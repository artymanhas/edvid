import manifest from '../public/sfx/brandpack/manifest.json';
export type SoundSettings={profile?:'matheus'|'blackout'|'rafaela';mode?:'off'|'discreet'|'marked';volume?:number;transitions?:boolean;highlights?:boolean};
type Word={text:string;startMs:number;endMs:number};
type Cue={startMs:number;endMs:number;preset:string};
export type SoundInput={durationSec:number;captions?:{enabled?:boolean;style?:string;sfx?:{enabled?:boolean};highlight?:{style?:string;words?:string[]}};motion?:{transition?:string;durationSec?:number;at?:number[]};soundDesign?:SoundSettings};
export type SoundEvent={at:number;file:string;duration:number;gain:number;kind:'transition'|'highlight'|'pencil'};
const norm=(s:string)=>s.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^\p{L}\p{N}]/gu,'');
export const buildSoundEvents=(data:SoundInput,words:Word[],cues:Cue[],cuts:number[],fps:number):SoundEvent[]=>{
 const cfg=data.soundDesign;
 if(!cfg||cfg.mode==='off')return [];
 const profile=manifest[cfg.profile||'blackout'];if(!profile)return [];
 const gain=(cfg.mode==='marked'?.32:.16)*Math.max(0,Math.min(1,cfg.volume??.65));
 if(gain===0)return [];
 const raw:SoundEvent[]=[];
 const add=(at:number,kind:SoundEvent['kind'])=>{const a=profile[kind];if(Number.isFinite(at)&&at>=0&&at<data.durationSec)raw.push({at,kind,file:a.file,duration:Math.min(a.duration,data.durationSec-at),gain});};
 if(cfg.transitions!==false&&data.motion?.transition&&data.motion.transition!=='none'){
  let last=-Infinity;
  [...new Set(data.motion.at??cuts)].sort((a,b)=>a-b).forEach(t=>{if(t<=0||t>=data.durationSec||t-last<1.25)return;last=t;add(Math.max(0,(Math.round(t*fps)+1)/fps-Math.min(.16,(data.motion?.durationSec??.3)/2)),'transition');});
 }
 if(cfg.highlights!==false&&data.captions?.enabled!==false&&data.captions?.sfx?.enabled!==false){
  if(data.captions?.style==='stacked'){
   for(const c of cues)if(c.preset==='SOLO_OUTLINE'||c.preset==='SOLO_BIG')add(Math.round(c.startMs/1000*fps)/fps+(c.preset==='SOLO_OUTLINE'?2/fps:0),c.preset==='SOLO_OUTLINE'?'pencil':'highlight');
  }else if(data.captions?.style?.startsWith('premium-')&&data.captions.highlight?.style&&data.captions.highlight.style!=='none'){
   const chosen=new Set((data.captions.highlight.words||[]).map(norm));const pencil=data.captions.highlight.style.startsWith('pencil-');
   for(const w of words)if(w.text.trim()&&w.endMs>w.startMs&&(!chosen.size||chosen.has(norm(w.text))))add(w.startMs/1000+(pencil?.02:0),pencil?'pencil':'highlight');
  }
 }
 // A word accent takes priority over a transition within 250 ms. Avoid clusters and repeats.
 const prioritized=raw.filter(e=>e.kind!=='transition'||!raw.some(w=>w.kind!=='transition'&&Math.abs(w.at-e.at)<.25));
 const result:SoundEvent[]=[];
 for(const e of prioritized.sort((a,b)=>a.at-b.at))if(!result.length||e.at-result[result.length-1].at>=.75)result.push(e);
 return result;
};
