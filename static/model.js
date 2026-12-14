// All coordinates use the same tenths of a millimetre as the cutting rules.
const byId = id => document.getElementById(id);
const [v, inside, options, joint, front] = JSON.parse(byId('model-data').textContent);
const {width: W, height: H, depth: D, side: S, rail: T} = v;
const {bays} = inside;
const settings = inside.settings || {};
const palette = {oak:'#dfbb8d', walnut:'#98613e', ivory:'#f3efde', graphite:'#59616a', sage:'#8ba495'};
const mm = key => Math.round(Number(options[key]) * 10);
const stage = byId('model-stage'), cabinet = byId('cabinet');
const angle = byId('angle'), doors = byId('doors-visible');
const travel=byId('travel');
const pull = byId('pull');
let flat = location.hash === '#front-view';
if (flat) angle.value=0;
const rows = inside.sections || Array(bays).fill(inside);
const widths = rows.map(row => row.width ?? inside.bay);
const editor = byId('editor');
const statusLine = byId('drag-status');
const arabic = document.documentElement.lang === 'ar';
let dirty=false;
editor?.addEventListener('input',()=>{dirty=true;});


function draw() {
  byId("front").setAttribute("aria-pressed",String(flat));
  byId("perspective").setAttribute("aria-pressed",String(!flat));
  cabinet.replaceChildren();
  stage.querySelectorAll('.grip').forEach(node=>node.remove());
  if (pull) pull.disabled = flat || !!doors?.checked;
  const yaw = Number(angle.value), pitch = flat ? 0 : -12;
  const extra = (mm('back_thickness') || 0) + (mm('door_thickness') || 0) + (travel ? mm('door_thickness') + Number(front.settings.track_gap)*10 : 0);
  const reach = pull?.checked && !doors?.checked && !flat ? mm('box_depth')*0.65 : 0;
  const scale = Math.min((stage.clientWidth - 42) / (flat ? W : Math.hypot(W, D + 2*extra + 2*reach)),
    (stage.clientHeight - 46) / (flat ? H : H + 0.21 * (W + D + 2*extra + 2*reach)));
  const px = n => n * scale + 'px';
  cabinet.style.transform = 'rotateX(' + pitch + 'deg) rotateY(' + yaw + 'deg)';
  function panel(kind, x,y,z,w,h,d, color='#dfbb8d') {
    const chosen = ['door','drawer'].includes(kind) ? settings.front_color : settings.body_color;
    const metal = kind === 'rod';
    if (!metal && chosen) color = palette[chosen];
    const node = document.createElement('div');
    node.className = 'panel3d ' + kind;
    node.style.transform = 'translate3d(' + [px(x+w/2-W/2),px(y+h/2-H/2),px(D/2-z-d/2)].join(',') + ')';
    function face(a,b,offset,rotation,shade) {
      const surface = document.createElement('div');
      surface.className = 'surface';
      Object.assign(surface.style, {width:px(a),height:px(b), left:px(-a/2), top:px(-b/2),
        background:shade,transform:rotation+' translateZ('+px(offset/2)+')'});
      if (metal) {
        surface.style.background = 'linear-gradient(#54636b,#fafcff 35%,#8d989f 60%,#374852)';
      } else {
        if (chosen) {
          surface.style.backgroundColor = color;
          surface.style.filter = 'brightness(' + (rotation.includes('Y(0') ? 1 : rotation.includes('X(90') ? 1.09 : 0.76) + ')';
        }
        if (settings.finish === 'wood') surface.style.backgroundImage = 'repeating-linear-gradient(93deg,#66350018,transparent 3px,#ffefce29 6px,transparent 10px)';
        if (settings.finish === 'satin') surface.style.backgroundImage = 'linear-gradient(130deg,transparent 10%,#ffffff55 42%,transparent 62%)';
      }
      node.append(surface);
    }
    face(w,h,d,'rotateY(0deg)',color);
    if (!flat) {
      for (const sign of [-1,1]) {
        face(d,h,w,'rotateY('+90*sign+'deg)',sign===1?'#ac815c':'#bc936d');
        face(w,d,h,'rotateX('+90*sign+'deg)',sign===1?'#f1d6ad':'#886b50');
      }
    }
    cabinet.append(node);
  }
  function grip(i,j,x,y) {
    if (!flat || !editor || doors?.checked) return;
    const horizontal = j < 0;
    const values = horizontal ? [...widths] : [...rows[i].openings];
    const index = horizontal ? i-1 : j;
    const a = values[index], b = values[index+1];
    const axis = horizontal ? 'clientX' : 'clientY';
    const button = document.createElement('button');
    button.type = 'button';
    button.className = horizontal ? 'grip x' : 'grip y';
    button.style.left = stage.clientWidth/2 + (x-W/2)*scale + 'px';
    button.style.top = stage.clientHeight/2 + (y-H/2)*scale + 'px';
    button.setAttribute('aria-label',horizontal ? (arabic?'فاصل ':'Divider ')+i :
      (arabic?'قسم ':'Bay ')+(i+1)+(arabic?' رف ':' shelf ')+(j+1));
    stage.append(button);
    let origin;
    function adjust(distance) {
      let low=1-a, high=b-1;
      if (!horizontal && !j && rows[i].rod)
        low += rows[i].rod + Math.floor(rows[i].diameter/2);
      const delta=Math.min(high,Math.max(low,Math.round(distance)));
      values[index]=a+delta;
      values[index+1]=b-delta;
      button.style.translate=horizontal ? px(delta)+' 0' : '0 '+px(delta);
      statusLine.textContent=values.map(n=>n/10).join(' · ')+' mm';
    }
    function commit() {
      if (dirty) {
        statusLine.textContent=arabic?'اضغط معاينة لتطبيق الحقول المعدّلة أولًا.':'Preview your edited fields before dragging.';
        button.style.translate='none';
        return;
      }
      if (values[index]===a) return;
      if (horizontal) {
        values.forEach((n,k)=>editor.elements['bay_'+(k+1)+'_width'].value=n/10);
      } else {
        editor.elements['bay_'+(i+1)+'_heights'].value=values.slice(0,-1).map(n=>n/10).join(', ');
      }
      editor.action='/rules#front-view';
      editor.requestSubmit(editor.querySelector('[value=preview]'));
    }
    button.onpointerdown=event=>{
      if(!event.isPrimary || event.button!==0) return;
      origin=event[axis];
      button.setPointerCapture(event.pointerId);
    };
    button.onpointermove=event=>{
      if(origin!==undefined && event.isPrimary) adjust((event[axis]-origin)/scale);
    };
    button.onpointerup=event=>{
      if(origin===undefined || !event.isPrimary) return;
      adjust((event[axis]-origin)/scale);
      origin=undefined;
      commit();
    };
    button.onpointercancel=()=>{origin=undefined;adjust(0);};
    button.onkeydown=event=>{
      const sign=(horizontal ? {ArrowLeft:-1,ArrowRight:1} : {ArrowUp:-1,ArrowDown:1})[event.key];
      if(!sign) return;
      event.preventDefault();
      adjust(sign*(event.shiftKey?100:10));
      commit();
    };
  }

  const between = joint==='between';
  for (const x of [0,W-S]) panel('side',x,between?0:T,0,S,between?H:H-2*T,D);
  for (const y of [0,H-T]) panel('rail',between?S:0,y,0,between?W-2*S:W,T,D);
  if (options.back_thickness) {
    const m = mm('back_inset');
    panel('back',m,m,D,W-2*m,H-2*m,mm('back_thickness'),'#a18c76');
  }
  let leftEdge=S;
  for(let i=0;i<bays;i++) {
    const x=leftEdge, B=widths[i];
    leftEdge+=S+B;
    if(i) grip(i,-1,x-S/2,H/2);
    if(i) panel('divider',x-S,T,0,S,H-2*T,D);
    const {drawers, openings, rod, diameter, rod_length} = inside.sections?.[i] || inside;
    if (rod) panel('rod', x+(B-rod_length)/2,T+rod-diameter/2,(D-diameter)/2,rod_length,diameter,diameter);
    let y = T;
    for(const [j,opening] of openings.slice(0,-1).entries()) {
      y += opening;
      panel('shelf',x,y,0,B,T,D);
      grip(i,j,x+B/2,y+T/2);
      y += T;
    }
    for(let j=0;j<drawers;j++) {
      const gap=mm('drawer_gap'), fh=mm('face_height');
      const top=H-T-(j+1)*(fh+gap);
      const wall=mm('wall'), floor=mm('floor'), clearance=mm('slide');
      const depth=mm('box_depth'), height=mm('box_height');
      const left=x+clearance, outer=B-2*clearance;
      const shift=(!flat && pull.checked && !doors?.checked && !j) ? depth*0.65 : 0;
      const base=top+(fh-height-floor)/2, start=T-shift;
      panel('drawer',x+gap,top,-shift,B-2*gap,fh,T,'#557d78');
      if(!flat) {
        for (const side of [left,left+outer-wall])
          panel('box-side',side,base,start,wall,height,depth);
        for (const end of [start,start+depth-wall])
          panel('box-end',left+wall,base,end,outer-2*wall,height,wall);
        panel('bottom',left,base+height,start,outer,floor,depth);
      }
    }
  }
  if (doors?.checked) {
    const count=Number(options.doors), gap=mm('gap'), thick=mm('door_thickness');
    if (front) {
      for(const leaf of front.leaves) {
        let x=leaf.x;
        if(travel) {
          const shift=Number(travel.value)/100;
          const distance=front.leaves[1].x-front.leaves[0].x;
          x+=distance*(leaf.track ? Math.min(shift,0) : Math.max(shift,0));
        }
        const z=-thick-(leaf.track ? thick+Number(front.settings.track_gap)*10 : 0);
        panel('door',x,leaf.top,z,leaf.width,leaf.height,thick,'#c5a479');
      }
      return;
    }
    const width=(W-(count+1)*gap)/count;
    for(let i=0;i<count;i++) panel('door',gap+i*(width+gap),gap,-thick,width,H-2*gap,thick,'#c5a479');
  }
}
byId('front').onclick=()=>{flat=true;angle.value=0;draw();};
byId('perspective').onclick=()=>{flat=false;angle.value=-26;draw();};
angle.oninput=()=>{flat=false;draw();};
if(travel) travel.oninput=()=>{doors.checked=true; draw();};
if(doors) doors.onchange=draw;
if(pull) pull.onchange=draw;
new ResizeObserver(draw).observe(stage);
draw();
