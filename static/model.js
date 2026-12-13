// All coordinates use the same tenths of a millimetre as the cutting rules.
const byId = id => document.getElementById(id);
const [v, inside, options, joint] = JSON.parse(byId('model-data').textContent);
const {width: W, height: H, depth: D, side: S, rail: T} = v;
const {bay: B, bays} = inside;
const settings = inside.settings || {};
const palette = {oak:'#dfbb8d', walnut:'#98613e', ivory:'#f3efde', graphite:'#59616a', sage:'#8ba495'};
const mm = key => Math.round(Number(options[key]) * 10);
const stage = byId('model-stage'), cabinet = byId('cabinet');
const angle = byId('angle'), doors = byId('doors-visible');
const pull = byId('pull');
let flat = false;

function draw() {
  cabinet.replaceChildren();
  if (pull) pull.disabled = flat || !!doors?.checked;
  const yaw = Number(angle.value), pitch = flat ? 0 : -12;
  const extra = (mm('back_thickness') || 0) + (mm('door_thickness') || 0);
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
  const between = joint==='between';
  for (const x of [0,W-S]) panel('side',x,between?0:T,0,S,between?H:H-2*T,D);
  for (const y of [0,H-T]) panel('rail',between?S:0,y,0,between?W-2*S:W,T,D);
  if (options.back_thickness) {
    const m = mm('back_inset');
    panel('back',m,m,D,W-2*m,H-2*m,mm('back_thickness'),'#a18c76');
  }
  for(let i=0;i<bays;i++) {
    const x = S+i*(S+B);
    if(i) panel('divider',x-S,T,0,S,H-2*T,D);
    const {drawers, openings, rod, diameter, rod_length} = inside.sections?.[i] || inside;
    if (rod) panel('rod', x+(B-rod_length)/2,T+rod-diameter/2,(D-diameter)/2,rod_length,diameter,diameter);
    let y = T;
    for(const opening of openings.slice(0,-1)) {
      y += opening;
      panel('shelf',x,y,0,B,T,D);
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
    const width=(W-(count+1)*gap)/count;
    for(let i=0;i<count;i++) panel('door',gap+i*(width+gap),gap,-thick,width,H-2*gap,thick,'#c5a479');
  }
}
byId('front').onclick=()=>{flat=true;angle.value=0;draw();};
byId('perspective').onclick=()=>{flat=false;angle.value=-26;draw();};
angle.oninput=()=>{flat=false;draw();};
if(doors) doors.onchange=draw;
if(pull) pull.onchange=draw;
new ResizeObserver(draw).observe(stage);
draw();
