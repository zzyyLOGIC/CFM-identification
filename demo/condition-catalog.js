/* Shared explanation of server-derived comparison permissions; no routing. */
(function(root){
 'use strict';
 const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const names={WITHDRAW:'撤去',RELAX:'允许偏离',ADOPT_IN_SCENARIO:'在对照中采用',
  ADD_BOUNDED_RESTRICTION:'在对照中限定差距',CHANGE_MEAN_RANGE:'修改均值范围',
  RELAX_DERIVED_LINK:'允许均值对应有偏差',REMOVE_LINK_WITHIN_DECLARED_RANGE:'仅保留结果范围'};
 function notice(option,action,hasOtherChanges=false){
  const s=option?.action_support?.[action];if(!s)return '';
  const label={UNSUPPORTED:'当前方法暂不支持',NEEDS_INPUT:'还缺相应资料',CHECK_ON_RUN:'提交后重新计算并核验'}[s.state];
  if(!label)return '';
  const prefix=s.scope==='SINGLE_CHANGE'?'单独'+(names[action]||'修改')+'这一项：':'';
  return '<aside class="cc-support-note" data-support-state="'+esc(s.state)+'"><p><b>'+esc(prefix+label)+'</b></p><p>'+esc(s.reason)+'</p>'+
   (hasOtherChanges?'<p>本组还包含其他修改。上面是单项说明，整组能否计算会重新检查。</p>':s.combination_note?'<p>'+esc(s.combination_note)+'</p>':'')+'</aside>';
 }
 function html(c){
  if(!c)return '<p class="muted">这份历史记录未保存逐项条件目录；下方仅展示已保存的对照。</p>';
  return `<details class="condition-catalog"><summary>哪些可以对照，哪些保持不变</summary>
   ${c.options.map(o=>`<article><h4>${esc(o.label)}</h4><p>原分析：${esc(o.baseline)}</p><p>可做的对照：${o.actions.map(a=>esc(names[a]||a)).join('、')}。</p><p>${esc(o.meaning)}</p>
   ${o.actions.filter(a=>['UNSUPPORTED','NEEDS_INPUT'].includes(o.action_support?.[a]?.state)).map(a=>notice(o,a)).join('')}
   ${o.basis==='DERIVED_MEAN_RELATION'?'<p class="muted">这条关系由原识别推导得到，不是材料里另行采用的一条独立假设。</p>':''}
   ${o.sources?.length?`<details><summary>原文依据</summary>${o.sources.map(s=>`<blockquote>${esc(s.quote)}</blockquote>`).join('')}</details>`:''}
   ${o.source_status==='RECORD_ONLY'?'<p class="muted">原记录保留了数学条件及范围，但没有逐条原文引用。</p>':''}</article>`).join('')}
   <p><b>保持不变：</b>${c.retained.map(esc).join('；')}。</p>
   ${c.unavailable.length?`<h4>当前不能单独放宽的内容</h4><ul>${c.unavailable.map(u=>`<li><b>${esc(u.label)}</b>：${esc(u.reason)}</li>`).join('')}</ul>`:''}
   ${c.boundary?`<p class="muted">${esc(c.boundary)}</p>`:''}
   </details>`;
 }
 function changeLabel(record,delta){
  // Both fields are canonical rational strings from the backend; do not round
  // a very small nonzero tolerance into the exact-comparability case.
  const found=record.condition_changes?.find(x=>String(x.delta)===String(delta));
  return found?.label||'δ = '+delta+'（本组情境）';
 }
 root.ConditionCatalog={html,changeLabel,notice};
})(window);
