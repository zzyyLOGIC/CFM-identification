'use strict';
const $=s=>document.querySelector(s), esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let csrf='', examples=[], selected=null, runId=null, timer=null, current=null, reviewSignature='', records={}, rowBindings=[], reviewSubmitting=false, querySubmitting=false, serviceFeatures=[], conditionTerms={};
let coverageInfo=null;
const uiText=(zh,en)=>window.IdLanguage?.text(zh,en)??zh;
const exampleCopy=x=>window.IdLanguage?.example(x)??x;
// Reuse the optional comparison widget with this ID-only server's CSRF/session.
window.AutoCFMAPI={request:(path,payload)=>api(path,payload),url:path=>path};
function conditionResult(result){
 if(result&&!result.state&&result.joint_entry?.completed)
  return {state:result.joint_entry.state,independent_replay:result.independent_replay,direct_verification:result};
 return result;
}

let providerCatalog={},savedConnection=null,providerSettingsDirty=false,displayedConnection='',providerTouched=false;
const names={POINT:'可点识别',PARTIAL:'可确定上下界',NEEDS_INPUT:'需要补充信息',CHECK_BLOCKED:'审核未通过',REVIEW_REQUIRED:'等待研究者审核',READING_RECHECK_REQUIRED:'读取需要复核',UNSUPPORTED:'当前方法未覆盖',ADAPTER_NOT_CONNECTED:'此类问题暂未接通',NO_ADAPTER:'估计目标未接通',ESTIMATED:'估计已完成',FAILED:'本次执行未完成'};
const stageNames={PREPARING:'整理输入',READING:'读取业务',SELECT_QUERY:'选择问题',REVIEW_REQUIRED:'等待核对',READING_FACTS:'读取事实',IDENTIFYING:'计算并验证识别结果',ESTIMATING:'效应估计',RESULT:'执行结束',STOPPED:'本次分析已停止'};
const labels={query:'业务目标与研究结构',source:'事实及来源',notes:'备注与缺项',information:'总体信息来源',plan:'目标与方法计划',data:'估计数据检查',binding:'数据与研究变量对应',science:'识别条件',field_role:'字段归属',value_state:'取值与确定程度',source_coverage:'引用是否完整',assignment_outcome_independence:'完整分配与潜在结果独立',consistency:'观察结果与实际完整安排一致',finite_conditional_means:'条件均值存在且有限',network_fixed_before_treatment:'网络在处理前固定',fixed_conditioning_matches_reviewed_query:'固定背景与已确认问题一致',conditioning_is_only_fixed_pretreatment_study_background:'背景仅限固定处理前条件',node_feature_order_and_original_outcome_scale:'节点、特征顺序及原始结果尺度一致',data_population_treatment_outcome_and_fixed_context_match:'数据与目标的对象、变量和背景一致',outcome_observation_ignorable_for_estimator:'结果观测机制符合估计要求',preprocessing_and_frozen_model_applicability_reviewed:'已核对预处理和冻结模型适用范围'};
const choiceLabels={PENDING:'待核对',ACCEPTED:'确认',REJECTED:'拒绝',MATERIAL_GAP:'原材料确实缺项',READING_ERROR:'模型读取错误',NONBLOCKING_COMMENT:'不阻断的说明',DEFER_TO_MATHEMATICS:'交由数学检查',REPRESENTED:'已在事实中保留',SOURCE_STATES_MISSING:'原文明示缺失',OMITTED_ESTIMATION_NOTE:'遗漏的纯估计说明'};
Object.assign(labels,{
 selected_query_matches_native_target:'将要计算的目标，是否仍是用户提出的问题？',
 complete_model_and_constraints_preserved:'全部已有信息与限制是否完整保留？',
 method_requests_and_projections_preserved:'交给定理的对象与信息转换是否正确？',
 target_policy_population_and_weights:'政策、评价名单与权重是否对应原问？',
 network_assignment_and_variable_meaning:'网络、随机分配与变量含义是否对应材料？',
 all_information_and_restrictions_preserved:'总体信息和科学限制是否完整交接？',
 source_entailment:'原文是否支持这里采用的解释？',
 known_assignment_law:'分配规则已明确，包括联合安排的概率',
 full_vector_randomization:'完整分配向量与潜在结果独立',
 fixed_pretreatment_network:'合作网络在处理前确定并固定',
 finite_conditional_first_moments:'所需条件均值存在且有限',
 a4_source_0:'总体信息声明 1：可用范围与来源已确认',
 target_kind_and_comparison:'效应类别与比较两端保持一致',
 treatment_same_variable_and_0_1_coding_without_transformation:'数据与研究使用同一个处理变量和 0/1 编码',
 outcome_same_variable_units_scale_and_direction_without_transformation:'结果变量、单位、尺度和方向完全对应',
 context_same_fixed_pretreatment_background_without_added_selection:'固定背景对应，未增加新的筛选条件'
});
function methodLabel(id){return coverageInfo?.method_labels?.[id]||'识别方法（见验证记录）';}
async function api(path,body){const res=await fetch(path,{method:body===undefined?'GET':'POST',headers:body===undefined?{}:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:body===undefined?undefined:JSON.stringify(body)});const value=await res.json();if(!res.ok)throw Object.assign(Error(value.error||'请求未完成'),{code:value.code||value.error,status:res.status});return value;}
function message(text,error=false){$('#input-message').textContent=text;$('#input-message').className='message'+(error?' error':'');}
function syncProviderOptions(h){
 const select=$('#provider'), providers=h.providers||{}, prior=select.value;
 providerCatalog=providers;savedConnection=h;
 const html=Object.entries(providers).map(([id,p])=>`<option value="${esc(id)}">${esc(p.label||p.model||id)}</option>`).join('');
 if(select.innerHTML!==html)select.innerHTML=html;
 const configured=h.configured&&providers[h.provider]?h.provider:null;
 select.value=(!providerTouched&&configured) || (providers[prior]?prior:null) || configured || Object.keys(providers)[0] || '';
}
function connectionFields(force=false){
 const id=$('#provider').value,p=providerCatalog[id]||{},h=savedConnection||{};
 const config=h.configured&&h.provider===id?{...p,...h.model_settings}:p;
 const signature=id+JSON.stringify(config);
 if(force||(!providerSettingsDirty&&displayedConnection!==signature)){
  const models=p.models||[p.model].filter(Boolean);
  $('#model-id').innerHTML=models.map(m=>`<option value="${esc(m)}">${esc(m)}</option>`).join('')+'<option value="__custom__">其他模型，自行填写…</option>';
  $('#model-id').value=models.includes(config.model)?config.model:'__custom__';
  $('#custom-model-id').value=models.includes(config.model)?'':config.model||'';
  $('#custom-model-field').hidden=$('#model-id').value!=='__custom__';
  $('#model-base-url').value=config.base_url||'';
  $('#model-workspace').value=config.workspace_id||'';
  $('#output-token-parameter').value=config.output_token_parameter||'max_tokens';
  $('#model-json-mode').value=String(config.json_mode!==false);displayedConnection=signature;
 }
 $('#provider-note').textContent=p.note||'';$('#provider-verification').textContent=p.verification||'';
 const docs=$('#provider-docs');docs.hidden=!/^https:\/\//.test(p.docs_url||'');docs.href=docs.hidden?'':p.docs_url;
 $('#workspace-field').hidden=id!=='claude';$('#custom-protocol').hidden=id!=='custom';
 window.IdLanguage?.localize($('#api-settings'));
}
function connectionInput(){
 const id=$('#provider').value;
 return {model:($('#model-id').value==='__custom__'?$('#custom-model-id').value:$('#model-id').value).trim(),base_url:$('#model-base-url').value.trim().replace(/\/+$/,''),
  ...(id==='claude'?{workspace_id:$('#model-workspace').value.trim()}:{}),
  ...(id==='custom'?{output_token_parameter:$('#output-token-parameter').value,json_mode:$('#model-json-mode').value==='true'}:{})};
}
function connectionError(error){
 const labels={MODEL_ID_REQUIRED:'请填写所选平台已开通的模型 ID。',MODEL_BASE_URL_INVALID:'请填写 HTTPS Base URL，不含密钥、查询参数或末尾的 /chat/completions。',PROVIDER_ENDPOINT_MISMATCH:'此地址不属于所选服务。使用中转服务请选择 SUFE 或“其他 OpenAI 兼容服务”。',MODEL_WORKSPACE_INVALID:'请检查 Claude 工作空间 ID。',MODEL_SETTINGS_INVALID:'模型连接参数格式不正确。',PROVIDER_PROTOCOL_MISMATCH:'所选官方接口的协议参数不匹配。',RUN_ALREADY_BUSY:'当前任务正在运行，完成后再修改模型连接。'};
 return labels[error.message]||error.message;
}
async function health(){const h=await api('/api/health');csrf=h.csrf;serviceFeatures=h.features||[];conditionTerms=h.condition_terms||{};coverageInfo=h.coverage_summary||null;renderUploadLimits();syncProviderOptions(h);connectionFields();updateConnectionLabels();if(!h.configured)$('#api-settings').open=true;return h;}
function updateConnectionLabels(){
 const h=savedConnection;
 if(!h)return;
 $('#connection').textContent=uiText('本地服务已连接','Connected');
 const status=$('#key-status');
 if($('#api-key').value)status.textContent=uiText('密钥已导入，请保存模型设置','Save settings to use this key');
 else if(providerSettingsDirty)status.textContent=uiText('设置已更改，请保存','Unsaved changes');
 else status.textContent=h.configured?uiText('已保存 ','Saved · ')+(h.providers[h.provider].label||h.provider)+' · '+(h.model_settings?.model||h.providers[h.provider].model):uiText('尚未配置 API Key','No API key saved');
}
function claim(x){if(x===null||x===undefined)return '未提供';if(typeof x==='string')return x==='UNKNOWN'?'原文未提供／保持未知':x;if(x.value!==undefined)return x.value??x.reason??x.state;if(x.reason)return x.reason;if(x.kind&&Object.keys(x).length===1)return x.kind;return JSON.stringify(x,null,2);}
function selects(options,value,attrs=''){return `<select ${attrs}>${options.map(x=>`<option value="${esc(x)}" ${x===value?'selected':''}>${esc(choiceLabels[x]||x)}</option>`).join('')}</select>`;}
function renderExamples(){
 $('#example-count').textContent=uiText(`${examples.length} 个示例 · 栏内滚动`,`${examples.length} examples`);
 const card=(source,i)=>{
  const x=exampleCopy(source);
  const citation=uiText(x.citation?.label, x.citation?.label?.replace(/^(?:改编自 |场景改编自 |方法背景：|准则依据：)/,''));
  return `<article class="example"><span class="tag">${esc(x.badge)}</span><h3>${esc(x.title)}</h3><p>${esc(x.description)}</p>${x.scope_note?`<p class="muted">${esc(x.scope_note)}</p>`:''}${x.citation&&/^https:\/\//.test(x.citation.url)?`<p><a href="${esc(x.citation.url)}" target="_blank" rel="noopener noreferrer">${esc(citation)}</a></p>`:''}<div class="example-actions"><button class="text-button" data-load="${i}">${uiText("载入并修改 →","Load example →")}</button><button class="text-button" data-view="${i}">${x.saved||x.saved_runs?.length?uiText('查看历史结果','Saved results'):uiText('看输入材料','Materials')}</button></div></article>`;
 };
 const main=examples.map((x,i)=>({x,i})).filter(({x})=>x.featured!==false).sort((a,b)=>(a.x.display_order??99)-(b.x.display_order??99));
 const extra=examples.map((x,i)=>({x,i})).filter(({x})=>x.featured===false);
 $('#examples').innerHTML=main.map(({x,i})=>card(x,i)).join('')+(extra.length?`<details style="grid-column:1/-1"><summary>${uiText(`基础例子与缺条件追问（${extra.length} 项）`,`More examples (${extra.length})`)}</summary><p class="muted">${uiText("缺条件例子用于演示追问，预期不会直接给出识别公式。历史记录不保证本次模型读取成功。","Some examples need a follow-up. A new run may differ from a saved result.")}</p>${extra.map(({x,i})=>card(x,i)).join('')}</details>`:'');
 $('#examples').onclick=e=>{if(e.target.dataset.load!==undefined)loadExample(examples[+e.target.dataset.load]);if(e.target.dataset.view!==undefined)showExample(examples[+e.target.dataset.view]);};
 return main[0]?.x;
}
function exampleMaterialsHTML(x){
 const files=x.network_files;
 const fileHTML=files?'<section class="example-file-material"><h4>随示例载入的文件</h4><label><input type="checkbox" id="use-example-network" checked>使用这两份关系文件</label><p>'+files.files.map(f=>`<a href="/api/example-file?id=${encodeURIComponent(x.id)}&role=${encodeURIComponent(f.role)}" download>${esc(f.label)}（CSV）</a>`).join(' · ')+'</p><p class="muted">名单每行一个对象，关系表每行一对编号。上传自己的文件后，将使用新文件中的名单和关系。</p></section>':'';
 const sourceHTML=s=>{
  const optional=(x.reference_only_sources||[]).includes(s.source_id);
  const field=`<textarea rows="4" class="source-edit" aria-label="${esc(s.label||s.source_id)}">${esc(s.text)}</textarea>`;
  return `<article class="source-doc" data-source="${esc(s.source_id)}"><label><input type="checkbox" class="include-source" ${optional?'':'checked'}>${esc(s.label||s.source_id)}${optional?'（可选）':''}</label>`+
   ((x.collapsed_source_ids||[]).includes(s.source_id)?`<details class="source-table"><summary>展开完整关系表并编辑</summary>${field}</details>`:field)+'</article>';
 };
 const shown=new Set();
 const groups=(x.material_groups||[]).map(group=>{
  const sources=x.case.sources.filter(s=>group.source_ids.includes(s.source_id)&&!shown.has(s.source_id));
  sources.forEach(s=>shown.add(s.source_id));
  return sources.length?`<details class="material-group"><summary>${esc(group.title)}</summary><p class="muted">${esc(group.description)}</p>${sources.map(sourceHTML).join('')}</details>`:'';
 }).join('');
 return fileHTML+'<p class="muted">下面是这道示例的配套说明，可按实际情况修改。分析前提需要另行确认。</p>'+groups+x.case.sources.filter(s=>!shown.has(s.source_id)).map(sourceHTML).join('');
}
function recordTimingNote(update){
 if(!update)return '';
 if(update.record_timing==='PLANNED')return '<p class="muted">'+uiText('这些记录尚待收集，未代入数值。','These records are still to be collected. No values have been used.')+'</p>';
 if(update.record_timing==='RECORDED'&&!update.pending_fields?.length)return '<p class="muted">'+uiText('已按补充说明核对记录范围。','The records have been checked against your reply.')+'</p>';
 return '';
}
function replyProgressHTML(report){
 // Report only the fields accepted by the update and still open in this revision.
 const update=report?.network_update,entry=report?.joint_entry;
 if(entry?.state!=='NEEDS_INPUT'||!update?.pending_fields?.length||!update.fields?.length)return '';
 const changed=update.fields,open=update.pending_fields;
 const records=k=>k==='information'||k.startsWith('information.');
 let message='';
 if(changed.includes('design')&&open.every(records)){
  message=uiText('已记下分配方式。还需核对记录。','The assignment rule is saved. Please clarify the remaining details about the records.');
 }else if(changed.some(records)){
  message=uiText('已记下你补充的记录信息。请看下面尚未明确的部分。','Your update to the records is saved. The remaining questions are below.');
 }
 return message?'<p class="muted">'+message+'</p>':'';
}
// The interface locale is independent of the text and scientific choices.
function showAssumptionChoices(reset=false){
 const group=$('#id-assumptions');
 if(!group)return;
 const en=window.IdLanguage?.english??false;
 const choices=Array.from(group.querySelectorAll('input[type=checkbox]'));
 if(reset){for(const item of choices)item.checked=false;group.open=false;}
 for(const el of document.querySelectorAll('#id-assumptions [data-copy-en],#go-to-network-files')){
  if(!el.dataset.copyZh)el.dataset.copyZh=el.textContent;
  el.textContent=en?el.dataset.copyEn:el.dataset.copyZh;
  el.lang=en?'en':'zh-CN';
 }
 const count=choices.filter(e=>e.checked).length;
 $('#assumptions-status').textContent=en?(count?count+' selected':'Optional'):(count?'已选 '+count+' 项':'可选');
}
if(window.IdLanguage)window.addEventListener('id-languagechange',()=>{
 showAssumptionChoices();
 updateConnectionLabels();
 renderUploadLimits();
 if(examples.length){
  const open=$('#examples > details')?.open;
  renderExamples();
  if(open && $('#examples > details'))$('#examples > details').open=true;
  showSelectedExample();
 }
 if(current)showRunHeading(current);
 const diff=$('#result .answer-difference');
 if(diff && current?.result)diff.outerHTML=AnswerDifference.html(current.result,uiText,esc);
});
showAssumptionChoices();
$('#question').addEventListener('input',()=>showAssumptionChoices());
$('#id-assumptions')?.addEventListener('change',()=>showAssumptionChoices());
$('#go-to-network-files')?.addEventListener('click',event=>{
 event.preventDefault();
 const panel=$('#network-input');
 panel.open=true;panel.scrollIntoView({block:'start'});
 panel.querySelector('summary').focus({preventScroll:true});
});
function loadExample(x,{focusInput=true}={}){
 selected=x;
 $('#question').value=x.case.business_question;showAssumptionChoices(true);
 $('#synthetic').checked=true;
 $('#selected-example').hidden=false;
 showSelectedExample();
 $('#example-practice').hidden=!x.clarification_practice;
 $('#example-practice').innerHTML=clarificationPracticeHTML(x);
 $('#example-documents').hidden=false;
 $('#example-sources').innerHTML=exampleMaterialsHTML(x);
 window.IdLanguage?.localize($('#example-sources'));
 if(x.network_files&&!$('#network-nodes').files.length&&!$('#network-edges').files.length){
  const d=x.network_files.declaration;
  $('#network-kind').value=d.kind;
  $('#network-completeness').value=d.completeness;
  $('#network-description').value=d.description;
 }
 message('');
 if(focusInput)$('#question').focus();
}
function clearInput(){selected=null;$('#question').value='';showAssumptionChoices(true);$('#documents').value='';$('#network-nodes').value='';$('#network-edges').value='';$('#network-description').value='';$('#network-kind').value='';$('#network-completeness').value='UNKNOWN';resetTableInputs();$('#file-list').innerHTML='';$('#selected-example').hidden=true;$('#example-documents').hidden=true;$('#example-practice').hidden=true;$('#example-practice').innerHTML='';$('#synthetic').checked=false;message('');}
$('#question').oninput=showSelectedExample;
function showSelectedExample(){
 if(!selected)return;
 const changed=$('#question').value.trim()!==selected.case.business_question.trim();
 $('#selected-example').innerHTML=changed
  ? `<div class="example-material-notice">${uiText('问题文字已修改，原来的配套材料仍会一起提交。','Your question changed. The original example files are still attached.')} <button type="button" id="check-example-materials" class="text-button">${uiText('核对配套材料 →','Review files →')}</button></div>`
  : `<div class="selected">${uiText('已载入「'+esc(selected.title)+'」及配套材料。','Example loaded. The question and files keep their original language.')}</div>`;
 if(changed)$('#check-example-materials').onclick=()=>{$('#example-documents').open=true;$('#example-documents').scrollIntoView({behavior:'smooth',block:'start'});};
};
function literatureComparisonHTML(x){const a=x.literature_comparison;if(!a)return '';return `<details class="optional literature-comparison"><summary>改编来源与公式依据：${esc(a.label)}</summary><p>${esc(a.verdict)}</p><ul>${a.checks.map(t=>`<li>${esc(t)}</li>`).join('')}</ul><p class="muted">${esc(a.execution_boundary)}</p></details>`;}
function clarificationPracticeHTML(x){const p=x.clarification_practice;return p?`<details class="optional"><summary>${esc(p.title)}</summary><p>${esc(p.answer)}</p><p class="muted">${esc(p.note)}</p></details>`:'';}
function showExample(x){
 $('#saved').hidden=false;$('#saved-title').textContent=x.title;
 const box=$('#saved-result');box.innerHTML=literatureComparisonHTML(x);
 const saved=x.saved_runs||[];
 if(saved.length){
  const note=document.createElement('p');note.className='muted';note.textContent=x.verification_note||'历史结果；打开对照时重新核验证书。';box.append(note);
  saved.forEach((r,index)=>{const item=document.createElement('section');
   item.innerHTML='<h3>'+esc(r.title)+'</h3>'+resultHTML(r.result,null);box.append(item);
   window.ConditionComparisonUI?.attach(item,{example_id:x.id,saved_index:index},conditionResult(r.result));
  });
 }else if(x.saved){box.innerHTML+=resultHTML(x.saved,null);}
 else{box.innerHTML+='<p>'+esc(x.case.business_question)+'</p><p class="muted">'+esc(x.verification_note||'该示例用于现场重新读取。')+'</p>';}
 box.insertAdjacentHTML('beforeend',clarificationPracticeHTML(x));$('#saved').scrollIntoView({behavior:'smooth',block:'start'});
}
async function upload(file,role){const bytes=new Uint8Array(await file.arrayBuffer());let parts=[];for(let i=0;i<bytes.length;i+=32768)parts.push(String.fromCharCode(...bytes.subarray(i,i+32768)));return {name:file.name,role,content:btoa(parts.join(''))};}
$('#documents').onchange=()=>{$('#file-list').innerHTML=Array.from($('#documents').files).map(f=>`<span class="file-chip">${esc(f.name)} · ${(f.size/1024).toFixed(0)} KB</span>`).join('');};
$('#key-file').onchange=async()=>{let text=await $('#key-file').files[0]?.text();if(text!==undefined){$('#api-key').value=text.trim();text=null;$('#key-file').value='';updateConnectionLabels();}};
$('#save-key').onclick=async()=>{let key=$('#api-key').value.trim();$('#api-key').value='';try{const provider=$('#provider').value,settings=connectionInput(),savedUrl=savedConnection?.model_settings?.base_url||providerCatalog[provider]?.base_url,reuse_key=!key&&savedConnection?.configured&&savedConnection.provider===provider&&settings.base_url===savedUrl;if(!key&&!reuse_key)throw Error('请导入所选服务的 API Key，再保存连接。');await api('/api/credentials',{provider,key,reuse_key:!!reuse_key,settings});key=null;providerSettingsDirty=false;await health();$('#api-settings').open=false;message('模型连接已保存到本机内存；尚未测试账号权限，开始读取时才发出 API 请求。');}catch(e){key=null;message(connectionError(e),true);}};
$('#clear-key').onclick=async()=>{await api('/api/credentials',{provider:$('#provider').value,key:''});$('#api-key').value='';await health();};
$('#clear-input').onclick=clearInput;$('#close-saved').onclick=()=>$('#saved').hidden=true;
$('#provider').onchange=()=>{providerTouched=true;providerSettingsDirty=true;$('#api-key').value='';$('#key-file').value='';connectionFields(true);$('#key-status').textContent=uiText('已切换服务，请导入对应密钥并保存','Enter the key for this provider and save.');};
for(const selector of ['#model-id','#custom-model-id','#model-base-url','#model-workspace','#output-token-parameter','#model-json-mode'])$(selector).oninput=()=>{providerSettingsDirty=true;updateConnectionLabels();};
$('#model-id').onchange=()=>{$('#custom-model-field').hidden=$('#model-id').value!=='__custom__';providerSettingsDirty=true;updateConnectionLabels();};
$('#start').onclick=async()=>{
 if($('#start').disabled)return;$('#start').disabled=true;
 try{const local=$('#reading-mode').value==='network_local_review';providerTouched=true;if(!local && providerSettingsDirty)throw Error('模型连接已修改，请先保存模型设置。');if(!local && !$('#allow-send').checked)throw Error('请先确认允许将业务文字与提取材料发送给所选模型。');const h=await health();if(!local && !h.configured)throw Error('请先配置 API Key。');if(!local && $('#provider').value!==h.provider)throw Error('所选模型与已配置密钥不对应，请先保存模型设置。');if(!serviceFeatures.includes('background_reading_review'))throw Error('后台仍是旧版本。请更新本地服务后使用自动流程；当前已保存的读取不会被删除。');if($('#question').value.trim().length<3)throw Error('请先描述业务问题。');$('#start').disabled=true;
 const uploadInput=await buildUploadInput();await checkUploadInput(uploadInput);
 const response=await api('/api/start',{question:$('#question').value,provider:local?null:$('#provider').value,reading_mode:$('#reading-mode').value,...uploadInput,...inputSelection(),synthetic:$('#synthetic').checked,allow_send:!local,automatic_review:true});runId=response.id;history.replaceState(null,'','#run='+runId);reviewSignature='';$('#workspace').hidden=false;$('#saved').hidden=true;$('#workspace').scrollIntoView({behavior:'smooth',block:'start'});message('已开始分析。上方输入框的后续修改不影响本次运行。');poll();
 }catch(e){message(e.message,true);}finally{$('#start').disabled=false;}
};
async function poll(){
 clearTimeout(timer);const requestedRun=runId;
 try{const run=await api('/api/run?id='+encodeURIComponent(requestedRun));if(runId!==requestedRun)return;current=run;renderRun(run);if(run.busy)timer=setTimeout(poll,1600);}
 catch(e){
  if(runId!==requestedRun)return;
  if(e.code==='RUN_NOT_FOUND'||[404,410].includes(e.status)){window.IdentificationStatus?.unavailable();if(current)current={...current,busy:false};$('#start').disabled=false;return;}
  window.IdentificationStatus?.disconnected();timer=setTimeout(poll,3000);
 }
}
function boundContrastHTML(report){
 const proof=report.proof,target=report.effective_answer?.target;
 if(!proof?.bound_fields||!target)return '';
 const items=[['评价对象',target.population,'population'],['原设计分配的变量',proof.assigned_variable,'treatment'],
              ['比较两端',[target.intervention,target.reference],'ends']];
 return '<details class="bound-contrast"><summary>核验采用的目标与原文</summary>'+items.map(([label,value,key])=>{
  const spans=proof.bound_fields[key]||[];
  return '<h4>'+esc(label)+'</h4><p>'+esc(Array.isArray(value)?value.join(' / '):value)+'</p>'+
   spans.map(s=>'<blockquote>'+esc(s.source_id)+' · '+esc(s.quote)+'</blockquote>').join('');
 }).join('')+'</details>';
}
function reviewClaimHTML(item,entry){
 // Localize only the generated labels around the exact bound target.
 // Free text and any extra scope in a different review format stay verbatim.
 const t=entry?.reading?.dag_target?.value;
 if(item.code==='target'&&t?.treatments?.length===1&&t.outcome?.length===1&&
    item.quote===t.context+'；设定 '+t.treatments[0]+'；结果 '+t.outcome[0]){
  return esc(t.context)+' · <span class="id-copy">本题设定</span> '+esc(t.treatments[0])+
    ' · <span class="id-copy">结果变量</span> '+esc(t.outcome[0]);
 }
 return esc(item.quote);
}
// Only explain a shortfall actually identified in the independent source
// review. A model answer or a decision about another group is never evidence.
function premiseGapHTML(item,entry){
 const receipt=entry?.audit?.network_premises;
 if(!item.requires_choice||receipt?.version!=='network-premises/1')return '';
 const rows=(entry.reading?.conditions||[]).map((c,i)=>({c,path:'conditions.'+i})).filter(x=>x.c.code===item.code);
 if(rows.length!==1||rows[0].c.status!=='UNKNOWN')return '';
 const path=rows[0].path;
 if(!entry.audit.findings?.some(x=>x.field===path&&x.verdict==='MATCH'))return '';
 const explanations={
  DRAW_ONLY:'材料说明了如何抽签。还需确认抽签与各对象可能出现的结果是否无关。',
  OWN_PROSPECTS_ONLY:'材料只说明每个对象的抽签与自身的结果无关。这里还要考虑其他对象的结果。',
  ASSIGNMENT_LOG_ONLY:'材料说明了谁接受了处理。还需确认记录的结果对应当时整套安排。',
  LINKS_OR_TIMING_ONLY:'有关系记录，还需确认关系何时确定、研究期间是否保持不变。',
  GROUPING_ONLY:'材料定义了同伴如何分组。组别相同时，换一批同伴会不会改变平均结果？',
  TWO_STAGE_RULE_ONLY:'材料说明了两次抽签的规则。最终名单相同时，第一轮方案还会影响结果吗？',
  ASSIGNMENT_LAW_ONLY:'材料给出了安排的概率。还需确认在相同背景下，不同安排能否直接比较。',
  BOUNDS_OR_TABLE_ONLY:'材料给出了范围或均值。求界时还需要知道是否有其他限制。'
 };
 const key=receipt[path];
 return Object.hasOwn(explanations,key)?'<span class="premise-gap">'+esc(explanations[key])+'</span>':'';
}
function decisionScopeHTML(scope,code){
 const graph=scope.assignment_scope==='DECLARED_VARIABLE_CAUSAL_MODEL';
 const labels={
  DECLARED_VARIABLE_CAUSAL_MODEL:'本次因果图中声明的变量与干预。',
  DECLARED_BINARY_IV_MODEL:'本次人群、邀请、实际处理与结果。',
  ALL_COMPLETE_ASSIGNMENTS:code==='consistency'?'无论哪套安排实际执行，每条记录都按当时的完整安排解释。':'本次研究的所有完整处理安排。',
  OBSERVED_CONSISTENCY:'每条记录对应的实际完整安排。',
  FIXED_PRETREATMENT_NETWORK:'分配前确定并在研究期间保持不变的关系。',
  TARGET_EVENT_MEANS:'仅限所列问题中需要比较的平均结果。'
 };
 const label=Object.hasOwn(labels,scope.assignment_scope)?labels[scope.assignment_scope]:'';
 const names=scope.nodes||[];
 const units=scope.population?esc(scope.population):'<span class="id-copy">'+(graph?'变量数':'对象数')+'</span> · '+names.length+
  (names.length&&names.length<=8?'<br>'+esc(names.join(', ')):'');
 const roster=!scope.population&&names.length>8?'<details><summary class="id-copy">查看完整名单</summary><p>'+esc(names.join(', '))+'</p></details>':'';
 return '<details class="condition-choice-scope"><summary><span class="id-copy">适用范围</span>'+
  (scope.target_indices?' · <span class="id-copy">问题</span> '+scope.target_indices.map(i=>i+1).join(', '):'')+'</summary><p>'+
  esc([scope.outcome,scope.period].filter(Boolean).join(' · '))+'</p><p>'+units+'</p>'+
  (label?'<p class="id-copy">'+label+'</p>':'')+roster+'</details>';
}
function renderNetworkConditions(run){
 const panel=$('#network-conditions'), form=$('#network-condition-form'), sheet=run.result?.condition_review;
 panel.hidden=!sheet||run.result.estimation_handoff_allowed||run.result.population_ate?.completed||(run.result.joint_entry?.completed&&!run.result.joint_entry?.pending_review)||
  ['COMPLETED','INCOMPLETE'].includes(run.result.local_targets?.state)||run.busy;
 if(panel.hidden)return;
 const saved=run.result.review_record?.decisions||{};
 // Polling a running study must not reset a choice being edited. An identical
 // sheet in another run, however, must never inherit the previous user's edit.
 const reviewRenderKey=JSON.stringify([run.id,sheet.binding,!!run.result.joint_entry?.pending_review,saved]);
 if(form.dataset.reviewRenderKey!==reviewRenderKey){
  form.dataset.reviewRenderKey=reviewRenderKey;
  form.dataset.binding=sheet.binding;
  $('#network-condition-message').textContent='';
  const reviewLabel=item=>item.code==='single_period_response'
    ?uiText('跨期影响的适用范围','Which periods are covered by the no-carryover assumption')
    :item.label;
  const fields=sheet.items.map(item=>`<label><b>${esc(reviewLabel(item))}</b><span>${esc(item.quote)}</span><select required name="${esc(item.code)}"><option value="">请选择</option><option value="ADOPTED">本次采用</option><option value="UNSURE">暂不确定</option><option value="DECLINED">本次不采用</option></select></label>`).join('');
  const bundle=run.result.joint_entry?.operation==='NETWORK_LOCAL_BUNDLE';
  $('#network-condition-items').innerHTML=bundle?'<p>下方已分别列出每个问题的名单和权重。请确认以下原材料中的研究前提；确认不会扩大它们的适用范围。</p><ul>'+sheet.items.filter(x=>!['targets','information'].includes(x.code)).map(x=>'<li>'+esc(x.quote)+'</li>').join('')+'</ul><details><summary>有不同意见或暂不确定：展开调整</summary>'+fields+'</details>':fields;
  const choices=sheet.decision_format==='condition-decisions/1';
  const alreadyChosen=x=>run.result.joint_entry?.pending_review&&saved[x.code]==='ADOPTED';
  const edited=x=>['UNSURE','DECLINED'].includes(saved[x.code]);
  const pending=sheet.items.filter(x=>(x.requires_choice===true&&!alreadyChosen(x))||(choices&&edited(x)));
  if(choices){
   const known=sheet.items.filter(x=>!pending.includes(x));
   // Some reviews also ask whether an invitation can discourage participation.
   // Only the standalone inventory check can be phrased as a yes/no question.
   const inventory=item=>run.result.joint_entry?.operation==='BINARY_IV_SOURCE'&&
     item.code==='complete_model'&&item.requires_choice&&!item.source_fields?.length;
   const decisionOptions=item=>inventory(item)
    ?'<option value="">'+uiText('请选择','Choose an option')+'</option><option value="ADOPTED">'+uiText('已列全','Yes, the list is complete')+'</option><option value="DECLINED">'+uiText('未列全','No, there are other conditions')+'</option><option value="UNSURE">暂不确定</option>'
    :'<option value="">请选择是否采用</option><option value="ADOPTED">本次采用</option><option value="DECLINED">本次不采用</option><option value="UNSURE">暂不确定</option>';
   const gap=item=>alreadyChosen(item)?'':premiseGapHTML(item,run.result.joint_entry);
   const field=item=>{
    const reason=gap(item);
    const explanation=reason&&item.code==='consistency'?'':'<span>'+esc(item.explanation||item.quote)+'</span>';
    return '<label class="condition-choice"><b>'+esc(reviewLabel(item))+'</b>'+explanation+reason+
     (item.required_scopes||[item.required_scope]).filter(Boolean).map(scope=>decisionScopeHTML(scope,item.code)).join('')+
     '<select required name="'+esc(item.code)+'">'+decisionOptions(item)+'</select></label>';
   };
   const single=pending.length===1&&(inventory(pending[0])||gap(pending[0]));
   const lead=single?'':pending.some(edited)?'<h4>上次未采用或未决定的条件</h4>':
    '<h4>需要你决定的前提</h4><p class="condition-choice-note">以下前提在材料中尚未明确采用。请逐项选择；不采用或暂不确定时，本次不会按这些前提计算。</p>';
   $('#network-condition-items').innerHTML=(pending.length?lead+pending.map(field).join(''):'')+
    (known.length?'<section class="condition-known"><h4>已核对的内容</h4><ul>'+known.map(x=>'<li><b>'+esc(reviewLabel(x))+'</b>'+
     (alreadyChosen(x)&&x.requires_choice?'<p>本次已确认采用。</p>':['information','observed_data_scope','outcome_domain'].includes(x.code)||x.quote.length>320?'<details><summary>查看说明与原文</summary><p>'+esc(x.quote)+'</p></details>':'<p>'+reviewClaimHTML(x,run.result.joint_entry)+'</p>')+'</li>').join('')+'</ul><details><summary>有不同意见，展开修改</summary>'+known.map(field).join('')+'</details></section>':'');
  }
  if(bundle){
   const summaries=(run.result.joint_entry.parts||[]).filter(p=>p.state==='READY')
     .map(p=>comparisonSummary(p.comparison)).join('');
   if(summaries)$('#network-condition-items').insertAdjacentHTML('afterbegin',summaries);
  }
  const submit=form.querySelector?.('button');
  if(submit){submit.textContent=choices?(pending.length?'提交选择并继续':'确认上述内容并继续'):bundle?'确认以上问题与前提，继续':'提交本次判断';submit.type=choices||bundle?'button':'submit';
   submit.onclick=choices||bundle?()=>{
    if(current?.busy)return;
    const unanswered=pending.find(item=>!form.elements.namedItem(item.code)?.value);
    if(unanswered){
     const select=form.elements.namedItem(unanswered.code);
     const label=select.closest?.('label')?.querySelector('b')?.textContent||unanswered.label;
     $('#network-condition-message').textContent=uiText('请先选择“'+label+'”本次是否采用。','Choose an option for “'+label+'”.');
     select.focus();return;
    }
    for(const item of sheet.items){const select=form.elements.namedItem(item.code);if(!select.value&&!item.requires_choice)select.value='ADOPTED';}
    form.requestSubmit();
   }:null;}
  for(const [key,value] of Object.entries(saved)){const field=form.elements.namedItem(key);if(field)field.value=value;}
 }
 if(run.result.review_scope==='SYNTHETIC_TEST_ONLY'&&!run.synthetic){
  $('#network-condition-message').textContent='此方法当前只登记合成示例的审核结果。真实研究可以查看条件计算和证据。';
 }else if(run.result.review_record)$('#network-condition-message').textContent=run.feedback?.category==='declined'?'已保存本次不采用的决定，本路线已停止。可修改选择后重新核对。':run.result.joint_entry?.pending_review?'已保留已完成问题的公式。暂不确定的条件只影响对应问题，可在这里继续选择。':'已保存本次选择；暂不确定的项目仍待确认，尚未执行识别。';
}
$('#network-condition-form').onsubmit=async event=>{
 event.preventDefault();
 const form=event.currentTarget, button=form.querySelector('button'), message=$('#network-condition-message');
 if(button.disabled||current?.busy)return;
 button.disabled=true;
 try{
  const action=current.result?.condition_review?.kind==='joint_natural'?'review_joint_conditions':current.result?.condition_review?.kind==='population_ate'?'review_population_ate_conditions':'review_network_conditions';
  await api('/api/action',{id:current.id,action,payload:{binding:form.dataset.binding,decisions:Object.fromEntries(new FormData(form))}});
  await poll();
 }catch(error){message.textContent=error.message;}
 finally{button.disabled=false;}
};
function isDirectVerification(result){
 return /^direct-verification\/[1-9]\d*$/.test(result?.version) && Array.isArray(result.checks) && typeof result.decision==='string';
}
function networkAlignmentHTML(alignment){
 if(!alignment || alignment.matched)return '';
 const labels={population:'焦点人群与权重',ends:'比较两端及顺序',exposure:'暴露映射与关系表',assignment:'分配变量与联合抽签规则'};
 const kinds={stratified:'分层抽签',grouped:'分组抽签',joint_list:'完整名单的联合分布',shared:'共同抽签'};
 const maps={any:'至少一名邻居接受处理',majority:'严格过半的邻居接受处理',count:'接受处理的邻居人数'};
 const value=(key,v)=>{
  if(v==null)return '尚未核准';
  if(key==='ends'&&Array.isArray(v)&&v.length===2&&v.every(Array.isArray))return v.map(e=>'('+e.join(',')+')').join(' 减 ');
  if(key==='population'&&typeof v==='object'&&!Array.isArray(v)){
   if(typeof v.scope==='string'&&Object.hasOwn(v,'population')){
    const scopes={whole:'全体名册',subgroup:'子人群',compliers:'依从者'};
    const names=Array.isArray(v.population)?v.population.join('、'):v.population;
    return '范围填写为'+(scopes[v.scope]??v.scope)+(names?'，同时填写的评价对象为'+names:'');
   }
   return Object.entries(v).map(([n,w])=>n+'（权重 '+w+'）').join('、');
  }
  if(key==='exposure'&&typeof v==='string')return Object.hasOwn(maps,v)?maps[v]:v;
  if(key==='assignment'&&typeof v==='object'){
   if(Object.hasOwn(kinds,v.protocol))return kinds[v.protocol];
   const subject=v.variable?'，分配变量为 '+v.variable:'';
   if(v.kind==='fixed'&&v.quota!=null){
    if(/^\d+$/.test(String(v.quota)))return '全网等概率无放回抽 '+v.quota+' 个'+subject;
    return [v.description,v.quota].filter(Boolean).join('，')+subject;
   }
   if(v.kind==='stratified'&&v.groups?.length===2&&Array.isArray(v.groups)&&v.groups.every(Array.isArray)&&Array.isArray(v.quotas)&&v.quotas.length===2)return '两层独立抽签，'+v.groups.map((g,i)=>'第 '+(i+1)+' 层（'+g.join('、')+'）等概率抽 '+v.quotas[i]+' 个').join('，')+subject;
   if(v.kind==='shared')return '共同抽签，概率 '+v.p+subject;
   if(v.kind==='independent')return '各对象独立抽签'+subject+'，概率 '+JSON.stringify(v.p??v.probabilities??'尚未核准');
  }
  return typeof v==='string'?v:JSON.stringify(v);
 };
 const items=Object.entries(alignment.fields).filter(([,f])=>f.state!=='MATCH').map(([key,f])=>
  '<li><strong>'+esc(labels[key])+'</strong><div>材料所示　'+esc(value(key,f.source))+'</div><div>求解器采用　'+esc(value(key,f.solver))+'</div>'+
  (f.model!=null?'<div>模型摘录　'+esc(value(key,f.model))+'</div>':'')+
  (f.table_note?'<p>'+esc(f.table_note)+'</p>':'')+
  (f.evidence||[]).map(e=>'<blockquote>'+esc(e.source_id)+' · '+esc(e.quote)+'</blockquote>').join('')+'</li>').join('');
 const heading=alignment.source_target_complete?'模型答卷与原材料存在分歧':'数学库尚未核准的项目';
 const note=alignment.source_target_complete?'网页已读取名册和关系表。模型原答保留供复核，本次未发送估计查询。':'本次未发送估计查询。';
 return '<section class="network-alignment"><h4>'+heading+'</h4><p>'+note+'</p><ul>'+items+'</ul></section>';
}
function modelOriginalHTML(raw){
 if(raw==null||typeof raw==='object'&&!Object.keys(raw).length)return '<p class="muted">本次没有保存模型原答。</p>';
 const answer=raw.answer??raw;
 // Some unvalidated original replies nest answers beside the network facts.
 // Display them only as model text; never turn this wrapper into approval.
 const answers=Array.isArray(answer)?answer:Array.isArray(answer.answers)?answer.answers:
  Array.isArray(answer.network_facts?.answers)?answer.network_facts.answers:[answer];
 const text=v=>typeof v==='string'||typeof v==='number'?String(v):v&&typeof v==='object'?(v.statement||v.description||v.label||v.name||''):'';
 const status={POINT:'模型认为可点识别',PARTIAL:'模型认为只能确定范围',NO_USEFUL_ID:'模型认为不能给出有效界限',NEEDS_INPUT:'模型认为需要补充信息',NOT_IDENTIFIED:'模型认为不可识别',NOT_COVERED:'模型认为当前方法未覆盖',NOT_POINT:'不能点识别',UNDEFINED:'目标未定义',INCOMPATIBLE:'条件冲突'};
 const mathTextHTML=value=>typeof ModelMath==='object'?ModelMath.render(value):esc(value);
 const modelNumber=v=>typeof v==='number'||(typeof v==='string'&&/^[+-]?\d+(?:\.\d+|\/[1-9]\d*)?%?$/.test(v));
 const modelValue=v=>Array.isArray(v)&&v.length===2&&v.every(modelNumber)?
  '['+v.join(', ')+']':typeof v==='object'?JSON.stringify(v):v;
 const displayValue=(value,depth=0)=>{
  if(value==null)return '';
  if(typeof value!=='object')return '<div class="model-formula-text">'+mathTextHTML(String(value))+'</div>';
  if(depth>=6)return '<pre>'+esc(JSON.stringify(value,null,2))+'</pre>';
  if(Array.isArray(value))return value.map(item=>displayValue(item,depth+1)).join('');
  const labels={conditional_identification:'识别表达式',formula:'公式',expression:'表达式',notation:'符号说明',qualification:'适用条件',target_definition:'目标定义'};
  return Object.entries(value).map(([key,item])=>'<div class="model-answer-part"><h5'+(labels[key]?' class="id-copy"':'')+'>'+esc(labels[key]||key)+'</h5>'+displayValue(item,depth+1)+'</div>').join('');
 };
 const body=answers.map((a,i)=>{
  if(typeof a==='string')return '<div class="model-formula-text">'+mathTextHTML(a)+'</div>';
  if(!a||typeof a!=='object')return '';
  const t=a.target||{};
  const comparison=text(t.intervention)&&text(t.reference)?(t.quantity==='difference'?text(t.intervention)+' − '+text(t.reference):uiText('情形：','Scenario · ')+text(t.intervention)+uiText('；参照：',' · Reference · ')+text(t.reference)):'';
  const goal=[text(t.population),text(t.outcome),text(t.time),comparison].filter(Boolean).join(' · ');
  const assumptionText=v=>{
   const label=({ADOPTED:'采用',NOT_ADOPTED:'不采用',UNDECIDED:'尚未决定',UNKNOWN:'未说明'})[v?.status];
   return (label?label+'：':'')+text(v);
  };
  const assumptions=Array.isArray(a.assumptions)?a.assumptions.map(assumptionText).filter(Boolean):[text(a.assumptions)].filter(Boolean);
  const functional=text(a.functional);
  return (answers.length>1?'<h4>'+esc(a.question_part||('子问题 '+(i+1)))+'</h4>':'')+
   (goal?(goal.length>240?'<details><summary>模型理解的问题</summary><p>'+esc(goal)+'</p></details>':'<p>'+esc(goal)+'</p>'):'')+
   (a.status?'<p><b>'+esc(status[a.status]||('模型判断：'+a.status))+'</b></p>':'')+
   (a.functional?'<h4>模型给出的公式或依据</h4>'+displayValue(a.functional):'')+
   (a.value!=null?'<p><span class="id-copy">模型给出的数值</span> · '+esc(modelValue(a.value))+'</p>':'')+
   (assumptions.length?'<details><summary>模型列出的条件</summary><ul>'+assumptions.map(s=>'<li>'+esc(s)+'</li>').join('')+'</ul></details>':'')+
   (a.reason?'<details><summary>模型的解释</summary><div class="model-formula-text">'+mathTextHTML(text(a.reason))+'</div></details>':'');
 }).join('');
 return body+'<details class="model-draft"><summary>查看模型原答（供对照）</summary><pre>'+esc(JSON.stringify(raw,null,2))+'</pre></details>';
}
function directResultHTML(report,receipt){
  // Once the source entry has supplied its reviewed reading, its per-question
  // diagnostics supersede the initial draft projection. Keep the latter in
  // the raw report, not as a second, potentially contradictory final verdict.
  const alignment=report.joint_entry?.reading&&report.joint_entry?.audit?'':networkAlignmentHTML(report.network_alignment);
  const code=report.coding_update?.reading?.event_code;
  const study=report.joint_entry?.reading?.study?.value;
  const pendingCode=study?.binary_coding_complete && study.binary_coding_complete.outcome!==true;
  const awaitingFacts=report.joint_entry?.state==='NEEDS_INPUT' || report.joint_entry?.state==='READING_RECHECK_REQUIRED';
  const codingNote=['0','1'].includes(code)?'<p class="id-copy">'+uiText('按补充说明，所问事件对应编码 ','The reply assigns this event the code ')+'<strong>'+code+'</strong></p>':'';
  const original=modelOriginalHTML(report.draft);
  const historical=report.coding_update||report.network_update;
  const draft=pendingCode||awaitingFacts?'<p>'+(pendingCode
    ?uiText('还需核对结果编码，目前无法判断效果方向。','The outcome codes are unclear. The direction of the effect is unverified.')
    :uiText('资料尚未核对完整，模型初答中的数值和方向可能会改变。','The study details are still open. The value or direction of the effect could change.'))+
    '</p><details class="prior-answer"><summary>'+uiText('查看模型原答','View the original answer')+'</summary>'+original+'</details>':
    historical?'<details class="prior-answer"><summary>'+uiText('查看补答前的模型原答','View the answer before clarification')+'</summary>'+original+'</details>':original;
  const difference=pendingCode||awaitingFacts||typeof AnswerDifference==='undefined'?'':AnswerDifference.html(report,uiText,esc);
  const modelNote=difference||pendingCode||awaitingFacts?'':'<p class="muted">'+(report.network_update?'这是补充材料前的初答。右侧已按补充内容重新核验。':report.coding_update?'这是补充编码前的初答。右侧已按补充后的材料重新核验。':'保留本轮读取的模型原答。右侧给出数学库的独立结果，二者可能不同。')+'</p>';
  const libraryNote=difference||awaitingFacts?'':'<p class="muted">按本次目标和确认的条件计算，未通过的地方会说明原因。</p>';
  return difference+'<div class="answer-comparison"><section class="model-answer" aria-label="LLM 原答"><h3>LLM 原答</h3>'+modelNote+draft+
  '</section><section class="library-answer" aria-label="数学库核验"><h3>数学库核验</h3>'+ (codingNote||libraryNote) + recordTimingNote(report.network_update)+directAnswerHTML(report,receipt)+alignment+'</section></div>';
}
function jointCertificateHTML(c,problem=null,policyTarget=null){
 const unitLegend=nodes=>{
  const items='<p>'+nodes.map((n,i)=>(i+1)+' · '+esc(n)).join(' &nbsp; ' )+'</p>';
  return nodes.length<=6?items:'<details><summary><span class="id-copy">公式中的对象编号</span> ('+nodes.length+')</summary>'+items+'</details>';
 };
 const math=tex=>ModelMath.render('\\['+tex+'\\]');
 const fraction=x=>{if(!/^-?\d+(?:\/\d+)?$/.test(x))throw Error('Invalid rational');const [a,b]=x.split('/');return b?'\\frac{'+a+'}{'+b+'}':a;};
  const linear=terms=>terms.map(([v,symbol],i)=>{const negative=v.startsWith('-'),absolute=negative?v.slice(1):v;return (negative?'-':i?'+':'')+(absolute==='1'?'':fraction(absolute))+symbol;}).join('');
 try{
  if(c.kind==='RANDOMIZED_WHOLE_ASSIGNMENT'){
   const n=c.node_order.length, weights=c.node_order.map(id=>c.target.weights[id]);
   const equal=weights.every(v=>v===weights[0]);
   const prefix=equal?'\\frac{1}{'+n+'}\\sum_{i=1}^{'+n+'}':'\\sum_{i=1}^{'+n+'} w_i';
   const contrast=c.target.quantity==='DIFFERENCE';
   const terms=c.plans.map((p,i)=>[p.coefficient,'\\mu_i(a_{'+(i+1)+'})']);
   const formula=(contrast?'\\Delta':'V')+'='+(terms.length?prefix+'\\left['+linear(terms)+'\\right]':'0');
   const plans=c.plans.map((p,i)=>{
    const active=c.node_order.filter((_,j)=>p.assignment[j]===1);
    const chosen=active.length===n?uiText('全部','All units'):active.length?active.map(esc).join(', '):uiText('无','None');
    const label=active.length>8&&active.length<n?'<details><summary>'+active.length+uiText(' 个对象',' units')+'</summary>'+chosen+'</details>':chosen;
    return '<tr><td>a<sub>'+(i+1)+'</sub></td><td>'+label+'</td><td>'+esc(p.draw_probability)+'</td></tr>';
   }).join('');
   const roster=equal?'':'<details><summary>'+uiText('对象权重','Unit weights')+'</summary><p>'+c.node_order.map((v,i)=>esc(v)+' · '+esc(weights[i])).join(', ')+'</p></details>';
   return math(formula)+'<p>'+uiText('比较完整安排，保留抽签后自然发生的相互影响，不按事后关系分组。',
     'The comparison includes interactions that follow the draw. It does not group units by those later links.')+'</p>'+
    (plans?'<p>'+uiText('μᵢ(a) 表示抽中安排 a 时，对象 i 的平均结果。','μᵢ(a) is the mean outcome for unit i when plan a is drawn.')+'</p>'+
    '<table class="whole-plan-coverage"><thead><tr><th>'+uiText('安排','Plan')+'</th><th>'+uiText('分配到的对象','Assigned units')+'</th><th>'+uiText('原抽签概率','Chance in the original draw')+'</th></tr></thead><tbody>'+plans+'</tbody></table>'+roster:'');
  }
  if(['OBSERVED_LOCAL_OUTER_BOUNDS','ADJUSTED_LOCAL_OUTER_BOUNDS'].includes(c.kind)){
   if(!c.endpoint_formulas)return '<p>已列条件没有共同解，未生成效果区间。</p>';
   const definitions=(c.problem?.parameters||[]).map(p=>'<li>'+math(p.id)+'<span>'+esc(p.description)+'</span></li>').join('');
   return math('L\\le\\tau\\le U')+math('L='+c.endpoint_formulas[0])+math('U='+c.endpoint_formulas[1])+
    '<p>τ 对应原问题的比较。这里显示数学库已核验的上下界公式；不宣称界限最紧。</p>'+
    (definitions?'<details><summary>公式中的总体均值</summary><ul>'+definitions+'</ul></details>':'');
  }
  const policyBounds=policyTarget && (c.kind==='NETWORK_MEAN_OUTER_BOUND'||c.version==='finite-mean-joint-1');
  if(c.kind==='RESPONSIVE_POLICY_OUTER_BOUND'||policyBounds){
   if(c.status==='INCOMPATIBLE')return policyBounds?'<p>'+uiText('已列条件没有共同解，未生成效果区间。','The stated conditions conflict. No range was calculated.')+'</p>':'';
   const scale=value=>{
    const [a,b='1']=value.split('/');
    const v=BigInt(a)*10000n, d=BigInt(b);
    return v%d===0n?String(Number(v/d)/100):null;
   };
   const contrast=(policyTarget||c.target).quantity==='DIFFERENCE', point=c.lower===c.upper;
   const unit=contrast?uiText(' 个百分点',' percentage points'):'%';
   const lo=scale(c.lower), hi=scale(c.upper);
   const binary=policyBounds?problem?.outcome_domain==='BINARY':c.outcome_kind==='binary';
   const readable=binary&&lo!==null&&hi!==null?
    '<p><strong>'+esc((point?lo:(lo+(contrast?'':'%')+uiText(' 至 ',' to ')+hi))+unit)+'</strong></p>':'';
   const range=readable+math(point?'\\theta='+fraction(c.lower):'\\theta\\in ['+fraction(c.lower)+','+fraction(c.upper)+']');
   if(policyBounds){
    if(point)return range;
    const note=c.kind==='NETWORK_MEAN_OUTER_BOUND'?
     uiText('其他限制可能使范围更窄。要判断两端能否达到，请说明还有哪些限制，或确认已全部列出。',
       'Other limits could narrow this range. To check whether both endpoints are possible, list any other restrictions or confirm the list is complete.'):
     uiText('在已确认的条件下，上下限都能达到。','Both endpoints are possible under the confirmed conditions.');
    return range+'<p>'+note+'</p>';
   }
   return range+
    '<p>'+uiText('所有对象共用一次方案选择。计算使用每套方案的总体占比，允许被选中时的结果与平时不同。','Each decision applies to all units. Outcomes when a plan is chosen may differ from its overall average.')+'</p>'+
    (point?'':'<p class="muted">'+uiText('这是保守范围，实际范围可能更窄。','These bounds may be wider than necessary.')+'</p>');
  }
  if(c.kind==='NETWORK_MEAN_OUTER_BOUND'){
   if(c.status==='INCOMPATIBLE')return '<p>已列条件没有共同解，未生成效果区间。</p>';
   return math('\\theta\\in ['+fraction(c.lower)+','+fraction(c.upper)+']')+
    '<p>这是当前已列条件能保证的范围。尚未确认是否还有其他限制，因此不声称上下界最紧。</p>'+
    '<p class="muted">θ 对应原问题的目标；评价对象、权重和全部已采用的均值限制保持不变。</p>';
  }
  if(c.kind==='IV_SAMPLE_SYMBOLIC'){
   const st=c.study,t=c.target;
   const formula=t.kind==='LATE'?math('\\tau_C='+(t.treated===0?'-':'')+'\\frac{\\mathbb E[Y\\mid Z=1]-\\mathbb E[Y\\mid Z=0]}{\\mathbb E[D\\mid Z=1]-\\mathbb E[D\\mid Z=0]}'):
    math('\\tau\\in[\\min_{q\\geq0,\\;\\mathbf1^Tq=1,\\;Aq=p}c^Tq,\\;\\max_{q\\geq0,\\;\\mathbf1^Tq=1,\\;Aq=p}c^Tq]');
   return formula+'<p>Z：'+esc(st.instrument)+'；D：'+esc(st.treatment)+'；Y：'+esc(st.outcome)+'。</p><p>'+
    (t.kind==='LATE'?'分母是总体参加率之差，须为正。':'p 是总体八格条件概率，q 是现有二元 IV 模型的潜在类型比例；A 与 c 保留在证书中。这里给出求界式，没有计算样本区间。')+
    '</p><p>公式以本次采用的研究条件成立为前提。样本比例未代入；尚未检查未知总体概率的数值相容性。</p>';
  }
  if(c.kind==='OBSERVATIONAL_SAMPLE_SYMBOLIC'){
   const a=c.target.first,b=c.target.second;
   return math('\\tau=\\sum_{i\\in V}w_i\\left(\\mathbb E[Y_i^{obs}\\mid T_i='+a.own+',S_i='+a.exposure+',W]-\\mathbb E[Y_i^{obs}\\mid T_i='+b.own+',S_i='+b.exposure+',W]\\right)')+
    '<p>V：'+esc(c.target.population.join('、'))+'；'+(c.target.aggregation==='WEIGHTED_MEAN'?'权重：'+esc(c.target.population.map(n=>n+'='+c.target.aggregation_weights[n]).join('、')):'各对象等权')+'。Y：'+esc(c.study.outcome)+'。</p><p>固定背景 W：'+esc(c.conditioning.definition)+
    '。其余安排按这一背景下的实际采用规律平均。</p><p>总体规律保留为未知符号；正支持是本次采用的条件，没有用样本频率代替，也尚未计算估计值。</p>';
  }
  if(c.kind==='DAG_EVENT_CONTRAST'){
   const values=x=>Object.entries(x).map(([n,v])=>esc(n)+' = '+esc(v)).join('，');
   return math('\\Delta=F(x^{(1)},y^*)-F(x^{(0)},y^*)')+
    '<p>两种安排下，同一个结果事件的概率之差。</p><table><tbody><tr><th>第一份安排</th><td>'+values(c.target.first)+
    '</td></tr><tr><th>减去第二份安排</th><td>'+values(c.target.second)+'</td></tr><tr><th>两端的结果事件</th><td>'+values(c.target.event)+
    '</td></tr></tbody></table><p>F 是下方数学库核验的干预分布公式，分别代入上述两份安排和结果事件。</p>'+jointCertificateHTML(c.distribution_certificate,c.native_problem);
  }
  if(c.kind==='POLICY_CHOICE_RANGE'){
   return math('\\Delta\\in['+fraction(c.lower)+','+fraction(c.upper)+']')+
    '<p>每份政策的均值均已核验。这里的范围来自尚未选定的方案比例；比例确定后，对应的政策效果是一个确定值。</p>'+
    '<table><thead><tr><th>政策</th><th>平均结果</th><th>选择比例</th></tr></thead><tbody>'+c.components.map((x,i)=>'<tr><td>'+esc(Object.entries(x.assignment).map(([k,v])=>k+'='+v).join('，'))+'</td><td>'+esc(x.mean)+'</td><td>'+esc(x.bounds.join(' 至 '))+'</td></tr>').join('')+'</tbody></table>';
  }
  if(c.version==='symbolic-mean-joint-1')return SymbolicBounds.html(c,problem);
  if(c.kind==='DAG_SINGLE_SOURCE'){
   if(c.native.nonidentification_proved)return '<p>在本题声明的因果图和总体资料下，已核验存在不能唯一确定该干预分布的见证。这是本图下的结论，不是程序未找到入口。</p>';
   const original=c.native.certificate;
   return jointCertificateHTML({...original,target:{...original.target,treatments:[original.target.treatment]}});
  }
  if(c.kind==='BINARY_IV_SOURCE'){
   const a=c.answer,t=c.target,st=c.study;
   const formula=a.status==='POINT'&&t.kind==='LATE'?math('\\tau_C='+(t.treated===0?'-':'')+'\\frac{\\mathbb E[Y\\mid Z=1]-\\mathbb E[Y\\mid Z=0]}{\\mathbb E[D\\mid Z=1]-\\mathbb E[D\\mid Z=0]}='+fraction(a.value)):
    Array.isArray(a.value)?math('\\tau\\in['+fraction(a.value[0])+','+fraction(a.value[1])+']'):a.value!==null?math('\\tau='+fraction(a.value)):'<p>'+esc(a.reason)+'</p>';
   const bounds=a.status==='PARTIAL'&&Array.isArray(a.value)&&c.native?.certificate_replayed===true&&c.native?.certificate?.status==='SHARP_BOUNDS';
   const native=c.native?.certificate;
   const wald=a.status==='POINT'&&t.kind==='LATE'&&c.native?.certificate_replayed===true&&
     native?.status==='POINT'&&Number.isFinite(native.itt_y)&&Number.isFinite(native.first_stage)&&native.first_stage>0;
   const reason=bounds?uiText(a.reason,'Both endpoints are attainable under the stated assumptions.'):
     wald?uiText(a.reason,'The outcome probability changes by '+native.itt_y+
       ' and the treatment probability by '+native.first_stage+' between the two instrument groups (1 minus 0).'):a.reason;
   const terms=[['Z',st.instrument],['D',st.treatment],['Y',st.outcome]].map(([k,v])=>'<p><b>'+k+'</b> · '+esc(v)+'</p>').join('');
   return formula+terms+'<p>'+esc(reason)+'</p><details><summary>查看识别库原始公式</summary><pre>'+esc(a.functional)+'</pre>'+(reason!==a.reason?'<p>'+esc(a.reason)+'</p>':'')+'</details>';
  }
   if(c.kind==='EXISTING_NETWORK_POLICY_COMPOSITION')return math('\\theta='+linear(c.coefficients.map((v,i)=>[v,'\\theta_{'+(i+1)+'}'])))+c.components.map((x,i)=>'<h4>θ'+(i+1)+' · <span class="id-copy">政策均值</span></h4>'+jointCertificateHTML(x)).join('');
  if(c.kind==='EXISTING_OBSERVATIONAL_EFFECT'){
   const r=c.native_outcome.result,proof=r.proofs[0],nodes=r.study.node_order;
    const terms=linear(proof.terms.map(t=>[t.coefficient,'\\,m_{'+(nodes.indexOf(t.node_id)+1)+'}('+t.own_treatment+','+t.exposure_state+')']));
   const avg=c.target.averaging,base='\\mathbb E[Y_i^{\\rm obs}\\mid T_i=a,S_i=s';
   let definition,guide;
   if(avg==='OBSERVED_ALLOCATION_CONDITIONAL'){definition='m_i(a,s)='+base+',W]';guide='其余安排按固定背景下实际采用规律平均。';}
   else if(avg==='SHARED_PRETREATMENT_STRATUM'){definition='m_i(a,s)=\\sum_b P(B=b\\mid W)'+base+',B=b,W]';guide='B：'+r.source.adjustment_variable+'；按其总体占比平均。';}
   else if(avg==='OWN_AND_NEIGHBOR_BINARY_FEATURE'){definition='m_i(a,s)=\\sum_c P(C_i=c\\mid W)'+base+',C_i=c,W]';guide='Cᵢ 由本人特征和全部关系邻居中该特征为1的人数组成；特征：'+r.source.feature_name+'。';}
   else throw Error('Unknown averaging');
   return math('\\tau='+terms)+math(definition)+'<p>'+esc(guide)+' Y 是结果，T 是本人使用状态，S 是材料定义的同伴状态，W 是固定背景。</p><p>'+nodes.map((n,i)=>(i+1)+'：'+esc(n)).join('；')+'。</p><details><summary>查看识别库原始公式</summary><pre>'+esc(c.identified_functional)+'</pre></details>';
  }
  if(c.kind==='EXISTING_NETWORK_POLICY'){
   const r=c.native_outcome.result,parts=r.components||[r];
   const origin=(c.information_basis?'<p>公式针对本题记录的变量。文件中的数值仍是样本记录，效果大小需在估计时计算。</p>':'')+'<details><summary>查看识别库原始公式</summary><pre>'+esc(c.identified_functional)+'</pre></details>';
   if(c.native_outcome.route==='R2_MEAN_SIGNATURE'){
    const terms=r.policy_node_classes.map(([node,a,s],i)=>[r.node_weights[i],'\\,\\mathbb E[Y_{'+(r.study.node_order.indexOf(node)+1)+'}^{\\rm obs}\\mid T_{'+(r.study.node_order.indexOf(node)+1)+'}='+a+',S_{'+(r.study.node_order.indexOf(node)+1)+'}='+s+',W]']);
    return math('\\theta='+linear(terms))+'<p>θ 是政策下的平均结果。Tᵢ 表示本人的安排，Sᵢ 表示同伴的状态，W 是固定的研究背景。</p>'+unitLegend(r.study.node_order)+origin;
   }
   if(!r.components&&!['R3_FULL_ASSIGNMENT','R1B_FULL_ASSIGNMENT'].includes(c.native_outcome.route))return '<pre class="formula">'+esc(c.identified_functional)+'</pre>'+origin;
   const body=parts.map((p,k)=>{
    const t=p.target;
    const terms=t.unit_weights.map((w,i)=>fraction(w)+'\\,\\mathbb E[Y_{'+(i+1)+'}^{\\rm obs}\\mid \\mathbf T=('+t.policy_assignment.join(',')+'),W]').join('+');
    return r.components?fraction(r.policy_probabilities[k])+'\\left('+terms+'\\right)':terms;
   }).join('+');
   return math('\\theta='+body)+'<p>θ 是政策下的平均结果。Y 是结果，T 是所有对象的安排，W 是固定的研究背景。</p>'+unitLegend(parts[0].study.node_order)+origin;
  }
  if(c.version==='finite-mean-joint-1'){
   if(c.status==='INCOMPATIBLE')return '<p>没有同时满足这些条件的均值，未生成区间。</p>';
   return math('\\theta '+(c.status==='POINT'?'='+fraction(c.lower):'\\in ['+fraction(c.lower)+','+fraction(c.upper)+']'))+'<p>θ 表示上面业务问题的目标值。</p>';
  }
  const names=new Map(c.graph.nodes.map((n,i)=>[n,'x_{'+(i+1)+'}'])),defs=[],memo=new Map();
  const list=xs=>xs.map(x=>{if(!names.has(x))throw Error('Unknown variable');return names.get(x);}).join(',');
  function expr(e,depth=0){
   if(depth>50)throw Error('Formula depth');
   if(e.operation==='OBSERVED_JOINT')return 'P('+list(c.graph.nodes)+')';
   if(e.operation==='SUM')return e.over.length?'\\sum_{'+list(e.over)+'}\\left('+expr(e.operand,depth+1)+'\\right)':expr(e.operand,depth+1);
   if(e.operation==='MARGINAL'){if(e.of.operation==='OBSERVED_JOINT')return 'P('+list(e.keep)+')';const over=e.scope.filter(x=>!e.keep.includes(x));return over.length?'\\sum_{'+list(over)+'}\\left('+expr(e.of,depth+1)+'\\right)':expr(e.of,depth+1);}
   if(e.operation==='PRODUCT')return e.operands.length===1?expr(e.operands[0],depth+1):e.operands.map(x=>'\\left('+expr(x,depth+1)+'\\right)').join('\\,')||'1';
   if(e.operation==='CONDITIONAL'){
    let law='P';if(e.of.operation!=='OBSERVED_JOINT'){const key=JSON.stringify(e.of);if(!memo.has(key)){const body=expr(e.of,depth+1),name='Q_{'+(memo.size+1)+'}';memo.set(key,name);defs.push(name+'='+body);}law=memo.get(key);}
    return law+'('+list(e.outcome)+(e.given.length?'\\mid '+list(e.given):'')+')';
   }throw Error('Unsupported formula node');
  }
  const formula='P('+list(c.target.outcome)+'\\mid \\operatorname{do}('+list(c.target.treatments)+'))='+expr(c.functional);
   return math(formula)+defs.map(math).join('')+'<p>'+c.graph.nodes.map((n,i)=>'X'+(i+1)+'：'+esc(n)).join('；')+'。</p>'+
    (c.information_basis?.output_kind==='SYMBOLIC_FUNCTIONAL_ONLY'?'<p>现有资料是有限样本。这里给出总体分布的符号公式，没有把样本频率当作总体概率，也尚未计算效果数值。</p>':'');
 }catch{return '<p>请展开证书查看完整公式结构。</p>';}
}
function sourceReadingDiagnosisHTML(entry){
 const pending=(entry.unresolved_source_findings||[]).map(row=>{
  const path=/^(remaining|material_notes)\.(\d+)$/.exec(row.field);
  return path?entry.reading?.[path[1]]?.[Number(path[2])]:null;
 });
 const statements=[...new Set([...(entry.unhandled_declarations||[]),...pending]
  .map(row=>row?.statement).filter(text=>typeof text==='string'&&text.trim()&&!entry.message?.includes(text)))];
 const retained=statements.length?'<details><summary>已保留但未核验的内容</summary><ul>'+
  statements.map(text=>'<li>'+esc(text)+'</li>').join('')+'</ul></details>':'';
 const problems=[...(entry.failure_details||[]).filter(x=>x.kind==='MODEL_SOURCE_MISMATCH').map(x=>'后台复核指出：'+x.reason),
  ...(entry.input_diagnostics||[]).filter(x=>x.cause==='READING_OMISSION').map(x=>'原文已有说明，但模型未完整保留：'+x.reason)];
 if(problems.length)return retained+'<ul class="reading-diagnostics">'+[...new Set(problems)].slice(0,3).map(x=>'<li>'+esc(x)+'</li>').join('')+'</ul>';
 if((entry.failure_details||[]).some(x=>x.kind==='MODEL_OUTPUT_CONTRACT'))return retained+'<p class="reading-diagnostics">模型的读取或复核答复格式仍有问题，后台重试未能解决。本次尚未完成识别，不需要因此补写研究条件。具体错误保存在下方记录中。</p>';
 return retained;
}
function conditionChoicesHTML(report){
 const labels={ADOPTED:'本次确认采用',DECLINED:'本次不采用',UNSURE:'本次暂不确定'};
 return (report.condition_review?.items||[]).filter(x=>x.requires_choice&&labels[report.review_record?.decisions?.[x.code]]).map(x=>{
  const scopes=(x.required_scopes||[x.required_scope]).filter(Boolean);
  return '<li><b>'+esc(x.label)+'</b>（'+esc(labels[report.review_record.decisions[x.code]])+'）<p>'+esc(x.explanation)+'</p>'+
   scopes.map(s=>'<p class="muted">'+esc((s.target_indices?'第 '+s.target_indices.map(i=>i+1).join('、')+' 问；':'')+(s.population||((s.nodes||[]).length+(s.assignment_scope==='DECLARED_VARIABLE_CAUSAL_MODEL'?' 个变量：':' 个对象：')+(s.nodes||[]).join('、')))+'；'+[s.outcome,s.period].filter(Boolean).join('；'))+'</p>').join('')+'</li>';
 }).join('');
}
function comparisonSummary(detail) {
 if(!detail || !['PER_ARM_DRAW','SAME_OTHERS'].includes(detail.basis))return '';
 const en=current?.case?.response_language==='en';
 const same=detail.peer_change
  ?(en?'Keep the assignments or their distribution the same outside the comparison.':'两种情况下，比较范围以外的安排或分配规律相同。')
  :(en?'Use the same assignments or the same distribution for everyone else in both cases.':'两种情况中，其他对象的安排或分配规律相同。');
 const rule=detail.basis==='PER_ARM_DRAW'?detail.choices[0]:same;
 const title=detail.disagrees?(en?'The first answer used a different comparison':'模型初答采用了不同的比较方式'):(en?'How the other places are allocated':'其他名额怎么安排');
 const other=detail.disagrees?'<p>'+(en?'First answer — ':'初答所用方式　')+esc(detail.basis==='PER_ARM_DRAW'?same:detail.choices[0])+'</p>':'';
 return '<aside class="assignment-summary"><strong>'+title+'</strong>'+other+
  '<p>'+(detail.disagrees?(en?'Your instructions — ':'按您的要求　'):'')+esc(rule)+'</p></aside>';
}
function directAnswerHTML(report,receipt){
 if(report.joint_entry?.reason_code==='RECORDED_TREATMENT_DIFFERS'){
  const e=report.joint_entry, en=current?.case?.response_language==='en';
  const issue=e.input_diagnostics?.[0]||{};
  const evidence=[...new Set((issue.evidence||[]).map(x=>x.quote).filter(Boolean))];
  const treatment=issue.requested||e.intervention_alignment?.requested||e.reading?.study?.value?.treatment;
  const showTreatment=typeof treatment==='string' && !e.message?.includes(treatment);
  return '<section><h3>'+(en?'The records do not measure the requested treatment':'文件没有记录问题所问的处理')+'</h3>'+
   (showTreatment?'<p><b>'+(en?'Requested treatment':'所问处理')+'</b> · '+esc(treatment)+'</p>':'')+
   '<p>'+esc(e.message)+'</p>'+(evidence.length?'<details><summary>'+(en?'View the source text':'查看相关原文')+'</summary>'+
   evidence.map(q=>'<blockquote>'+esc(q)+'</blockquote>').join('')+'</details>':'')+'</section>';
 }
 if(report.joint_entry?.operation==='NETWORK_LOCAL_BUNDLE'){
  const e=report.joint_entry,s=e.reading,labels={POINT:'可点识别',READY:'等待确认研究前提',REVIEW_REQUIRED:'本问的研究前提尚未确认',NEEDS_INPUT:'需要补充信息',UNSUPPORTED:'当前方法尚不能处理本问',READING_RECHECK_REQUIRED:'本问读取尚未通过复核',RECHECK_REQUIRED:'本问结果需要重新核对'};
  const single=e.state==='BUNDLE_COMPLETE' && e.parts?.length===1 && e.parts[0].state==='POINT' &&
    e.parts[0].independent_replay===true && report.independent_replay===true;
  const parts=(e.parts||[]).map((p,i)=>{
   const t=p.target,terms=p.summary?.constituent_arms;
   const status=p.state==='READY'&&e.state==='NEEDS_INPUT'?'NEEDS_INPUT':p.state;
   return '<section class="local-target">'+(single?'<p>'+esc(p.question)+'</p>':'<h4><span class="id-copy">问题</span> '+(i+1)+' · '+esc(p.question)+'</h4><p><b>'+esc(e.reason_code==='REVIEW_PREMISE_DECLINED'?'此路线已停止':labels[status]||'本问尚未完成')+'</b></p>')+
    (Object.keys(t.weights||{}).length?'<details><summary>评价对象与权重</summary><p>'+Object.entries(t.weights).map(([n,w])=>esc(n)+' '+esc(w)).join(' · ')+'</p></details>':'')+
    comparisonSummary(p.comparison)+
    (terms&&p.independent_replay?'<h4>识别公式</h4>'+linearArmMathHTML(terms,t.kind)+'<p>本问证书已独立核验。其他对象仍保留在完整关系网中。</p>':'')+
    (p.outcome?'<p><span class="id-copy">结果指标</span> · '+esc(p.outcome.outcome)+'</p>':'')+
    (p.information_basis?'<p>上式给出总体观测分布中的识别关系；本次文件仍是有限样本，尚未代入估计数值。</p>':'')+
    (p.message?'<p>'+esc(p.message)+'</p>':'')+'</section>';
  }).join('');
  const adopted=(s?.conditions||[]).filter(c=>c.status==='ADOPTED'&&report.review_record?.decisions[c.code]==='ADOPTED');
  const chosen=conditionChoicesHTML(report);
  const infoLabels={NODE_ARM_MEANS:'逐对象、本人和同伴状态的总体均值',NODE_FULL_LAW:'每个对象的结果与完整处理安排的总体分布',FULL_JOINT_LAW:'所有对象的结果与完整处理安排的联合总体分布',FINITE_SAMPLE:'有限样本记录',OTHER:'其他资料',UNKNOWN:'资料形式尚不明确'};
  const info=(s?.information||[]).map(c=>'<span class="id-copy">'+esc(infoLabels[c.value.operator]||c.value.operator)+'</span> · '+c.value.outcome_nodes.length+' <span class="id-copy">个结果对象</span>').join('；');
  const verified=(e.parts||[]).filter(p=>p.state==='POINT'&&p.independent_replay).length;
  const overview=verified&&verified<(e.parts||[]).length?'<p class="bundle-summary">'+verified+' 个问题已得到公式，其余问题的停止原因分别列在下面。已完成的结果会保留；整组完成后才交付估计查询。</p>':'';
  return '<section><h3>'+esc(single?labels.POINT:e.message)+'</h3>'+sourceReadingDiagnosisHTML(e)+overview+(info?'<p><b>读取到的资料：</b>'+info+'</p>':'')+parts+
   (adopted.length||chosen?'<details><summary>本次前提的选择与适用范围</summary><ul>'+adopted.map(c=>'<li>'+esc(c.statement)+'（'+esc(c.covered_nodes.join('、'))+'）</li>').join('')+chosen+'</ul></details>':'')+
   '<details><summary>各问来源、公式和证书</summary><pre>'+esc(JSON.stringify(e,null,2))+'</pre></details><p class="muted">'+
   (report.estimation_handoff_allowed&&['QUEUED','RECEIVED'].includes(receipt?.state)&&receipt?.mode==='ESTIMATE_POINT_BUNDLE'
    ?'<span class="id-receipt" data-targets="'+esc(receipt.target_count)+'" data-queries="'+esc(receipt.query_count)+'">已登记 '+esc(receipt.target_count)+' 个问题、'+esc(receipt.query_count)+' 项总体均值查询。各问分别保留系数和证书；尚未运行样本估计器。</span>'
    :'本入口尚未交付估计查询。')+'</p></section>';
 }
 if(report.joint_entry){
  const entry=report.joint_entry,s=entry.reading,c=entry.native_result?.certificate;
  const supplied=entry.given_probability_source;
  const sourceValue=supplied?.state==='MATCHED_SOURCE_VALUE'?'<section class="given-source-value"><h4>材料已经给出的数值</h4><p><strong>'+esc(supplied.value)+'</strong>。对应 '+Object.entries(supplied.quantity.intervention).map(([k,v])=>esc(k)+'='+esc(v)).join('，')+' 时 '+Object.entries(supplied.quantity.event).map(([k,v])=>esc(k)+'='+esc(v)).join('，')+' 的概率。</p><p>'+esc(supplied.quantity.population)+'；'+esc(supplied.quantity.period)+'；'+esc(supplied.quantity.context)+'。</p><p>已核对这条材料与本题的范围。图和额外条件的联合数学核验尚未完成。</p><details><summary>查看这条数值的原文</summary>'+supplied.evidence.map(e=>'<blockquote>'+esc(e.quote)+'</blockquote>').join('')+'</details></section>':supplied?.state==='CONFLICTING_SOURCE_VALUES'?'<section class="given-source-value"><h4>材料给出了不同数值</h4><p>同一目标在材料中分别为 '+supplied.values.map(esc).join('、')+'，尚不能选取其中一个作为答案。</p></section>':'';
  const titles={POINT:'可点识别',PARTIAL:'可确定上下界',SYMBOLIC_BOUNDS:'随参数变化的上下界',INCOMPATIBLE:'条件互相冲突',NONIDENTIFIABLE:'已验证不可识别',RECHECK_REQUIRED:'结果需要重新核对',REVIEW_REQUIRED:'确认本次问题与科学前提',NEEDS_INPUT:'需要补充信息',UNSUPPORTED:'当前完整材料尚不支持',READING_RECHECK_REQUIRED:'后台读取尚未通过复核'};
  const target=s?.dag_target?.value||s?.network_target?.value||s?.target?.value||(s?.problem?{description:s.problem.target_description}:null);
  const observed=entry.operation==='NETWORK_OBSERVATIONAL_EFFECTS';
  const observedTarget=observed?(report.condition_review?.items||[]).find(x=>x.code==='target')?.quote:'';
   const note=entry.operation==='DAG_EVENT_CONTRAST'?'保留同一个因果图、事件及研究条件，分别代入两份完整安排，再按原问方向相减。':entry.operation==='DAG_SINGLE_SOURCE'?'一般ID方法按本题的单变量干预及完整因果图检查。':entry.operation==='BINARY_IV_SOURCE'?'结果针对本题的人群、实际处理两端及采用的工具变量条件。':entry.operation==='DAG_JOINT_ID'?'这是同一次联合干预的分布公式，没有把多个单变量结果拼接。':c?.kind==='EXISTING_NETWORK_POLICY_COMPOSITION'?'公式按原题的政策分量、相减方向及概率加权。':c?.kind==='EXISTING_NETWORK_POLICY'?'这是按原题完整方案和评价权重核验的政策均值。':observed?'公式保留本题比较两端及原文指定的平均方式。':'界限针对本次列明的全部均值及线性限制；已保留不直接出现在目标里的约束。';
  const decisionLabel=code=>({ADOPTED:'本次确认采用',DECLINED:'本次不采用',UNSURE:'本次暂不确定'}[report.review_record?.decisions?.[code]]);
  const choices=conditionChoicesHTML(report);
  const choiceCodes=new Set((report.condition_review?.items||[]).filter(x=>x.requires_choice&&report.review_record?.decisions?.[x.code]).map(x=>x.code));
  const conditions=(observed?(report.condition_review?.items||[]).filter(x=>x.code!=='target'&&!choiceCodes.has(x.code)).map(x=>'<li>'+esc(x.quote)+(decisionLabel(x.code)?'（'+esc(decisionLabel(x.code))+'）':'')+'</li>').join(''):(s?.conditions||[]).filter(x=>x.status!=='UNKNOWN'&&!choiceCodes.has(x.code)).map(x=>'<li>'+esc(x.statement)+'（'+esc(decisionLabel(x.code)||{ADOPTED:'原文采用',NOT_ADOPTED:'原文不采用',UNDECIDED:'尚未决定',CONTRADICTED:'冲突'}[x.status]||x.status)+'）</li>').join(''))+choices;
  const constraints=[...(s?.constraints||[]),...(s?.mean_orders||[])].map(x=>'<li>'+esc(x.description)+'（'+esc({ADOPTED:'采用',NOT_ADOPTED:'不采用',UNDECIDED:'尚未决定'}[x.status]||x.status)+'）</li>').join('');
  const values=Object.entries(target?.intervention_values||{}).map(([k,v])=>esc(k)+'='+esc(v)).join('，');
  const diagnosis=sourceReadingDiagnosisHTML(entry);
  const stopped=entry.state==='UNSUPPORTED'&&['REVIEW_PREMISE_DECLINED','REQUIRED_PREMISE_NOT_ADOPTED','IV_PREMISE_NOT_ADOPTED'].includes(entry.reason_code);
  const stoppingConditions=entry.reason_code==='IV_PREMISE_NOT_ADOPTED'?
   (s?.conditions||[]).filter(x=>entry.rejected_conditions?.includes(x.code)):entry.audited_stopping_conditions||[];
  const refused=stopped?stoppingConditions.filter(x=>x.status==='NOT_ADOPTED'):[];
  const quotes=[...new Set(refused.flatMap(x=>(x.evidence||[]).map(ev=>ev.quote)).filter(Boolean))];
  const sourceNote=quotes.length?'<details><summary>查看未采用条件的原文</summary>'+
   quotes.map(q=>'<blockquote>'+esc(q)+'</blockquote>').join('')+'</details>':'';
  const description=target||observedTarget?'<p>'+esc(observedTarget||target.description||target.context)+'</p>':'';
  const period=target?.period||s?.study?.value?.period?'<p><span class="id-copy">评价时期</span> · '+esc(target?.period||s.study.value.period)+(values?' · <span class="id-copy">本题设定</span> · '+values:'')+'</p>':'';
  const policyTarget=['randomized-full-assignment-means/1','observed-mean-binding/1'].includes(entry.projection?.version)?target:null;
  const outer=c?.kind==='RESPONSIVE_POLICY_OUTER_BOUND'||c?.kind==='NETWORK_MEAN_OUTER_BOUND';
  if(outer)titles.PARTIAL=uiText('已核验保守范围','Verified outer bounds');
  else if(policyTarget&&c?.sharp===true)titles.PARTIAL=uiText('已核验最紧范围','Verified sharp bounds');
  const deliveryNote=outer&&report.estimation_handoff_allowed?
   uiText('已登记核验结果，未运行样本估计。','Result registered. No sample estimate was calculated.'):
   (report.estimation_handoff_allowed?'本问题的公式或界限已交付查询接口。尚未选择或执行样本估计器，不能把该回执当作估计结果。':'本入口尚未交付估计查询。');
  return '<section><h3>'+esc(stopped||entry.reason_code==='REVIEW_PREMISE_DECLINED'?'本路线已停止':c?.kind==='POLICY_CHOICE_RANGE'?'不同方案比例对应的结果范围':titles[entry.state]||entry.state)+'</h3><p>'+esc(entry.message)+'</p>'+sourceNote+(stopped?'':description)+
   diagnosis+sourceValue+
   (entry.native_result?.population_evaluation?.state==='EVALUATED_POPULATION_FUNCTIONAL'?'<p><strong><span class="id-copy">代入原文的总体均值</span> · '+esc(entry.native_result.population_evaluation.result)+'</strong> <span class="id-copy">这是总体公式的数值，不是样本估计。</span></p>':'')+
   (c&&report.independent_replay?jointCertificateHTML(c,entry.problem,policyTarget)+'<p>'+(outer||policyTarget||c.kind==='RANDOMIZED_WHOLE_ASSIGNMENT'?uiText('证书核验通过。','Certificate verified.'):esc(note)+'证书核验通过。')+'</p>':'')+
   (stopped?(description||period?'<details><summary>查看读取的问题与时期</summary>'+description+period+'</details>':''):period)+
   (conditions||constraints?'<details><summary>本次采用与保留的条件</summary><ul>'+conditions+constraints+'</ul></details>':'')+
   '<details><summary>来源、转换及证书记录</summary><pre>'+esc(JSON.stringify(entry,null,2))+'</pre></details><p class="muted">'+esc(deliveryNote)+'</p></section>';
 }
 if(report.local_targets){
  const entry=report.local_targets;
  const titles={POINT:'可点识别',REVIEW_REQUIRED:'等待确认共同前提',NEEDS_INPUT:'需要补充信息',NOT_COVERED:'当前入口尚未覆盖',READING_RECHECK_REQUIRED:'目标尚未完整核对',UNDEFINED:'原设计下该比较未定义'};
  const parts=entry.parts.map((p,i)=>{
   const a=p.answer,n=p.native?.summary;
   const coords=n?'<p>评价对象：'+esc(a.target.population.join('、'))+'；结果：'+esc(a.target.outcome)+'；时期：'+esc(a.target.time)+'。</p>':'';
   const formula=n?'<h4>识别公式</h4>'+localTargetFormulaHTML(p)+'<p>本问证书已独立重放。权重与比较方向按原材料保留。</p>':'';
   return '<section class="local-target"><h4><span class="id-copy">问题</span> '+(i+1)+' · '+esc(p.question)+'</h4><p><b>'+esc(titles[p.state]||p.state)+'</b></p>'+coords+formula+(p.message?'<p>'+esc(p.message)+'</p>':'')+
    (n?'<details><summary>本问的查询、权重和证书</summary><pre>'+esc(JSON.stringify({queries:a.estimate_handoff,certificate:n},null,2))+'</pre></details>':'')+'</section>';
  }).join('');
  const adopted=report.review_record?.decisions||{};
  const conditions=(report.condition_review?.items||[]).filter(x=>adopted[x.code]==='ADOPTED');
  const conditionsHTML=conditions.length?'<section class="local-target-conditions"><h4>本次采用的共同前提</h4><ul>'+conditions.map(x=>'<li>'+esc(x.quote)+'</li>').join('')+'</ul><p class="muted">公式以这些前提成立为条件；证书不证明现实中的假设成立。</p></section>':'';
  return '<section><h3>'+esc(entry.message)+'</h3>'+parts+conditionsHTML+'<p>每个问题单独核验；未完成的问题不会被省略。本入口交付识别公式和证书，尚不自动下发估计。</p></section>';
 }
 if(report.population_ate){
  const entry=report.population_ate, t=entry.reading?.target?.value, a=report.conditional_answer;
  const titles={POINT:'可点识别',PARTIAL:'可确定上下界',NO_USEFUL_ID:'当前条件不能给出有效界限',
   NEEDS_INPUT:'需要确认研究信息',REVIEW_REQUIRED:'确认本次问题与科学前提',
   NOT_COVERED:'当前方法尚不能核验这份完整研究',READING_RECHECK_REQUIRED:'业务读取尚未通过复核',CONFLICT:'材料中的条件存在冲突'};
  const first=t?.direction==='0-1'?t?.treatment_0:t?.treatment_1,second=t?.direction==='0-1'?t?.treatment_1:t?.treatment_0;
  const target=t?'<p>评价对象：'+esc(t.population)+'。结果：'+esc(t.outcome)+'；时期：'+esc(t.period)+'。</p><p>'+esc(first)+' 减去 '+esc(second)+'。</p>':'';
  const certified=report.independent_replay===true;
  const resultLabel=a?.status==='POINT'?'识别公式':a?.status==='NO_USEFUL_ID'?'当前可确定的范围':'识别界限';
  const verifiedNote=report.proof?.target_operation?'原方向的证书已独立重放；比较方向的转换随本题记录保存，可重放核对。处理编码不变。':'公式由现有数学库生成，证书独立重放通过。';
  const formula=certified&&a?'<h4>'+resultLabel+'</h4>'+populationFormulaHTML(a)+'<p>T=1：'+esc(t.treatment_1)+'；T=0：'+esc(t.treatment_0)+'；Y：'+esc(t.outcome)+'。</p><p>'+verifiedNote+'这里尚未代入样本计算估计值。</p>':'';
  const stateNames={ADOPTED:'原文采用',NOT_ADOPTED:'原文不采用',UNDECIDED:'尚未决定',UNKNOWN:'未说明',CONTRADICTED:'存在否定或冲突'};
  const conditions=(entry.reading?.conditions||[]).filter(c=>c.status!=='UNKNOWN').map(c=>'<li>'+esc(stateNames[c.status])+ '：'+esc(c.statement)+'</li>').join('');
  const design=entry.reading?.design?.value;
  const designNote=design?.kind==='RANDOMIZED'?'<p>处理按原文所述规则随机分配，接受处理的概率为 '+esc(design.probability)+'。</p>':'';
  const native=entry.native_result?'<details><summary>数学执行与证书记录</summary><pre>'+esc(JSON.stringify(report.proof?.target_operation?{native_result:entry.native_result,target_operation:report.proof.target_operation}:entry.native_result,null,2))+'</pre></details>':'';
  return '<section><h3>'+esc(titles[entry.state]||entry.state)+'</h3>'+target+(certified?'':'<p>'+esc(entry.message)+'</p>')+formula+
    (certified&&a?.value!=null?'<p><strong>代入原文总体概率：'+esc(Array.isArray(a.value)?'['+a.value.join(', ')+']':a.value)+'</strong>。这是识别公式的数值，不是样本估计。</p>':'')+
   (conditions?'<h4>本次条件</h4>'+designNote+'<ul>'+conditions+'</ul>':'')+
    '<details><summary>目标、来源与后台核对记录</summary><pre>'+esc(JSON.stringify({reading:entry.reading,audit:entry.audit,review:report.review_record},null,2))+'</pre></details>'+native+'</section>';
 }
 const method=report.proof?.method;
 const binding=report.condition_review?.binding;
 const received=!!(binding&&report.estimation_handoff_allowed&&receipt?.binding===binding&&receipt.state==='RECEIVED'&&receipt.consumer==='autocfm_estimation_query_intake');
 if(['TWO_STAGE_POLICY_BRANCH_MEANS','INCOMPLETE_NETWORK_FOCAL_SUPPORT','RANDOM_INVITATION_RECEIPT_NOT_IDENTIFIED'].includes(method)){
  const a=report.effective_answer,p=report.proof,h=a.estimate_handoff;
  let title,details='';
  if(method==='TWO_STAGE_POLICY_BRANCH_MEANS'){
   title=a.value==null?'档案已算出加权值，政策水平待核实':'已核实目标对象的政策水平';
   const cells=p.terms.map(t=>'<tr>'+[t.history,t.action,t.weight,t.mean,t.contribution].map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>').join('');
   details='<table><thead><tr><th>分支</th><th>政策动作</th><th>权重</th><th>总体均值</th><th>加权项</th></tr></thead><tbody>'+cells+'</tbody></table>';
  }else if(method==='INCOMPLETE_NETWORK_FOCAL_SUPPORT'){
   title=p.probabilities?'效应和两端支持均已核实':'效应可点识别，具体支持概率待补';
  }else{
   title='现有邀请资料无法点识别实际'+p.intervention+'效果';
  }
  const spans=[...p.sources,...(p.terms||[]).flatMap(t=>[t.weight_source,t.source])];
  const refs=[...new Set(spans.map(s=>s.source_id+' · '+s.quote))].map(x=>'<blockquote>'+esc(x)+'</blockquote>').join('');
  const formula=a.functional===a.reason?'':'<p>'+esc(a.functional)+'</p>';
  return '<section><h3>'+esc(title)+'</h3>'+details+formula+'<p>'+esc(a.reason)+'</p>'+
   '<details><summary>目标、原文和估计交接</summary>'+refs+'<pre>'+esc(JSON.stringify({target:a.target,estimate_handoff:h},null,2))+'</pre></details></section>';
 }
 if(report.proof?.method==='POPULATION_WEIGHTED_SAVINGS'){
  const a=report.effective_answer;
  return '<section><h3>全体成员的平均节约量</h3><p>'+esc(a.functional)+'</p>'+(a.value!=null?'<p>'+esc(a.reason)+'</p>':'')+'<details><summary>分组结果与原文依据</summary>'+
   report.proof.sources.map(s=>'<blockquote>'+esc(s.quote)+'</blockquote>').join('')+'</details></section>';
 }
 if(report.scope_worksheet&&!report.scope_choice)return '<p>请先选定本次评价范围，再核验支持概率。</p>';
 if(['source-policy-registration/1','source-policy-registration/2'].includes(report.proof?.binder)){
  const a=report.conditional_answer,h=a.estimate_handoff;
  const bounds=h.mode==='ESTIMATE_BOUNDS';
  const description=bounds?`下界 ${h.lower}、上界 ${h.upper}`:h.value!=null?`已知总体值 ${h.value}`:`${h.queries.length} 条加权的完整名单条件均值查询`;
  const notAdopted=Object.values(report.review_record?.decisions||{}).some(v=>v!=='ADOPTED');
  const state=received?'估计端已收到':report.estimation_handoff_allowed?'前提已确认，等候估计端回执。待交接内容为':notAdopted?'本次前提尚未全部采用，暂缓交接':'确认前提后可交接';
  const sources=[...a.assumptions,...a.source_facts].map(s=>`<li>${esc(s.statement||s.label)}<blockquote>${esc(s.source||s.source_id)} · ${esc(s.quote)}</blockquote></li>`).join('');
  const title=h.mode==='STOP'?'原材料中的约束不相容':a.target.kind==='FIXED_POLICY_CONTRAST'?'两政策之差的条件识别结果':bounds?'数学库按所列前提复算的全体政策均值锐界':'数学库按所列前提复算的政策均值';
  const pendingResearch=report.review_scope==='SYNTHETIC_TEST_ONLY'&&!report.estimation_handoff_allowed;
  const delivery=h.mode==='STOP'?'请核对不相容的原材料。':pendingResearch?'合成示例逐项采用前提后可登记'+esc(description)+'。真实研究的估计交接待单独审核。':esc(state)+esc(description)+'。';
  return `<section><h3>${title}</h3><p>${esc(a.target.population.join('、'))}，${esc(a.target.outcome)}。</p><p>${esc(a.functional)}</p><p>${esc(a.reason)}</p><p>${delivery}</p><details><summary>科学前提与材料依据</summary><ul>${sources}</ul></details><details><summary>查看估计查询与权重或界的计算依据</summary><pre>${esc(JSON.stringify(h,null,2))}</pre></details></section>`;
 }
 if(report.proof?.binder==='uploaded-network-comparison/1'){
  const a=report.effective_answer,proof=report.proof, n=proof.population.length;
  const titles={PREMISES_REQUIRED:'原比较有识别公式，等待确认前提',CORRECTED:'已按原设计纠正识别结论',CONDITIONAL_RESULT:'网络比较的核验结果'};
  const registered=report.estimation_handoff_allowed;
  const summary=a.status==='UNDEFINED'?a.functional:`对 ${n} 个评价对象，将 (${proof.ordered_events[0]}) 的条件均值减去 (${proof.ordered_events[1]}) 的条件均值后等权平均。`;
  const details=registered?`${received?'估计端已收到':'前提已确认，等候估计端回执。待交接'} ${a.estimate_handoff.queries.length} 条逐单位均值查询。`:a.reason;
  const natural=proof.binding_source==='natural-network-materials/1';
  const fromFiles=natural||proof.binding_source==='uploaded-materials/1';
  const manifest=report.network_manifest;
  const source=fromFiles&&manifest?`<p>上传的名册有 ${manifest.nodes.length} 个对象，关系表有 ${manifest.edges.length} 条关系。网页已按原分配规则逐一计算比较两端的联合概率。</p>`:'';
  let probabilities='';
  if(natural){
   const [left,right]=proof.ordered_events;
   const rows=proof.population.map(unit=>`<tr><th scope="row">${esc(unit)}</th><td>${esc(proof.joint_probabilities[unit][left])}</td><td>${esc(proof.joint_probabilities[unit][right])}</td></tr>`).join('');
   probabilities=`<details${n<=8?' open':''}><summary>逐对象的联合概率</summary><table><thead><tr><th>评价对象</th><th>左端 (${esc(left)})</th><th>右端 (${esc(right)})</th></tr></thead><tbody>${rows}</tbody></table></details>`;
  }
  const diagnostic={target:a.target,support:proof.joint_probabilities,formula:report.conditional_answer?.functional,
   assumptions:report.condition_review?.items||a.assumptions,estimate_handoff:report.conditional_answer?.estimate_handoff};
  if(natural)diagnostic.source_evidence=report.network_alignment?.fields;
  const h=(report.conditional_answer||a).estimate_handoff;
  const terms=h?.queries?.length&&h.queries.length===h?.operator_spec?.forms?.[0]?.length?h.queries.map((q,i)=>({node_id:q.unit,own_treatment:q.own,exposure_state:q.exposure,coefficient:h.operator_spec.forms[0][i]})):[];
  const formula=a.status==='POINT'?linearArmMathHTML(terms):'';
  return `<section><h3>${esc(titles[report.decision])}</h3><p>${esc(summary)}</p>${source}${formula}${probabilities}<p>${esc(details)}</p><details><summary>查看联合概率与公式</summary><pre>${esc(JSON.stringify(diagnostic,null,2))}</pre></details></section>`;
 }
 if(report.proof?.method==='DAG_INPUT'||report.checks?.some(c=>c.code==='BOUNDED_MATERIALS')){
  const a=report.effective_answer||{};
  const title=report.clarification_questions?.length?'需要补充研究信息':'当前方法尚不能核验这份完整材料';
  return `<section><h3>${esc(title)}</h3><p>${esc(a.functional||a.reason)}</p><p>没有生成识别证明，也没有向估计端发送结果。模型原答仅供参考。</p><details><summary>查看材料核对依据</summary><pre>${esc(JSON.stringify(report.checks,null,2))}</pre></details></section>`;
 }
 const titles={UNCHECKED:'当前材料需进一步核验',CONDITIONAL_RESULT:'完整声明下的数学结果',RETAINED:'保留模型草案',CORRECTED:'数学核验已纠正原答',WITHHELD:'原答已拦下，需核对'};
 const hasMath=!!(report.conditional_answer&&report.proof&&Object.keys(report.proof).length);
 const displaysMath=hasMath&&['CORRECTED','CONDITIONAL_RESULT'].includes(report.decision);
 if(!hasMath&&['CORRECTED','CONDITIONAL_RESULT'].includes(report.decision))titles[report.decision]='程序已核对部分内容，识别结论待核验';
 if(report.clarification_questions?.length)titles[report.decision]='需要补充研究信息';
 const show=value=>esc(typeof value==='string'?value:JSON.stringify(value,null,2));
 const displayed=displaysMath?report.conditional_answer:report.effective_answer;
 const a=displayed?.answer??displayed;
 const sourceStates={CITED:'引文存在，取值待核对',UNVERIFIED:'缺少可核对的引文',SOURCE_ONLY:'按原文重算',AGREES:'与按原文重算的取值一致',CORRECTED_FROM_SOURCE:'已按原文纠正摘录'};
 const fields=Array.isArray(a?.answers)?a.answers.map((p,i)=>[p.question_part||('子问题 '+(i+1)),p]):a?[['研究目标',a.target],['识别结论',a.status],['识别公式或依据',a.functional],['数值',a.value],['科学假设',a.assumptions],['估计交接建议',a.estimate_handoff],['推导',a.reason]]:[];
 const evidence=report.checks.map(c=>`<li><b>${esc(({CHECKED:'已检查',CONFLICT:'有冲突',UNCHECKED:'待核对'})[c.state]||c.state)}</b> ${esc(c.detail)}</li>`).join('');
 const provenance=displaysMath?'以下结果由数学库按所列条件得到。':a?'以下为研究草案，各项的核验情况见程序记录。':'';
 const fieldHTML=displaysMath?fields.filter(([,v])=>v!==null&&v!==undefined).map(([label,v])=>`<h4>${esc(label)}</h4><pre>${show(v)}</pre>`).join(''):
  '<p>尚未生成数学库核验结果。</p>'+(a?.reason?'<p>'+show(a.reason)+'</p>':'')+
  (a?'<details><summary>程序保留的待核验记录</summary><pre>'+show(a)+'</pre></details>':'');
 const reading=report.network_reading?'<details><summary>网络事实与原文依据</summary>'+Object.entries(report.network_reading.fields).map(([k,v])=>'<h4>'+esc(({network:'处理前网络',exposure:'暴露映射',assignment:'分配规则',contrast:'比较两端'})[k])+'</h4><p>'+esc(sourceStates[v.state]||v.state)+'</p>'+(v.proposed!=null?'<pre>'+show(v.proposed)+'</pre>':'')+(v.source_value!=null?'<p>原文核验取值</p><pre>'+show(v.source_value)+'</pre>':'')+(v.evidence?.length?'<p>模型所引原文</p>':v.source_candidates?.length?'<p>程序定位的相关原文</p>':'')+((v.evidence?.length?v.evidence:v.source_candidates)||[]).map(e=>'<blockquote><strong>'+esc(e.source_id)+'</strong> '+esc(e.quote)+'</blockquote>').join('')).join('')+'</details>':'';
 const proof=hasMath?`<details><summary>条件化数学结果与重放证据</summary><pre>${show(report.conditional_answer)}</pre><pre>${show(report.proof)}</pre></details>`:'';
 return `<section><h3>${esc(titles[report.decision])}</h3>${provenance?'<p>'+provenance+'</p>':''}${fieldHTML}${boundContrastHTML(report)}${reading}<h4>程序核对记录</h4><ul>${evidence}</ul>${proof}</section>`;
}
function showRunHeading(r){
 $('#workspace-title').textContent=r.result?uiText('本次分析结果','Study results'):r.error?uiText('本次分析已停止','Analysis stopped'):uiText('正在分析你的问题','Analyzing your study');
 $('#run-label').textContent=(r.synthetic?uiText('合成研究','Synthetic study'):uiText('研究审核','Study review'))+' · '+r.provider+' · '+r.id.slice(0,8);
}
function renderRun(r){
 $('#steps').hidden=!!r.automatic_review;
 renderStudyReview(r);
 showRunHeading(r);
 const last=r.events.at(-1),elapsed=Math.round((Date.now()/1000)-(last?.time||r.created));$('#progress').innerHTML=(r.busy?'<span class="spinner"></span>':'')+esc(last?.message||stageNames[r.stage])+ (r.busy?` <span class="muted">本阶段 ${elapsed} 秒</span>`:'');
 const level=r.stage==='ESTIMATING'||r.estimate||r.review_kind==='data'?3:r.stage==='IDENTIFYING'||r.result?.backend_called||r.review_kind==='science'||r.review_kind==='information'?2:r.queries.length?1:0;$('#steps').querySelectorAll('li').forEach((e,i)=>e.classList.toggle('active',i<=level));
 $('#run-error').hidden=!r.error;$('#run-error').innerHTML=r.error?`<p>${esc(errorExplanation(r.error))}</p><details><summary>技术诊断（可选）</summary><p>${esc(r.error.code+'：'+r.error.message)}</p></details>`:'';
 $('#retry-reading').hidden=!r.can_retry_reading;$('#retry-reading').disabled=r.busy;
 $('#query-select').innerHTML=r.stage==='SELECT_QUERY'?r.queries.map(q=>`<button class="secondary query-button" data-query="${esc(q.query_id)}">${esc(claim(q.business_goal||q.goal))} →</button>`).join(''):'';
 $('#query-select').onclick=async e=>{
  if(!e.target.dataset.query||querySubmitting||current?.busy)return;
  querySubmitting=true;$('#query-select').querySelectorAll('button').forEach(b=>b.disabled=true);
  try{await api('/api/action',{id:runId,action:'select',payload:{query_id:e.target.dataset.query}});await poll();}
  catch(error){$('#run-error').hidden=false;$('#run-error').textContent=error.message;}
  finally{querySubmitting=false;}
 };
 const warnings=r.attachment_report?.receipt?.issues||r.attachment_report?.warnings||[];$('#material-summary').innerHTML=warnings.length?`<p class="message error">附件读取提示：${esc(warnings.join('；'))}。请检查是否需要补充文字材料。</p>`:'';
 const signature=r.id+'|'+r.review_kind+'|'+Object.values(r.review_sheets||{}).map(x=>JSON.stringify(reviewIdentity(x))).join('|');
 if(r.review_kind&&signature!==reviewSignature){reviewSignature=signature;renderReview(r);}
 else if(r.review_kind)renderCompactReview(r);
 $('#review').hidden=!r.review_kind||r.busy||(r.automatic_review&&!['science','data','information'].includes(r.review_kind));$('#submit-review').disabled=r.busy;
 renderClarification(r);
 renderNetworkConditions(r);
 const goal=r.queries.find(q=>q.query_id===r.query_id)?.business_goal;
 $('#result').innerHTML=isDirectVerification(r.result)?directResultHTML(r.result,r.estimate_receipt):r.result?`${goal?`<p class="answer-goal"><b>你提出的问题</b><br>${esc(claim(goal))}</p>`:''}`+resultHTML(r.result,null,{questionsInForm:!$('#clarification').hidden}):'';
 if(!r.busy&&!r.review_kind&&!r.error)window.ConditionComparisonUI?.attach($('#result'),{run_id:r.id},conditionResult(r.result));
 $('#request-point').hidden=!(r.stage==='RESULT' && r.result?.proof?.point_optional && !r.result?.clarification_questions?.length);
 $('#request-point').disabled=r.busy;
 $('#events').innerHTML=r.events.map(e=>`<li>${new Date(e.time*1000).toLocaleTimeString()} · ${esc(e.message)}</li>`).join('');
 $('#downloads').innerHTML=`<details class="optional"><summary>下载输入与结果</summary><div class="download-links">${r.downloads.map(n=>`<a href="/api/download?id=${encodeURIComponent(r.id)}&name=${encodeURIComponent(n)}">${esc(n)}.json ↓</a>`).join('')}</div></details>`;
 window.IdentificationStatus?.render(r,async(action,binding)=>{
  await api('/api/action',{id:r.id,action:action.id,payload:{...(action.payload||{}),feedback_binding:binding}});
  await poll();
 });
 if(r.entry_diagnostics){
  const d=r.entry_diagnostics,details=document.createElement('details'),summary=document.createElement('summary'),content=document.createElement('p');
  summary.textContent='为什么使用这个方法／停在哪里';
  content.textContent=[d.method?.label,d.method?.preparation_basis,...(d.missing_or_stopping||[]),d.alternative_methods].filter(Boolean).join('\n');
  details.append(summary,content);$('#downloads').append(details);
 }
 if(!r.busy&&r.result&&['direct_verify','network_direct_verify','network_local_review'].includes(r.reading_mode)){
  const box=$('#downloads'),extra=r.uploaded_math;
  if(extra){
   const el=document.createElement(extra.error?'p':'a');
   if(extra.error){el.textContent=extra.error;}else{
    el.href='/math-library#study='+encodeURIComponent(r.id);
    el.textContent='按本次原问核对上传的数学规格，并在本地运行';
   }
   box.prepend(el);
   if(r.uploaded_math_review?.source_binding===extra.binding){
    const details=document.createElement('details'),summary=document.createElement('summary'),pre=document.createElement('pre');
    summary.textContent='上传规格的独立审核结果';pre.textContent=JSON.stringify(r.uploaded_math_review.result,null,2);
    details.append(summary,pre);box.append(details);
   }
  }
  const link=document.createElement('a');link.href='/math-library#source='+encodeURIComponent(r.id);
  link.textContent='用同一份原文和上传材料进入完整识别库';box.append(link);
  if(['RETAINED','UNCHECKED','WITHHELD'].includes(r.result.decision)&&!r.result.proof&&!r.user_question){
   const label=document.createElement('label'),consent=document.createElement('input'),button=document.createElement('button');
   consent.type='checkbox';label.append(consent,document.createTextNode(' 同意将同一份原问和附件再次交给所选模型分阶段读取。'));
   button.type='button';button.className='secondary';button.disabled=true;button.textContent='继续逐项审核可用方法';
   consent.onchange=()=>button.disabled=!consent.checked;
   button.onclick=async()=>{button.disabled=true;try{
    const response=await api('/api/library-reading',{source_run:r.id,allow_send:consent.checked});
    location.href='/#run='+encodeURIComponent(response.id);location.reload();
   }catch(error){$('#run-error').hidden=false;$('#run-error').textContent=error.message;button.disabled=!consent.checked;}};
   box.append(label,button);
  }
 }
 window.IdLanguage?.localize($('#workspace'));
}
$('#result').addEventListener('click',async event=>{
 const button=event.target.closest('[data-retry-registration]');
 if(!button||current?.busy)return;
 button.disabled=true;
 try{await api('/api/action',{id:runId,action:'retry_estimate_registration',payload:{}});await poll();}
 catch(error){$('#run-error').hidden=false;$('#run-error').textContent=error.message;}
 finally{button.disabled=false;}
});
$('#request-point').onclick=async()=>{
 try{$('#request-point').disabled=true;await api('/api/action',{id:runId,action:'request_point',payload:{}});await poll();}
 catch(error){$('#run-error').hidden=false;$('#run-error').textContent=error.message;}
 finally{$('#request-point').disabled=!!current?.busy;}
};
$('#retry-reading').onclick=async()=>{
 try{$('#retry-reading').disabled=true;await api('/api/action',{id:runId,action:'retry_reading',payload:{}});await poll();}
 catch(e){$('#run-error').textContent=e.message;}
 finally{$('#retry-reading').disabled=!!current?.busy;}
};
function renderStudyReview(run){
 const box=$('#compact-plan'),p=run.compact_plan;box.hidden=!p||run.busy;
 if(!p){if(box.dataset?.binding){box.replaceChildren();delete box.dataset.binding;}return;}
 if(box.dataset.binding===p.binding)return;
 box.dataset.binding=p.binding;
 const possible=p.methods.filter(m=>!m.missing.length), keys=[...new Set(possible.flatMap(m=>m.conditions))];
 const items=Object.assign({},...possible.map(m=>m.review_items));
 const iv=p.spec.iv;
 const conditionName=k=>{
  if(iv&&k==='randomization')return '实际处理 '+iv.d+' 的完整分配独立于潜在结果';
  if(iv&&k==='iv_independence')return '工具 '+iv.z+' 独立于潜在处理和潜在结果';
  return coverageInfo?.condition_labels?.[k]||k;
 };
 const other=Object.keys(p.spec.assumptions).filter(k=>!keys.includes(k));
 const otherText=other.length?'<details open><summary>当前可审核的方法未使用的条件陈述</summary><ul>'+other.map(k=>'<li>'+esc(conditionName(k))+' · '+esc(p.spec.assumptions[k])+'</li>').join('')+'</ul></details>':'';
 const check=(k,label)=>`<label><input type="checkbox" data-study-field="${esc(k)}"> ${esc(label)}</label>`;
 box.innerHTML='<h3>核对研究规格</h3><p>'+esc(possible.map(m=>methodLabel(m.method)).join('、'))+'</p><details open><summary>本次目标与读取的事实</summary><pre>'+esc(JSON.stringify(p.spec,null,2))+'</pre></details><details><summary>核对原文</summary><pre>'+esc(p.sources.map(s=>s.text).join('\n'))+'</pre></details>'+
 otherText+check('target_and_source_reading','目标、方向、总体信息和条件所指变量与原材料一致')+Object.entries(items).map(([k,v])=>check(k,v)).join('')+keys.map(k=>check(k,conditionName(k)+' · '+p.spec.assumptions[k])).join('')+
 '<label>核对人<input data-reviewer></label><label>核对依据<input data-evidence></label><button type="button" class="primary">提交已核对的项目</button><p role="status"></p>';
 box.querySelector('button').onclick=async()=>{
  const decisions=Object.fromEntries([...box.querySelectorAll('[data-study-field]')].map(x=>[x.dataset.studyField,x.checked?'ACCEPTED':'PENDING']));
  const reviewer=box.querySelector('[data-reviewer]').value,evidence=box.querySelector('[data-evidence]').value;
  if(decisions.target_and_source_reading!=='ACCEPTED'||reviewer.trim().length<3||evidence.trim().length<12){box.querySelector('[role=status]').textContent='请确认目标和原文，填写至少3个字符的核对人和至少12个字符的核对依据。';return;}
  try{await api('/api/action',{id:run.id,action:'compact_confirm',payload:{binding:p.binding,authority:run.synthetic?'SYNTHETIC_TEST':'EXTERNAL_RESEARCH_REVIEW',reviewer,evidence,decisions}});await poll();}
  catch(e){box.querySelector('[role=status]').textContent=e.message;}
 };
}
function clarificationText(item,result){
 const raw=typeof item==='string'?item:item.display_question||item.question||item.text||'请说明下面这段原文的意思；不清楚时可以直接注明。';
 const copies={"请说明理论识别可以使用的总体观测信息及覆盖范围；有限样本不能代替。": "除了这一次收集的记录，你还有其他可用资料吗？例如以往试验的记录，或研究方案已经给出的平均结果、发生比例。请说明资料来自哪里、包括哪些对象，以及他们接受了什么处理。只有这一次的记录，或暂时不清楚，也请直接说明；系统会检查这些资料能用于哪一步。", "请核对并补充完整历史分配规则及其参数；规则资料不完整不等于当前数学方法未覆盖。": "当时是怎样决定谁接受处理、谁不接受的？如果抽签，请说明每人中签的机会，或各组抽多少人；如果不是抽签，请说明实际选择办法。可以直接上传试验方案。", "请说明原试点是否逐对象独立抽签，以及每个对象的已知概率。": "当时是每个对象分别抽签，还是先规定一共选多少个？如果分别抽签，每个对象中签的机会是多少？例如“每家各自抽签，各有一半机会”；没有记录时请说明。", "请明确比较两端的自身处理、同伴状态及相减方向。": "你想比较哪两种情形？请分别说明本人做什么、相关的人或单位做什么，以及想知道哪一种比另一种增加或减少多少。", "请明确评价全体、指定子集还是单个对象，以及汇总方式。": "你关心全部对象、其中一组，还是某一个对象？如果有多个对象，是看每个对象的结果，还是平均结果？如果取平均，每个对象是否同等重要？", "请明确同伴分组定义；不能仅凭受到同事影响而选择分组规则。": "你想怎样描述相关对象的参与情况？例如参与的人数、参与比例，或是否有人参与。请说明你的分法；还没决定时可以直接注明。", "请核对原文是否明确：处理前固定网络。": "这些联系是在实施处理前就确定的吗？实施处理后，哪些人或单位彼此相连会不会改变？", "请核对原文是否明确：两端结果定义、期间和背景相同。": "两种情形是否比较同一个指标、同一段时间和同样的背景？如果有不同，请说明具体哪里不同。", "本问希望在哪些已指定的条件下评价，还是希望跨背景评价？请说明条件、所指背景及时间；尚未决定可以保留。": "这个问题只看某个地区、时期或条件下的效果，还是把不同情况合在一起看？请说明你关心的范围；还没决定可以直接说。", "本次评价的是处理前研究名单中的全体／事先确定的小组，还是按本轮实际启用、回访或结果筛选出的对象？请说明选择依据；不需要提供提出问题的日期。": "这次想评价哪些对象，是怎样选出来的？是试点前名单中的全部或事先选好的一组，还是试点后按是否使用、是否回访或实际表现选出的？不需要说明你何时提出问题。", "关注的结果是二元状态、次数，还是连续数值？请说明结果的取值含义。": "这个结果记录的是什么？例如是否感染（是/否）、投诉次数，或收入金额。若用数字编码，请说明每个值的含义。", "请核对效应名称、两端条件和相减方向；系统不会交换两端或补齐基准。": "你想知道哪种情形比哪种情形增加或减少多少？请分别写明本人和相关对象在两种情形下做什么。", "请核对要用哪个完整方案减去哪个基准方案，以及是否比较同一结果、单位、期间与研究背景。": "你希望用哪个方案与哪个方案比较？请写明各方案中谁接受处理、谁不接受，以及比较的是不是同一批对象、同一指标、同一时期和同一背景。", "下面这些说明是在描述已有资料与待确认事项，还是希望为本次计算另外增加条件？请说明你的原意。": "这段话是在介绍已有资料，还是你希望本次分析采用的一项假设？如果只是可能采用、还没有决定，或明确不采用，请直接说明。"};
 // This registered field diagnostic asks for the same assignment rule as
 // the accompanying business question. Share its wording so the existing
 // display deduplication leaves one actionable question; keep raw records.
 const key=raw==='请补充原文中的设计或暴露字段：assignment.kind'?'请核对并补充完整历史分配规则及其参数；规则资料不完整不等于当前数学方法未覆盖。':raw;
 if(Object.hasOwn(copies,key))return copies[key];
 const finite=finiteClarification(raw);if(finite)return finite;
 const match=raw.match(/^本次计算需要以下条件，请说明是否采用：“(.+)”。不知道或尚未决定也可以说明。$/);
 if(match){
  const science={"给定本次背景，完整处理安排与潜在结果独立": "在本次限定的背景下，处理名单不因对象在不同安排下可能出现的结果而被选择。", "实际观察结果对应实际完整安排下的潜在结果": "实际记录的结果对应当时实际执行的安排，包括本人和其他对象接受的处理。", "本次所需的总体条件均值存在且有限": "本次比较用到的平均结果有定义，而且不是无穷大。", "最终完整处理名单相同时，第一阶段配额方案不再直接影响结果": "只要最终每个对象接受的处理相同，最初抽到哪一种名额方案就不会另外改变结果。"};
  const known=Object.values(conditionTerms).find(x=>x.text===match[1]);
  const meaning=science[match[1]]||known?.explanation?.meaning;
  if(meaning)return '本方法需要采用这项假设：'+meaning+' 本次是否采用？可以回答“采用”“不采用”或“尚未决定”，并说明依据；系统不会默认采用。';
 }
 return raw;
}
function renderClarification(r){
 $('#clarification h3').textContent='需要补充的信息';
 const scope=r.result?.scope_worksheet;
 if(scope&&!r.result.scope_choice){
  const panel=$('#clarification');panel.hidden=r.busy;
  $('#clarification-answer').labels?.forEach(l=>l.hidden=true);
  $('#clarification-answer').hidden=true;$('#send-clarification').hidden=true;
  const box=$('#clarification-questions');box.innerHTML='<p>'+esc(scope.question)+'</p>';
  for(const o of scope.options){
   const b=document.createElement('button');b.type='button';b.textContent=o.label;b.className='secondary';
   b.onclick=async()=>{if(current?.busy||b.disabled)return;for(const v of box.querySelectorAll('button'))v.disabled=true;
    try{await api('/api/action',{id:r.id,action:'choose_network_population',payload:{binding:scope.binding,option:o.id}});await poll();}
    catch(e){$('#clarification-message').textContent=e.message;for(const v of box.querySelectorAll('button'))v.disabled=false;}};
   box.append(b);
  }
  return;
 }
 $('#clarification-answer').labels?.forEach(l=>l.hidden=false);
 $('#clarification-answer').hidden=false;$('#send-clarification').hidden=false;
 const items=(r.user_question?.items||[]).map(x=>clarificationText(x,r.result));
 if(r.automatic_review&&r.review_kind==='notes')items.push(...Object.values(r.review_sheets?.notes?.notes||{}).map(n=>'下面这句话是背景介绍，还是本次要采用的假设？也可以回答不采用或尚未决定：'+n.text));
 if(r.result?.state==='NEEDS_INPUT'&&stopExplanation(r.result).kind!=='reading')items.push(...(r.result.clarification_questions||[]).map(x=>clarificationText(x,r.result)));
 $('#clarification').hidden=r.busy||!items.length;
 const quotes=[...new Set((r.user_question?.items||[]).flatMap(x=>x.source_texts||[]))];
 const entry=r.result?.joint_entry,diagnostics=entry?.input_diagnostics||entry?.gap_reviews?.at(-1)?.findings||[];
 const science=new Set(diagnostics.filter(x=>/(^|\.)conditions(\.|$)/.test(x.field||'')&&x.question).map(x=>clarificationText(x.question,r.result)));
 const unique=[...new Set(items)],decisions=unique.filter(x=>science.has(x)),facts=unique.filter(x=>!science.has(x));
 const list=xs=>'<ul>'+xs.map(q=>`<li>${esc(q)}</li>`).join('')+'</ul>';
 if(decisions.length)$('#clarification h3').textContent=facts.length?'请核对以下内容':'需要决定的研究前提';
 const note=r.user_question?.message;
 const progress=replyProgressHTML(r.result);
 const questionsHTML=decisions.length?(facts.length?'<h4>需要补充的信息</h4>'+list(facts):'')+
   (facts.length?'<h4>需要决定的研究前提</h4>':'')+'<p class="id-copy">以下前提需要你决定是否用于本次分析。可以采用、不采用或暂不决定，系统不会默认采用。</p>'+list(decisions):
   progress+(note&&note!=='请补充这些问题所缺的信息。'?'<p class="id-copy">'+esc(note)+'</p>':'')+list(unique);
 const limitations=entry?.input_limitations||[];
 const limitHTML=limitations.length?'<aside class="clarification-source"><b>本入口另有以下限制</b>'+limitations.map(x=>`<p>${esc(x.message)}</p>`).join('')+'</aside>':'';
 $('#clarification-questions').innerHTML=questionsHTML+limitHTML+(quotes.length?`<div class="clarification-source"><b>需要说明的原文</b>${quotes.map(q=>`<blockquote>${esc(q)}</blockquote>`).join('')}</div>`:'')+'<p class="muted">提交后继续检查。暂时无法回答时，可以保留当前结果。</p>';
 if(items.length && entry?.comparison_choices?.length){
  const en=r.case?.response_language==='en';
  const box=$('#clarification-questions'), input=$('#clarification-answer');
  $('#clarification h3').textContent=en?'How should we make this comparison?':'这两种情况怎么比较？';
  box.innerHTML=list(unique)+limitHTML;
  for(const detail of entry.comparison_choices){
   const options=document.createElement('div');
   options.className='assignment-choices';
   for(const text of detail.choices){
    const b=document.createElement('button');
    b.type='button';b.className='secondary';b.textContent=text;
    b.onclick=()=>{
     if(current?.busy || r.id!==current?.id)return;
     const lines=input.value.split('\n').filter(v=>v.trim() && !detail.choices.includes(v));
     input.value=[...lines,text].join('\n');
     input.focus();
    };
    options.append(b);
   }
   box.append(options);
  }
  const hint=document.createElement('p');hint.className='muted';
  hint.textContent=en?'Choose a starting point or write your own answer. Review it before sending.':'点选后可以修改，也可以直接填写其他安排。提交后再继续。';
  box.append(hint);
 }
 const proof=r.result?.proof;
 if(items.length && proof?.binder==='source-grounded-contrast/1' && proof.alternative_joint_probabilities?.['逐人独立'] && proof.alternative_joint_probabilities?.['同签']){
  const choices=document.createElement('div');
  for(const text of ['各单位独立抽签','所有单位同签同处理','仍不清楚']){
   const button=document.createElement('button');
   button.type='button';button.textContent=text;
   button.onclick=()=>{const input=$('#clarification-answer');input.value=text;input.focus();};
   choices.append(button);
  }
  $('#clarification-questions').append(choices);
 }
 $('#send-clarification').disabled=r.busy;
}
function errorExplanation(error){
 const text=error.code+' '+error.message;
 if(error.code==='HTTP_ERROR'&&Number.isInteger(error.http_status)&&error.http_status>=400&&error.http_status<=599&&typeof error.message==='string')return error.message;
 if(error.code==='READING_REVIEW_DISAGREEMENT')return '模型对原文的理解仍有冲突，识别尚未开始。可点击“重新核对”；无需改写已明确的条件。';
 if(error.code==='INCOMPLETE_COMPLETION')return '模型回复被截断，核对未完成。请点击“重新核对”；无需修改研究问题。';
 if(error.code==='LOCAL_API_CALL_LIMIT')return '已达到本地演示服务设置的 API 调用次数上限，本次未继续发送模型请求。输入和已有结果仍保留。';
 if(/\bcredit_balance_exhausted\b/.test(text))return '模型服务返回：API 余额不足。请检查当前 API Key 所属组织的账单余额；本次材料已保存。';
 if(/\bproject_spend_limit_exceeded\b/.test(text))return '当前 API 项目已达到消费额度上限。请检查该项目的额度设置；本次材料已保存。';
 if(/\borganization_spend_limit_exceeded\b/.test(text))return '当前 API 组织已达到消费额度上限。请检查组织的额度设置；本次材料已保存。';
 if(/\borganization_usage_limit_exceeded\b/.test(text))return '当前 API 组织已达到服务商分配的用量上限。请检查组织的用量额度；本次材料已保存。';
 if(/\binsufficient_quota\b/.test(text))return '模型服务返回 API 额度不足，具体类别见技术诊断。请检查该密钥所属项目和组织的额度；本次材料已保存。';
 if(/\b(rate_limit_exceeded|rate_limit_error|slow_down)\b/.test(text))return '模型服务正在限流，请按服务端提示等待后重试；本次材料已保存。';
 if(/API_KEY|401|403|Unauthorized/.test(text))return '模型连接失败，请检查 API Key 和模型权限。已提交的材料仍保留。';
 if(/TIMEOUT|timeout|timed out/i.test(text))return '模型请求超时。此前的读取已保存，可点击“重新核对”继续。';
 if(/\b429\b/.test(text))return '模型服务拒绝了本次请求（HTTP 429），具体原因请展开技术诊断查看。本次材料已保存。';
 if(/READING_AUDIT/.test(text))return '模型的核对回复格式不正确，识别尚未开始。材料已保存，可重新核对。';
 return '本次运行未完成，输入和读取记录已保存。请展开技术诊断查看错误。';
}
$('#send-clarification').onclick=async()=>{
 const text=$('#clarification-answer').value.trim();
 const shortReply=['TWO_STAGE_POLICY_BRANCH_MEANS','INCOMPLETE_NETWORK_FOCAL_SUPPORT'].includes(current?.result?.proof?.method)&&current?.result?.clarification_questions?.length;
 if(text.length<(shortReply?1:3)){$('#clarification-message').textContent='请先填写补充说明。';return;}
 try{
  $('#send-clarification').disabled=true;
  await api('/api/action',{id:runId,action:'clarify',payload:{text}});
  $('#clarification-answer').value='';$('#clarification-message').textContent='';await poll();
 }catch(e){$('#clarification-message').textContent=e.message;}
 finally{$('#send-clarification').disabled=!!current?.busy;}
};
function rowTitle(path,field){return labels[path]||field?.definition?.meaning||field?.role||path||'核对本问材料是否完整保留';}
function sourceText(v){return typeof v==='string'?v:v.quote||v.text||JSON.stringify(v);}
function compactChanges(r){
 const changes=Object.values(r.review_sheets||{}).flatMap(s=>Object.values(s.changes||{}));
 return {changes,allowed:r.review_kind==='changes'&&changes.length>0&&changes.length<=12&&changes.every(d=>
  /^\/(additional_restrictions|unresolved)(\/|$)/.test(d.field_path)||(/\/source_ids(\/|$)/.test(d.field_path)&&JSON.stringify(d).length<2500))};
}
function fieldName(path){
 if(path.startsWith('/additional_restrictions'))return '模型列出的额外说明';
 if(path.startsWith('/unresolved'))return '模型列出的待解决问题';
 const names={'/study':'研究对象与变量','/target/first':'比较的第一种情形','/target/second':'比较的第二种情形','/target':'比较目标与评价对象','/assignment':'试点分配安排','/information':'可用信息','/scientific_statements':'拟采用的科学条件'};
 return Object.entries(names).find(([key])=>path.startsWith(key))?.[1]||'材料记录';
}
function noteItems(r){
 // Only the backend's current native receipt may resolve a retained note.
 // Older servers without this flag retain the existing visible warning.
 if(r.review_kind==='science'&&r.review_summary?.reading_notes_resolved===true&&r.review_summary?.compact_confirmation_available===true)return [];
 if(r.recheck_preview?.items?.length)return r.recheck_preview.items;
 const sheet=r.review_sheets?.source, facts=sheet?.fields?.['']?.candidate||r.plan?.reading_candidate||{};
 return ['additional_restrictions','unresolved'].flatMap(name=>(facts[name]||[]).map((item,i)=>({path:`/${name}/${i}`,text:typeof item==='string'?item:item.text,
  quotes:(item.source_ids||[]).filter(sid=>sheet?.source_catalog?.[sid]).map(sid=>sourceText(sheet.source_catalog[sid]))})));
}
function renderIssues(r){
 const items=noteItems(r),delta=compactChanges(r),box=$('#review-issues');
 const value=x=>x==null?'未列出':Array.isArray(x)?(x.length?x.map(v=>typeof v==='object'?(v.text||JSON.stringify(v)):v).join('；'):'无此项'):typeof x==='object'?(x.text||JSON.stringify(x)):String(x);
 box.hidden=!items.length&&!delta.changes.length;
 box.innerHTML=delta.changes.length?`<h4>复核具体改了什么</h4><p>以下是模型修改的内容，请对照原文核对。采用哪些研究假设会另行确认。</p>${delta.changes.map(d=>`<article class="issue-item"><b>${esc(fieldName(d.field_path))}${d.field_path.includes('/source_ids')?' · 原文引用':''}</b><p>复核前：${esc(value(d.before))}</p><p>复核后：${esc(value(d.after))}</p></article>`).join('')}${delta.allowed?'':'<p>本次还改动了目标或其他关键事实，需要核对完整变化，不能一键接受。</p>'}`:
  items.length?`<h4>模型标记了 ${items.length} 条需要核对的说明</h4><p>这些说明需要重新核对，未必是材料缺失。可点击下方按钮让模型检查原文。</p>${items.map(item=>`<article class="issue-item"><p>${esc(item.text)}</p>${item.quotes?.length?`<details><summary>查看对应原文</summary>${item.quotes.map(q=>`<blockquote>${esc(q)}</blockquote>`).join('')}</details>`:''}</article>`).join('')}`:'';
 const show=items.length>0&&!delta.allowed&&['source','notes','changes'].includes(r.review_kind);
 $('#request-recheck').hidden=!show;
 $('#request-recheck').disabled=!r.recheck_preview?.available||r.busy||reviewSubmitting;
 $('#request-recheck').textContent='让模型复核这 '+items.length+' 条说明';
 if(show&&!r.recheck_preview){box.innerHTML+='<p class="message">当前服务版本不支持自动复核，请更新后继续。本次读取已保存。</p>';}
 else if(show&&!r.recheck_preview.available)box.innerHTML+='<p>自动复核暂不能继续：未找到对应原文，或已达到复核次数上限。请查看详细记录。</p>';
 if(show)$('#confirm-summary').hidden=true;
}
// Presentation compatibility for a running server that predates review_summary.
// Read existing candidates only: do not repair model answers or grant a review.
function reviewSummary(r){
 const sheets=r.review_sheets||{},templates=r.review_templates||{},plan=r.plan||{};
 const registered=registeredReviewSummary(r);
 if(registered)return registered;
 const query=(r.queries||[]).find(q=>q.query_id===r.query_id)||{},sem=query.semantics||{};
 const fields=sheets.query?.fields||{},qfield=key=>fields[`queries.${r.query_id}.${key}`]?.candidate;
 const text=x=>x===undefined||x===null?'未明确':String(claim(x));
 const candidate=sheets.source?.fields?.['']?.candidate||plan.reading_candidate;
 const facts=candidate&&typeof candidate==='object'?candidate:{},target=facts.target||{};
 let comparison=text(query.business_goal||qfield('goal'));
 if(target.kind==='FIXED_POLICY_MEAN'&&target.assignment&&typeof target.assignment==='object'){
  const pairs=Object.entries(target.assignment);
  comparison=[1,0].map(level=>{const nodes=pairs.filter(([,v])=>v===level).map(([n])=>n);return nodes.length?
   (pairs.length<=6?nodes.join('、'):nodes.length+' 个对象')+(level?'接受处理':'不接受处理'):null;}).filter(Boolean).join('；')||comparison;
 }
 if([target.first,target.second].every(end=>end&&typeof end==='object'&&'own' in end)){
  const arm=end=>{
   const own={0:'本人不接受处理',1:'本人接受处理'}[end.own]||'本人状态待明确';
   const peer=facts.exposure?.kind==='STRICT_MAJORITY_TIES_LOW'
    ?({0:'相邻对象中至多一半接受处理',1:'相邻对象中超过一半接受处理'}[end.exposure]||'同伴状态待明确')
    :'同伴状态 '+text(end.exposure);
   return own+'、'+peer;
  };
  comparison=arm(target.first)+'，减去'+arm(target.second);
 }
 const contrastFacts=facts.version==='network-policy-contrast-reading-1'&&target.kind==='FIXED_POLICY_MEAN_DIFFERENCE';
 if(contrastFacts&&target.first?.assignment&&target.second?.assignment)comparison='第一方案：'+policyText(target.first.assignment)+'；减去第二方案：'+policyText(target.second.assignment);
 const commonTarget=contrastFacts?(target.first||{}):target;
 const scope=Array.isArray(commonTarget.population)?`${commonTarget.population.length} 个评价对象`:text(sem.target_population||qfield('semantics.target_population'));
 const aggregation=commonTarget.aggregation==='EQUAL_MEAN'?'等权平均':text(sem.aggregation||qfield('semantics.aggregation'));
 const outcome=text(facts.study?.outcome||sem.outcome||qfield('semantics.outcome')||fields['common.outcome']?.candidate);
 const conditions=[],assignment=facts.assignment||{},statements=facts.scientific_statements||{};
 const scienceNames={assignment_outcome_independence:'完整安排与潜在结果独立',consistency:'实际结果对应实际完整安排',finite_conditional_means:'所需平均值存在且有限'};
 if(assignment.kind==='INDEPENDENT_BERNOULLI'){
  const probabilities=[...new Set(Object.values(assignment.probabilities||{}).map(String))];
  conditions.push('每个对象独立随机分配'+(probabilities.length===1?'，启用概率为 '+probabilities[0]:'，各对象的概率见方案'));
 }else if(assignment.kind)conditions.push('按材料中的分配方案：'+assignment.kind);
 else if(fields['common.assignment_law']?.candidate)conditions.push(text(fields['common.assignment_law'].candidate));
 const proposed=[],adopted=[];
 for(const [key,item] of Object.entries(statements)){
  if(item.status==='PROPOSED')proposed.push(scienceNames[key]||key);
  else if(item.status==='ADOPTED')adopted.push(scienceNames[key]||key);
  else conditions.push((scienceNames[key]||key)+'：'+({NOT_STATED:'原文未声明',UNDECIDED:'尚未决定',NOT_ADOPTED:'不采用',REJECTED:'不采用',CONFLICTING:'材料存在冲突'}[item.status]||'状态待核对'));
 }
 if(proposed.length)conditions.push('本次拟采用：'+proposed.join('；'));
 if(adopted.length)conditions.push('原文明确采用：'+adopted.join('；'));
 const stageStatus=facts.first_stage_exclusion?.status;
 if(assignment.kind==='TWO_STAGE_QUOTA_MIXTURE')conditions.push('第一阶段条件：最终完整名单相同时，名额方案本身不再直接影响结果（'+({ADOPTED:'原文采用',PROPOSED:'拟采用'}[stageStatus]||'尚未明确采用')+'）');
 if(facts.design_facts?.network_fixed_before_treatment?.value===true)conditions.push('使用试点前固定的关系网络');
 if(!conditions.length)conditions.push('依据原研究方案；具体科学条件尚待读取，不在此默认批准。');
 const data=r.attachment_report?.factual_data;
 // Network readers use rows; graph readers carry a joint-information object.
 const informationRows=Array.isArray(facts.information)?facts.information:[];
 let dataText=data?`${data.nodes??'未知'} 个对象，${data.observed??'未知'} 条结果记录，${data.features??'未知'} 项特征。`:'以本次材料声明的总体信息为准。';
 dataText+=informationRows.some(x=>x.availability==='SYMBOLIC_POPULATION_OPERATOR')?'识别依据材料另行声明的总体信息；有限记录仅用于估计。':data?'有限记录不自动变为已知总体信息。':'';
 if(informationRows.some(x=>x.operator==='ALL_OUTCOMES_TOGETHER_WITH_FULL_ASSIGNMENT'&&x.availability==='SYMBOLIC_POPULATION_OPERATOR'))dataText+=' 本次声明可用：全体对象的结果与完整使用安排的联合总体分布（符号形式）。';
 const fallbackCards=[{title:'要比较什么',lines:[comparison,scope+' · '+aggregation,outcome]},
  {title:'按什么条件计算',lines:conditions},{title:'用什么数据估计',lines:[dataText]}];
 const supplied=r.review_summary;
 const valid=supplied&&Array.isArray(supplied.cards)&&supplied.cards.length===3&&supplied.cards.every(c=>
  c&&typeof c.title==='string'&&Array.isArray(c.lines)&&c.lines.length&&c.lines.every(line=>typeof line==='string'))&&typeof supplied.compact_confirmation_available==='boolean';
 const attention=[...(plan.rejected_fields||[])];
 if(Array.isArray(supplied?.needs_individual_attention))attention.push(...supplied.needs_individual_attention);
 if(supplied?.compact_confirmation_available===false&&!attention.length)attention.push('本阶段有待处理事项，可按需展开详情；不能集中确认。');
 const changeInfo=compactChanges(r);
 if(!['query','source','science','data'].includes(r.review_kind)&&!changeInfo.allowed)attention.push('本阶段需要先处理材料中的具体问题。');
 const entries=Object.entries(templates);
 if(!entries.length||Object.keys(sheets).length!==entries.length)attention.push('审核记录未完整返回，请刷新状态后重试。');
 for(const [name,record] of entries){
  const sheet=sheets[name];
  if(!sheet||!record.binding_sha256||record.binding_sha256!==sheet.binding_sha256)attention.push('审核记录与当前材料不对应，请刷新状态。');
  if(record.material_decisions||!record.decisions||!Object.keys(record.decisions).length)attention.push('存在需要单独判断的材料，不能集中确认。');
  for(const decision of Object.values(record.decisions||{})){
   const object=decision&&typeof decision==='object';
   const change=changeInfo.allowed&&sheet?.changes&&object&&'disposition' in decision;
   if(object&&!change&&!['field_role','value_state','source_coverage'].every(k=>k in decision))attention.push('审核记录类型需要单独处理。');
   const states=object?(change?[decision.disposition]:[decision.field_role,decision.value_state,decision.source_coverage]):[decision];
   if(states.includes('REJECTED'))attention.push('已有拒绝项，集中确认不会覆盖它。');
   else if(states.some(s=>!['PENDING','ACCEPTED'].includes(s)))attention.push('存在未支持的审核状态。');
   if(object&&!Object.keys(sheet?.source_catalog||{}).length)attention.push('缺少可核对的原材料来源。');
  }
 }
 if(facts.additional_restrictions?.length||facts.unresolved?.length)attention.push('模型标出了需要核对的说明，具体内容及处理入口见下方。');
 const localFacts=facts.version==='network-randomized-effect-reading-1';
 const fixedFacts=facts.version==='network-source-selections-1'&&target.kind==='FIXED_POLICY_MEAN';
 if(contrastFacts&&(target.operation!=='FIRST_MINUS_SECOND'||JSON.stringify(target.first?.population)!==JSON.stringify(target.second?.population)||target.first?.aggregation!==target.second?.aggregation||target.shared_outcome_and_context?.value!==true))attention.push('比较方向、共同评价名单、加权方式或共同结果背景尚未对齐。');
 if(['source','science','data'].includes(r.review_kind)&&!localFacts&&!fixedFacts&&!contrastFacts)attention.push('当前材料不足以生成可确认的条件摘要。');
 if(r.review_kind==='science'){
  if(!plan.methods?.length||plan.methods.some(m=>!(localFacts&&m.method==='network.randomized.local_contrast')&&!(fixedFacts&&m.method==='network.randomized.full_policy_mean')&&!(contrastFacts&&m.method==='network.randomized.full_policy_contrast')))attention.push('本路线的科学条件需要单独核对。');
  if(assignment.kind==='TWO_STAGE_QUOTA_MIXTURE'&&!['ADOPTED','PROPOSED'].includes(stageStatus))attention.push('第一阶段名额方案的排除条件尚未明确采用，不能直接确认。');
  for(const key of Object.keys(scienceNames))if(!['ADOPTED','PROPOSED'].includes(statements[key]?.status))attention.push(scienceNames[key]+'尚未明确采用或拟采用，不能直接确认。');
 }
 const cards=structuredClone(valid?supplied.cards:fallbackCards);
 if(r.review_kind==='data')cards[2].lines.push('本次确认：数据与目标对应，结果记录的缺失方式和预处理符合当前估计器要求。');
 return {cards,compact_confirmation_available:attention.length===0&&(!valid||supplied.compact_confirmation_available),
  needs_individual_attention:[...new Set(attention)],is_approval:false,
  confirmation_label:valid&&typeof supplied.confirmation_label==='string'?supplied.confirmation_label:
   r.review_kind==='changes'?'确认上述复核变化并继续':r.review_kind==='science'?'确认采用上述条件并继续':r.review_kind==='data'?'确认数据与问题对应并估计':'与原材料一致，继续'};
}
// A checked plan owns its native review identities, including DAG protocols.
// Fail closed on stale summaries, omitted worksheets, changed keys or refusals.
function reviewIdentity(sheet){const keys=sheet&&'binding_sha256' in sheet?['version','binding_sha256']:['version','bundle_sha256','candidate_sha256','problem_sha256'];return Object.fromEntries(Object.entries(sheet||{}).filter(([k])=>keys.includes(k)).sort(([a],[b])=>a.localeCompare(b)));}
function registeredReviewSummary(r){
 const s=r.review_summary;
 if(r.review_kind!=='science'||s?.contract!=='registered-web-review-1')return null;
 const errors=[...(s.needs_individual_attention||[])],plan=r.plan||{},sheets=r.review_sheets||{},records=r.review_templates||{};
 const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
 if(!s.plan_sha256||s.plan_sha256!==plan.plan_sha256||plan.state!=='REVIEW_REQUIRED')errors.push('研究条件已变更，请刷新后重新确认。');
 if(!same(s.methods,(plan.methods||[]).map(m=>m.method)))errors.push('当前方法与确认摘要不对应。');
 if(!same(Object.keys(sheets).sort(),Object.keys(records).sort())||!same(Object.keys(sheets).sort(),Object.keys(s.review_bindings||{}).sort())||!Object.keys(sheets).length)errors.push('审核记录不完整。');
 for(const [name,sheet] of Object.entries(sheets)){
  const record=records[name],bound=s.review_bindings?.[name];
  if(!record||!bound||!same(reviewIdentity(record),reviewIdentity(sheet))||!same(reviewIdentity(bound.identity),reviewIdentity(sheet))||!same(Object.keys(record.decisions||{}).sort(),bound.decisions)||!same(Object.keys(sheet.decisions||{}).sort(),bound.decisions))errors.push('审核记录与当前材料不对应。');
  if(!Object.keys(record?.decisions||{}).length||Object.values(record?.decisions||{}).some(v=>!['PENDING','ACCEPTED'].includes(v)))errors.push('存在拒绝或尚不能确认的记录。');
 }
 const validCards=Array.isArray(s.cards)&&s.cards.length===3&&s.cards.every(c=>typeof c.title==='string'&&Array.isArray(c.lines)&&c.lines.length&&c.lines.every(x=>typeof x==='string'));
 if(!validCards)errors.push('必要条件摘要未完整返回。');
 return {...s,cards:validCards?s.cards:[{title:'当前摘要尚未完成',lines:['请保留材料，待处理当前接口问题。']}],
  compact_confirmation_available:!!s.compact_confirmation_available&&!errors.length,needs_individual_attention:[...new Set(errors)]};
}
const informationChoices={};
function informationDocuments(r){
 if(r.review_kind!=='information')throw Error('当前不是信息来源确认阶段。');
 return Object.entries(r.review_sheets||{}).map(([name,sheet])=>{
  const record=r.review_templates?.[name];
  if(!record||!['network-information-evidence-review-1','network-contrast-information-evidence-review-1'].includes(sheet.version)||JSON.stringify(reviewIdentity(record))!==JSON.stringify(reviewIdentity(sheet))||record.disposition==='REJECTED')throw Error('来源记录已变更或已拒绝，不能集中确认。');
  const docs={};for(const [ref,source] of Object.entries(sheet.source_catalog||{})){
   if(!source.doc_id)throw Error('来源材料缺少文件标识。');
   (docs[source.doc_id]??=[]).push({ref,text:sourceText(source)});
  }
  if(Object.keys(docs).length<2)throw Error('来源目录不完整。');
  return {name,sheet,docs,key:r.id+':'+sheet.binding_sha256};
 });
}
function informationRecords(r,choices){
 const groups=informationDocuments(r);if(!groups.length)throw Error('缺少来源记录。');
 const answer=structuredClone(r.review_templates);
 for(const {name,sheet,docs,key} of groups){
  const selected=choices[key];if(!docs[selected])throw Error('请先选择真正提供全部总体数值的文件。');
  const table=docs[selected].map(x=>x.ref),support=Object.entries(docs).filter(([id])=>id!==selected).flatMap(([,rows])=>rows.map(x=>x.ref));
  if(sheet.entry_source_ids&&Object.values(sheet.entry_source_ids).some(ids=>!ids.some(id=>table.includes(id))))throw Error('并非每一条总体信息都引用了这份表，请核对材料。');
  Object.assign(answer[name],{reviewer:'Local browser user',evidence:'我核对了本页原文：全部精确总体数值来自所选文件，其余引用仅解释定义，不增加信息或科学限制。',disposition:'ACCEPTED',table_source_ids:table,supporting_source_ids:support});
 }
 return answer;
}
function renderInformationQuestion(r){
 try{
  const groups=informationDocuments(r);
  $('#compact-review').innerHTML='<p>模型同时引用了信息表和说明文件。请确认：全部精确总体数值来自哪一份文件？其他文件只能解释对象、编码或期间，不能包含另一份数据、方程或限制。</p>'+groups.map((g,i)=>`<label>提供总体数值的文件<select data-information-choice="${i}"><option value="">请选择；无法确认时不要继续</option>${Object.entries(g.docs).map(([id])=>`<option value="${esc(id)}" ${informationChoices[g.key]===id?'selected':''}>${esc(id)}</option>`).join('')}</select></label>${Object.entries(g.docs).map(([id,rows])=>`<details><summary>查看 ${esc(id)} 的相关原文</summary><div class="sources">${rows.map(x=>esc(x.text)).join('\n\n')}</div></details>`).join('')}`).join('');
  const update=()=>{try{informationRecords(r,informationChoices);$('#confirm-summary').disabled=r.busy||reviewSubmitting;$('#review-message').textContent='';}catch(e){$('#confirm-summary').disabled=true;$('#review-message').textContent=e.message;}};
  $('#compact-review').querySelectorAll('[data-information-choice]').forEach(el=>{el.onchange=()=>{informationChoices[groups[Number(el.dataset.informationChoice)].key]=el.value;update();};});
  $('#compact-review').hidden=false;$('#confirm-summary').hidden=false;$('#confirm-summary').textContent='确认来源分工并继续';update();
 }catch(e){$('#compact-review').textContent=e.message;$('#confirm-summary').disabled=true;}
}
function conditionEntry(text){
 const exact=Object.values(conditionTerms).find(item=>item.text&&item.text===text);
 return exact?{...exact,text}:{text,label:text,term:'',category:'other'};
}
function conditionExplanation(item){
 const known=item.key?conditionTerms[item.key]:Object.values(conditionTerms).find(x=>x.text&&x.text===item.text);
 return known?.explanation||null;
}
function conditionHeading(item){const help=conditionExplanation(item);return esc(help?.label||item.label||item.text)+(item.term?` <span class="condition-heading-term">(${esc(item.term)})</span>`:'');}
function conditionDetailHTML(item){
 const help=conditionExplanation(item);
 return `<b>${conditionHeading(item)}</b>`+(help?
  `<p>${esc(help.meaning)}</p><p><b>${item.category==='science'?'为什么需要：':'用于：'}</b>${esc(help.purpose)}</p><details class="condition-formal"><summary>本次记录的正式条件</summary><p>${esc(item.text||item.label)}</p></details>`:
  `<p>${esc(item.text||item.label)}</p><p class="muted">此项暂无简明解释，保留本次记录的原文。</p>`);
}

function conciseReviewHTML(compact,r){
 const cards=compact.cards||[],science=r.review_kind==='science';
 const items=compact.condition_items?.length?compact.condition_items:(cards[1]?.lines||[]).map(conditionEntry);
 const scienceItems=items.filter(item=>item.category==='science');
 const headings=[...new Set((scienceItems.length?scienceItems:items).map(item=>conditionExplanation(item)?.label||item.label||item.text))];
 const info=compact.information_brief||cards[2]?.lines||[];
 const rows=[{title:'① 研究目标',status:science?'已读取 · 可核对':'请核对',lines:cards[0]?.lines?.slice(0,3)||[]},
  {title:'② 研究假设',status:science?'需你确认采用':'待核对',lines:headings},
  {title:'③ 可用信息',status:science?'已读取 · 可核对':'请核对',lines:info.slice(0,3)}];
 const open=$('#confirmation-scope')?.open?' open':'';
 return `<div class="review-highlights">${rows.map((c,i)=>`<article><div class="confirm-card-head"><h4>${esc(c.title)}</h4><span class="confirm-status ${science&&i===1?'needs-decision':''}">${esc(c.status)}</span></div>${i===1?'<ul class="condition-chips">'+c.lines.map(x=>`<li>${esc(x)}</li>`).join('')+'</ul>':c.lines.map(x=>`<p>${esc(x)}</p>`).join('')}</article>`).join('')}</div>`+
  `<p class="confirmation-intent">${science?'请确认采用第②栏的假设，并核对第①、③栏。完整说明可展开查看。':'请核对下面三项是否符合原意。'}</p>`+
  `<details id="confirmation-scope" class="optional"${open}><summary>查看完整条件与适用范围（${cards.reduce((n,c)=>n+c.lines.length,0)}项说明）</summary>${cards.map((c,i)=>`<h4>${esc(rows[i]?.title||c.title)}</h4><ul>${c.lines.map((line,j)=>`<li>${i===1&&items[j]?conditionDetailHTML(items[j]):esc(line)}</li>`).join('')}</ul>`).join('')}</details>`;
}
function renderCompactReview(r){
 if(r.review_kind==='information'){renderInformationQuestion(r);return;}
 const compact=reviewSummary(r);
 $('#compact-review').innerHTML=conciseReviewHTML(compact,r);
 $('#compact-review').hidden=false;
 $('#confirm-summary').hidden=false;
 $('#confirm-summary').disabled=!compact.compact_confirmation_available||r.busy||reviewSubmitting;
 $('#confirm-summary').textContent=compact.compact_confirmation_available?compact.confirmation_label:'需先处理上述问题';
 $('#review-message').textContent=compact.needs_individual_attention.length?compact.needs_individual_attention.slice(0,2).join('；'):'';
 renderIssues(r);
}
function renderReview(r){
 records=structuredClone(r.review_templates||{});rowBindings=[];$('#use-review-json').checked=false;
 renderCompactReview(r);
 $('#review-details').open=false;
 $('#review-title').textContent={query:'系统理解的问题',source:'系统读到的研究方案',notes:'需要核对这几条说明',changes:'模型复核后改了哪些内容？',information:'这些总体信息是否确实可用？',science:'请确认本次采用的假设',data:'这些数据能否用于本次估计？'}[r.review_kind]||'请核对当前问题';
 let html='';
 if(r.plan?.proposed_target){const t=r.plan.proposed_target;html+=`<div class="target-preview"><h4>本次交给识别库的目标</h4><p>${esc(t.outcome||t.kind)}</p><p>评价对象：${esc((t.evaluation_population||t.node_order||[]).join('、'))}</p><p>背景／时期：${esc(t.context||'以原始研究说明为准')}</p><details><summary>核对完整目标与权重</summary><pre>${esc(JSON.stringify(t,null,2))}</pre></details></div>`;}
 for(const [name,sheet] of Object.entries(r.review_sheets||{})){
  const record=records[name]||{};
  const title=labels[name]||(coverageInfo?.method_labels?.[name.replace(/\.(science_review|reading_review)$/,'')]||name.replace(/\.(science_review|reading_review)$/,''))+(name.endsWith('.science_review')?' · 科学条件':' · 目标和条件交接');
  html+=`<details class="review-sheet" open><summary>${esc(title)}</summary>`;
  if(sheet.correspondence)html+=`<pre>${esc(JSON.stringify(sheet.correspondence,null,2))}</pre>`;
  if(sheet.instruction)html+=`<p class="muted">${esc(sheet.instruction)}</p>`;
  for(const [path,d] of Object.entries(record.decisions||{})){
   const field=sheet.fields?.[path]||{},id='r'+rowBindings.length;rowBindings.push({id,name,path});
   const obj=typeof d==='object',catalog=sheet.source_catalog||{};
   const hints=(field.actual_citations||[]).map(c=>c.ref).concat(Object.values(field.citation_groups||{}).flat());
   const refs=[...new Set(hints)].filter(x=>x in catalog);
   html+=`<article class="review-row" id="${id}"><h4>${esc(rowTitle(path,field))}</h4>`;
   if(field.definition?.excludes)html+=`<div class="muted">${esc(field.definition.excludes)}</div>`;
   if(field.candidate!==undefined)html+=path===''?`<details><summary>完整候选（用于检查遗漏）</summary><pre>${esc(claim(field.candidate))}</pre></details>`:`<div class="candidate">${esc(claim(field.candidate))}</div>`;
   if(sheet.notes?.[path])html+=`<div class="candidate">${esc(claim(sheet.notes[path]))}</div>`;
   if(sheet.changes?.[path])html+=`<pre>${esc(JSON.stringify(sheet.changes[path],null,2))}</pre>`;
   if(field.explicit_definitions&&Object.keys(field.explicit_definitions).length)html+=`<details><summary>共同定义与依赖证据</summary><pre>${esc(JSON.stringify(field.explicit_definitions,null,2))}</pre></details>`;
   if(refs.length)html+=`<details><summary>模型实际引用的原文</summary><div class="sources">${refs.map(x=>`[${esc(x)}] ${esc(sourceText(catalog[x]))}`).join('\n\n')}</div></details>`;
   if(obj&&'field_role' in d){html+='<div class="axes">';for(const dim of ['field_role','value_state','source_coverage'])html+=`<label>${labels[dim]}${selects(['PENDING','ACCEPTED','REJECTED'],d[dim],`data-dimension="${dim}"`)}</label>`;html+='</div>';}
   else if(obj)html+=selects(sheet.changes?['PENDING','ACCEPTED','REJECTED']:['PENDING','MATERIAL_GAP','READING_ERROR','NONBLOCKING_COMMENT','DEFER_TO_MATHEMATICS'],d.disposition,'data-dimension="disposition"');
   else html+=selects(['PENDING','ACCEPTED','REJECTED'],d,'data-dimension="simple"');
   if(obj){html+=`<textarea class="reason" rows="2" placeholder="说明本条判断的原文依据，至少 12 个字符"></textarea><div class="row-tools"><button type="button" class="text-button reuse-reason">采用顶部的审核说明</button></div><details><summary>本条审核所依据的来源（勾选）</summary><div class="source-select">${Object.entries(catalog).map(([key,val])=>`<label title="${esc(sourceText(val))}"><input type="checkbox" data-ref="${esc(key)}" ${refs.includes(key)?'checked':''}>${esc(key)}</label>`).join('')}</div><div class="sources">${Object.entries(catalog).map(([key,val])=>`[${esc(key)}] ${esc(sourceText(val))}`).join('\n\n')}</div></details>`;}
   html+='</article>';
  }
  if('disposition' in record&&!record.decisions){html+=`<div data-information="${esc(name)}">${selects(['PENDING','ACCEPTED','REJECTED'],'PENDING','data-info-disposition')}<label>原始信息表来源编号（逗号分隔）<input data-table-refs placeholder="从下方来源目录选择"></label><label>仅支持定义解释的来源编号（逗号分隔）<input data-support-refs></label><pre>${esc(JSON.stringify(sheet.source_catalog,null,2))}</pre></div>`;}
  if(record.material_decisions)html+='<p class="muted">本记录含独立材料覆盖判断，请在下方“完整审核记录”中逐项填写 material_decisions。</p>';
  html+='</details>';
 }
 $('#review-fields').innerHTML=html;$('#review-json').value=JSON.stringify(records,null,2);
 $('#review-fields').onclick=e=>{if(e.target.classList.contains('reuse-reason'))e.target.closest('.review-row').querySelector('.reason').value=$('#review-evidence').value;};
}
// This button is a user review action, not an automatic semantic verifier.
// It produces the same bound records as the detailed form. Rejections never
// become approvals, and unknown scientific conditions still stop in the Core adapter.
$('#confirm-summary').onclick=async()=>{
 if(reviewSubmitting)return;
 if(current?.review_kind==='information'){
  try{if(current.busy)throw Error('正在处理，请稍候。');const answer=informationRecords(current,informationChoices);reviewSubmitting=true;$('#confirm-summary').disabled=true;await api('/api/action',{id:runId,action:'review',payload:{kind:'information',records:answer}});poll();}
  catch(e){$('#review-message').textContent=e.message;}finally{reviewSubmitting=false;}return;
 }
 try{
  if(!current||!reviewSummary(current).compact_confirmation_available||current.busy)throw Error('本阶段需要处理具体问题，不能集中确认。');
  if($('#use-review-json').checked)throw Error('你正在编辑独立审核记录，请用下方按钮提交该记录。');
  if(document.querySelector('#review-fields select option[value="REJECTED"]:checked'))throw Error('存在已拒绝项，集中确认不会覆盖它。请展开处理或提交拒绝。');
  const reviewer=$('#reviewer').value.trim()||'Local browser user';
  if(reviewer.length<3){$('#review-details').open=true;$('#reviewer').focus();throw Error('自填的记录标识至少需要 3 个字符，也可以留空。');}
  const purpose={query:'我已核对问题摘要及原材料，确认本次比较、评价对象和研究口径。',source:'我已核对事实摘要与原材料，确认字段解释和引用，未在此批准科学条件。',changes:'我已逐项查看本页展示的复核前后变化，确认与原材料一致；本操作不批准科学条件。',science:'我确认本研究采用摘要及展开记录中列出的科学条件，按当前材料进行识别。',data:'我已核对配套数据与目标的对应及估计适用条件，同意继续计算。'}[current.review_kind];
  const evidence=$('#review-evidence').value.trim()||purpose;
  const answer=structuredClone(records);
  for(const [name,record] of Object.entries(answer)){
   record.reviewer=reviewer;record.evidence=evidence;
   const sheet=current.review_sheets[name],catalog=sheet.source_catalog||{};
   for(const [path,decision] of Object.entries(record.decisions)){
    const binding=rowBindings.find(x=>x.name===name&&x.path===path),el=$('#'+binding.id);
    if(typeof decision==='object'){
     let refs=Array.from(el.querySelectorAll('[data-ref]:checked')).map(x=>x.dataset.ref);
     // For absence/coverage review, the user attests to the current materials.
     // These are reviewer sources only; model citations remain byte-for-byte unchanged.
     if(!refs.length)refs=Object.keys(catalog);
     if(!refs.length)throw Error('缺少可核对的原材料，请展开查看。');
     Object.assign(decision,sheet.changes?{disposition:'ACCEPTED',reason:el.querySelector('.reason').value.trim()||evidence,source_ids:refs}:
      {field_role:'ACCEPTED',value_state:'ACCEPTED',source_coverage:'ACCEPTED',reason:el.querySelector('.reason').value.trim()||evidence,source_ids:refs});
    }else record.decisions[path]='ACCEPTED';
   }
  }
  reviewSubmitting=true;$('#confirm-summary').disabled=true;$('#submit-review').disabled=true;
  await api('/api/action',{id:runId,action:'review',payload:{kind:current.review_kind,records:answer}});await poll();
 }catch(e){$('#review-message').textContent=e.message;}
 finally{reviewSubmitting=false;$('#confirm-summary').disabled=!current||current.busy||!reviewSummary(current).compact_confirmation_available;$('#submit-review').disabled=!!current?.busy;}
};
$('#request-recheck').onclick=async()=>{
 if(reviewSubmitting||current?.busy)return;
 try{
  if(!current?.recheck_preview?.available)throw Error('本轮尚不能一键复核，请查看上方具体说明。');
  reviewSubmitting=true;$('#request-recheck').disabled=true;
  await api('/api/action',{id:runId,action:'recheck',payload:{binding_sha256:current.recheck_preview.binding_sha256}});
  await poll();
 }catch(e){$('#review-message').textContent=e.message;}
 finally{reviewSubmitting=false;$('#request-recheck').disabled=!!current?.busy||!current?.recheck_preview?.available;}
};
$('#submit-review').onclick=async()=>{
 try{let answer;if($('#use-review-json').checked)answer=JSON.parse($('#review-json').value);else{
  answer=structuredClone(records);for(const record of Object.values(answer)){record.reviewer=$('#reviewer').value.trim();record.evidence=$('#review-evidence').value.trim();}
  for(const {id,name,path} of rowBindings){const el=$('#'+id),d=answer[name].decisions[path];for(const field of el.querySelectorAll('[data-dimension]')){if(field.dataset.dimension==='simple')answer[name].decisions[path]=field.value;else d[field.dataset.dimension]=field.value;}if(typeof d==='object'){d.reason=el.querySelector('.reason').value.trim();d.source_ids=Array.from(el.querySelectorAll('[data-ref]:checked')).map(x=>x.dataset.ref);}}
  for(const el of document.querySelectorAll('[data-information]')){const d=answer[el.dataset.information];d.disposition=el.querySelector('[data-info-disposition]').value;for(const [field,selector] of [['table_source_ids','[data-table-refs]'],['supporting_source_ids','[data-support-refs]']])d[field]=el.querySelector(selector).value.split(/[,，\s]+/).filter(Boolean);}
 }
 $('#submit-review').disabled=true;await api('/api/action',{id:runId,action:'review',payload:{kind:current.review_kind,records:answer}});poll();
 }catch(e){$('#run-error').hidden=false;$('#run-error').textContent=e.message;}finally{$('#submit-review').disabled=false;}
};
function mathText(x){return `<mtext>${esc(x)}</mtext>`;}
function policyText(policy){const pairs=Object.entries(policy||{});return [1,0].map(level=>{const nodes=pairs.filter(([,v])=>v===level).map(([n])=>n);return nodes.length?(pairs.length<=6?nodes.join('、'):nodes.length+' 个对象')+(level?'接受处理':'不接受处理'):null;}).filter(Boolean).join('；');}
function peerText(kind,state){
 if(kind==='THREE_LEVEL_TREATED_NEIGHBOR_FRACTION')return {0:'启用的邻居不足三分之一',1:'启用的邻居至少三分之一且不足三分之二',2:'启用的邻居至少三分之二'}[state]||'同伴状态待明确';
 if(kind==='PRETREATMENT_CORE_COLLABORATOR_MAJORITY')return {0:'预先指定的核心伙伴中至多一半启用',1:'预先指定的核心伙伴中超过一半启用'}[state]||'同伴状态待明确';
 if(kind==='STRICT_MAJORITY_TIES_LOW')return {0:'相邻对象中至多一半接受处理',1:'相邻对象中超过一半接受处理'}[state]||'同伴状态待明确';
 if(kind==='ANY_TREATED_NEIGHBOR')return {0:'没有相邻对象接受处理',1:'至少一名相邻对象接受处理'}[state]||'同伴状态待明确';
 if(kind==='EXACT_TREATED_NEIGHBOR_COUNT')return `恰好 ${state} 名相邻对象接受处理`;
 return '同伴状态 '+state;
}
function expectation(own,peer,policy){const condition=policy!==undefined?`T = (${policy.join(', ')})`:`Tᵢ = ${own}, Sᵢ = ${peer}`;return `<mi mathvariant="double-struck">E</mi><mo>[</mo><msubsup><mi>Y</mi><mi>i</mi><mtext>obs</mtext></msubsup><mo>∣</mo>${mathText(condition+', W')}<mo>]</mo>`;}
function numberMath(x){const s=String(x);return /^-?\d+\/\d+$/.test(s)?'<mfrac>'+s.split('/').map(v=>'<mn>'+esc(v)+'</mn>').join('')+'</mfrac>':mathText(s);}
// Render executed coordinates, never infer a certified formula from model prose.
// The factored form is used only when every pair has opposite exact coefficients
// and the same two states. Otherwise display the actual term list without factoring.
function linearArmMathHTML(terms,quantity='CONTRAST'){
 if(!Array.isArray(terms)||!terms.length||terms.some(t=>!t.node_id||
   !/^-?\d+(?:\/[1-9]\d*)?$/.test(String(t.coefficient))||
   !Number.isInteger(t.own_treatment)||!Number.isInteger(t.exposure_state)))return '';
 const nodes=[...new Set(terms.map(t=>t.node_id))];
 const groups=nodes.map(node=>terms.filter(t=>t.node_id===node));
 const equalState=(a,b)=>a.own_treatment===b.own_treatment&&a.exposure_state===b.exposure_state;
 const pairs=groups.map(g=>({positive:g.find(t=>!String(t.coefficient).startsWith('-')),
                           negative:g.find(t=>String(t.coefficient).startsWith('-')),length:g.length}));
 const pairable=pairs.every(p=>p.length===2&&p.positive&&p.negative&&
   String(p.negative.coefficient)==='-'+String(p.positive.coefficient))&&
   pairs.every(p=>equalState(p.positive,pairs[0].positive)&&equalState(p.negative,pairs[0].negative));
 const mu=(i,a,s)=>'<mrow><msub><mi>μ</mi>'+mathText(i)+'</msub><mo stretchy="false">(</mo>'+numberMath(a)+'<mo>,</mo>'+numberMath(s)+'<mo stretchy="false">)</mo></mrow>';
 let body='<mi>'+(quantity==='MEAN'?'θ':'τ')+'</mi><mo>=</mo>';
 if(pairable){
  const p=pairs[0];
  body+='<munder><mo>∑</mo><mrow><mi>i</mi><mo>∈</mo><mi>V</mi></mrow></munder><msub><mi>w</mi><mi>i</mi></msub><mrow><mo>[</mo>'+mu('i',p.positive.own_treatment,p.positive.exposure_state)+'<mo>−</mo>'+mu('i',p.negative.own_treatment,p.negative.exposure_state)+'<mo>]</mo></mrow>';
 }else{
  body+=terms.map((t,j)=>{const c=String(t.coefficient),neg=c.startsWith('-'),abs=neg?c.slice(1):c;
   return (neg?'<mo>−</mo>':j?'<mo>+</mo>':'')+(abs==='1'?'':numberMath(abs)+'<mo>·</mo>')+mu(nodes.indexOf(t.node_id)+1,t.own_treatment,t.exposure_state);
  }).join('');
 }
 const weights=pairable?'<div class="formula-weight-list">'+nodes.map((n,i)=>'<span>'+esc(n)+'：<math><msub><mi>w</mi><mn>'+(i+1)+'</mn></msub><mo>=</mo>'+numberMath(pairs[i].positive.coefficient)+'</math></span>').join('')+'</div>':'<p>'+nodes.map((n,i)=>(i+1)+'：'+esc(n)).join('；')+'</p>';
 return '<div class="formula native-linear-formula"><math display="block" aria-label="按已验证系数合成的'+(quantity==='MEAN'?'局部均值':'局部效应')+'"><mrow>'+body+'</mrow></math></div>'+
  (nodes.length>8?'<details><summary>查看评价名单与权重</summary>'+weights+'</details>':weights)+
  '<details class="formula-guide"><summary>符号含义</summary><p>'+(quantity==='MEAN'?'θ 是本问的平均结果':'τ 是本问的平均结果差')+'；i 按所列名单顺序编号。'+(pairable?'V 是参与平均的对象，wᵢ 是评价权重。':'各项系数按识别库原式保留。')+'</p><div class="formula"><math display="block"><mrow>'+mu('i','a','s')+'<mo>=</mo>'+expectation('a','s')+'</mrow></math></div><p>μᵢ(a,s) 是本人状态为 a、同伴状态为 s 时的总体条件均值；Y 是结果，T 是本人处理状态，S 是同伴状态，W 是本次固定背景。其余安排按原分配规则在该情形下平均。</p></details>';
}
function localTargetFormulaHTML(part){
 const n=part.native?.summary;if(!n)return '';
 const rendered=linearArmMathHTML(n.constituent_arms);
 const exposure={any:'S=1：至少一名相邻对象接受处理；S=0：没有相邻对象接受处理。',majority:'S=1：超过一半相邻对象接受处理；S=0：至多一半。',count:'S 是相邻对象中接受处理的人数。'}[part.proof?.exposure]||'';
 const treatment=part.proof?.assignment?.variable;
 return (rendered||'<pre class="formula">'+esc(n.identified_functional)+'</pre>')+
  '<p class="muted">'+esc((treatment?'T 是“'+treatment+'”的0/1编码。':'')+exposure)+'</p>'+
  '<details class="formula-origin"><summary>查看识别库原始公式</summary><pre>'+esc(n.identified_functional)+'</pre></details>';
}
function populationFormulaHTML(answer){
 // A strict display tokenizer: preserve operators and parentheses, with no
 // symbolic simplification or interpretation of arbitrary model prose/HTML.
 const source=String(answer.functional||'');
 const token=/^(\s+|E\[Y\s*\|\s*T=[01]\]|P\(Y=[01],T=[01]\)|(?:inf|∞)|\d+(?:\.\d+)?(?:\/[1-9]\d*)?|[+−\-()[\],])/;
 function expression(text){let rest=text,body='';
 while(rest){
  const m=rest.match(token);if(!m)return null;
  const s=m[0];rest=rest.slice(s.length);if(/^\s+$/.test(s))continue;
  if(s.startsWith('E['))body+='<mi mathvariant="double-struck">E</mi><mo>[</mo><mi>Y</mi><mo>∣</mo><mi>T</mi><mo>=</mo><mn>'+s.match(/T=([01])/)[1]+'</mn><mo>]</mo>';
  else if(s.startsWith('P(')){const v=s.match(/Y=([01]),T=([01])/);body+='<mi>P</mi><mo>(</mo><mi>Y</mi><mo>=</mo><mn>'+v[1]+'</mn><mo>,</mo><mi>T</mi><mo>=</mo><mn>'+v[2]+'</mn><mo>)</mo>';}
  else if(s==='inf'||s==='∞')body+='<mi>∞</mi>';
  else if(/^\d/.test(s))body+=numberMath(s);
  else body+='<mo>'+esc(s==='-'?'−':s)+'</mo>';
 }
 return body;
 }
 const body=expression(source);
 if(body===null)return '<pre class="formula">'+esc(source)+'</pre>';
 if(!body)return '';
 let content='<mrow><mi>τ</mi><mo>'+(answer.status==='POINT'?'=':'∈')+'</mo>'+body+'</mrow>';
 if(answer.status!=='POINT'&&'[('.includes(source[0])&&'])'.includes(source.at(-1))){
  const inner=source.slice(1,-1);let depth=0,split=-1;
  for(let i=0;i<inner.length;i++){if('(['.includes(inner[i]))depth++;else if(')]'.includes(inner[i]))depth--;else if(inner[i]===','&&depth===0){split=i;break;}}
  if(split>0){
   const row=(name,value)=>'<mtr><mtd columnalign="right"><mi>'+name+'</mi><mo>=</mo></mtd><mtd columnalign="left"><mrow>'+expression(value)+'</mrow></mtd></mtr>';
   content='<mrow><mi>τ</mi><mo>∈</mo><mo>'+source[0]+'</mo><mi>L</mi><mo>,</mo><mi>U</mi><mo>'+source.at(-1)+'</mo></mrow></math></div><div class="formula"><math display="block"><mtable rowspacing="0.7em">'+row('L',inner.slice(0,split))+row('U',inner.slice(split+1))+'</mtable>';
  }
 }
 return '<div class="formula"><math display="block">'+content+'</math></div><p class="muted">τ 表示本次指定方向的平均结果差。</p><details class="formula-origin"><summary>查看识别库原始公式</summary><pre>'+esc(source)+'</pre></details>';
}
function dagSymbols(f){
 if(f.operation==='CLASSICAL_FRONTDOOR')return [
  {variable:f.free_values.intervention_value.variable,symbol:'X',value:'x',role:'处理'},
  {variable:f.free_values.outcome_value.variable,symbol:'Y',value:'y',role:'结果'},
  {variable:f.expression.bind.variable,symbol:'M',value:'m',role:'中介'}];
 if(['BACKDOOR_ADJUSTMENT','COVARIATE_ADJUSTMENT'].includes(f.operation))return [
  {variable:f.treatment,symbol:'X',value:'x',role:'处理'},
  {variable:f.outcome,symbol:'Y',value:'y',role:'结果'},
  ...f.sum_over.map((variable,i)=>({variable,symbol:f.sum_over.length===1?'Z':'Z'+(i+1),value:f.sum_over.length===1?'z':'z'+(i+1),role:'调整变量'}))];
 return [];
}
function symbolLegend(f){
 const rows=dagSymbols(f);
 return rows.length?'<dl class="formula-symbols">'+rows.map(x=>`<div><dt>${esc(x.symbol)}</dt><dd>${esc(x.variable)} <small>${esc(x.role)}</small></dd></div>`).join('')+'</dl><p class="muted">小写字母表示对应变量的取值'+(f.operation==='CLASSICAL_FRONTDOOR'?'；x′ 是内层求和的处理取值，与干预值 x 区分':'')+'。</p>':'';
}
function dagFormula(f){
 const symbols=dagSymbols(f),alias=new Map(symbols.map(s=>[s.variable,s.value]));
 const variable=x=>{if(!alias.has(x))throw Error('Unbound certified variable');return alias.get(x);};
 const P=(out,given=[])=>'<mrow><mi>P</mi><mo stretchy="false">(</mo>'+mathText(out.join(', '))+(given.length?'<mo stretchy="false">∣</mo>'+mathText(given.join(', ')):'')+'<mo stretchy="false">)</mo></mrow>';
 const sum=(v,body)=>'<munder><mo>∑</mo>'+mathText(v)+'</munder>'+body;
 if(['BACKDOOR_ADJUSTMENT','COVARIATE_ADJUSTMENT'].includes(f.operation)){
  const body=P(f.conditional.outcomes.map(variable),f.conditional.given.map(variable))+(f.sum_over.length?P(f.marginal.variables.map(variable)):'');
  return P([variable(f.outcome)],['do('+variable(f.treatment)+')'])+'<mo>=</mo>'+(f.sum_over.length?sum(f.sum_over.map(variable).join(', '),body):body);
 }
 if(f.operation==='CLASSICAL_FRONTDOOR'){
  const roles={intervention_value:'x',outcome_value:'y',mediator_value:'m',treatment_marginal_value:'x′'};
  const val=x=>{variable(x.variable);if(!roles[x.value_role])throw Error('Unbound certified value role');return roles[x.value_role];};
  function expr(e){
   if(e.operation==='SUM'){variable(e.bind.variable);return sum(roles[e.bind.role],'<mo>[</mo>'+expr(e.summand)+'<mo>]</mo>');}
   if(e.operation==='PRODUCT')return e.factors.map(expr).join('<mo>·</mo>');
   if(['CONDITIONAL_PROBABILITY','PROBABILITY'].includes(e.operation))return P(e.outcomes.map(val),(e.given||[]).map(val));
   throw Error('Unsupported certified expression');
  }
  return P([variable(f.free_values.outcome_value.variable)],['do('+variable(f.free_values.intervention_value.variable)+')'])+'<mo>=</mo>'+expr(f.expression);
 }
 return '';
}
function boundSymbol(s){return /^b[1-9][0-9]*$/.test(s)?'<msub><mi>b</mi><mn>'+s.slice(1)+'</mn></msub>':mathText(s);}
function boundAffine(e){
 const pieces=[];
 for(const [s,coef] of Object.entries(e.terms||{})){
  if(coef==='0')continue;
  const negative=coef.startsWith('-'),abs=negative?coef.slice(1):coef;
  pieces.push((negative?'<mo>−</mo>':pieces.length?'<mo>+</mo>':'')+(abs==='1'?'':numberMath(abs)+'<mo>·</mo>')+boundSymbol(s));
 }
 if(e.constant!=='0'||!pieces.length){const negative=e.constant.startsWith('-'),abs=negative?e.constant.slice(1):e.constant;pieces.push((negative?'<mo>−</mo>':pieces.length?'<mo>+</mo>':'')+numberMath(abs));}
 return pieces.join('');
}
function boundFormulaHTML(c){
 const f=c.bound_formula,t=c.target||{},symbol=t.kind?.includes('CONTRAST')?'Δ':'θ';
 const interval=(lower,upper)=>'<mi>'+symbol+'</mi>'+(c.kind==='POINT'?'<mo>=</mo>'+lower:'<mo>∈</mo><mo>[</mo><mrow>'+lower+'</mrow><mo>,</mo><mrow>'+upper+'</mrow><mo>]</mo>');
 const math=body=>'<div class="formula"><math display="block"><mrow>'+body+'</mrow></math></div>';
 const row=(label,expression)=>'<mtr><mtd columnalign="right"><mi>'+label+'</mi><mo>(</mo><mi>b</mi><mo>)</mo><mo>=</mo></mtd><mtd columnalign="left"><mrow>'+expression+'</mrow></mtd></mtr>';
 const bounds='<mtable rowspacing="0.7em">'+row('L',boundAffine(f.lower))+row('U',boundAffine(f.upper))+'</mtable>';
 let html=c.kind==='POINT'?math(interval(boundAffine(f.lower),boundAffine(f.upper))):math(bounds)+'<p>识别范围为 <math><mi>'+symbol+'</mi><mo>∈</mo><mo>[</mo><mi>L</mi><mo>(</mo><mi>b</mi><mo>)</mo><mo>,</mo><mi>U</mi><mo>(</mo><mi>b</mi><mo>)</mo><mo>]</mo></math>。</p>';
 const used=new Set([...Object.keys(f.lower.terms||{}),...Object.keys(f.upper.terms||{})]);
 const parameters=(f.parameters||[]).filter(p=>used.has(p.symbol));
 if(parameters.length)html+='<p class="muted">b 的下标对应已声明的总体均值，不是样本平均值。</p>';
 if(Array.isArray(c.interval))html+='<p>代入本次提供的总体数值：</p>'+math(interval(numberMath(c.interval[0]),numberMath(c.interval[1])));
 else html+='<p class="muted">此处给出计算公式；尚未代入总体数值。公式对下列允许范围内的总体均值成立。</p>';
 if(f.parameters?.length){html+='<details class="bound-parameters"><summary>查看总体均值的定义'+(Array.isArray(c.interval)?'与代入值':'与公式适用范围')+'</summary><p>以下状态都沿用本次研究的处理编码、同伴状态定义及共同背景。未出现在公式中的已声明均值，也须符合模型范围。</p><table><thead><tr><th>符号</th><th>对象</th><th>本人状态</th><th>同伴状态</th><th>值或允许范围</th></tr></thead><tbody>'+(f.parameters||[]).map(p=>'<tr><td><math>'+boundSymbol(p.symbol)+'</math></td><td>'+esc(p.cell[0])+'</td><td>'+esc(p.cell[1])+'</td><td>'+esc(p.cell[2])+'</td><td>'+(p.value!==undefined?'<math>'+numberMath(p.value)+'</math>':'<math><mo>[</mo>'+numberMath(p.lower)+'<mo>,</mo>'+numberMath(p.upper)+'<mo>]</mo></math>')+'</td></tr>').join('')+'</tbody></table></details>';}
 return html+'<details class="formula-origin muted"><summary>公式来源</summary><p>由识别库根据本次目标、总体信息与均值界限生成，证书已独立重放。数值代入不会替代对数据来源和科学条件的审核。</p></details>';
}
function formulaHTML(result){const c=result.mathematical_claim||{},t=c.target||{};let content='';
 if(c.bound_formula)return boundFormulaHTML(c);
 const cert=result.certificate||{},sum='<munder><mo>∑</mo><mrow><mi>i</mi><mo>∈</mo><mi>V</mi></mrow></munder><msub><mi>w</mi><mi>i</mi></msub>';
 if(c.functional)content=dagFormula(c.functional);
 if(c.representation==='EXACT_IDENTIFIED_INTERVAL'&&Array.isArray(c.interval)&&c.interval.length===2)content='<mi>'+ (t.kind?.includes('CONTRAST')?'Δ':'θ') +'</mi><mo>∈</mo><mo>[</mo>'+numberMath(c.interval[0])+'<mo>,</mo>'+numberMath(c.interval[1])+'<mo>]</mo>';
 else if(c.kind==='POINT'&&['R2','R3_MEAN_SIGNATURE'].includes(cert.route)&&t.assignment)content='<mi>θ</mi><mo>=</mo>'+sum+expectation('aᵢ','gᵢ(a)');
 else if(c.kind==='POINT'&&cert.route==='R3_FULL_ASSIGNMENT'&&t.assignment)content='<mi>θ</mi><mo>=</mo>'+sum+expectation(null,null,t.assignment);
 else if(c.kind==='POINT'&&t.kind==='FIXED_FULL_ASSIGNMENT_POLICY_MEAN'&&result.certificate?.route?.startsWith('R1B_'))content='<mi>θ</mi><mo>=</mo><munder><mo>∑</mo><mrow><mi>i</mi><mo>∈</mo><mi>V</mi></mrow></munder><msub><mi>w</mi><mi>i</mi></msub>'+expectation(null,null,t.assignment);
 else if(c.kind==='POINT'&&t.kind==='FIXED_FULL_ASSIGNMENT_POLICY_CONTRAST'&&cert.terms?.length)content='<mi>Δ</mi><mo>=</mo>'+cert.terms.map(x=>'<mo>(</mo>'+numberMath(x.coefficient)+'<mo>)</mo>'+mathText(x.observable)).join('<mo>+</mo>');
 else if(c.kind==='POINT'&&['R3_EXPOSURE_ADJUSTED_EFFECTS','R3_NODEWISE_EXPOSURE_ADJUSTED_EFFECTS'].includes(cert.route)){
  const variable=cert.route==='R3_EXPOSURE_ADJUSTED_EFFECTS'?'B':'Cᵢ';
  const mean=a=>'<mi mathvariant="double-struck">E</mi><mo>[</mo>'+mathText('Yᵢ obs')+'<mo>∣</mo>'+mathText(`Tᵢ=${a[0]}, Sᵢ=${a[1]}, ${variable}=c, W`)+'<mo>]</mo>';
  content='<mi>τ</mi><mo>=</mo>'+sum+'<munder><mo>∑</mo><mi>c</mi></munder>'+mathText(`P(${variable}=c ∣ W)`)+'<mo>[</mo>'+mean(t.first)+'<mo>−</mo>'+mean(t.second)+'<mo>]</mo>';
 }
 else if(c.kind==='POINT'&&t.kind==='SINGLE_ARM_MEAN')content='<mi>θ</mi><mo>=</mo>'+expectation(t.first[0],t.first[1]);
 else if(c.kind==='POINT'&&t.kind==='FINITE_POLICY_MEAN')content='<mi>θ</mi><mo>=</mo>'+t.policies.map(p=>numberMath(p.weight)+'<mo>·</mo><mo>(</mo>'+sum+expectation(null,null,p.assignment)+'<mo>)</mo>').join('<mo>+</mo>');
 else if(c.kind==='POINT'&&['DIRECT_EFFECT','SPILLOVER_EFFECT','LOCAL_TOTAL_EFFECT'].includes(t.kind)&&t.first&&t.second)content='<mi>τ</mi><mo>=</mo><munder><mo>∑</mo><mrow><mi>i</mi><mo>∈</mo><mi>V</mi></mrow></munder><msub><mi>w</mi><mi>i</mi></msub><mo>(</mo>'+expectation(t.first[0],t.first[1])+ '<mo>−</mo>'+expectation(t.second[0],t.second[1])+'<mo>)</mo>';
 else if(!content&&typeof c.expression==='string')content=mathText(c.expression);
 const f=c.functional,legend=f?symbolLegend(f):'';
 return content?`<div class="formula"><math display="block"><mrow>${content}</mrow></math></div>${legend}<details class="formula-origin muted"><summary>公式来源</summary><p>按本次识别库返回的目标、公式和证书展示。</p></details>`:'';
}
function populationHTML(t){const nodes=t.evaluation_population||t.population||(t.unit_weights?(t.node_order||[]).filter((n,i)=>!['0','0/1'].includes(String(t.unit_weights[i]))):t.node_order)||[];const names=esc(nodes.join('、'));return nodes.length>8?`<details><summary>${nodes.length} 个评价对象（展开名单）</summary><p>${names}</p></details>`:`<p>${names}</p>`;}
function comparisonText(t){
 if(t.kind==='SINGLE_ARM_MEAN')return `本人${t.first[0]?'接受':'不接受'}处理，${peerText(t.exposure,t.first[1])}时的平均结果。其余安排按原设计条件概率平均。`;
 if(t.kind==='FINITE_POLICY_MEAN')return t.policies.map(p=>'以概率 '+p.weight+' 采用 '+policyText(Object.fromEntries(t.node_order.map((n,i)=>[n,p.assignment[i]])))).join('；');
 if(t.kind==='INTERVENTIONAL_DISTRIBUTION')return '设定“'+t.treatment+'”，其余机制保持不变，求“'+t.outcome+'”的干预分布。';
 if(['DIRECT_EFFECT','SPILLOVER_EFFECT','LOCAL_TOTAL_EFFECT'].includes(t.kind)&&t.first&&t.second){
  const arm=a=>({0:'本人不接受处理',1:'本人接受处理'}[a[0]]||'本人状态 '+a[0])+'，'+peerText(t.exposure,a[1]);
  return arm(t.first)+'；减去：'+arm(t.second)+'。';
 }
 const policy=a=>policyText(Object.fromEntries((t.node_order||[]).map((n,i)=>[n,a[i]])));
 if(t.first&&t.second)return '第一方案：'+policy(t.first)+'；减去第二方案：'+policy(t.second)+'。';
 return t.assignment?'评价以下安排下的平均结果：'+policy(t.assignment)+'。':'以本次目标定义为准。';
}
function formulaGuide(t,c={}){
 if(['EXACT_IDENTIFIED_INTERVAL','PARAMETRIC_IDENTIFIED_INTERVAL'].includes(c.representation))return '<p class="muted">'+(t.kind?.includes('CONTRAST')?'Δ 表示第一方案减去第二方案的平均结果差。':'θ 表示所指定政策下的平均结果。')+'</p>';
 if(t.kind==='SINGLE_ARM_MEAN')return '<p class="muted">i 是选定对象，Sᵢ 是所述同伴状态。此均值按原设计在该状态下的条件分配律平均其余安排，不把其余人逐一固定。</p>';
 if(t.kind==='FINITE_POLICY_MEAN')return '<p class="muted">外层权重是未来选择完整方案的概率，内层 wᵢ 是评价对象权重；两者均不同于历史试点的分配概率。</p>';
 if(t.averaging==='SHARED_PRETREATMENT_STRATUM'||t.averaging==='OWN_AND_NEIGHBOR_BINARY_FEATURE')return '<p class="muted">wᵢ 是评价对象权重；B 是共同处理前分层，Cᵢ 是本人二元特征与全部邻居中特征为1的人数。按各自总体分布求和；分层权重不是历史处理概率。</p>';
 if(!['DIRECT_EFFECT','SPILLOVER_EFFECT','LOCAL_TOTAL_EFFECT','FIXED_FULL_ASSIGNMENT_POLICY_MEAN','FIXED_FULL_ASSIGNMENT_POLICY_CONTRAST'].includes(t.kind))return '';
 const local=['DIRECT_EFFECT','SPILLOVER_EFFECT','LOCAL_TOTAL_EFFECT'].includes(t.kind);
 const weights=t.unit_weights||[];
 return '<p class="muted">'+esc('V 是评价名单，wᵢ 是本次采用的对象权重'+(weights.length&&new Set(weights).size===1?'（本次每个对象为 '+weights[0]+'）':'')+'；Yᵢ 是该对象的结果，T 是处理安排，W 是本次固定背景。'+(local?'Tᵢ 是本人状态，Sᵢ 是同伴状态。':'')+(t.exposure==='STRICT_MAJORITY_TIES_LOW'?'同伴状态 1 表示相邻对象中超过一半接受处理，0 表示至多一半。':t.exposure==='ANY_TREATED_NEIGHBOR'?'同伴状态 1 表示至少一名邻居接受处理，0 表示无人接受处理。':t.exposure==='EXACT_TREATED_NEIGHBOR_COUNT'?'同伴状态就是接受处理的邻居人数。':''))+'</p>'+(t.remaining_assignment==='ORIGINAL_DESIGN_CONDITIONAL'?'<p class="muted">未指定的其余安排按原随机设计在对应条件下平均；这不是把每位同伴的安排逐一固定。</p>':'');
}
function formulaHelpHTML(t,c){
 const guide=formulaGuide(t,c);
 if(!guide)return '';
 // A short explanation of Δ/θ belongs next to the bounds. Long notation
 // and averaging definitions stay available without filling the result card.
 if(['EXACT_IDENTIFIED_INTERVAL','PARAMETRIC_IDENTIFIED_INTERVAL'].includes(c.representation))return guide;
 return `<details class="formula-guide"><summary>符号含义与平均方式</summary>${guide}</details>`;
}
function certifiedAssumptions(result){
 const used=new Set();
 function visit(c){
  if(!c||typeof c!=='object')return;
  for(const x of c.assumptions_used||[])if(typeof x==='string')used.add(x);
  for(const child of c.results||[])visit(child);
  if(c.certificate)visit(c.certificate);
 }
 visit(result.certificate);
 const record=result.condition_record;
 if(result.independent_replay===true&&record?.origin==='EXECUTED_CERTIFICATES'&&record.source_batch_sha256&&record.source_batch_sha256===result.certificate?.source_batch_sha256)
  for(const key of record.keys||[])if(typeof key==='string')used.add(key);
 for(const answer of result.answers||[]){
  visit(answer.certificate);
  // Composition summaries list common assumptions. The replayed native
  // anchor also owns design-specific conditions, e.g. the first-stage exclusion.
  if(result.independent_replay===true&&answer.independent_replay===true)
   visit(answer.native_evidence?.result?.source_batch?.anchor?.result);
 }
 return [...used];
}
function resultConditions(result){
 const summary=result.independent_replay===true?result.web_review_summary:null;
 const lines=summary?.contract==='registered-web-review-1'?summary.cards?.[1]?.lines:[];
 if(lines?.length)return lines.map((text,i)=>{
  const item=summary.condition_items?.[i];
  return item?.text===text?item:conditionEntry(text);
 });
 // Older results use only the requirements actually recorded by their certificates.
 // An example author's prose is never a substitute for executed evidence.
 return certifiedAssumptions(result).map(key=>conditionTerms[key]||{key,label:labels[key]||key,text:labels[key]||key,category:'science'});
}
function resultConditionsHTML(result){
 const items=resultConditions(result);if(!items.length)return '';
 const groups=[['science','采用的研究假设'],['information','本次使用的信息与范围'],['other','其他已记录条件']];
 const t=result.mathematical_claim?.target||{};
 const context=[t.treatment?'本题的处理：'+t.treatment:'',t.outcome?'关注的结果：'+t.outcome:''].filter(Boolean);
 return '<section class="adopted-conditions"><h4>本次结论依赖的条件</h4><div class="condition-groups">'+groups.map(([kind,title])=>{
  const rows=items.filter(x=>(x.category||'information')===kind);
  return rows.length?`<div><h5>${title}</h5><ul>${rows.map(x=>`<li>${conditionHeading(x)}</li>`).join('')}</ul></div>`:'';
 }).join('')+'</div><details class="condition-definitions"><summary>这些假设在本题中是什么意思？</summary>'+
 (context.length?'<p class="condition-context">'+context.map(esc).join('<br>')+'</p>':'')+
 '<ul>'+items.map(x=>`<li class="condition-explanation">${conditionDetailHTML(x)}</li>`).join('')+'</ul></details><p class="muted">结论以这些条件成立为前提。证书验证不证明现实中的假设一定成立。</p></section>';
}
function resultHTML(result,estimate,options={}){
 if(result.reason_code==='REVIEWED_COMPACT_METHODS'){
  const c=result.mathematical_claim,h=result.estimate_handoff,show=v=>esc(typeof v==='string'?v:JSON.stringify(v,null,2));
  return '<article class="result-card"><h3>'+esc(result.state)+'</h3><p>'+esc(c.target.comparison)+'</p><p>采用的方法 · '+esc(methodLabel(c.method))+'</p><h4>识别公式和取值</h4><pre>'+show(c.functional)+'</pre><p>'+show(c.at||'')+' '+show(c.value??'')+'</p><h4>采用的条件与来源</h4><pre>'+show(result.assumptions)+'</pre><h4>估计交接</h4><pre>'+show(h)+'</pre><details><summary>各方法的原始验证记录</summary><pre>'+show(result.method_results)+'</pre></details></article>';
 }
 const state=result.state||result.kind,good=['POINT','PARTIAL'].includes(state),claimData=result.mathematical_claim;
 const stop=good?null:stopExplanation(result),title=stop?.title||names[state]||state;
 let html=`<article class="result-card ${good?'':'blocked'}"><div class="result-header"><h3>${esc(title)}</h3><span class="tag">${esc(result.independent_replay?'证书独立重放通过':good?'请核对验证记录':'未生成认证结论')}</span></div>`;
 if(result.independent_replay===true&&state==='POINT')html+='<p class="identification-conclusion">在下列假设下，本题目标可以由可用的总体信息唯一确定。下面的公式供后续估计使用。</p>';
 if(claimData){const t=claimData.target||{};html+=`<div class="result-facts"><div><b>关注的结果与背景</b><p>${esc(t.outcome||t.kind||'见数学目标')}</p><p class="muted">${esc(t.context||'')}</p>${t.treatment?`<p class="muted">处理含义：${esc(t.treatment)}</p>`:''}</div><div><b>评价对象与比较</b>${populationHTML(t)}<p>${esc(comparisonText(t))}</p></div></div><h4>识别公式</h4>${formulaHTML(result)}${formulaHelpHTML(t,claimData)}`;if(state==='POINT'&&!claimData.bound_formula)html+='<p class="muted">这是识别公式，效应数值需在估计阶段计算。</p>';}
 if(['EXACT_IDENTIFIED_INTERVAL','PARAMETRIC_IDENTIFIED_INTERVAL'].includes(claimData?.representation))html+=`<p>${claimData.sharp===true?'在所列假设下，这是最紧的上下界（sharp bounds）。':'是否为最紧的上下界，请查看验证记录。'}${claimData.informative===false?'现有信息没有进一步缩小预先给定的范围。':''}</p>`;
 if(stop)html+=`<p><b>当前情况：</b>${esc(stop.message)}</p><p class="stop-next"><b>接下来：</b>${esc(stop.next)}</p>`;
 html+=methodScopeHTML(result);
 const choices=(result.assumption_choices_review?.retained||[]).filter(c=>c.required===false);
 const choiceLabels={MEAN_EXPOSURE_SUFFICIENCY:'同伴分组的均值充分性',OUTCOME_EXPOSURE_SUFFICIENCY:'同伴分组确定每个潜在结果的假设'};
 if(choices.length)html+='<p class="muted">'+choices.map(c=>esc(choiceLabels[c.condition]?('本次'+(c.status==='NOT_ADOPTED'?'不采用':'尚未决定是否采用')+choiceLabels[c.condition]+'；所用方法不需要这项假设。'):c.condition)).join('；')+'</p>';
 const questions=stop?.kind==='reading'||options.questionsInForm?[]:result.clarification_questions||[];if(questions.length)html+='<div class="stop-questions"><b>读取记录中还需核对</b><ul>'+[...new Set(questions.map(q=>clarificationText(q,result)))].map(q=>`<li>${esc(q)}</li>`).join('')+'</ul></div>';
 html+=restrictionDetailsHTML(result);
 html+=resultConditionsHTML(result);
 const registration=result.estimate_registration;
 if(registration?.state==='RECEIVED'||registration?.state==='QUEUED'){
  const action=registration.state==='RECEIVED'?'估计端已收到':'交接已入队，等待估计端接收';
  const contents=registration.mode==='ESTIMATE_BOUNDS'?'识别下界 '+registration.interval[0]+'、上界 '+registration.interval[1]:
    registration.query_count+' 条总体查询及其组合公式';
  html+='<section><h4>估计交接</h4><p>'+esc(action+' · '+contents)+'</p><p class="muted">数据适用性待审核。</p></section>';
 }else if(registration?.state==='DELIVERY_FAILED'){
  html+='<section><h4>估计交接</h4><p>识别结果已保存，估计端尚未确认收件。</p><button type="button" data-retry-registration>重试估计交接</button></section>';
 }
 if(!good)html+='<p class="muted">'+(state==='NEEDS_INPUT'?'不清楚或尚未决定的内容，请注明。':'本次停止不代表已证明不可识别。')+'</p>';
 html+=`<details><summary>${good?'查看公式与验证记录':'查看停止原因与原始记录'}</summary><pre>${esc(JSON.stringify(result,null,2))}</pre></details></article>`;
 return html;
}
// Presentation only: these descriptions never select a method or change a result.
function renderUploadLimits(){
 const limits=coverageInfo?.import_limits;
 $('#network-import-limit').textContent=limits?uiText(`文件最多 ${limits.nodes} 个对象、${limits.edges} 条关系`,`Up to ${limits.nodes} units and ${limits.edges} links`):uiText('文件数量上限由当前服务检查','The local service checks file limits.');
}
function resultFacts(r){return r?.facts||r?.reading_candidate||r?.endpoint_readings?.first?.facts||{};}
function methodScopeHTML(r){
 if(!r)return '';
 const code=r.reason_code||'',f=resultFacts(r),n=f.study?.nodes?.length,limits=coverageInfo?.finite_partial;
 // Show a limit only when it actually stopped this request. Successful or
 // pending cases do not need a tutorial about all other method boundaries.
 const extended=code==='EXTENDED_DESIGN_EXACT_ENUMERATION_LIMIT_8';
 const exceeded=extended||code==='FINITE_REPLAY_NODE_LIMIT_EXCEEDED'||
  (code==='BOUNDED_D1_D8_E1_E5_FINITE_DOMAIN_REQUIRED'&&limits&&n>limits.max_nodes);
 if(!exceeded)return '';
 const max=limits?(extended?limits.extended_design_max_nodes:limits.max_nodes):null;
 return `<p class="method-scope">${n?`本次完整研究名单有 ${n} 个对象；`:''}${max?`当前求界方法最多支持 ${max} 个对象。`:'本题超过当前求界方法的规模上限。'}这里按完整名单计数，不按回访人数计数。</p>`;
}
function stopExplanation(r){
 const state=r.state||r.kind,code=r.reason_code||'',f=resultFacts(r),n=f.study?.nodes?.length;
 const row=(kind,title,message,next)=>({kind,title,message,next});
 const reread='请先重新核对读取结果；原文已经写清楚的条件无需重写。本轮无法继续时，可以用原材料重新开始。原始回复保留在下方记录中。';
 if(code==='TARGET_FIELD_CONTRACT_CONFLICT_AFTER_REREAD')
  return row('reading','读取到的问题与比较方式不一致','模型填写的目标类别和比较两端相互冲突，重读后仍未解决，尚未开始识别。','这是读取解释的问题，不表示你的材料缺少研究条件。原文无需为此补条件，可保留原材料重试。');
 if(state==='READING_RECHECK_REQUIRED'||['TARGET_FIRST_CONTRACT_REJECTED','COMBINED_OR_AMBIGUOUS_GRAPH_REPRESENTATIONS','TARGET_AVERAGING_AND_POPULATION_OPERATOR_MISMATCH','MEAN_ORDER_AND_COUPLING_DECLARATION_CONFLICT','DUPLICATE_A4_CELL_ACROSS_ENTRIES'].includes(code))
  return row('reading','读取或核对未通过',({TARGET_FIRST_CONTRACT_REJECTED:'模型回复漏填或错填了必要字段。',COMBINED_OR_AMBIGUOUS_GRAPH_REPRESENTATIONS:'读取结果混用了对象之间的联系与变量之间的因果图。',TARGET_AVERAGING_AND_POPULATION_OPERATOR_MISMATCH:'读取到的评价方式与信息范围不一致。',MEAN_ORDER_AND_COUPLING_DECLARATION_CONFLICT:'同一项顺序条件被写成了互相矛盾的声明。',DUPLICATE_A4_CELL_ACROSS_ENTRIES:'同一对象、本人状态和同伴状态的总体均值被重复列出。'})[code]||'模型的读取或复核结果仍有冲突，暂未完成识别。',reread);
 if(code==='EXTENDED_DESIGN_EXACT_ENUMERATION_LIMIT_8'||code==='FINITE_REPLAY_NODE_LIMIT_EXCEEDED'||(code==='BOUNDED_D1_D8_E1_E5_FINITE_DOMAIN_REQUIRED'&&n>(coverageInfo?.finite_partial?.max_nodes??12)))
  return row('coverage','超过当前求界的规模上限','当前有限网络求界器需要枚举处理安排，本题超出了它已实现的规模范围。','保留原研究范围，改用支持该规模的方法。不要只删减名单或更改人数来绕过限制。');
 if(['ADDITIONAL_INFORMATION_OR_RESTRICTIONS_REQUIRE_SEPARATE_ADAPTER','ADDITIONAL_EFFECT_MODEL_REQUIRES_SEPARATE_ADAPTER','ADDITIONAL_INFORMATION_OR_COUPLING_REQUIRES_OTHER_MODEL','FULL_INFORMATION_CANNOT_BE_DOWNGRADED_TO_MEAN_BOX'].includes(code))
  return row('coverage','当前求解方法不能处理全部已读条件','读取记录中还有额外的信息或限制，当前方法不能把它们全部纳入计算，因此没有给出认证结论。','请核对下方保留的声明：若读取有误，应重读；若确实是本题条件，应保留，由维护者接入相应方法。');
 if(code.startsWith('DECLARED_MODEL_EXCLUDES:')||code.startsWith('REQUIRED_ASSUMPTION_NOT_ADOPTED:')||code==='BOUNDED_MEAN_SIGNATURE_MODEL_NOT_ADOPTED')
  return row('declined','本次未采用该方法所需的假设','当前方法依赖一项本次不采用的条件，程序没有代你接受它。','可以保留这一决定，寻找适用于当前条件的方法；只有研究判断发生变化时才修改假设。');
 if(code==='ALL_MODEL_NODES_REQUIRE_MEAN_SUFFICIENCY')
  return row('missing','一项求界假设尚未确认','当前读取记录尚未确认：全部对象在所有安排下，平均结果能否只用本人处理和已定义的同伴状态来描述。','请说明本次是否采用这项假设，以及适用于哪些对象和安排；可以回答“不采用”或“尚未决定”。若原文已明确，请先核对是否漏读。');
 if(['POPULATION_INFORMATION_NOT_DECLARED','EXACT_POPULATION_SIGNATURE_MEANS_REQUIRED'].includes(code))
  return row('missing','可用于识别的信息尚未明确','当前记录没有明确本方法可使用的总体信息。一次试点的样本均值不能直接当作精确总体均值。','请说明已有资料的来源和覆盖范围。没有总体数值时，也可说明允许使用哪些总体分布或均值；系统再检查能否给出符号公式。只有样本时请如实保留。');
 const scopes={COUNT_BOUNDED_MODEL_NOT_CONNECTED:'当前求界接口尚不支持次数型结果。',MIXED_SYMBOLIC_NUMERIC_A4_NOT_CONNECTED:'当前接口尚不能联合使用符号和数值两类总体均值。',MEAN_ORDER_D2_E1_DOMAIN_REQUIRED:'当前均值顺序求界仅接入固定名额、过半分组（D2/E1）。',BOUNDED_D1_D8_E1_E5_FINITE_DOMAIN_REQUIRED:'当前求界要求已接入的分配设计和同伴分组，并满足有限网络规模限制。',FINITE_MODEL_EXPOSURE_UNDEFINED_FOR_ISOLATE:'当前同伴比例分组没有为无邻居的对象定义状态。'};
 if(scopes[code])return row('coverage','本题超出当前方法的适用范围',scopes[code],'保留本题目标与条件，使用相应的研究接口或扩展方法；这不是不可识别证明。');
 if(state==='NEEDS_INPUT')return row('missing','还有信息需要核对','读取记录中仍有必要内容未明确；这可能是原材料缺项，也可能是模型遗漏。','请核对需要补充的信息。原文已经说明的内容应重读；确实未说明的再补充，不知道时可直接注明。');
 if(['ADAPTER_NOT_CONNECTED','UNSUPPORTED'].includes(state))return row('coverage','当前方法尚不能完成本题','本次目标或条件未通过当前入口的适用范围检查。','请保留当前问题和材料，查看下方具体原因；不要把停止理解为数学上已证明不可识别。');
 if(state==='REVIEW_REQUIRED')return row('review','研究条件等待确认','所列条件尚未完成独立审核。','确认你实际愿意采用的条件；不采用或未决定的条件不会自动通过。');
 return row('check','本次检查未通过','读取、条件或程序检查没有完成，暂不能给出认证结论。','查看下方原始记录定位失败环节；当前信息不足以断定是材料缺失或方法未覆盖。');
}
function restrictionDetailsHTML(r){
 const f=resultFacts(r),entries=[...(f.additional_restrictions||[])];
 if(f.bounded_model?.no_additional_coupling_constraints?.value===false)entries.push({text:'读取记录表示，已列基础条件之外仍有其他限制。'});
 if(f.bounded_model?.listed_means_are_complete_information?.value===false)entries.push({text:'读取记录表示，已列总体均值之外仍有其他可用信息。'});
 const text=[...new Set(entries.map(x=>typeof x==='string'?x:x.text||x.claim||'').filter(Boolean))];
 return text.length?'<details class="retained-restrictions"><summary>查看读取中保留的额外声明</summary><p class="muted">以下是本次读取内容，尚不表示这些声明已被证明或接受。</p>'+text.map(t=>`<blockquote>${esc(t)}</blockquote>`).join('')+'</details>':'';
}
function finiteClarification(raw){
 if(raw==='请说明理论识别可以使用的总体观测信息及覆盖范围；有限样本不能代替。')
  return '请核对研究方案：推导公式可以依据哪些对象、哪些处理安排下的平均结果或结果分布？若附件已有说明，请指出位置；没有或不清楚可直接注明。不必编造数值，也不要把这次样本的平均值当成精确的总体平均值。';
 if(raw==='请补充原文中的分配或科学条件字段：assignment.treated_sets/set_probabilities or unit_weights')
  return '读取中缺少抽签概率的说明：固定选出若干对象时，各个名单的中签机会如何确定？可以提供完整名单及概率，或原方案使用的权重规则。若附件已经写明，应重新读取。';
 const pairs=[
 ['该有限模型需另行确认全部对象、全部完整二元安排上的均值暴露充分性及明确的同伴状态定义。','在任何完整使用安排下，如果某个对象自己的使用状态、同伴分组都相同，你是否愿意假设它的平均结果也相同？此方法要求这项假设覆盖全部对象；不采用或未决定请注明。'],
 ['请核对精确总体签名均值的来源、格子和数值；不能使用样本估计替代。','已知哪些对象在哪种本人和同伴状态下的总体平均结果？请说明来源；可以只给出要使用的均值名称和范围，不必编造数值。样本平均值请注明是估计值。'],
 ['请核对总体均值覆盖的对象、自身状态与同伴状态；符号信息不填数值，已声明精确数值的信息不能漏值。','请核对每项总体均值对应的对象、本人使用状态和同伴状态。已有精确数值的请保留；只声明总体均值而没有数值的，可以保持符号形式。'],
 ['请明确科学界限及其含义，并单独说明总体信息和模型限制是否完整。','你愿意采用的结果或平均结果范围是多少，适用于哪些对象和时期？已列资料是否包括本次全部可用的总体信息？还有没有其他假设？不清楚可注明。'],
 ['请核对逐对象界限、均值界或结果界、期间单位、全部安排范围，以及信息完整性和无额外耦合限制声明。','请核对各对象的范围及单位、时期：限制的是每次结果还是平均结果，是否适用于所有使用安排？另外还有未列出的总体信息或其他约束吗？'],
 ];
 const found=pairs.find(([key])=>key===raw);if(found)return found[1];
 // Unknown internal diagnostics stay in the raw record. Never invent their meaning.
 if(/\b(assignment|scientific_statements|bounded_model|mean_sufficiency|study|target)\.[a-z_]+|\b[A-Z][A-Z_]{5,}\b/.test(raw))return '有一项读取内容尚未明确，具体字段保留在原始记录中。请先核对材料是否已经说明；系统不会自动补齐。';
 return null;
}
async function init(){
 const composer=$('.composer'),newQuestion=$('#clear-input');
 let untouched=true;
 const keepInput=()=>{untouched=false;};
 composer.addEventListener('input',keepInput);
 newQuestion.addEventListener('click',keepInput);
 try{
  await health();
  examples=await api('/api/examples');
  const defaultExample=renderExamples();
  const match=location.hash.match(/^#run=([a-f0-9]{32})$/);
  if(match){
   runId=match[1];
   $('#workspace').hidden=false;
   poll();
  }else if(defaultExample&&untouched&&!$('#question').value){
   loadExample(defaultExample,{focusInput:false});
  }
 }catch(e){
  $('#connection').textContent=uiText('本地服务未连接','Offline');
  message('请在仓库根目录运行 python demo/serve.py。'+e.message,true);
 }finally{
  composer.removeEventListener('input',keepInput);
  newQuestion.removeEventListener('click',keepInput);
 }
}
init();
