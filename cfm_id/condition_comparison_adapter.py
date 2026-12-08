"""Standalone ID adapter for the existing, source-bound condition comparisons.

No estimation/Policy imports, no model calls, and no scientific approval.
The host must provide its own retained original case and verified result.
"""
from contextlib import contextmanager
from hashlib import sha256
from importlib import import_module
from pathlib import Path
import json
import sys


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                             allow_nan=False).encode('utf8')).hexdigest()


class ConditionComparisonAdapter:
    ROUTES = {
        'NETWORK_FINITE_POLICY': ('research_partial.route_condition_variants', ('POINT',)),
        'NETWORK_OBSERVATIONAL_POLICY': ('research_partial.route_condition_variants', ('POINT',)),
        'BINARY_IV_SOURCE': ('research_partial.iv_condition_variants', ('POINT', 'PARTIAL', 'INCOMPATIBLE')),
        'DAG_SINGLE_SOURCE': ('research_partial.dag_condition_variants', ('POINT', 'NONIDENTIFIABLE')),
        'DAG_JOINT_ID': ('research_partial.dag_condition_variants', ('POINT',)),
        'NETWORK_OBSERVATIONAL_EFFECTS': ('research_partial.local_condition_variants', ('POINT', 'PARTIAL', 'INCOMPATIBLE')),
    }

    def __init__(self, *, locations=None):
        if locations is not None:
            raise ValueError('Standalone identification uses its own installed sources.')
        self.root = Path(__file__).resolve().parents[1]
        self.fingerprint = self._fingerprint()

    def _fingerprint(self):
        prefixes = ('cfm_id', 'cfm_id_llm', 'cfm_id_bridge', 'pfn_pipeline', 'research_partial')
        for name, module in tuple(sys.modules.items()):
            if name.split('.')[0] in prefixes and getattr(module, '__file__', None):
                if not Path(module.__file__).resolve().is_relative_to(self.root):
                    raise ValueError('CONFLICTING_IDENTIFICATION_SOURCE')
        files = {}
        for prefix in prefixes:
            for path in sorted((self.root / prefix).rglob('*.py')):
                files[path.relative_to(self.root).as_posix()] = sha256(path.read_bytes()).hexdigest()
        return digest(files)

    @contextmanager
    def verified(self):
        if self._fingerprint() != self.fingerprint:
            raise ValueError('识别实现已变化，请重新启动服务并重新打开原分析。')
        try:
            yield
        finally:
            if self._fingerprint() != self.fingerprint:
                raise ValueError('计算期间识别实现发生变化，本次对照不能交付。')

    def describe(self, problem, certificate, source_entry=None):
        with self.verified():
            from research_partial.condition_variants import describe
            return describe(problem, certificate, source_entry)

    def compare(self, problem, certificate, changes, source_entry=None):
        with self.verified():
            from research_partial.condition_variants import compare
            return compare(problem, certificate, changes, source_entry)

    @classmethod
    def _route(cls, report):
        entry = report.get('joint_entry') or {}
        module, states = cls.ROUTES.get(entry.get('operation'), (None, ()))
        if module is None or entry.get('state') not in states:
            raise ValueError('该识别结果尚未接入条件对照。')
        if entry.get('operation') == 'NETWORK_OBSERVATIONAL_EFFECTS' and ((report.get('proof') or {}).get('certificate') or {}).get('kind') in ('ADJUSTED_LOCAL_OUTER_BOUNDS', 'ADJUSTED_IDENTIFIED_MEAN_CONSTRAINTS'):
            module = 'research_partial.adjusted_mean_condition_variants'
        return import_module(module)

    def describe_route(self, case, report):
        with self.verified():
            return self._route(report).describe(case, report)

    def compare_route(self, case, report, changes):
        with self.verified():
            return self._route(report).compare(case, report, changes)

    def describe_numeric_route(self, case, report):
        if ((report.get('proof') or {}).get('certificate') or {}).get('kind') not in ('ADJUSTED_LOCAL_OUTER_BOUNDS', 'ADJUSTED_IDENTIFIED_MEAN_CONSTRAINTS'):
            return dict(available=False, parameters=[])
        with self.verified():
            from research_partial.numeric_condition_values import describe
            return describe(case, report)

    def calculate_numeric_route(self, case, report, variant, values):
        with self.verified():
            from research_partial.numeric_condition_values import calculate
            return calculate(case, report, variant, values)
