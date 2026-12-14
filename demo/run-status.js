'use strict';
// Shared by the standalone and team ID views. Actions come from the host API.
window.IdentificationStatus = (() => {
 const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 let sending = false;
 const formHomes = new Map();
 function placeForm(node, parent) {
  if(!node)return;
  if(!formHomes.has(node)){const marker=document.createComment('ID form position');node.before(marker);formHomes.set(node,marker);}
  if(parent){if(node.parentElement!==parent)parent.append(node);}
  else {const marker=formHomes.get(node);if(node.previousSibling!==marker)marker.after(node);}
 }
 function focus(selector) {
  const node = [...document.querySelectorAll(selector)].find(e => !e.hidden);
  if (!node) return false;
  for (let e=node;e;e=e.parentElement) if(e.tagName==='DETAILS') e.open=true;
  node.scrollIntoView({behavior:'smooth',block:'center'});
  const input=node.querySelector('textarea,select,input,button');if(input)input.focus({preventScroll:true});
  return true;
 }
 function render(run, perform, options={}) {
  const f=run.feedback;if(!f || f.version!=='identification-feedback/1')return false;
  let card=document.getElementById('id-run-status');
  if(!card){
   card=document.createElement('section');card.id='id-run-status';card.className='id-run-status';card.setAttribute('aria-live','polite');
   document.getElementById('progress').before(card);
   card.innerHTML='<div class="id-status-summary"></div><div class="id-status-progress"></div><div class="id-status-actions"></div><p class="id-status-action-message" role="status"></p><div class="id-status-input"></div>';
   card.querySelector('.id-status-progress').append(document.getElementById('progress'));
   // Keep each existing form and its listeners; do not create a second form.
   if(options.moveForms!==false&&options.moveForms!=='identification')for(const id of ['review','network-conditions','clarification']){const el=document.getElementById(id);if(el)card.querySelector('.id-status-input').append(el);}
  }
  if(options.moveForms==='identification'){
   const slot=card.querySelector('.id-status-input');
   const kind=run.public_request?.kind;
   placeForm(document.getElementById('review'),['SCIENCE_REVIEW','CLARIFICATION','FIELD_REVIEW','METHOD_READING_REVIEW','READING_RECHECK','READING_CHANGE_REVIEW','INFORMATION_REVIEW'].includes(kind)?slot:null);
   for(const id of ['network-conditions','clarification'])placeForm(document.getElementById(id),slot);
  }
  card.querySelector('.id-status-input').hidden=!!run.busy;
  const progressNode=document.getElementById('progress');
  if(f.progress?.downstream){if(progressNode.parentElement!==card.parentElement)card.before(progressNode);}
  else if(progressNode.parentElement!==card.querySelector('.id-status-progress'))card.querySelector('.id-status-progress').append(progressNode);
  const en=f.language==='en';card.dataset.category=f.category;
  const details=f.issue?.details||[];
  const summary='<h3>'+esc(f.title)+'</h3><p>'+esc(f.message)+'</p>'+
   (f.retained?.length?'<p class="id-status-retained">'+(en?'Retained: ':'已保留：')+f.retained.map(esc).join(en?', ':'、')+'</p>':'')+
   (details.length?'<details><summary>'+(en?'What needs attention':'查看具体原因')+'</summary><ul>'+details.map(s=>'<li>'+esc(s)+'</li>').join('')+'</ul></details>':'')+
   (run.error&&f.issue?'<details class="id-status-diagnostics"><summary>'+(en?'Technical details':'技术诊断')+'</summary><p>'+esc(run.error.code)+(run.error.http_status?' · HTTP '+esc(run.error.http_status):'')+'</p></details>':'');
  const summaryBox=card.querySelector('.id-status-summary');
  if(summaryBox.dataset.content!==summary){summaryBox.innerHTML=summary;summaryBox.dataset.content=summary;}
  if(run.busy&&!f.progress?.downstream){
   const progress=document.getElementById('progress');
   progress.innerHTML='<span class="spinner"></span>'+esc(f.progress.label);
  }
  const legacyRetry=document.getElementById('retry-reading');if(legacyRetry)legacyRetry.hidden=true;
  const legacyError=document.getElementById('run-error');
  if(run.error&&legacyError&&!f.progress?.downstream)legacyError.hidden=true;
  const box=card.querySelector('.id-status-actions');box.replaceChildren();
  // The questions and confirmation form already contain their submit button.
  const actions=(f.actions||[]).filter(a=>!['clarify','conditions'].includes(a.id));
  for(const [i,action] of actions.entries()){
   const b=document.createElement('button');b.type='button';b.className=i===0?'primary':'secondary';b.textContent=action.label;b.disabled=run.busy||sending;
   if(action.model_request)b.title=en?'This action sends a model request.':'此操作会调用模型。';
   b.onclick=async()=>{
    if(sending)return;
    const message=card.querySelector('.id-status-action-message');message.textContent='';
    if(action.kind==='focus'){
     if(!focus(action.selector))message.textContent=en?'Refresh the task to view the current operation.':'请刷新任务状态后查看当前可用操作。';
     return;
    }
    if(action.requires_ack&&!window.confirm(en?'The earlier request may have reached the model service. Retrying may incur another charge. Continue?':'上次请求可能已到达模型服务，重新请求可能再次计费。是否继续？'))return;
    sending=true;box.querySelectorAll('button').forEach(x=>x.disabled=true);
    try{await perform(action, f.binding);}
    catch(error){message.textContent=/STALE|已变化/.test(error.message)?(en?'The task changed. Refresh before continuing.':'任务状态已变化，请刷新后再操作。'):(en?'This action did not complete. Your materials and results are retained.':'本次操作未完成，原材料与已有结果保留。请刷新后查看当前状态。');}
    finally{sending=false;box.querySelectorAll('button').forEach(x=>x.disabled=!!run.busy);}
   };
   box.append(b);
  }
  if(actions.some(a=>a.model_request)){
   const note=document.createElement('span');note.className='id-status-cost';note.textContent=en?'Retrying sends a model request.':'重新核对会调用模型。';box.append(note);
  }
  return true;
 }
 function disconnected(){
  const progress=document.getElementById('progress');
  if(progress)progress.textContent='与网页服务的连接暂时中断，正在重新获取任务状态；不会重复提交分析。';
 }
 function unavailable(){
  const card=document.getElementById('id-run-status');
  if(card){card.dataset.category='stale';card.querySelector('.id-status-summary').innerHTML='<h3>暂时找不到这次运行</h3><p>可能是服务已重新启动，或当前浏览器会话已变化。请保留已有下载记录；需要重新运行时，回到输入区检查材料后提交。</p>';card.querySelector('.id-status-actions').replaceChildren();card.querySelector('.id-status-input').hidden=true;}
  const progress=document.getElementById('progress');if(progress)progress.textContent='已停止获取这次运行的状态，没有重新发送模型请求。';
 }
 return {render,disconnected,unavailable};
})();
