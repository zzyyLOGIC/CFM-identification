/* Optional, conditional mean-value calculations. No LLM or estimate calls. */
(function(root){
 'use strict';
 const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 function versions(data,target){return [{key:'',label:'原分析',parameters:target.numeric_values.parameters},
  ...data.variants.map((v,i)=>({v,i})).filter(({v})=>v.target_id===target.id&&v.independent_replay&&v.parameters?.length)
  .map(({v,i})=>({key:v.change_key,label:'对照 '+(i+1),parameters:v.parameters}))];}
 function bounds(r){
  if(r.status==='INCOMPATIBLE')return '这组均值与所选条件不能同时成立';
  const tex=v=>String(v).includes('/')?'\\frac{'+String(v).split('/').join('}{')+'}':String(v);
  const f=r.status==='POINT'?'\\tau='+tex(r.lower):'\\tau\\in['+tex(r.lower)+','+tex(r.upper)+']';
  return root.ModelMath?.render?root.ModelMath.render('$$'+f+'$$'):esc('['+r.lower+'，'+r.upper+']');
 }
 function history(data,target){
  const choices=versions(data,target),rows=(data.numeric_evaluations||[]).filter(r=>r.target_id===target.id);
  if(!rows.length)return '';
  return '<div class="ccnum-history"><h4>数值试算记录</h4>'+rows.map((r,i)=>{
   const label=choices.find(v=>v.key===(r.variant_key||''))?.label||'已保存条件版本';
   const reason=r.optimization==='COMPUTED'?(r.tightened?'共同概率与均值限制一起计算后，范围进一步缩小。':'联合计算后的范围与原外界一致。'):
    r.reason==='ORIGINAL_CONDITIONS_INCOMPATIBLE'?'原条件已不相容，本次没有给出效果区间。':
    r.reason==='NO_JOINT_MEAN_COORDINATES'?'本版本沿用已核验公式代入；没有另建联合求解。':'当前联合计算超出规模限制，保留原公式的有效外界。';
   return '<section class="ccnum-record"><h4>试算 '+(i+1)+' · '+esc(label)+'</h4><p class="cc-scope">'+r.parameters.map((p,j)=>'m'+(j+1)+' = '+esc(r.parameter_values[p.id])).join('；')+'</p>'+
    '<div class="cc-results"><div><span>原公式代入</span><div class="cc-formula">'+bounds(r.original_evaluation)+'</div></div><div><span>本次具体界限</span><div class="cc-formula">'+bounds(r.result)+'</div></div></div>'+
    '<p>'+esc(r.state==='INCOMPATIBLE'?'这些数值与本组条件冲突，不代表原材料有误。':reason)+'</p>'+
    '<p class="cc-proof">按所填总体均值计算 · 证书已核验 · 原分析保留</p></section>';
  }).join('')+'<p class="cc-footnote">界限以这组总体均值和条件为前提，不是置信区间。当前不保证最紧，也不判断端点能否取到；外界非空不等于已证明完整模型可实现。</p>'+
   '<a class="cc-download" href="'+esc(root.AutoCFMAPI.url(data.download))+'">下载数值、条件和核验证书</a></div>';
 }
 function html(data,target){
  if(!target.numeric_values?.available)return '';
  return '<details class="ccnum-panel"><summary>代入均值查看具体界限</summary><p>公式中的均值是总体均值。这里可填写数值试算，不改原资料，也不替换估计结果；样本平均值不能直接当作已知总体均值。</p>'+
   '<form class="ccnum-form"><label>采用哪组条件<select class="ccnum-version">'+versions(data,target).map(v=>'<option value="'+esc(v.key)+'">'+esc(v.label)+'</option>').join('')+'</select></label><div class="ccnum-fields"></div>'+
   '<button type="submit" class="secondary ccnum-submit">按填写的均值计算</button><p class="ccnum-status" role="status" aria-live="polite"></p></form>'+history(data,target)+'</details>';
 }
 function attach(m,target,refresh){
  const panel=m.node.querySelector('.ccnum-panel');if(!panel)return;
  const form=panel.querySelector('form'),select=form.querySelector('select'),fields=form.querySelector('.ccnum-fields');
  const choices=versions(m.data,target),state=m.numericDraft?.target===target.id?m.numericDraft:{target:target.id,key:'',values:{}};
  if(choices.some(v=>v.key===state.key))select.value=state.key;
  panel.open=!!m.numericOpen;
  panel.addEventListener('toggle',()=>{m.numericOpen=panel.open;});
  const draw=()=>{
   const chosen=choices.find(v=>v.key===select.value);
   fields.innerHTML=chosen.parameters.map((p,j)=>'<label><span>m'+(j+1)+' · '+esc(p.description)+'</span><small>范围：'+esc(p.lower)+' 至 '+esc(p.upper)+'</small><input required type="text" inputmode="decimal" maxlength="100" data-parameter="'+esc(p.id)+'" aria-label="m'+(j+1)+'" value="'+esc(state.values[p.id]??'')+'" placeholder="填写总体均值，例如 25 或 1/4"></label>').join('');
  };
  select.onchange=()=>{form.querySelectorAll('[data-parameter]').forEach(i=>state.values[i.dataset.parameter]=i.value);state.key=select.value;draw();};draw();
  form.onsubmit=async e=>{
   e.preventDefault();if(m.busy)return;
   const values=Object.fromEntries([...form.querySelectorAll('[data-parameter]')].map(i=>[i.dataset.parameter,i.value.trim()]));
   m.numericDraft={target:target.id,key:select.value,values};m.numericOpen=true;m.busy=true;
   const button=form.querySelector('button'),status=form.querySelector('.ccnum-status');button.disabled=true;status.textContent='正在计算并核验证书…';
   try{
    m.data=await root.AutoCFMAPI.request('/api/conditions/values',{id:m.data.id,binding_digest:m.data.binding_digest,target_id:target.id,
     variant_key:select.value||null,values,value_basis:'CONDITIONAL_PARAMETER_VALUES'});
    refresh(m);
   }catch(error){status.textContent=error.message;button.disabled=false;}
   finally{m.busy=false;}
  };
 }
 root.ConditionValues={html,attach};
})(window);
