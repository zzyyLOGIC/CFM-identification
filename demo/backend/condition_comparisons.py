"""Optional, owner-scoped comparison history; original research tasks are read-only."""
from copy import deepcopy
from hashlib import sha256
import json
import threading
import time

from cfm_id.condition_comparison import ConditionComparison
from .condition_storage import ComparisonStore, atomic_json


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                             separators=(',', ':'), allow_nan=False).encode()).hexdigest()


class ConditionComparisonService:
    def __init__(self, research):
        self.research = research
        self.store = ComparisonStore(research.storage / 'condition-comparisons')
        self.lock = threading.RLock()
        self.api = None

    def _api(self):
        if self.api is None:
            self.api = ConditionComparison()
        return self.api

    def _baseline(self, owner, source):
        if not isinstance(source, dict):
            raise ValueError('请选择已经完成的原分析。')
        if set(source) == {'run_id'}:
            view = self.research.view(owner, source['run_id'])
            if view['busy'] or view.get('error') or view.get('public_request') or view.get('review_kind'):
                raise ValueError('请先完成原分析，再建立条件对照。')
            result = view.get('result')
            context = dict(source=source, problem=view['case'], research=view.get('research_context', dict(synthetic=view.get('synthetic', False))),
                           input_receipt=view.get('attachment_report'))
            label = '本次分析'
            question = view['case'].get('question', view['case'].get('business_question', ''))
        elif set(source) == {'example_id', 'saved_index'}:
            if type(source['saved_index']) is not int or source['saved_index'] < 0:
                raise ValueError('示例历史记录编号无效。')
            example = next((x for x in self.research.examples if x['id'] == source['example_id']), None)
            if example is None or source['saved_index'] >= len(example.get('saved_runs', [])):
                raise ValueError('没有找到这个示例的原分析。')
            result = example['saved_runs'][source['saved_index']]['result']
            context = dict(source=source, problem=example['case'], scope=example.get('scope_note'))
            label = '示例历史分析（本地重新核验证书）'
            question = example['case']['business_question']
        else:
            raise ValueError('条件对照只能引用本会话的分析或网页已有的示例历史。')
        result = normalized_result(result)
        if not result or result.get('independent_replay') is not True:
            raise ValueError('原分析尚未通过核验。')
        return deepcopy(result), deepcopy(context), label, question

    def _path(self, owner, key):
        return self.store.folder(owner, key) / 'comparison.json'

    def _load(self, owner, key):
        try:
            doc = json.loads(self._path(owner, key).read_text('utf8'))
        except FileNotFoundError:
            raise ValueError('本会话没有这份条件对照。') from None
        if doc.get('baseline_sha256') != digest(dict(result=doc['baseline'], context=doc['context'])):
            raise ValueError('保存的原分析不一致，已停止对照。')
        return doc

    def prepare(self, owner, payload):
        if set(payload) != {'source'}:
            raise ValueError('只能提交原分析的引用，不能替换原题或证书。')
        with self.lock:
            baseline, context, label, question = self._baseline(owner, payload['source'])
            prepared = self._api().prepare(baseline, context=context)
            if not prepared['available']:
                return prepared
            key = digest(dict(owner=owner, binding=prepared['binding_digest']))[:32]
            path = self._path(owner, key)
            if not path.exists():
                doc = dict(id=key, source=deepcopy(payload['source']), label=label, question=question,
                    baseline=baseline, context=context, prepared=prepared, variants=[], created=time.time(),
                    baseline_sha256=digest(dict(result=baseline, context=context)))
                atomic_json(path, doc)
            return self.view(owner, key)

    def calculate(self, owner, payload):
        if set(payload) != {'id', 'binding_digest', 'target_id', 'changes', 'confirmed'}:
            raise ValueError('请求包含未开放的改动；原问题和材料不能在此修改。')
        with self.lock:
            doc = self._load(owner, payload['id'])
            baseline, context, _, _ = self._baseline(owner, doc['source'])
            if digest(dict(result=baseline, context=context)) != doc['baseline_sha256']:
                raise ValueError('原分析已经变化，请重新打开当前结果。')
            if payload['binding_digest'] != doc['prepared']['binding_digest']:
                raise ValueError('这份条件选择已过期，请重新打开对照。')
            if payload['confirmed'] is not True:
                raise ValueError('请点击计算，明确提交本次对照条件。')
            change_key = digest({k: payload[k] for k in ('binding_digest', 'target_id', 'changes')})
            if any(v['change_key'] == change_key for v in doc['variants']):
                return self.view(owner, doc['id'])
            report = self._api().compare(baseline, context=context,
                **{k: payload[k] for k in ('binding_digest', 'target_id', 'changes', 'confirmed')})
            # Persist a separate version. Never edit a task, its conditions,
            # estimates, Policy results or an existing certificate.
            doc['variants'].append(dict(change_key=change_key, created=time.time(), report=report,
                decision=dict(actor='local_user', selected_conditions=deepcopy(payload['changes']),
                    unchanged_conditions='Retained from this exact baseline; no additional empirical approval claimed.',
                    declaration='按所选条件计算对照，保留原分析。')))
            atomic_json(self._path(owner, doc['id']), doc)
            return self.view(owner, doc['id'])

    def view(self, owner, key):
        with self.lock:
            doc = self._load(owner, key)
            rows = []
            for variant in doc['variants']:
                r = variant['report']
                row = dict(created=variant['created'], change_key=variant['change_key'], **{k: r[k] for k in (
                    'state', 'target_id', 'target', 'baseline_state', 'baseline_interval',
                    'comparison_interval', 'changes', 'relation', 'independent_replay',
                    'unchanged_target_and_information')})
                row.update({k:r[k] for k in ('baseline_formula','comparison_formula','formula_latex',
                    'diagnostics','methods','parameters','baseline_parameters','bound_scope','sharp_for_original_model',
                    'baseline_formula_view','comparison_formula_view','parameter_conditions','baseline_parameter_conditions') if k in r})
                rows.append(row)
            numeric = [dict(key=v['key'], created=v['created'], variant_key=v['variant_key'],
                       **{k: value for k, value in v['report'].items() if k != 'numeric_proof'})
                       for v in doc.get('numeric_evaluations', [])]
            return dict(id=key, label=doc['label'], question=doc['question'], **doc['prepared'],
                variants=rows, numeric_evaluations=numeric, download='/api/conditions/download?id=' + key)

    def calculate_values(self, owner, payload):
        if set(payload) != {'id', 'binding_digest', 'target_id', 'variant_key', 'values', 'value_basis'}:
            raise ValueError('只能选择已保存的条件版本并填写均值，不能提交新证书或修改原题。')
        with self.lock:
            doc = self._load(owner, payload['id'])
            baseline, context, _, _ = self._baseline(owner, doc['source'])
            if digest(dict(result=baseline, context=context)) != doc['baseline_sha256']:
                raise ValueError('原分析已经变化，请重新打开当前结果。')
            if payload['binding_digest'] != doc['prepared']['binding_digest']:
                raise ValueError('这份条件选择已过期，请重新打开对照。')
            variant = None
            if payload['variant_key'] is not None:
                saved = next((v for v in doc['variants'] if v['change_key'] == payload['variant_key']), None)
                if not saved or saved['report']['target_id'] != payload['target_id']:
                    raise ValueError('没有找到本目标已保存的条件版本。')
                variant = saved['report']
            # Verify again even for duplicate requests: a runtime/source change
            # must not serve an earlier numeric calculation as a fresh result.
            report = self._api().calculate_values(baseline, context=context, variant=variant,
                **{k: payload[k] for k in ('binding_digest', 'target_id', 'values', 'value_basis')})
            key = digest(dict(binding=payload['binding_digest'], target=payload['target_id'],
                              variant=payload['variant_key'], values=report['parameter_values']))
            history = doc.setdefault('numeric_evaluations', [])
            if not any(v['key'] == key for v in history):
                history.append(dict(key=key, created=time.time(), variant_key=payload['variant_key'], report=report))
                atomic_json(self._path(owner, doc['id']), doc)
            return self.view(owner, doc['id'])

    def download(self, owner, key):
        with self.lock:
            return deepcopy(self._load(owner, key))


def normalized_result(result):
    """Retain the complete direct report while adding its public result envelope."""
    if not isinstance(result, dict):
        return result
    entry = result.get('joint_entry') or {}
    if 'state' not in result and entry.get('completed'):
        return dict(state=entry.get('state'), independent_replay=result.get('independent_replay'),
                    direct_verification=deepcopy(result))
    return result
