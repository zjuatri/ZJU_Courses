export const stages = [
  {id:"section", title:"截交算法实现", chapter:"第 4–5 章", note:"三角面片与当前水平面求交。比较同一层的线段结果和计算时间。", keys:["segments","contours"]},
  {id:"join", title:"拼接算法实现", chapter:"第 6–7 章 · 开放选题 3", note:"比较同一批线段的闭环、开链和修补位置。", keys:["segments","contours","open","invalid","repairs","issues"]},
  {id:"shell", title:"轮廓路径生成", chapter:"第 8 章", note:"按道宽逐圈偏置，保留孔洞，并连接近邻偏置环。", keys:["contours","offset","shell"]},
  {id:"direction", title:"方向路径生成", chapter:"第 9 章", note:"扫描或裁剪得到填充线。凹峰分区和折返连接减少跳刀。", keys:["contours","partition","hatch","sparse","solid"]},
  {id:"support", title:"支撑生成", chapter:"第 10 章", note:"网格竖线识别悬垂下方的空隙，每层裁除模型与避让区。", keys:["contours","support_raw","support_region","support_shell","support_fill","samples","columns","overhang"]},
  {id:"optimize", title:"支撑优化", chapter:"第 10 章", note:"用网格支撑体积评价模型姿态，比较粒子群优化前后的估算结果。", keys:["contours","columns","optimized_columns"]},
  {id:"end", title:"端面封闭", chapter:"第 11 章", note:"比较上下相邻切片，再沿连续实体传播密实区。", keys:["contours","top","bottom","solidArea","sparseArea"]},
  {id:"nc", title:"NC 代码生成", chapter:"第 11 章", note:"将模型和支撑的五类路径转换为可下载的 G-code。", keys:["shell","solid","sparse","support_shell","support_fill"]},
  {id:"cam", title:"CAM 软件实现", chapter:"完整流程", note:"选择课程样例或上传 STL，调整工艺参数后生成整模型路径。", keys:["contours","shell","solid","sparse","support_shell","support_fill"]},
  {id:"verify", title:"3D 打印验证", chapter:"软件验证", note:"独立回读导出的 G-code。逐层区分空移和挤出，并检查坐标和层高。", keys:["shell","solid","sparse","support_shell","support_fill","travel"]},
];
export const styles = {
  contours:["模型轮廓","#e1ebfa"], segments:["截交线段","#57baff"], open:["开放链","#ff7486"],
  invalid:["无效链","#f5a3ff"], repairs:["修补位置","#64e5bc"], issues:["异常端点","#ffb660"],
  offset:["偏置环","#8ecbff"], shell:["轮廓路径","#51b5ff"], hatch:["填充线","#64d6d0"],
  partition:["分区边界","#c1a1ff"], solid:["密实填充","#ffbe68"], sparse:["稀疏填充","#5fdfc0"],
  support_raw:["原始区域","#d9acd2"],support_region:["裁剪支撑","#c3a3ff"],
  support_shell:["支撑轮廓","#b29bff"],support_fill:["支撑填充","#dfb3ff"],
  samples:["采样点","#f3b6ed"], columns:["原始支撑柱","#bda3f5"],overhang:["悬垂面","#fb9b9f"],
  optimized_columns:["优化支撑柱","#6fe1c6"],top:["上端面","#fdba69"],bottom:["下端面","#ff93ae"],
  solidArea:["密实区","#f9ba61"],sparseArea:["稀疏区","#5de3bf"],travel:["空移","#8b9fba"],
  demo_a:["矩形 A","#71b6ff"],demo_b:["矩形 B","#cba8ff"],demo_result:["布尔结果","#65e3b9"],
  demo_base:["原轮廓","#d8e5ff"],demo_inset:["内偏置","#5de3bf"],demo_outset:["外偏置","#f8bc75"],
};
export const names={brutal:"暴力法",sweep:"扫描平面",match:"层高匹配",topo:"拓扑切片",dorder:"字典排序",dlook:"字典查询",spatial:"约束端点配对",faces:"平面成面",scan:"扫描线",clip:"裁剪线",optimized:"优化方向"};
export const defaults={layer:.5,width:.45,shells:2,solid_layers:3,density:.22,angle:45,join:"square",hatch:"scan",slice_method:"sweep",link_method:"dlook",support:true,support_grid:2,support_angle:60,support_gap:.4,support_density:.2,support_style:"cross"};
export const groups = [
  ["切片与填充",[
    ["layer","层厚（mm）",.025,20,.025],["width","道宽（mm）",.08,4,.01],
    ["shells","轮廓圈数",1,10,1],["solid_layers","密实层数",1,30,1],
    ["density","稀疏填充比例",.02,1,.01],["angle","起始填充角（°）",-180,180,1],
    ["slice_method","截交算法",{sweep:"扫描平面法",match:"二分层高匹配",topo:"拓扑切片",brutal:"暴力法"}],
    ["link_method","拼接算法",{dlook:"双向查找",dorder:"双向排序",brutal:"暴力拼接"}],
    ["hatch","填充线算法",{scan:"扫描线法",clip:"Clipper 裁剪"}],
    ["join","偏置接角",{square:"方角",round:"圆角",miter:"尖角"}],
  ]],
  ["模型支撑",[
    ["support","生成支撑",null],["support_angle","临界角（°）",0,85,1],["support_grid","网格间距（mm）",.25,40,.25],
    ["support_gap","XY 避让（mm）",0,10,.05],["support_density","支撑填充比例",.02,1,.01],
    ["support_style","支撑路径",{cross:"相邻层交替",parallel:"各层同向"}],
  ]]
];
