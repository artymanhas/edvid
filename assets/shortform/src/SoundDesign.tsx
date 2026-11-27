import React from 'react';
import {Audio,Sequence,staticFile,useVideoConfig} from 'remotion';
import editData from '../public/edit-data.json';
import words from '../public/captions.json';
import cues from '../public/caption-cues.json';
import segments from '../public/segments.json';
import {buildSoundEvents,SoundInput,SoundEvent} from './soundPlan';
export const SoundEvents:React.FC<{events:SoundEvent[]}>=({events})=>{
 const {fps,durationInFrames}=useVideoConfig();
 return <>{events.map((e,i)=>{const from=Math.round(e.at*fps);const dur=Math.min(Math.ceil(e.duration*fps),durationInFrames-from);return dur>0?<Sequence key={i} from={from} durationInFrames={dur} layout="none"><Audio src={staticFile('sfx/brandpack/'+e.file)} volume={f=>e.gain*Math.min(1,f/Math.max(1,fps*.008),(dur-f)/Math.max(1,fps*.02))}/></Sequence>:null;})}</>;
};
export const SoundDesign:React.FC=()=>{
 const {fps}=useVideoConfig();
 return <SoundEvents events={buildSoundEvents(editData as SoundInput,words,cues,segments.segments.slice(1).map(s=>s.start),fps)}/>;
};
