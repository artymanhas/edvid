// Compact stacked captions, using the same typographic families as Edvid's original StackedCaptions.
import React, {useMemo} from 'react';
import {AbsoluteFill, useCurrentFrame, useVideoConfig} from 'remotion';
import {loadFont as loadPoppins} from '@remotion/google-fonts/Poppins';
import {loadFont as loadSerif} from '@remotion/google-fonts/PlayfairDisplay';
import {measureText} from '@remotion/layout-utils';
import editData from '../public/edit-data.json';
import captionData from '../public/captions.json';
import {SketchAccent,SKETCH_ACCENTS} from './SketchAccent';

const poppins = loadPoppins('normal', {weights:['400','500','600','700'],subsets:['latin']}).fontFamily;
loadPoppins('italic', {weights:['600','700'],subsets:['latin']});
const serif = loadSerif('italic', {weights:['600'],subsets:['latin']}).fontFamily;
loadPoppins('normal', {weights:['900'],subsets:['latin']});
export const PREMIUM_STYLES = ['premium-clean','premium-editorial','premium-fashion','premium-bold','premium-marker','premium-focus'];
// highlight.font "solo": the selected words take the big-word look of the original Empilhada
// (Poppins Black, white gradient, drop shadow). Absent = previous behaviour.
const SOLO_SCALE = 1.12;
const SOLO_LOOK: React.CSSProperties = {fontWeight:900,fontStyle:'normal',letterSpacing:'-.035em',
  backgroundImage:'linear-gradient(180deg, #ffffff 0%, #ffffff 46%, #cfcfcf 100%)',WebkitBackgroundClip:'text',backgroundClip:'text',
  WebkitTextFillColor:'transparent',textShadow:'none',filter:'drop-shadow(0 4px 7px rgba(0,0,0,.55))'};
type Word = {text:string;startMs:number;endMs:number};
// highlight.fill "accent": those words take the highlight colour instead of the white gradient.
const accentFill=(c:string):React.CSSProperties=>({backgroundImage:`linear-gradient(180deg, ${c} 0%, ${c} 55%, color-mix(in srgb, ${c} 78%, #000) 100%)`});
type Settings = {style?:string;fontSize?:number;fontScale?:number;maxWords?:number;safeWidth?:number;paddingBottom?:number;windows?:{start:number;end:number;paddingBottom:number}[];highlight?:{style?:string;words?:string[];color?:string;font?:'solo';fill?:'accent'};typography?:{scale?:number;position?:number}};
const norm=(s:string)=>s.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^\p{L}\p{N}]/gu,'');
const clamp=(v:number,a:number,b:number)=>Math.max(a,Math.min(b,v));
const rowsOf=(words:Word[])=>{
  const count=Math.min(3,words.length);
  const lengths=Array(count).fill(Math.floor(words.length/count));
  for(let n=0;n<words.length%count;n++)lengths[(n+1)%count]++;
  let offset=0;
  return lengths.map(n=>{const row=words.slice(offset,offset+n);offset+=n;return row;});
};

export const PremiumCaptions:React.FC<{settings?:Settings;words?:Word[]}>=({settings,words:inputWords})=>{
  const frame=useCurrentFrame();
  const {fps,width,height}=useVideoConfig();
  const C=settings || editData.captions as Settings;
  const now=frame*1000/fps;
  const variant=C.style || 'premium-clean';
  const accent=C.highlight?.color || '#ff5200';
  const maxWords=clamp(C.maxWords || 5,1,6);
  const available=Math.min(width*.76,C.safeWidth || width*.76);
  const base=clamp(Math.min(C.fontSize || 72,76)*(C.typography?.scale || 1)*width/1080,14,width*.11);
  const groups=useMemo(()=>{
    const words=(inputWords || captionData as Word[]).filter(w=>w.text.trim()&&Number.isFinite(w.startMs)&&w.endMs>w.startMs);
    const groups:Word[][]=[];let group:Word[]=[];
    for(const word of words){
      const previous=group[group.length-1];
      if(previous&&(group.length>=maxWords||word.startMs-previous.endMs>450||/[.!?]$/.test(previous.text.trim()))){groups.push(group);group=[];}
      group.push(word);
    }
    if(group.length)groups.push(group);
    return groups;
  },[inputWords,maxWords]);
  const current=groups.find((group,i)=>now>=group[0].startMs&&now<group[group.length-1].endMs+Math.min(160,Math.max(0,(groups[i+1]?.[0].startMs ?? Infinity)-group[group.length-1].endMs)));
  if(!current)return null;
  const rows=rowsOf(current);
  const chosen=new Set((C.highlight?.words || []).map(norm));
  const treatment=C.highlight?.style || 'none';
  const soloFont=C.highlight?.font==='solo'&&chosen.size>0;
  const window=C.windows?.find(w=>frame>=Math.round(w.start*fps)+1&&frame<Math.round(w.end*fps)+1);
  const bottom=window?window.paddingBottom:height*(C.typography?.position ?? ((C.paddingBottom || height*.21)/height));
  return <AbsoluteFill style={{pointerEvents:'none',alignItems:'center',justifyContent:'flex-end',paddingBottom:clamp(bottom,height*.08,height*.75)}}>
    <div style={{display:'flex',flexDirection:'column',alignItems:'center',maxWidth:available,textAlign:'center',gap:base*.035,color:'#fff',textShadow:'0 2px 5px rgba(0,0,0,.45)'}}>
      {rows.map((row,ri)=>{
        const keyLine=rows.length===1||ri===1;
        const editorial=variant==='premium-editorial'&&ri===rows.length-1&&row.length===1;
        const family=editorial?serif:poppins;
        const weight=variant==='premium-fashion'?(keyLine?600:400):variant==='premium-bold'?(keyLine?700:600):(keyLine?600:500);
        const italic=editorial||(keyLine&&variant!=='premium-clean'&&variant!=='premium-fashion');
        const requested=base*(keyLine?1:ri===0?.8:.9);
        const text=row.map(w=>w.text.trim()).join(' ');
        const soloText=soloFont?row.filter(w=>chosen.has(norm(w.text))).map(w=>w.text.trim()).join(' '):'';
        // the Black words are wider than the row weight: measure them at 900 and their own scale
        const measured=(soloText
          ?measureText({text:row.filter(w=>!chosen.has(norm(w.text))).map(w=>w.text.trim()).join(' '),fontFamily:family,fontSize:requested,fontWeight:weight}).width
            +measureText({text:soloText,fontFamily:poppins,fontSize:requested*SOLO_SCALE,fontWeight:900}).width+requested*.3
          :measureText({text,fontFamily:family,fontSize:requested,fontWeight:weight}).width)*(italic?1.06:1);
        const size=requested*Math.min(1,available/Math.max(1,measured));
        return <div key={ri} style={{fontFamily:family,fontSize:size,fontWeight:weight,fontStyle:italic?'italic':'normal',lineHeight:1.12,letterSpacing:'-.025em',whiteSpace:'pre-wrap',overflowWrap:'anywhere',maxWidth:available}}>
          {row.map((word,wi)=>{
            const elapsed=now-word.startMs;
            const enter=clamp(elapsed/(variant==='premium-focus'?150:100),0,1);
            const active=now>=word.startMs&&now<word.endMs;
            const selected=active&&(!chosen.size||chosen.has(norm(word.text)));
            const sketch=Object.prototype.hasOwnProperty.call(SKETCH_ACCENTS,treatment);
            const drawSelected=sketch&&(chosen.size?now>=word.startMs&&chosen.has(norm(word.text)):active);
            const kind=selected||drawSelected?treatment:'none';
            const pulse=kind==='pop'?1+.055*Math.sin(Math.PI*clamp(elapsed/180,0,1)):1;
            const marker=kind==='marker';
            const underline=kind==='underline'||(variant==='premium-marker'&&selected);
            const solo=soloFont&&chosen.has(norm(word.text))&&!marker;
            const wordSize=solo?size*SOLO_SCALE:size;
            return <React.Fragment key={word.startMs+'-'+wi}><span style={{display:'inline-block',position:'relative',maxWidth:'100%',opacity:enter,translate:`0 ${(1-enter)*8}px`,scale:String(pulse),
              color:kind==='color'||kind==='pop'?accent:'#fff',background:marker?`color-mix(in srgb, ${accent} 30%, transparent)`:undefined,
              borderRadius:2,WebkitTextStroke:kind==='outline'?`${Math.max(.4,size*.007)}px ${accent}`:undefined,
              textDecorationLine:underline?'underline':undefined,textDecorationColor:accent,textDecorationThickness:size*.035,textUnderlineOffset:'.13em',
              ...(solo?{...SOLO_LOOK,...(C.highlight?.fill==='accent'?accentFill(accent):{}),fontFamily:poppins,fontSize:wordSize}:{})}}>{word.text.trim()}{drawSelected?<SketchAccent kind={kind} progress={clamp((elapsed-20)/Math.min(240,Math.max(90,word.endMs-word.startMs-40)),0,1)} fontSize={wordSize}/>:null}</span>{wi<row.length-1?' ':null}</React.Fragment>;
          })}
        </div>;
      })}
    </div>
  </AbsoluteFill>;
};
