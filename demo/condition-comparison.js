/* Optional result-side comparison. No model calls or normal-workflow actions. */
(function(root) {
 'use strict';
 const mounts=new Map(),versions=new Set(['mean-order-d2-e1-1','finite-mean-joint-1']);
 const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const request=(path,payload)=>root.AutoCFMAPI.request(path,payload);
 function eligible(r){
  const route=r?.direct_verification?.joint_entry||r?.joint_entry;
  const cert=(r?.direct_verification?.proof||r?.proof)?.certificate||route?.native_result?.certificate;
  if(route?.operation==='NETWORK_RESPONSIVE_BOUNDS'||['RESPONSIVE_POLICY_OUTER_BOUND','NETWORK_MEAN_OUTER_BOUND'].includes(cert?.kind))return false;
  // Full-plan means and outcome definitions cannot be edited as assumptions.
  if(route?.projection?.version==='randomized-full-assignment-means/1')return false;
  if(r?.independent_replay===true&&route?.completed&&route.operation==='NETWORK_OBSERVATIONAL_EFFECTS'&&['ADJUSTED_LOCAL_OUTER_BOUNDS','ADJUSTED_IDENTIFIED_MEAN_CONSTRAINTS'].includes(cert?.kind)&&['POINT','PARTIAL','INCOMPATIBLE'].includes(route.state)&&(!r.state||r.state===route.state))return true;
  if(r?.independent_replay===true&&(!r.state||r.state==='POINT')&&route?.completed&&route.state==='POINT'&&['NETWORK_FINITE_POLICY','NETWORK_OBSERVATIONAL_POLICY'].includes(route.operation))return true;
  if(r?.independent_replay===true&&route?.completed&&route.operation==='BINARY_IV_SOURCE'&&['POINT','PARTIAL','INCOMPATIBLE'].includes(route.state)&&(!r.state||['POINT','PARTIAL','INCOMPATIBLE'].includes(r.state)))return true;
  if(r?.independent_replay===true&&route?.completed&&['DAG_SINGLE_SOURCE','DAG_JOINT_ID','NETWORK_OBSERVATIONAL_EFFECTS'].includes(route.operation)&&['POINT','NONIDENTIFIABLE'].includes(route.state)&&(!r.state||['POINT','NONIDENTIFIABLE'].includes(r.state)))return true;
  if(r?.independent_replay!==true||!['POINT','PARTIAL','BUNDLE_COMPLETE'].includes(r.state))return false;
  return versions.has(r.direct_verification?.joint_entry?.problem?.version)||versions.has(r.problem?.version)||
   (r.answers||[]).some(a=>a.independent_replay===true&&versions.has(a.native_evidence?.problem?.version));
 }
 function number(q){const [a,b='1']=String(q).split('/');return Number(a)/Number(b);}
 function interval(values,target){
  if(!values)return '条件互相冲突，不能给出效果范围';
  if(target.scale==='percentage_points')return '['+values.map(x=>new Intl.NumberFormat('zh-CN',{maximumFractionDigits:4}).format(number(x)*100)).join('，')+'] 个百分点';
  return '['+values.map(esc).join('，')+']（原目标单位）';
 }
 function conditionValue(row){
  const v=row.after||row;
  if(v.outcome_range){const d=v.outcome_range;return ('tolerance' in v?'允许均值差距最多 '+v.tolerance+' '+d.unit:'撤去可比性')+'；结果范围 ['+d.lower+'，'+d.upper+'] '+d.unit;}
  if('tolerance' in v)return '允许偏离最多 '+v.tolerance+'（原式单位）';
  if('lower' in v)return '['+v.lower+'，'+v.upper+']';
  if('relation' in v)return (v.adopted?'采用':'不采用')+'；'+({EQ:'等于',LE:'不大于',GE:'不小于'}[v.relation])+' '+v.rhs;
  return v.adopted?'采用':'不采用';
 }
 function sourceName(id){
  return String(id||'').replace(/^(study\/)?user_input_conditions/,'采用的假设与其他限制')
   .replace(/^(study\/)?user_input_data/,'数据记录了什么').replace(/^(study\/)?user_input_design/,'研究怎么开展').replace(/#L(\d+)$/,' · 第 $1 行');
 }
 function sourcesHTML(row){
  if(!row.sources?.length)return '<p class="cc-source-missing">'+esc(row.source_note||'原分析未保留逐条原文对应；这里展示的是保存的条件记录。')+'</p>';
  return '<details class="cc-sources"><summary>查看这条条件的原文</summary>'+row.sources.map(s=>
   '<div><p class="cc-source-name">'+esc(sourceName(s.source_id))+'</p><blockquote>'+esc(s.quote)+'</blockquote></div>').join('')+'</details>';
 }
 function rangeEvidence(row){
  const d=row.after?.outcome_range;if(!d)return '';
  return '<p class="cc-scope">结果范围由你依据原文确认，适用于原评价对象的所有相关安排；不是根据这批样本的最大最小值设定。</p>'+sourcesHTML({sources:[{source_id:d.source_id,quote:d.quote}]});
 }
 function fixedHTML(target){
  const rows=target.fixed_information||[];
  if(!rows.length)return '';
  return '<details class="cc-fixed-data"><summary>已知信息与保持不变的限制（'+rows.length+' 项）</summary><p class="cc-scope">已知总体数值、结果定义不作为假设开关；来源性质未明确的限制也保持原样。</p>'+rows.map(r=>
   '<div class="cc-fixed-item"><b>'+esc(r.label)+'</b><p>'+esc(r.description)+'</p>'+(r.sources?.length?sourcesHTML(r):'')+'</div>').join('')+'</details>';
 }
 function conclusion(r){
  if(r.diagnostics)return r.diagnostics.join(' ');
  if(r.state==='INCOMPATIBLE')return '修改后的条件不能同时成立。请检查条件；这不是“效果为零”。';
  const old=r.baseline_interval.map(number),now=r.comparison_interval.map(number);
  const same=old.every((v,i)=>v===now[i]);
  if(same)return '本次修改后，识别范围保持不变。';
  if(old[0]>0&&now[0]<=0)return '原条件下能确定效果为正；本次对照已不能确定效果一定为正。';
  if(old[1]<0&&now[1]>=0)return '原条件下能确定效果为负；本次对照已不能确定效果一定为负。';
  if(r.relation==='WEAKENED')return '少了所选限制，可确定的范围变宽。';
  if(r.relation==='STRENGTHENED')return '增加或收紧所选限制，可确定的范围变窄。';
  return '所选条件已改变，以下分别列出两次计算的范围。';
 }
 function resultHTML(values,target,formula,latex,state,view){
  if(view&&typeof DirectIDView!=='undefined')return '<div class="cc-formula">'+DirectIDView.jointCertificateHTML(view)+'</div>';
  if(formula){
   const rendered=latex&&root.ModelMath?.render?root.ModelMath.render('$$'+formula+'$$'):'<p class="cc-formula-text">'+esc(formula)+'</p>';
   return '<div class="cc-formula">'+rendered+'</div>';
  }
  if(!values&&state!=='INCOMPATIBLE')return '<p>未给出新的识别结论，请查看下方原因。</p>';
  return '<strong>'+interval(values,target)+'</strong>';
 }
 function parameterConditions(rows){
  if(!rows?.length)return '';
  return '<details class="cc-parameter-conditions"><summary>总体均值须满足的关系</summary>'+rows.map(r=>root.ModelMath?.render?root.ModelMath.render('$$'+r.latex+'$$'):'<p>'+esc(r.latex)+'</p>').join('')+'</details>';
 }
 function history(data,target){
  const rows=data.variants.map((r,i)=>({r,i})).filter(x=>x.r.target_id===target.id);
  if(!rows.length)return '';
  const labels={POINT:'可点识别',PARTIAL:'可确定界限',NEEDS_INPUT:'现有资料不足',UNSUPPORTED:'现有方法暂不支持',INCOMPATIBLE:'资料与条件不相容',NONIDENTIFIABLE:'图模型下不可点识别',RESOURCE_LIMIT:'超出当前计算规模',NO_FORMULA_YET:'当前方法未给出公式或证明',CHECK_BLOCKED:'对照核验未通过'};
  const baselineLegend=(target.parameters?.length?'<details><summary>原公式中的总体均值</summary>'+target.parameters.map(p=>'<p><b>'+esc(p.symbol)+'</b>：'+esc(p.description)+'</p>').join('')+'</details>':'')+parameterConditions(target.parameter_conditions);
  return '<div class="cc-history"><h4>同一问题的结果对照</h4><div class="cc-overview"><div class="cc-baseline"><span>原分析 · '+esc(labels[target.state]||target.state)+'</span>'+resultHTML(target.interval,target.target,target.formula,target.formula_latex,target.state,target.formula_view)+'<p>原有条件全部保留</p>'+baselineLegend+'</div>'+rows.map(({r,i})=>
   '<div><span>对照 '+(i+1)+' · '+esc(labels[r.state]||r.state)+'</span>'+resultHTML(r.comparison_interval,r.target,r.comparison_formula,r.formula_latex,r.state,r.comparison_formula_view)+'<p>'+r.changes.map(c=>esc(c.label)+'：'+esc(conditionValue(c.after))).join('<br>')+'</p></div>').join('')+'</div>'+rows.map(({r,i})=>'<section class="cc-version"><h4>对照 '+(i+1)+'</h4><p class="cc-conclusion">'+esc(conclusion(r))+'</p>'+parameterConditions(r.parameter_conditions)+(r.parameters?.length?'<details><summary>公式中的总体均值</summary>'+r.parameters.map(p=>'<p><b>'+esc(p.symbol)+'</b>：'+esc(p.description)+'</p>').join('')+'</details>':'')+'<details><summary>查看本组修改与原文</summary>'+r.changes.map(c=>
   '<p class="cc-change"><b>'+esc(c.label)+'</b>：'+esc(conditionValue(c.before))+' → '+esc(conditionValue(c.after))+'</p>'+('tolerance' in c.after?'<p class="cc-scope">'+esc(c.tolerance_unit)+'。'+esc(c.tolerance_scope)+'</p>':'')+sourcesHTML(c)+rangeEvidence(c)).join('')+
   '</details><p class="cc-proof">目标与固定信息未变 · '+(r.independent_replay?'原分析及对照证书均已核验':'原分析已核验；本组未生成新的结论证书')+'</p></section>').join('')+
   '<p class="cc-footnote">界限表示所列条件能确定的范围，不是置信区间。原来的估计结果仍对应原条件。</p><a class="cc-download" href="'+esc(root.AutoCFMAPI.url(data.download))+'">下载条件、结果和核验记录</a></div>';
 }
 function optionsHTML(target){return '<option value="">选择一项条件</option>'+target.options.map(o=>'<option value="'+esc(o.id)+'">'+esc(o.label)+(Array.isArray(o.scope)?'（'+o.scope.length+' 个对象）':Array.isArray(o.scope?.nodes)?'（'+o.scope.nodes.length+' 个对象）':'')+'</option>').join('');}
 function render(m){
  const d=m.data,body=m.node.querySelector('.cc-body');
  if(!d.available){body.textContent=d.message;return;}
  m.target=m.target&&d.targets.some(t=>t.id===m.target)?m.target:d.targets[0].id;
  const t=d.targets.find(t=>t.id===m.target);
  body.innerHTML='<p class="cc-intro">只改变下面选中的条件。问题、评价对象、数据和其他条件沿用原分析。</p>'+
   '<p class="cc-origin">'+esc(d.label)+'</p>'+
   (d.targets.length>1?'<label>要比较的问题<select class="cc-target">'+d.targets.map((v,i)=>'<option value="'+esc(v.id)+'"'+(v.id===t.id?' selected':'')+'>'+esc((i+1)+'．'+v.target.description)+'</option>').join('')+'</select></label>':'')+
   '<details class="cc-fixed"><summary>查看保持不变的问题与范围</summary><p>'+esc(d.question)+'</p><p>'+esc(t.target.description)+'</p>'+
   (t.target.population?'<p>评价对象：'+t.target.population.map(esc).join('、')+'；权重：'+t.target.weights.map(esc).join('、')+'。</p>':'')+
   '<p>'+esc(t.target.outcome)+'；'+esc(t.target.context)+'</p><p>原题资料与其余前提不变；更换数据或目标需要新建分析。</p></details>'+
   (root.ConditionCatalog?.html(t.condition_catalog)||'')+fixedHTML(t)+(t.options.length?'':'<p class="cc-source-missing">原分析未留下可安全修改的条件及来源对应。本次只展示保留的信息，不改原结论。</p>')+
   '<form class="cc-form"><label>要改变的条件<select class="cc-option"'+(!t.options.length?' disabled':'')+'>'+optionsHTML(t)+'</select></label><div class="cc-editor"></div>'+
   '<button type="button" class="secondary cc-add" disabled>加入本组条件</button><p class="cc-scope">只改一项可以直接计算；要一起改几项，逐项加入本组后再计算。</p><div class="cc-pending"></div>'+
   '<p class="cc-submit-note">每组都从原分析出发，只计算本组假设情境，不改原研究的采用决定，也不重新调用模型。</p><button type="submit" class="secondary cc-submit" disabled>计算本组对照</button><p class="cc-status" role="status" aria-live="polite"></p></form>'+history(d,t)+(root.ConditionValues?.html(d,t)||'');
  const targetSelect=body.querySelector('.cc-target');if(targetSelect)targetSelect.onchange=()=>{m.target=targetSelect.value;m.pending={};render(m);};
  body.querySelector('.cc-option').onchange=()=>editor(m);
  body.querySelector('.cc-add').onclick=()=>{try{const change=readChange(m);if(!change)return;m.pending=m.pending||{};m.pending[change.id]=change;body.querySelector('.cc-option').value='';editor(m);pending(m);}catch(e){body.querySelector('.cc-status').textContent=e.message;}};
  body.querySelector('.cc-form').onsubmit=event=>{event.preventDefault();calculate(m);};
  pending(m);
  root.ConditionValues?.attach(m,t,render);
 }
 function pending(m){
  const b=m.node.querySelector('.cc-body'),t=m.data.targets.find(t=>t.id===m.target),rows=Object.values(m.pending||{});
  b.querySelector('.cc-pending').innerHTML=rows.length?'<p><b>本组已选 '+rows.length+' 项</b></p>'+rows.map(c=>'<div class="cc-pending-item"><span>'+esc(t.options.find(o=>o.id===c.id).label)+'：'+esc(conditionValue(c))+'</span><button type="button" data-remove="'+esc(c.id)+'">移除</button></div>').join(''):'';
  b.querySelectorAll('[data-remove]').forEach(button=>button.onclick=()=>{delete m.pending[button.dataset.remove];pending(m);});
  b.querySelector('.cc-submit').disabled=!rows.length&&!b.querySelector('.cc-option').value;
  supportNotice(m);
 }
 function supportNotice(m){
  const b=m.node.querySelector('.cc-body'),t=m.data.targets.find(t=>t.id===m.target),o=t.options.find(o=>o.id===b.querySelector('.cc-option').value);
  const slot=b.querySelector('.cc-support');if(!slot||!o)return;
  const mode=b.querySelector('[name=adopted]');
  const action=['range','range_group'].includes(o.kind)?'CHANGE_MEAN_RANGE':mode?.value==='relaxed'?'RELAX':
   mode?.value==='false'?'WITHDRAW':!o.adopted?'ADOPT_IN_SCENARIO':null;
  let record=t.condition_catalog?.options.find(x=>x.id===o.id);
  if(o.outcome_range_required&&b.querySelector('[name=outcome_confirmed]')?.checked&&record?.action_support?.[action]?.state==='NEEDS_INPUT'){
   record={...record,action_support:{...record.action_support,[action]:{...record.action_support[action],state:'CHECK_ON_RUN',reason:'范围已填写并确认。提交后核对原文和本组条件，再计算界限。'}}};
  }
  slot.innerHTML=root.ConditionCatalog?.notice(record,action,Object.keys(m.pending||{}).some(id=>id!==o.id))||'';
 }
 function needsOutcomeRange(o,mode){
  const action=mode==='relaxed'?'RELAX':mode==='false'?'WITHDRAW':null;
  return o.outcome_range_required&&action&&(!o.outcome_range_actions||o.outcome_range_actions.includes(action));
 }
 function editor(m){
  const b=m.node.querySelector('.cc-body'),t=m.data.targets.find(t=>t.id===m.target),o=t.options.find(o=>o.id===b.querySelector('.cc-option').value);
  const e=b.querySelector('.cc-editor');b.querySelector('.cc-status').textContent='';
  b.querySelector('.cc-add').disabled=!o;
  if(!o){e.innerHTML='';pending(m);return;}
  let html='<div class="cc-condition-card"><span class="cc-role">'+esc(o.role)+'</span><p>原分析：<b>'+esc(conditionValue(o))+'</b></p>';
  if(o.scope)html+='<p class="cc-scope">适用对象：'+o.scope.map(esc).join('、')+'。</p>';
  if(o.scope_note)html+='<p class="cc-scope">'+esc(o.scope_note)+'</p>';
  html+=sourcesHTML(o)+'</div>';
  if(o.kind==='order')html+='<p class="cc-scope">只改变上述对象的这条均值假设。其余安排保持不变；适用于原题列出的全部完整安排。</p>';
  if(o.kind==='linear')html+='<details><summary>原条件的表达式与出处</summary><p>'+Object.entries(o.coefficients).map(([k,v])=>esc(v)+' × '+esc(k)).join(' + ')+'</p><p>'+esc(o.description)+'</p></details>';
  if(['range','range_group'].includes(o.kind))html+='<div class="cc-range"><label>对照下限<input name="lower" value="'+esc(o.lower)+'" required autocomplete="off"></label><label>对照上限<input name="upper" value="'+esc(o.upper)+'" required autocomplete="off"></label></div><p class="cc-scope">可填写小数或分数。这是对总体均值的条件，不能用样本最小值、最大值代替。</p>';
  else html+='<label>本次对照<select name="adopted"><option value="true"'+(o.adopted?' selected':'')+'>'+ (o.adopted?'保留原条件':'在对照中采用这项条件')+'</option>'+(o.can_relax?'<option value="relaxed">'+esc(o.tolerance_action_label||'允许小幅偏离')+'</option>':'')+'<option value="false"'+(!o.adopted?' selected':'')+'>'+(o.adopted?'撤去这项条件':'仍不采用')+'</option></select></label><p class="cc-scope">不采用表示不再要求这条假设成立，不表示相反的假设成立。</p>'+(o.can_relax?'<div class="cc-tolerance" hidden><label>最大允许偏离<input name="tolerance" placeholder="例如 0.05 或 1/20" autocomplete="off"></label><p class="cc-scope">'+esc(o.tolerance_unit)+'。'+esc(o.tolerance_scope)+' 这是你为本次对照设定的范围，不是数据估计值。</p></div>':'');
  if(o.kind==='linear')html+='<div class="cc-range"><label>关系<select name="relation">'+Object.entries({EQ:'等于',LE:'不大于',GE:'不小于'}).map(([k,v])=>'<option value="'+k+'"'+(o.relation===k?' selected':'')+'>'+v+'</option>').join('')+'</select></label><label>右侧数值<input name="rhs" value="'+esc(o.rhs)+'" required autocomplete="off"></label></div>';
  if(o.outcome_range_required)html+='<fieldset class="cc-outcome-range"><legend>结果本身能取到什么范围</legend><p>'+esc(o.outcome_definition)+'</p><p class="cc-scope">使用原结果定义的范围。例如评分限定在 0–100 分，填 0 和 100；不能填这批样本出现的最小值和最大值。没有这项依据时，先保留原分析。</p><div class="cc-range"><label>结果下限<input name="outcome_lower" autocomplete="off"></label><label>结果上限<input name="outcome_upper" autocomplete="off"></label></div><label>原单位<input name="outcome_unit" placeholder="例如：分" autocomplete="off"></label><label>依据哪份原材料<select name="outcome_source">'+(o.range_sources||[]).map(s=>'<option value="'+esc(s.source_id)+'">'+esc(s.label||sourceName(s.source_id))+'</option>').join('')+'</select></label><details class="cc-range-original"><summary>查看所选材料</summary><blockquote></blockquote></details><label>说明取值范围的原文<textarea name="outcome_quote" rows="3" placeholder="从原材料摘录结果定义，保留其范围和适用对象。"></textarea></label><label class="cc-range-confirm"><input type="checkbox" name="outcome_confirmed">我确认上述范围来自原结果定义，单位未变，适用于原评价对象在所有相关安排下的结果。</label><p class="cc-scope cc-range-reuse">这是你对范围的确认。本次对照会单独记录，原分析和估计结果不变。</p></fieldset>';
  e.innerHTML=html+'<div class="cc-support"></div>';b.querySelector('.cc-submit').disabled=false;
  const rangeSource=e.querySelector('[name=outcome_source]');
  if(rangeSource){
   const sourceText=()=>{e.querySelector('.cc-range-original blockquote').textContent=(o.range_sources||[]).find(s=>s.source_id===rangeSource.value)?.quote||'';};
   const last=m.pending?.[o.id]?.outcome_range||Object.values(m.pending||{}).map(c=>c.outcome_range).find(Boolean)||[...(m.data.variants||[])].reverse().filter(v=>v.target_id===m.target).map(v=>v.changes.find(c=>c.after.outcome_range)?.after.outcome_range).find(Boolean);
   if(last){for(const [name,key] of Object.entries({lower:'lower',upper:'upper',unit:'unit',source:'source_id',quote:'quote'}))e.querySelector('[name=outcome_'+name+']').value=last[key];e.querySelector('[name=outcome_confirmed]').checked=last.confirmed===true;e.querySelector('.cc-range-reuse').textContent='沿用你上次确认的结果范围。只改允许偏差时，不必再次填写；修改范围或依据后需重新确认。';}
   const changed=()=>{e.querySelector('[name=outcome_confirmed]').checked=false;e.querySelector('.cc-range-reuse').textContent='范围或依据已修改，请重新确认后计算。';supportNotice(m);};
   e.querySelectorAll('.cc-outcome-range input:not([type=checkbox]),.cc-outcome-range textarea').forEach(x=>x.addEventListener('input',changed));
   rangeSource.onchange=()=>{sourceText();changed();};sourceText();
   e.querySelector('[name=outcome_confirmed]').onchange=()=>{
    e.querySelector('.cc-range-reuse').textContent=e.querySelector('[name=outcome_confirmed]').checked?
     '已确认本次范围。只改允许偏差时，不必再次填写；修改范围或依据后需重新确认。':
     '请确认范围来自原结果定义，再计算对照。';
    supportNotice(m);
   };
  }
  if(['route_condition','dag_absence'].includes(o.kind)){const select=e.querySelector('[name=adopted]');select.querySelector('[value=true]').remove();select.value='false';}
  const mode=e.querySelector('[name=adopted]');
  if(mode){mode.onchange=()=>{const box=e.querySelector('.cc-tolerance');if(box)box.hidden=mode.value!=='relaxed';const range=e.querySelector('.cc-outcome-range');if(range)range.hidden=!needsOutcomeRange(o,mode.value);supportNotice(m);};mode.onchange();}
  supportNotice(m);
 }
 function readChange(m){
  const b=m.node.querySelector('.cc-body'),t=m.data.targets.find(t=>t.id===m.target),o=t.options.find(o=>o.id===b.querySelector('.cc-option').value);
  if(!o)return null;
  const fields=new FormData(b.querySelector('form')),change={id:o.id};
  if(['range','range_group'].includes(o.kind)){change.lower=fields.get('lower');change.upper=fields.get('upper');}
  else {change.adopted=fields.get('adopted')!=='false';if(fields.get('adopted')==='relaxed'){change.tolerance=String(fields.get('tolerance')||'').trim();if(!change.tolerance)throw Error('请填写最大允许偏离。');}else if(o.kind==='linear'){change.relation=fields.get('relation');change.rhs=fields.get('rhs');}}
  if(needsOutcomeRange(o,fields.get('adopted'))){
   const value=name=>String(fields.get('outcome_'+name)||'').trim();
   if(!['lower','upper','unit','quote'].every(k=>value(k))||fields.get('outcome_confirmed')!=='on')throw Error('请填写并确认原结果定义的范围、单位和原文依据；不能使用样本极值。');
   change.outcome_range={lower:value('lower'),upper:value('upper'),unit:value('unit'),source_id:value('source'),quote:value('quote'),basis:'OUTCOME_DEFINITION',scope:'ALL_ORIGINAL_TARGET_POTENTIAL_OUTCOMES',confirmed:true};
  }
  return change;
 }
 async function calculate(m){
  if(m.busy)return;
  const b=m.node.querySelector('.cc-body'),form=b.querySelector('form'),changes={...(m.pending||{})};
  try{const change=readChange(m);if(change)changes[change.id]=change;}catch(e){b.querySelector('.cc-status').textContent=e.message;return;}
  if(!Object.keys(changes).length)return;
  m.busy=true;form.querySelectorAll('button,input,select,textarea').forEach(x=>x.disabled=true);
  b.querySelector('.cc-status').textContent='正在检查可用方法并核验结果…';
  try{
   m.data=await request('/api/conditions/compare',{id:m.data.id,binding_digest:m.data.binding_digest,target_id:m.target,changes:Object.values(changes),confirmed:true});
   m.pending={};
   render(m);m.node.querySelector('.cc-status').textContent='对照已保存，原分析保持不变。';
  }catch(error){b.querySelector('.cc-status').textContent='本次未完成：'+error.message;form.querySelectorAll('button,input,select,textarea').forEach(x=>x.disabled=false);}
  finally{m.busy=false;}
 }
 function attach(container,source,result){
  if(!container||!eligible(result))return;
  const key=JSON.stringify(source);let m=mounts.get(key);
  if(m&&m.result!==JSON.stringify(result)){mounts.delete(key);m=null;}
  if(!m){
   const node=document.createElement('details');node.className='condition-comparison';
   node.innerHTML='<summary>比较另一组条件 <span>可选</span></summary><div class="cc-body"></div>';
   m={node,source,result:JSON.stringify(result),data:null,busy:false};mounts.set(key,m);
   node.addEventListener('toggle',async()=>{
    if(!node.open||m.data||m.busy)return;
    m.busy=true;node.querySelector('.cc-body').textContent='正在核对原分析…';
    try{m.data=await request('/api/conditions/prepare',{source});render(m);}
    catch(error){node.querySelector('.cc-body').textContent='暂时无法建立对照：'+error.message;}
    finally{m.busy=false;}
   });
  }
  container.appendChild(m.node);
 }
 root.ConditionComparisonUI={attach,eligible};
})(window);
