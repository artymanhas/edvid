// Original implementation: deterministic transitions around an approved cut.
// The outgoing/incoming pictures hold at their cut edges; audio and duration stay on the approved timeline.
//
// 2026-11-25 — pacote "capcut": +24 transições (chicote com desfoque de movimento, flash, giro,
// zoom através, RGB split, tremida, cortinas, portas, persiana, estica...) e TRANSIÇÃO POR CORTE:
//   motion.transition  = um nome, OU uma lista que vai alternando corte a corte
//   motion.cuts        = [{at, transition, durationSec?, intensity?}]  (manda sobre o resto)
// Sem motion.cuts o comportamento antigo continua idêntico (mesma transição em todo corte).
import React from 'react';
import {AbsoluteFill, Freeze, useCurrentFrame, useVideoConfig} from 'remotion';
import {DynamicVideo} from './Main';
import editData from '../public/edit-data.json';
import segments from '../public/segments.json';

export const MOTION_TRANSITIONS = [
  'none','dissolve','fade-black','slide','iris','zoom-blur','glitch','light-leak',
  // pacote capcut
  'whip-left','whip-right','whip-up','whip-down','push-left','push-right','push-up',
  'flash','dip-white','spin','spin-zoom','zoom-in','zoom-out','rgb-split','shake',
  'wipe-left','wipe-right','wipe-up','wipe-diagonal','doors','blinds','stretch','blur-dissolve','circle-close',
];
const clamp = (n:number,a:number,b:number) => Math.max(a,Math.min(b,n));
type Cut = {at:number;transition:string;durationSec?:number;intensity?:number};
type Motion = {transition?:string|string[];durationSec?:number;intensity?:number;at?:number[];cuts?:Cut[]};

// Desfoque de movimento direcional (CSS blur só faz o redondo): SVG feGaussianBlur "x y".
const MotionBlur:React.FC<{id:string;x:number;y:number}> = ({id,x,y}) =>
  <svg width={0} height={0} style={{position:'absolute'}}><filter id={id} x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation={`${x.toFixed(1)} ${y.toFixed(1)}`}/></filter></svg>;

export const MotionTransitions: React.FC<{settings?:Motion; cutTimes?:number[]; Picture?:React.ComponentType<{muted?:boolean}>}> = ({settings,cutTimes,Picture=DynamicVideo}) => {
  const f = useCurrentFrame();
  const {fps,width,height,durationInFrames} = useVideoConfig();
  const motion = settings || (editData as {motion?:Motion}).motion;
  if (!motion) return null;
  const dur = durationInFrames/fps;
  // lista de cortes com a transição de cada um
  let list:Cut[];
  if (motion.cuts?.length) list = motion.cuts.filter(c=>c.transition&&c.transition!=='none');
  else {
    const kinds = Array.isArray(motion.transition)?motion.transition:[motion.transition||'none'];
    if (kinds.every(k=>k==='none')) return null;
    const times = cutTimes ?? motion.at ?? segments.segments.slice(1).map(s=>s.start);
    list = times.map((at,i)=>({at,transition:kinds[i%kinds.length]}));
  }
  const cuts = list.filter(c=>Number.isFinite(c.at)&&c.at>0&&c.at<dur&&MOTION_TRANSITIONS.includes(c.transition)&&c.transition!=='none')
    .map(c=>({...c,frame:Math.round(c.at*fps)+1})).sort((a,b)=>a.frame-b.frame);
  let selected:{c:typeof cuts[number];start:number;end:number}|undefined;
  cuts.forEach((c,i)=>{
    const half = Math.max(1,Math.round(clamp(c.durationSec ?? motion.durationSec ?? .3,.08,.8)*fps/2));
    const start = Math.max(0,c.frame-half,i?Math.ceil((cuts[i-1].frame+c.frame)/2):0);
    const end = Math.min(durationInFrames,c.frame+half,i+1<cuts.length?Math.floor((c.frame+cuts[i+1].frame)/2):durationInFrames);
    if(f>=start&&f<end) selected={c,start,end};
  });
  if (!selected) return null;
  const {c,start,end}=selected;
  const kind=c.transition;
  const cut=c.frame;
  const p=clamp((f-start)/Math.max(1,end-start-1),0,1);
  const eased=p*p*(3-2*p);
  const peak=Math.sin(Math.PI*p);
  const intensity=clamp(c.intensity ?? motion.intensity ?? .6,0,1);
  const fromFrame=clamp(Math.min(f,cut-1),0,durationInFrames-1);
  const toFrame=clamp(Math.max(f,cut),0,durationInFrames-1);
  const out = f < cut; // metade de saída?
  const cutP = clamp((f-start)/Math.max(1,cut-start),0,1);      // 0→1 até o corte
  const inP = clamp((f-cut)/Math.max(1,end-cut-1),0,1);          // 0→1 depois do corte
  const expoIn=(t:number)=>t*t*t, expoOut=(t:number)=>1-Math.pow(1-t,3);
  let from:React.CSSProperties={};
  let to:React.CSSProperties={opacity:eased};
  let overlay:React.ReactNode=null;
  let blur:React.ReactNode=null;
  const blurId=`mb${f}`;

  if(kind==='slide') { from={translate:`${-eased*width}px 0`}; to={translate:`${(1-eased)*width}px 0`}; }
  if(kind==='iris') to={clipPath:`circle(${eased*Math.hypot(width,height)/2}px at 50% 50%)`};
  if(kind==='zoom-blur') {
    from={scale:String(1+eased*.22*intensity),filter:`blur(${peak*16*intensity}px)`};
    to={opacity:eased,scale:String(1+(1-eased)*.22*intensity),filter:`blur(${peak*16*intensity}px)`};
  }
  if(kind==='glitch') {
    const shift=((f%3)-1)*width*.035*peak*intensity;
    from={translate:`${shift}px 0`,filter:`hue-rotate(${Math.round(peak*35*intensity)}deg)`};
    to={opacity:eased,translate:`${-shift}px 0`};
  }
  if(kind==='fade-black') {from={opacity:p<.5?1-p*2:0};to={opacity:p<.5?0:(p-.5)*2};}

  // ---- chicote (whip pan): rastro de desfoque de movimento + deslize curto. A imagem fica
  // ampliada o bastante pra o deslize NUNCA mostrar borda preta (deslize ≤ sobra do zoom).
  if(kind.startsWith('whip-')){
    const h=kind==='whip-left'||kind==='whip-right';
    const sign=kind==='whip-left'||kind==='whip-up'?-1:1;
    const sc=1.22+.08*intensity;
    const span=(h?width:height)*(sc-1)/2*.95;
    const bl=peak*60*(.4+intensity);
    blur=<MotionBlur id={blurId} x={h?bl:0} y={h?0:bl}/>;
    const o=expoIn(cutP)*span*sign, i=(1-expoOut(inP))*-span*sign;
    from={translate:h?`${o}px 0`:`0 ${o}px`,filter:`url(#${blurId})`,opacity:out?1:0,scale:String(sc)};
    to={translate:h?`${i}px 0`:`0 ${i}px`,filter:`url(#${blurId})`,opacity:out?0:1,scale:String(sc)};
  }
  // ---- empurra: as duas imagens andam juntas (com leve desfoque)
  if(kind.startsWith('push-')){
    const h=kind!=='push-up';
    const sign=kind==='push-left'||kind==='push-up'?-1:1;
    const span=h?width:height;
    const e=eased;
    const bl=peak*30*intensity;
    blur=<MotionBlur id={blurId} x={h?bl:0} y={h?0:bl}/>;
    from={translate:h?`${e*span*sign}px 0`:`0 ${e*span*sign}px`,filter:`url(#${blurId})`};
    to={translate:h?`${(e-1)*span*sign}px 0`:`0 ${(e-1)*span*sign}px`,filter:`url(#${blurId})`,opacity:1};
  }
  // ---- flash branco seco no corte (o clássico do CapCut)
  if(kind==='flash'){
    from={opacity:out?1:0}; to={opacity:out?0:1};
    const k=out?expoIn(cutP):1-expoOut(inP);
    overlay=<AbsoluteFill style={{background:'#fff',opacity:clamp(k*(.55+.45*intensity),0,1)}}/>;
  }
  // ---- mergulho no branco (mais suave/longo que o flash)
  if(kind==='dip-white'){
    from={opacity:p<.5?1:0}; to={opacity:p<.5?0:1};
    overlay=<AbsoluteFill style={{background:'#fff',opacity:peak*(.7+.3*intensity)}}/>;
  }
  // ---- giro (com ou sem zoom)
  if(kind==='spin'||kind==='spin-zoom'){
    const ang=(out?expoIn(cutP):-(1-expoOut(inP)))*(120+120*intensity);
    const sc=kind==='spin-zoom'?1.9+peak*.6*intensity:2.1; // girando, só um zoom grande esconde os cantos
    blur=<MotionBlur id={blurId} x={peak*14*intensity} y={peak*14*intensity}/>;
    from={rotate:`${ang}deg`,scale:String(sc),opacity:out?1:0,filter:`url(#${blurId})`};
    to={rotate:`${ang}deg`,scale:String(sc),opacity:out?0:1,filter:`url(#${blurId})`};
  }
  // ---- zoom através: a saída mergulha (amplia) e a entrada chega ampliada e assenta.
  // zoom-out: a entrada vem de MUITO perto e recua até o normal. Nunca abaixo de 1 (sem borda).
  if(kind==='zoom-in'||kind==='zoom-out'){
    const zin=kind==='zoom-in';
    const a=out?expoIn(cutP):1-expoOut(inP);
    const sOut=zin?1+a*(1.2+intensity):1+a*.25;
    const sIn=zin?1+a*.45:1+a*(1.2+intensity);
    from={scale:String(sOut),filter:`blur(${a*18*intensity}px)`,opacity:out?1:0};
    to={scale:String(sIn),filter:`blur(${a*18*intensity}px)`,opacity:out?0:1};
  }
  // ---- RGB split (aberração cromática) + leve tremida
  if(kind==='rgb-split'){
    const d=peak*width*.03*intensity;
    const sh=((f*7)%5-2)*peak*6*intensity;
    const show=out?fromFrame:toFrame;
    return <AbsoluteFill style={{overflow:'hidden',background:'#000',pointerEvents:'none'}}>
      <AbsoluteFill style={{translate:`${sh}px 0`}}><Freeze frame={show}><Picture muted/></Freeze></AbsoluteFill>
      <AbsoluteFill style={{translate:`${-d+sh}px 0`,mixBlendMode:'screen',opacity:.85,filter:'url(#rOnly)'}}><Freeze frame={show}><Picture muted/></Freeze></AbsoluteFill>
      <AbsoluteFill style={{translate:`${d+sh}px 0`,mixBlendMode:'screen',opacity:.85,filter:'url(#bOnly)'}}><Freeze frame={show}><Picture muted/></Freeze></AbsoluteFill>
      <svg width={0} height={0} style={{position:'absolute'}}>
        <filter id="rOnly"><feColorMatrix type="matrix" values="1 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 1 0"/></filter>
        <filter id="bOnly"><feColorMatrix type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 1 0 0  0 0 0 1 0"/></filter>
      </svg>
    </AbsoluteFill>;
  }
  // ---- tremida no corte (impacto)
  if(kind==='shake'){
    const amp=peak*width*.025*(.5+intensity);
    const sx=Math.sin(f*2.3)*amp, sy=Math.cos(f*3.1)*amp*.7;
    const t={translate:`${sx}px ${sy}px`,scale:String(1.06+peak*.04)};
    from={...t,opacity:out?1:0}; to={...t,opacity:out?0:1};
  }
  // ---- cortinas (wipe) com borda macia
  if(kind.startsWith('wipe-')){
    const e=eased*100, soft=6;
    const dir=kind==='wipe-left'?'to left':kind==='wipe-right'?'to right':kind==='wipe-up'?'to top':'135deg';
    const mask=`linear-gradient(${dir}, #000 ${Math.max(0,e-soft)}%, transparent ${Math.min(100,e+soft)}%)`;
    to={WebkitMaskImage:mask,maskImage:mask} as React.CSSProperties;
  }
  // ---- portas: a imagem nova abre do meio
  if(kind==='doors'){
    const w=eased*50;
    to={clipPath:`inset(0 ${50-w}% 0 ${50-w}%)`};
    from={scale:String(1+eased*.08)};
  }
  // ---- persiana: 8 faixas abrindo
  if(kind==='blinds'){
    const n=8, h=100/n, k=eased*h;
    const poly=Array.from({length:n},(_,i)=>`inset(${i*h}% 0 ${100-(i*h+k)}% 0)`);
    // clipPath não soma vários insets; usamos máscara em faixas
    const stops=Array.from({length:n},(_,i)=>`#000 ${i*h}%, #000 ${i*h+k}%, transparent ${i*h+k}%, transparent ${(i+1)*h}%`).join(',');
    void poly;
    const mask=`linear-gradient(to bottom, ${stops})`;
    to={WebkitMaskImage:mask,maskImage:mask} as React.CSSProperties;
  }
  // ---- estica: a imagem estica na horizontal e volta
  if(kind==='stretch'){
    const a=out?expoIn(cutP):1-expoOut(inP);
    const sx=1+a*(1.5+intensity*2);
    from={scale:`${sx} ${1+a*.06}`,opacity:out?1:0,filter:`blur(${a*8}px)`};
    to={scale:`${sx} ${1+a*.06}`,opacity:out?0:1,filter:`blur(${a*8}px)`};
  }
  // ---- dissolve com desfoque (o "blur" do CapCut)
  if(kind==='blur-dissolve'){
    from={filter:`blur(${peak*24*intensity}px)`};
    to={opacity:eased,filter:`blur(${peak*24*intensity}px)`};
  }
  // ---- círculo fechando na saída e a nova aparece
  if(kind==='circle-close'){
    const r=(1-expoIn(cutP))*Math.hypot(width,height)/2;
    from={clipPath:`circle(${out?r:0}px at 50% 45%)`};
    to={opacity:out?0:1,scale:String(1+(1-expoOut(inP))*.1)};
  }

  return <AbsoluteFill style={{overflow:'hidden',background:'#000',pointerEvents:'none'}}>
    {blur}
    <AbsoluteFill style={from}><Freeze frame={fromFrame}><Picture muted /></Freeze></AbsoluteFill>
    <AbsoluteFill style={to}><Freeze frame={toFrame}><Picture muted /></Freeze></AbsoluteFill>
    {kind==='light-leak'?<AbsoluteFill style={{opacity:peak*.65*intensity,background:`radial-gradient(ellipse at ${p*100}% 40%, #fff3b0, #ff6a28 35%, transparent 75%)`,mixBlendMode:'screen'}}/>:null}
    {overlay}
  </AbsoluteFill>;
};
