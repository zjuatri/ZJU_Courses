import {styles} from "./stages.js";

const fills = new Set(["solidArea","sparseArea","top","bottom","support_raw","support_region","demo_result"]);
const rgb = (parts) => "rgb(" + parts.map(Math.round).join(",") + ")";

export class Scene {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.data = {};
    this.reset();
    new ResizeObserver(() => this.queue()).observe(canvas);
    canvas.addEventListener("pointerdown", (e) => {
      canvas.setPointerCapture(e.pointerId);
      this.drag = [e.clientX,e.clientY];
    });
    canvas.addEventListener("pointermove", (e) => {
      if (!this.drag) return;
      const [x,y] = this.drag;
      if (this.data.view === "2d" || e.shiftKey) {
        this.offset[0] += e.clientX - x;
        this.offset[1] += e.clientY - y;
      } else {
        this.yaw -= (e.clientX-x)*.009;
        this.pitch = Math.max(-1.5,Math.min(1.5,this.pitch+(e.clientY-y)*.009));
      }
      this.drag = [e.clientX,e.clientY];
      this.queue();
    });
    for (const type of ["pointerup","pointercancel","lostpointercapture"]) {
      canvas.addEventListener(type,() => {this.drag = null;});
    }
    canvas.addEventListener("wheel", (e) => {
      e.preventDefault();
      this.zoom = Math.max(.25,Math.min(7,this.zoom*Math.exp(-e.deltaY*.001)));
      this.queue();
    },{passive:false});
    canvas.addEventListener("keydown", (e) => {
      if (!["ArrowLeft","ArrowRight","ArrowUp","ArrowDown","+","-","0"].includes(e.key)) return;
      e.preventDefault();
      if (e.key==="0") this.reset();
      else if (e.key==="+" || e.key==="-") this.zoom = Math.max(.25,Math.min(7,this.zoom*(e.key==="+"?1.12:.89)));
      else if (this.data.view==="2d") {
        this.offset[0] += (e.key==="ArrowRight"?1:e.key==="ArrowLeft"?-1:0)*12;
        this.offset[1] += (e.key==="ArrowDown"?1:e.key==="ArrowUp"?-1:0)*12;
      } else {
        this.yaw -= (e.key==="ArrowRight"?1:e.key==="ArrowLeft"?-1:0)*.11;
        this.pitch = Math.max(-1.5,Math.min(1.5,this.pitch+(e.key==="ArrowDown"?1:e.key==="ArrowUp"?-1:0)*.11));
      }
      this.queue();
    });
  }
  reset() {
    this.yaw = -.62;
    this.pitch = .62;
    this.zoom = 1;
    this.offset = [0,0];
    this.queue();
  }
  set(data) {this.data = data;this.queue();}
  queue() {
    if (this.frame) return;
    this.frame = requestAnimationFrame(() => {this.frame = null;this.draw();});
  }
  draw() {
    const {canvas,ctx}=this;
    const {bounds,view,mesh,geometry={},keys=[],z=0,moves,playhead,columns=[],optimized=[],overhang=[],points=[]}=this.data;
    const w = canvas.clientWidth,h = canvas.clientHeight;
    if (!w || !h) return;
    const dpr = Math.min(window.devicePixelRatio || 1,2);
    if (canvas.width!==Math.round(w*dpr) || canvas.height!==Math.round(h*dpr)) {
      canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);
    }
    ctx.setTransform(dpr,0,0,dpr,0,0);
    const bg=ctx.createRadialGradient(w*.5,h*.45,0,w*.5,h*.45,Math.max(w,h)*.7);
    bg.addColorStop(0,"#192d43");bg.addColorStop(1,"#0d1826");
    ctx.fillStyle=bg;ctx.fillRect(0,0,w,h);
    if (!bounds) return;
    const [x0,x1,y0,y1,z0,z1]=bounds;
    const two=view==="2d";
    const size=Math.max(Math.hypot(x1-x0,y1-y0,two?0:z1-z0),1e-5);
    const scale=Math.min(w,h)*(two ? .87 : .98)/size*this.zoom;
    const center=[(x0+x1)/2,(y0+y1)/2,(z0+z1)/2];
    const cy=Math.cos(this.yaw),sy=Math.sin(this.yaw),cp=Math.cos(this.pitch),sp=Math.sin(this.pitch);
    const project=(point)=>{
      const x=point[0]-center[0],y=point[1]-center[1],height=(point[2]??z)-center[2];
      if(two)return [w/2+this.offset[0]+scale*x,h/2+this.offset[1]-scale*y,0];
      const lateral=x*cy-y*sy, depth=x*sy+y*cy;
      return [w/2+this.offset[0]+scale*lateral,h/2+this.offset[1]+scale*(depth*sp-height*cp),depth*cp+height*sp];
    };
    const trace=(path)=>{
      for(let i=0;i<path.length;i++){
        const p=project(path[i]);
        if(i===0)ctx.moveTo(p[0],p[1]);else ctx.lineTo(p[0],p[1]);
      }
    };
    const drawPaths=(paths,color,width=1,fill=false)=>{
      if(!paths?.length)return;
      ctx.beginPath();for(const path of paths)trace(path);
      if(fill){ctx.fillStyle=color+"39";ctx.fill("evenodd");}
      ctx.strokeStyle=color;ctx.lineWidth=width;ctx.globalAlpha=fill?.7:1;ctx.stroke();ctx.globalAlpha=1;
    };
    const spacing=Math.pow(10,Math.floor(Math.log10(size/7)));
    const unit=size/spacing>30?5*spacing:size/spacing>15?2*spacing:spacing;
    ctx.beginPath();
    for(let i=-10;i<=10;i++){
      const x=center[0]+i*unit,y=center[1]+i*unit;
      trace([[x,center[1]-10*unit,z0],[x,center[1]+10*unit,z0]]);
      trace([[center[0]-10*unit,y,z0],[center[0]+10*unit,y,z0]]);
    }
    ctx.strokeStyle="#30496386";ctx.lineWidth=.8;ctx.stroke();
    const axisLen=unit*2.3;
    drawPaths([[[x0,y0,z0],[x0+axisLen,y0,z0]]],"#a15360");
    drawPaths([[[x0,y0,z0],[x0,y0+axisLen,z0]]],"#538f7c");
    if (!two) {
      drawPaths([[[x0,y0,z0],[x0,y0,z0+axisLen]]],"#5579ae");
      const renderMesh=(triangles,highlight=false)=>{
        if (!triangles?.length) return;
        const screen=triangles.map(t=>t.map(project)).sort((a,b)=>
          a[0][2]+a[1][2]+a[2][2]-b[0][2]-b[1][2]-b[2][2]);
        ctx.globalAlpha=highlight ? .55 : 1;
        for(const t of screen){
          const [a,b,c]=t;
          const ux=b[0]-a[0],uy=b[1]-a[1],uz=(b[2]-a[2])*scale;
          const vx=c[0]-a[0],vy=c[1]-a[1],vz=(c[2]-a[2])*scale;
          const nx=uy*vz-uz*vy,ny=uz*vx-ux*vz,nz=ux*vy-uy*vx;
          if(Math.abs(nz)<.002)continue;
          // 光源位于视角左上方，用面法线显示起伏。
          const light=Math.max(0,Math.sign(nz)*(-.44*nx-.55*ny+.71*nz)/Math.hypot(nx,ny,nz));
          const shade=103*light;
          ctx.beginPath();ctx.moveTo(a[0],a[1]);ctx.lineTo(b[0],b[1]);ctx.lineTo(c[0],c[1]);ctx.closePath();
          ctx.fillStyle=highlight?"#ed777d":rgb([82+shade,112+shade,146+shade]);
          ctx.fill();
          if(screen.length<90 || !highlight){
            ctx.strokeStyle=screen.length<90?(highlight?"#ff7779":"#acc4e0a0"):ctx.fillStyle;
            ctx.lineWidth=screen.length<90?.65:.55;
            ctx.stroke();
          }
        }
        ctx.globalAlpha=1;
      };
      renderMesh(mesh);
      if(keys.includes("overhang"))renderMesh(overhang,true);
      if(!this.data.noPlane){
        const plane=[[x0,y0,z],[x1,y0,z],[x1,y1,z],[x0,y1,z],[x0,y0,z]];
        drawPaths([plane],"#648cab",.9,true);
      }
      if(keys.includes("columns"))drawPaths(columns.map(([x,y,lo,hi])=>[[x,y,lo],[x,y,hi]]),styles.columns[1],1);
      if(keys.includes("optimized_columns"))drawPaths(optimized.map(([x,y,lo,hi])=>[[x,y,lo],[x,y,hi]]),styles.optimized_columns[1],1);
    }
    if (moves) {
      const lines={};
      for(const [a,b,type] of moves.slice(0,playhead)) if(keys.includes(type))(lines[type]??=[]).push([a,b]);
      if(lines.travel)drawPaths(lines.travel,styles.travel[1],.75);
      for(const [type,paths] of Object.entries(lines))if(type!=="travel")drawPaths(paths,styles[type][1],1.7);
      if(playhead>0 && moves[playhead-1]){
        const [x,y]=project(moves[playhead-1][1]);ctx.beginPath();ctx.arc(x,y,4,0,2*Math.PI);ctx.fillStyle="#fafcff";ctx.fill();
      }
    } else {
      for(const key of [...keys.filter(k=>fills.has(k)),...keys.filter(k=>!fills.has(k))]){
        if(!geometry[key] || !styles[key])continue;
        if(key==="issues"){
          ctx.beginPath();
          for(const point of geometry.issues){
            const [x,y]=project(point);
            ctx.moveTo(x+4,y);ctx.arc(x,y,4,0,2*Math.PI);
          }
          ctx.fillStyle=styles.issues[1];ctx.fill();
          continue;
        }
        const width=key==="repairs"?2.8:key==="contours"?1.4:1.15;
        drawPaths(geometry[key],styles[key][1],width,fills.has(key));
      }
    }
    if(keys.includes("samples") && points.length) {
      ctx.beginPath();
      for(const point of points){const [x,y]=project(point);ctx.moveTo(x+2,y);ctx.arc(x,y,2,0,Math.PI*2);}
      ctx.fillStyle=styles.samples[1];ctx.fill();
    }
  }
}
