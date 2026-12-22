import {names,styles} from "./stages.js";
export const fmt=(v,n=2)=>Number(v??0).toLocaleString("zh-CN",{maximumFractionDigits:n});
const ms=v=>fmt(v*1000,2)+" ms";
export const esc=(v)=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const metric=(name,value)=>'<div class="metric"><strong>'+value+'</strong><span>'+name+'</span></div>';
const metrics=(...items)=>'<div class="metrics">'+items.map(([k,v])=>metric(k,v)).join("")+'</div>';
const section=(title,body)=>'<section><h3>'+title+'</h3>'+body+'</section>';
const action=(key,label,disabled=false)=>'<button class="button neutral" data-action="'+key+'"'+(disabled?" disabled":"")+'>'+label+'</button>';
const choices=(label,key,items,value)=>'<label class="form-line"><span>'+label+'</span><select data-choice="'+key+'">'+Object.entries(items).map(([k,v])=>'<option value="'+k+'"'+(k===value?" selected":"")+'>'+v+'</option>').join("")+'</select></label>';
const lengths=(layer, keys)=>metrics(...keys.map(k=>[styles[k][0],fmt(layer.geometry[k]?.length,0)]));
function times(items) {
  const max=Math.max(...items.map(([,v])=>v),.0001);
  return '<div class="chart">'+items.map(([k,v])=>'<div class="bar-row"><span>'+k+'</span><span class="bar-track"><i style="width:'+Math.max(4,v/max*100)+'%"></i></span><strong>'+ms(v)+'</strong></div>').join("")+'</div>';
}
function graph(series, label) {
  if(series.length<2)return "";
  const min=Math.min(...series),max=Math.max(...series);
  const points=series.map((v,i)=>[7+i/(series.length-1)*246,47-(v-min)/Math.max(max-min,1e-8)*39].join(",")).join(" ");
  return '<svg class="line-chart" aria-label="'+label+'" role="img" viewBox="0 0 260 55" preserveAspectRatio="none"><path d="M7 47H253" stroke="#b6c8e2"/><polyline fill="none" stroke="#397ad9" stroke-width="2" points="'+points+'"/></svg>';
}
const joinSources={
  layer:"当前 STL 层", course:"课件的三个轮廓", near:"紧邻双环的小缝",
  ambiguous:"证据不足的紧邻双环", hole:"带噪声的窄间距内孔", crossing:"方框、对角线与 T 形支线"
};
const joinDefaults={layer:.05,course:0,near:.2,ambiguous:.2,hole:.08,crossing:0};

function joinDetails(state) {
  const {layer,comparison,method,joinSource,joinTolerance,loading,fail}=state;
  const selected=comparison?.[method];
  const methods=joinSource==="layer"?["brutal","dorder","dlook","spatial","faces","topo"]:
    ["dorder","dlook","spatial","faces"];
  const tolerance=joinTolerance ?? joinDefaults[joinSource];
  const controls=choices("输入线段","joinSource",joinSources,joinSource)
    +choices("查看算法","method",Object.fromEntries(methods.map(k=>[k,names[k]])),method)
    +'<label class="form-line"><span>端点容差（mm）</span><input type="number" data-choice="joinTolerance" min="0" max="10" step="any" value="'+tolerance+'" required></label>'
    +action("compare","运行同批线段对比",loading || (joinSource==="layer" && !layer));
  if(loading)return section("轮廓修复与成面",controls+'<p class="inline-state" role="status">正在计算拼接结果…</p>');
  if(fail)return section("轮廓修复与成面",controls+'<p role="alert" class="inline-state validation failed">'+esc(fail)+'</p>');
  if(!selected)return section("轮廓修复与成面",controls);

  const {geometry,openGeometry,invalidGeometry,repairs,issues}=selected;
  const stats=metrics(
    [selected.faces===null?"闭环":"有界面",fmt(selected.faces ?? geometry.length,0)],
    [method==="faces"?"面外线段":"开链",fmt(openGeometry.length,0)],["无效链",fmt(invalidGeometry.length,0)],
    ...(method==="spatial"?[["修补",fmt(repairs.length,0)],["异常端点",fmt(issues.length,0)]]:[])
  );
  const issueList=issues.length?'<p class="inline-state">'+issues.slice(0,5).map(
    issue=>esc(issue.reason)+" · 线段 "+fmt(issue.segment,0)+" ("+issue.point.map(v=>fmt(v,4)).join(", ")+")"
  ).join("<br>")+(issues.length>5?"<br>其余位置见图中标记":"")+'</p>':"";
  const move=repairs.reduce((max,[a,b])=>Math.max(max,Math.hypot(a[0]-b[0],a[1]-b[1])/2),0);
  const repairList=repairs.length?'<p class="inline-state">最大单端位移 '+fmt(move,4)+' mm</p>':"";
  const measured=methods.filter(k=>k!=="topo" && comparison[k]);
  const resultInfo=method==="faces"?'<p class="inline-state">有界面结果用于平面成面对照。</p>':"";
  const timing=times(measured.map(k=>[names[k],comparison[k].seconds]));
  const topology=comparison.topo?'<p class="inline-state">拓扑切片用时 '+ms(comparison.topo.seconds)+'，含面片邻接构建。</p>':"";
  return section("轮廓修复与成面",controls+stats+resultInfo+repairList+issueList)
    +section("同批线段拼接耗时",timing+topology);
}

export function renderDetails(stage,state) {
  const head='<div class="detail-head"><span class="chapter">'+stage.chapter+'</span><h2>'+stage.title+'</h2><p>'+stage.note+'</p></div>';
  const {layer,summary,params,comparison,loading,method,operation,join,lab,pose,playing,playhead,fail}=state;
  if(stage.id==="join")return head+joinDetails(state);
  if(!layer || !summary)return head+'<p>生成路径后即可查看本项结果。</p>';
  const geom=layer.geometry;
  const ready=loading?'<p class="inline-state" role="status">正在计算对比结果…</p>':fail?'<p class="inline-state validation failed">'+esc(fail)+'</p>':"";
  let body="";
  if(stage.id==="section"){
    const items=comparison?.methods;
    body=lengths(layer,["segments","contours"])+section("同层对比",choices("查看算法","method",{brutal:names.brutal,sweep:names.sweep,match:names.match},method)
      +action("compare","计算三种算法",loading)+ready+(items?'<p class="inline-state">'+(comparison.equal?"三种方法的线段一致":"算法输出存在差异")+'</p>'+times(Object.entries(items).map(([k,v])=>[names[k],v.seconds])):""));
  } else if(stage.id==="shell"){
    const depths=layer.nesting?.depths||[];
    body=lengths(layer,["offset","shell"])+section("当前层轮廓",metrics(["最大嵌套深度",fmt(Math.max(0,...depths),0)],["偏置与连接耗时",ms(layer.shellSeconds??0)])
      +(depths.length?'<p class="inline-state">'+depths.slice(0,5).map((d,i)=>'轮廓 '+(i+1)+'（深度 '+d+'）').join('、')+(depths.length>5?'…':'')+'</p>':'<p class="inline-state">当前层没有封闭轮廓。</p>'))
      +section("几何练习",choices("展示","lab",{model:"当前模型",boolean:"矩形布尔运算",offset:"回字形偏置"},lab)
      +(lab==="boolean"?choices("布尔运算","operation",{intersection:"交集",union:"并集",difference:"差集",xor:"异或"},operation):"")
      +(lab==="offset"?choices("接角样式","join",{square:"方角",round:"圆角",miter:"尖角"},join):"")
      +(lab==="boolean"&&comparison?metrics(["结果面积",fmt(comparison.area)+" mm²"]):"")+ready);
  } else if(stage.id==="direction"){
    body=lengths(layer,["hatch","partition"])+section("填充方向对比",choices("显示路径","method",{scan:names.scan,clip:"Clipper 裁剪",optimized:names.optimized},method)+action("compare","比较算法并搜索角度",loading)+ready+
      (comparison&&!comparison.empty?metrics(["原跳刀",fmt(comparison.before,0)],["优化跳刀",fmt(comparison.after,0)],["候选角",fmt(comparison.angle)+"°"],["当前跳刀",fmt(comparison[method]?.jumps,0)])+graph(comparison.scores.map(([,v])=>v),"候选角度与跳刀次数"):comparison?.empty?'<p>该层内区为空，可切换到面积更大的层。</p>':""));
  } else if(stage.id==="support"){
    body=metrics(["当前层采样点",fmt(layer.supportPoints.length,0)],["估算体积",fmt(summary.supportVolume,0)+" mm³"])
      +section("支撑参数",metrics(["临界角",fmt(params.support_angle)+"°"],["网格间距",fmt(params.support_grid)+" mm"])
      +'<p class="inline-state">'+(geom.support_region.length?"此层有裁剪后的支撑区域。":"此层无支撑区域。可切换到较低层或选择斜方体。")+'</p>'+ready);
  } else if(stage.id==="optimize"){
    body=section("姿态对照",choices("显示姿态","pose",{before:"初始摆放",after:"优化摆放"},pose)+action("compare","运行支撑优化",loading)+ready)+
      (comparison?section("估算支撑体积",metrics(["优化前",fmt(comparison.before,0)],["优化后",fmt(comparison.after,0)],["绕 X",fmt(comparison.angles[0])+"°"],["绕 Y",fmt(comparison.angles[1])+"°"])+graph(comparison.curve,"粒子群逐轮最佳支撑体积")+'<p>单位 mm³ · 评估网格 '+fmt(comparison.grid)+' mm'+(comparison.coarse?" · 搜索使用简化模型":"")+'</p>'):"");
  } else if(stage.id==="end"){
    body=metrics(...[["上端面","top"],["下端面","bottom"],["密实区","solid"],["稀疏区","sparse"]].map(([n,k])=>[n,fmt(layer.areas[k])+" mm²"]))
      +section("连续密实层",'<p>沿相邻实体传播 '+params.solid_layers+' 层。图例可单独显隐上端面、下端面和疏密区域。</p>');
  } else if(stage.id==="nc"){
    body=section("当前层路径",lengths(layer,["shell","sparse","solid","support_shell","support_fill"]))
      +section("G-code 预览",'<pre tabindex="0">'+esc(layer.code)+(layer.codeMore?"\n… 另有 "+layer.codeMore+" 行":"")+'</pre>');
  } else if(stage.id==="cam"){
    body=metrics(["STL 面片",fmt(summary.facets,0)],["切片层数",fmt(summary.zs.length,0)],["总轮廓",fmt(summary.contours,0)],["开放链",fmt(summary.open,0)])
      +section("处理耗时",times(Object.entries(summary.timings).map(([k,v])=>[({slice:"截交",link:"拼接",end:"端面",support:"支撑",paths:"路径",verify:"回读"})[k],v])))
      +section("工艺参数",action("settings","修改工艺参数"));
  } else if(stage.id==="verify"){
    const v=summary.verification;
    body='<div class="validation'+(v.ok?"":" failed")+'" role="status">'+(v.ok?"软件验证通过 · 层高、坐标、挤出":"软件验证发现 "+v.error_count+" 项问题")+'</div>'
      +(v.errors.length?'<p class="inline-state">'+v.errors.map(esc).join("<br>")+'</p>':"")
      +section("当前层回放",'<div class="buttons">'+action("play",playing?"暂停":"从头播放")+action("all","显示全层")+'</div><p class="inline-state" id="play-progress">'+fmt(playhead,0)+" / "+fmt(layer.moves.length,0)+' 条移动</p>')
      +section("全模型回读",metrics(["挤出移动",fmt(v.deposited,0)],["空移",fmt(v.travel,0)],["耗材长度",fmt(v.filament)+" mm"],["单位","mm"]));
  }
  return head+body;
}
