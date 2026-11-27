import React from 'react';

export const SKETCH_ACCENTS = {
  'pencil-orange': {shape:'oval',color:'#F07A2B'},
  'pencil-beige': {shape:'oval',color:'#D9BC94'},
  'pencil-double-orange': {shape:'double',color:'#F07A2B'},
  'pencil-double-beige': {shape:'double',color:'#D9BC94'},
  'pencil-box-orange': {shape:'box',color:'#F07A2B'},
  'pencil-box-beige': {shape:'box',color:'#D9BC94'},
} as const;
const OVAL='M 30 78 C 26 40,120 20,190 24 C 262 28,300 52,288 82 C 276 114,150 132,78 122 C 28 114,8 92,34 66 C 50 50,96 40,150 42';
const SECOND='M 22 70 C 40 22,160 16,242 36 C 312 52,295 99,217 119 C 144 141,48 128,24 99';
const BOX='M 22 40 Q 122 26,285 31 Q 294 60,288 119 Q 164 128,24 118 Q 16 82,22 40 L 54 36';

export const SketchAccent:React.FC<{kind:string;progress:number;fontSize?:number}>=({kind,progress,fontSize=72})=>{
  const config=SKETCH_ACCENTS[kind as keyof typeof SKETCH_ACCENTS];
  if(!config)return null;
  const p=Math.max(0,Math.min(1,progress));
  const ease=(t:number)=>t*t*(3-2*t);
  const second=config.shape==='double';
  const first=ease(Math.min(1,p/(second ? .72 : 1)));
  const follow=ease(Math.max(0,Math.min(1,(p-.58)/.42)));
  const common={fill:'none',stroke:config.color,strokeWidth:Math.max(2,fontSize*.036),strokeLinecap:'round' as const,strokeLinejoin:'round' as const,vectorEffect:'non-scaling-stroke' as const,pathLength:1,strokeDasharray:1};
  return <svg aria-hidden="true" viewBox="0 0 312 150" preserveAspectRatio="none" style={{position:'absolute',left:'-10%',top:'-22%',width:'120%',height:'150%',overflow:'visible',pointerEvents:'none'}}>
    <path {...common} d={config.shape==='box'?BOX:OVAL} strokeDashoffset={1-first}/>
    {second?<path {...common} d={SECOND} strokeDashoffset={1-follow} opacity={.62}/>:null}
  </svg>;
};
