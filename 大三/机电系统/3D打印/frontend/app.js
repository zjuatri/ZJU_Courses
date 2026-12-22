import {defaults,groups,stages,styles} from "./stages.js";
import {Scene} from "./scene.js";
import {esc,fmt,renderDetails} from "./details.js";

const $=(id)=>document.getElementById(id);
const scene=new Scene($("scene"));
const state={stage:"cam",view:"3d",params:{...defaults},samples:[],summary:null,layer:null,preview:null,
  index:0,job:null,source:null,name:"",comparison:null,support:null,lab:"model",operation:"intersection",
  join:"square",pose:"before",method:"sweep",joinSource:"layer",joinTolerance:null,playing:false,playhead:0,disabled:new Set(),loading:false,fail:"",
  sequence:0,layerSequence:0,compareSequence:0};

async function api(path,options) {
  const res=await fetch(path,options);
  if(!res.ok){
    const body=await res.json().catch(()=>({}));
    throw new Error(typeof body.detail==="string"?body.detail:"请求失败（"+res.status+"）");
  }
  return res.json();
}
function error(message=""){
  $("error").hidden=!message;$("error").textContent=message;
}
function status(message,kind="ready"){
  $("status").textContent=message;$("status").dataset.state=kind;
}
function overlay(title,note){
  const box=$("scene-overlay");
  box.hidden=!title;
  box.querySelector("strong").textContent=title;
  box.querySelector("span:last-child").textContent=note||"";
}
const current=()=>stages.find(s=>s.id===state.stage);

$("stages").innerHTML=stages.map((s,i)=>'<button class="stage" data-stage="'+s.id+'" aria-current="'+(s.id===state.stage)+'"><span class="number">'+String(i+1).padStart(2,"0")+'</span><span>'+s.title+'</span><span class="chevron" aria-hidden="true">›</span></button>').join("");
function setView(view,reset=true){
  if(view!==state.view && reset)scene.reset();
  state.view=view;
  document.querySelectorAll("[data-view]").forEach(b=>b.setAttribute("aria-pressed",b.dataset.view===view));
  $("canvas-hint").textContent=view==="2d"?"拖动平移 · 滚轮缩放":"拖动旋转 · 滚轮缩放";
  $("axis-key").lastElementChild.hidden=view==="2d";
  draw();
}
function resetComparison(){
  state.compareSequence++;
  state.comparison=null;state.fail="";state.loading=false;
}
function changeStage(id){
  if(id===state.stage)return;
  stop();
  state.stage=id;
  resetComparison();
  state.disabled.clear();
  state.lab="model";state.pose="before";
  state.method={section:"sweep",join:"spatial",direction:"scan"}[id]||"";
  document.querySelectorAll("[data-stage]").forEach(b=>b.setAttribute("aria-current",b.dataset.stage===id));
  setView(["join","shell","direction","end","nc","verify"].includes(id)?"2d":"3d");
  render();
  if(id==="join" && state.joinSource!=="layer")compare();
  if(id==="support" || id==="optimize")loadSupport();
}
function keysForStage(){
  if(state.stage==="shell" && state.lab==="boolean")return ["demo_a","demo_b","demo_result"];
  if(state.stage==="shell" && state.lab==="offset")return ["demo_base","demo_inset","demo_outset"];
  return current().keys;
}
function draw(){
  const result=state.comparison;
  const layer=state.layer;
  let bounds=state.summary?.bounds??state.preview?.bounds, mesh=state.preview?.mesh, geometry={...(layer?.geometry||{})}, z=layer?.z??0;
  let noPlane=!layer, moves=null, optimized=[], columns=state.support?.columns||[], overhang=state.support?.overhang||[];
  if(state.stage==="optimize" && result?.before_columns)columns=result.before_columns;
  if(state.stage==="section" && result?.methods?.[state.method])geometry.segments=result.methods[state.method].geometry;
  if(state.stage==="join" && result?.[state.method]){
    const selected=result[state.method];
    geometry={segments:result.segments,contours:selected.geometry,open:selected.openGeometry,
      invalid:selected.invalidGeometry,repairs:selected.repairs,issues:selected.issues.map(issue=>issue.point)};
  }
  if(state.stage==="join" && state.joinSource!=="layer"){
    bounds=result?.bounds;mesh=null;z=0;noPlane=true;
    if(!result)geometry={};
  }
  if(state.stage==="direction" && result?.[state.method]){
    const selected=result[state.method];
    geometry.hatch=selected.hatch;geometry.partition=selected.parts;geometry.sparse=selected.geometry;geometry.solid=[];
  }
  if(state.stage==="shell" && state.lab!=="model"){
    bounds=[-1,13,-1,11,0,0];mesh=null;z=0;noPlane=true;
    geometry=result?{demo_a:result.a,demo_b:result.b,demo_result:result.result,demo_base:result.base,
      demo_inset:result.inset,demo_outset:result.outset}:{};
  }
  if(state.stage==="optimize" && state.pose==="after" && result?.surface){
    mesh=result.surface;optimized=result.columns;columns=[];geometry={};noPlane=true;
    const limits=[Infinity,-Infinity,Infinity,-Infinity,Infinity,-Infinity];
    for(const tri of mesh)for(const p of tri)for(let i=0;i<3;i++){
      limits[i*2]=Math.min(limits[i*2],p[i]);limits[i*2+1]=Math.max(limits[i*2+1],p[i]);
    }
    bounds=limits;
  }
  if(state.stage==="verify")moves=layer?.moves||[];
  scene.set({bounds,view:state.view,mesh,geometry,z,noPlane,moves,playhead:state.playhead,columns,optimized,overhang,
    points:layer?.supportPoints,keys:keysForStage().filter(k=>!state.disabled.has(k))});
}
function render(){
  const {layer,summary}=state;
  const joinCase=state.stage==="join" && state.joinSource!=="layer";
  $("model-caption").textContent=joinCase?"二维线段样例":state.name||"等待模型";
  $("view-title").textContent=state.stage==="verify"?"G-code 回放":state.stage==="optimize"?"摆放与支撑预览":"几何预览";
  $("footer-model").textContent=state.name||"—";
  $("footer-stats").textContent=summary?fmt(summary.facets,0)+" 个面片 · "+summary.zs.length+" 层 · "+fmt(state.params.layer)+" mm 层厚":
    state.preview?fmt(state.preview.facets,0)+" 个面片":"—";
  $("layer").max=Math.max(0,(summary?.zs.length||1)-1);
  $("layer").value=state.index;$("layer").disabled=joinCase||!summary;
  $("layer-prev").disabled=joinCase||!summary||state.index<=0;
  $("layer-next").disabled=joinCase||!summary||state.index>=summary.zs.length-1;
  $("layer-label").textContent=joinCase?"二维样例":summary?"第 "+(state.index+1)+" / "+summary.zs.length+" 层":"当前层 —";
  $("height-label").textContent=joinCase?"独立于 STL 层号":summary?"Z "+fmt(summary.zs[state.index],3)+" mm":"Z —";
  const tag=joinCase?state.comparison?.label:layer?(state.stage==="shell"&&state.lab!=="model"?"二维算例":
    state.stage==="optimize"&&state.pose==="after"?"优化摆放":"切片高度 "+fmt(layer.z,3)+" mm"):
    state.preview?(state.preview.sampled?"简化模型预览":"模型预览"):"";
  $("canvas-tag").hidden=!tag;$("canvas-tag").textContent=tag||"";
  $("legend").innerHTML=keysForStage().map(k=>'<button data-key="'+k+'" aria-pressed="'+(!state.disabled.has(k))+'"><i class="swatch" style="background:'+styles[k][1]+'"></i>'+styles[k][0]+'</button>').join("");
  $("details").innerHTML=renderDetails(current(),state);
  draw();
}
async function loadLayer(index){
  if(!state.job || !state.summary)return;
  index=Math.max(0,Math.min(state.summary.zs.length-1,index));
  const token=++state.layerSequence;
  const job=state.job;
  stop();
  state.index=index;
  if(["section","direction"].includes(state.stage) || (state.stage==="join" && state.joinSource==="layer"))resetComparison();
  state.layer=null;
  render();
  try{
    const layer=await api("/api/jobs/"+job+"/layers/"+index);
    if(token!==state.layerSequence || job!==state.job)return;
    state.layer=layer;state.playhead=layer.moves.length;
    render();
  }catch(e){if(token===state.layerSequence)error(e.message);}
}
const delay=(ms)=>new Promise(resolve=>setTimeout(resolve,ms));
function setDownload(job){
  $("download").classList.toggle("disabled",!job);
  $("download").setAttribute("aria-disabled",String(!job));
  if(job){$("download").href="/api/jobs/"+job+"/download";$("download").download=state.name.replace(/\.stl$/i,"")+".gcode";}
  else $("download").removeAttribute("href");
}
async function run(){
  if(!state.source)return;
  $("scene-overlay").querySelector(".loader").hidden=false;
  const token=++state.sequence;state.layerSequence++;stop();resetComparison();
  const source=state.source;
  const newModel=state.preview?.source!==source;
  if(newModel)state.preview=null;
  state.layer=null;state.summary=null;state.support=null;state.index=0;
  if(newModel)setView("3d");
  setDownload(null);error();
  $("run").disabled=true;overlay(state.preview?"":"正在读取模型预览","路径同时在后台计算");
  status("正在计算","running");render();
  const previewRequest=state.preview?Promise.resolve(true):api("/api/preview?source="+encodeURIComponent(source)).then(preview=>{
    if(token!==state.sequence)return false;
    state.preview={...preview,source};
    overlay("");render();
    return true;
  }).catch(()=>false);
  try{
    const {id}=await api("/api/jobs",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({source,params:state.params})});
    if(token!==state.sequence)return;
    state.job=id;
    for(;;){
      const result=await api("/api/jobs/"+id);
      if(token!==state.sequence)return;
      if(result.state==="error")throw new Error(result.message);
      if(result.state==="ready"){
        state.summary=result.summary;state.name=result.name;
        // 默认显示中间层以便观察稀疏填充，支撑模型用较低层。
        const start=state.source==="inclined cube.stl"?.24:.52;
        state.index=Math.floor((state.summary.zs.length-1)*start);
        setDownload(id);
        status(result.summary.verification.ok?"路径已生成":"路径已生成，验证有提示");
        if(result.summary.open)error("发现 "+result.summary.open+" 条开放链，未将开放链用于填充。可在拼接页检查。");
        const meshPromise=previewRequest.then(async ready=>{
          if(ready || token!==state.sequence)return;
          const mesh=await api("/api/jobs/"+id+"/mesh");
          if(token!==state.sequence)return;
          state.preview={source,mesh,bounds:result.summary.bounds,facets:result.summary.facets,
            sampled:mesh.length<result.summary.facets};
          render();
        }).catch(e=>{if(token===state.sequence)error(e.message);});
        await loadLayer(state.index);
        if(token!==state.sequence)return;
        overlay("");
        if(state.stage==="support" || state.stage==="optimize")loadSupport();
        await meshPromise;
        return;
      }
      status(result.message+" · "+result.progress+"%","running");
      if(!state.preview)overlay("正在读取模型预览",result.message+" · "+result.progress+"%");
      await delay(240);
    }
  }catch(e){
    if(token===state.sequence){
      error(e.message);status("计算未完成","error");
      overlay(state.preview?"":"计算未完成","更换模型或调整工艺参数后重试");
      $("scene-overlay").querySelector(".loader").hidden=true;
    }
  }finally{
    if(token===state.sequence)$("run").disabled=false;
  }
}
async function loadSupport(){
  if(!state.job || !state.summary || state.support)return;
  const job=state.job;
  try{
    const result=await api("/api/jobs/"+job+"/compare/support");
    if(state.job===job){state.support=result;draw();}
  }catch(e){if(state.job===job)error(e.message);}
}
async function compare(){
  const stage=state.stage,job=state.job,index=state.index;
  const joinCase=stage==="join" && state.joinSource!=="layer";
  if((!joinCase&&!state.layer) || state.loading)return;
  state.loading=true;state.fail="";render();
  const token=++state.compareSequence;
  try{
    const tolerance=state.joinTolerance;
    let url=stage==="shell"?"/api/clipper?operation="+state.operation+"&join="+state.join:
      "/api/jobs/"+job+"/compare/"+stage+"?index="+index;
    if(joinCase)url="/api/contour-cases/"+encodeURIComponent(state.joinSource)+(tolerance===null?"":"?tolerance="+tolerance);
    else if(stage==="join" && tolerance!==null)url+="&tolerance="+tolerance;
    const data=await api(url);
    if(token!==state.compareSequence)return;
    state.comparison=data;
    if(stage==="optimize"){state.pose="after";setView("3d");}
  }catch(e){if(token===state.compareSequence)state.fail=e.message;}
  finally{if(token===state.compareSequence){state.loading=false;render();}}
}
let playingFrame;
function progressReadout(){
  if($("play-progress"))$("play-progress").textContent=fmt(state.playhead,0)+" / "+fmt(state.layer?.moves.length,0)+" 条移动";
}
function stop(){
  state.playing=false;if(playingFrame)cancelAnimationFrame(playingFrame);
}
function togglePlay(){
  if(state.playing){stop();render();return;}
  if(!state.layer?.moves.length)return;
  if(state.playhead>=state.layer.moves.length)state.playhead=0;
  state.playing=true;render();
  const start=performance.now(),offset=state.playhead,count=state.layer.moves.length;
  function frame(t){
    if(!state.playing)return;
    state.playhead=Math.min(count,offset+Math.ceil((t-start)*Math.max(40,count/5)/1000));
    progressReadout();draw();
    if(state.playhead<count)playingFrame=requestAnimationFrame(frame);
    else {stop();render();}
  }
  playingFrame=requestAnimationFrame(frame);
}

$("stages").addEventListener("click",e=>{const b=e.target.closest("[data-stage]");if(b)changeStage(b.dataset.stage);});
for(const b of document.querySelectorAll("[data-view]"))b.addEventListener("click",()=>setView(b.dataset.view));
$("reset-view").addEventListener("click",()=>scene.reset());
$("run").addEventListener("click",()=>{$("scene-overlay").querySelector(".loader").hidden=false;run();});
$("layer-prev").addEventListener("click",()=>loadLayer(state.index-1));
$("layer-next").addEventListener("click",()=>loadLayer(state.index+1));
let layerTimer;
$("layer").addEventListener("input",e=>{
  const i=Number(e.target.value);
  $("layer-label").textContent="第 "+(i+1)+" / "+state.summary.zs.length+" 层";
  $("height-label").textContent="Z "+fmt(state.summary.zs[i],3)+" mm";
  clearTimeout(layerTimer);
  layerTimer=setTimeout(()=>loadLayer(i),60);
});
$("legend").addEventListener("click",e=>{
  const key=e.target.closest("[data-key]")?.dataset.key;if(!key)return;
  if(state.disabled.has(key))state.disabled.delete(key);else state.disabled.add(key);
  e.target.closest("button").setAttribute("aria-pressed",String(!state.disabled.has(key)));
  draw();
});
$("details").addEventListener("click",e=>{
  const action=e.target.closest("[data-action]")?.dataset.action;
  if(action==="compare")compare();
  if(action==="play")togglePlay();
  if(action==="settings")openSettings();
  if(action==="all"){stop();state.playhead=state.layer.moves.length;render();}
});
$("details").addEventListener("change",e=>{
  const field=e.target.dataset.choice;
  if(!field)return;
  if(field==="joinTolerance"){
    if(!e.target.reportValidity())return;
    state.joinTolerance=e.target.valueAsNumber;
    resetComparison();compare();return;
  }
  state[field]=e.target.value;
  if(field==="joinSource"){
    state.joinTolerance=null;state.method="spatial";
    resetComparison();state.disabled.clear();scene.reset();setView("2d");compare();
  }else if(["lab","operation","join"].includes(field)){
    resetComparison();state.disabled.clear();
    if(state.lab!=="model"){setView("2d");compare();}
  }else if(field==="method"&&!state.comparison)compare();
  render();
});
function selectSample(id){
  const sample=state.samples.find(v=>v.id===id);
  if(!sample)return;
  state.source=id;state.name=sample.name;
  state.params={...state.params,layer:sample.layer,support_grid:sample.grid};
  scene.reset();run();
}
$("model").addEventListener("change",e=>selectSample(e.target.value));
$("upload-label").addEventListener("keydown",e=>{if(["Enter"," "].includes(e.key)){e.preventDefault();$("upload").click();}});
$("upload").addEventListener("change",async(e)=>{
  if(!e.target.files.length)return;
  const form=new FormData();form.append("file",e.target.files[0]);error();
  try{
    const source=await api("/api/upload",{method:"POST",body:form});
    const option=new Option(source.name,source.id);$("model").add(option);$("model").value=source.id;
    state.source=source.id;state.name=source.name;scene.reset();run();
  }catch(err){error(err.message);}
  finally{e.target.value="";}
});
function openSettings(){
  const fields=$("parameter-fields");
  fields.innerHTML=groups.map(([title,items])=>'<div class="field-title">'+title+'</div><div class="fields">'+items.map(([key,label,lo,hi,step])=>{
    const value=state.params[key];
    let input;
    if(lo===null)input='<input name="'+key+'" type="checkbox"'+(value?" checked":"")+'>';
    else if(typeof lo==="object")input='<select name="'+key+'">'+Object.entries(lo).map(([k,v])=>'<option value="'+k+'"'+(k===value?" selected":"")+'>'+v+'</option>').join("")+'</select>';
    else input='<input name="'+key+'" type="number" min="'+lo+'" max="'+hi+'" step="any" value="'+value+'" required>';
    return '<label class="field"><span>'+label+'</span>'+input+'</label>';
  }).join("")+'</div>').join("");
  $("parameter-dialog").showModal();
}
$("settings").addEventListener("click",openSettings);
for(const id of ["close-dialog","cancel-dialog"])$(id).addEventListener("click",()=>$("parameter-dialog").close());
$("parameter-form").addEventListener("submit",e=>{
  e.preventDefault();
  for(const input of $("parameter-fields").querySelectorAll("select,input")){
    state.params[input.name]=input.type==="checkbox"?input.checked:input.type==="number"?Number(input.value):input.value;
  }
  $("parameter-dialog").close();run();
});
async function boot(){
  render();
  try{
    state.samples=await api("/api/samples");
    $("model").replaceChildren(...state.samples.map(s=>new Option(s.label,s.id)));
    const start=state.samples.find(s=>s.id==="cube-10mm.stl")||state.samples[0];
    if(!start)throw new Error("未找到 STL 示例，可上传模型继续");
    $("model").value=start.id;selectSample(start.id);
  }catch(e){error(e.message);status("连接未完成","error");overlay("等待 STL","可通过顶部按钮上传");}
}
boot();
