'use strict';
// Original Edvid catalogue and preview controls. Each preview is illustrative; the final video is rendered by Remotion.
const MOTION_PRESETS = [
  ['premium-clean','Empilhada suave'],['premium-editorial','Empilhada editorial'],['premium-fashion','Empilhada leve'],
  ['premium-bold','Empilhada firme'],['premium-marker','Empilhada com realce'],['premium-focus','Empilhada progressiva'],
];
const MOTION_CHOICES = [['none','Nenhuma'],['dissolve','Dissolver'],['fade-black','Passagem pelo preto'],['slide','Deslizar'],['iris','Abertura circular'],['zoom-blur','Zoom com desfoque'],['glitch','Glitch'],['light-leak','Vazamento de luz']];
const HIGHLIGHTS = [['none','Sem destaque'],['color','Cor'],['underline','Sublinhado'],['marker','Marca-texto'],['pop','Pulso'],['outline','Contorno'],['pencil-orange','Lápis oval · laranja'],['pencil-beige','Lápis oval · bege'],['pencil-double-orange','Lápis duplo · laranja'],['pencil-double-beige','Lápis duplo · bege'],['pencil-box-orange','Lápis em caixa · laranja'],['pencil-box-beige','Lápis em caixa · bege']];
const motionDefaults = {transition:'none', durationSec:.3, intensity:.6};
const typographyDefaults = {scale:1, position:.21};
const highlightDefaults = {style:'none',words:[]};

for (const [id,name] of MOTION_PRESETS) {
  STYLE_CATALOG.captions.splice(STYLE_CATALOG.captions.length-1,0,{id,name,demo:id});
  if(id==='premium-marker')ACCENT_USERS.captions.push(id);
  CAP_BUILDERS[id] = host => {
    const sample=document.createElement('div'); sample.className=`motion-caption-sample ${id}`;
    sample.innerHTML='<span class="stack-preview-line">É assim</span><strong class="stack-preview-line">que sua legenda</strong><em class="stack-preview-line">irá aparecer</em>'; 
    host.appendChild(sample);
    return now=>{
      const phase=now%2.4;
      sample.style.opacity=phase<2?Math.min(1,phase/.16):Math.max(0,(2.4-phase)/.4);
      sample.querySelector('strong').style.textDecoration=id==='premium-marker'&&phase>.6?'underline':'';
      sample.querySelector('strong').style.textDecorationColor='var(--hl-accent)';
      [...sample.children].forEach((line,i)=>{line.style.opacity=String(Math.max(0,Math.min(1,(phase-i*.32)/.15)));line.style.translate=`0 ${Math.max(0,1-(phase-i*.32)/.15)*3}px`;});
    };
  };
}
const originalDefaultStyle = defaultStyle;
defaultStyle = function(){return {...originalDefaultStyle(),motion:{...motionDefaults},typography:{...typographyDefaults},highlight:{...highlightDefaults}};};

const motionGroup=document.createElement('div');
motionGroup.className='setup-group motion-pack';
motionGroup.innerHTML=`<div class="group-head"><span class="group-title">Transições de imagem</span><span class="group-note">Nos cortes entre takes</span></div>
  <div class="motion-trans-grid" id="motionCards"></div>
  <div class="motion-controls"><label>Duração <input id="motionDuration" type="range" min=".08" max=".8" step=".02"><output id="motionDurationValue"></output></label>
  <label>Intensidade <input id="motionIntensity" type="range" min="0" max="1" step=".05"><output id="motionIntensityValue"></output></label></div>
  <div class="group-head"><span class="group-title">Destaque de palavras</span></div>
  <div class="motion-controls"><label>Tratamento <select id="motionHighlight"></select></label>
  <label>Palavras importantes <input type="text" id="motionWords" placeholder="Ex.: novidade, coleção, exclusivo"></label></div>
  <p class="motion-help" id="motionHelp"></p>
  <div class="motion-word-demo" id="motionWordDemo">Uma palavra <strong>importante</strong></div>
  <div class="group-head"><span class="group-title">Tamanho e posição da legenda</span></div>
  <div class="motion-controls"><label>Tamanho <input id="motionScale" type="range" min=".6" max="1.5" step=".05"><output id="motionScaleValue"></output></label>
  <label>Distância da base <input id="motionPosition" type="range" min=".08" max=".65" step=".01"><output id="motionPositionValue"></output></label></div>
  <p class="motion-help">Demonstrações de estilo. Salve e peça ao chat para aplicar no vídeo.</p>`;
$('optCaptions').parentElement.after(motionGroup);
const soloGroup=document.createElement('div');
soloGroup.id='soloOutlineGroup';soloGroup.className='setup-group motion-pack';
soloGroup.innerHTML=`<div class="group-head"><span class="group-title">Contorno da palavra grande</span><span class="group-note">Empilhada original</span></div><div class="motion-controls"><label>Cor do risco de lápis <select id="soloOutline"><option value="green">Verde original</option><option value="orange">Laranja</option><option value="beige">Bege</option><option value="matheus">Matheus Auto Center · laranja forte</option><option value="blackout">Blackout · bege intenso</option><option value="rafaela">Rafaela Palskuski · dourado</option></select></label></div><p class="motion-help">A palavra aparece sozinha e grande, com o mesmo risco animado e som de lápis do estilo original.</p><div class="motion-word-demo" style="min-height:100px"><strong id="soloDemoWord" style="position:relative;font-size:38px;font-weight:800;color:white">textura<svg aria-hidden="true" viewBox="0 0 312 150" preserveAspectRatio="none" style="position:absolute;left:-10%;top:-22%;width:120%;height:150%;overflow:visible;pointer-events:none"><path id="soloDemoPath" d="M 30 78 C 26 40,120 20,190 24 C 262 28,300 52,288 82 C 276 114,150 132,78 122 C 28 114,8 92,34 66 C 50 50,96 40,150 42" fill="none" stroke-width="4" stroke-linecap="round" vector-effect="non-scaling-stroke" pathLength="1" stroke-dasharray="1"/></svg></strong></div>`;
motionGroup.before(soloGroup);
$('soloOutline').addEventListener('change',()=>{S.style.soloOutline=$('soloOutline').value;renderSetup();});

for(const [id,name] of HIGHLIGHTS){const option=document.createElement('option');option.value=id;option.textContent=name;$('motionHighlight').append(option);}

function renderMotionControls(){
  if(!S.style)return;
  S.style.motion={...motionDefaults,...S.style.motion};
  S.style.typography={...typographyDefaults,...S.style.typography};
  S.style.highlight={...highlightDefaults,...S.style.highlight};
  const M=S.style.motion,T=S.style.typography,H=S.style.highlight;
  const soloColor={green:'#39E508',orange:'#F07A2B',beige:'#D9BC94',matheus:'#EA3401',blackout:'#C9A477',rafaela:'#D4AF37'}[S.style.soloOutline||'green']||'#39E508';
  $('soloOutlineGroup').style.display=S.style.captions==='stacked'?'block':'none';
  $('soloOutline').value=S.style.soloOutline||'green';
  $('soloDemoPath').setAttribute('stroke',soloColor);
  $('soloDemoPath').setAttribute('stroke-width',['matheus','blackout','rafaela'].includes(S.style.soloOutline)?'5.8':'4');
  capAnims.push(now=>{const p=Math.max(0,Math.min(1,((now%2.6)-.3)/.5));$('soloDemoPath').setAttribute('stroke-dashoffset',String(1-p*p*(3-2*p)));});
  const host=$('motionCards');host.replaceChildren();
  for(const [id,name] of MOTION_CHOICES){
    const card=document.createElement('button');card.type='button';card.className=`motion-card${M.transition===id?' on':''}`;
    card.setAttribute('aria-pressed',String(M.transition===id));card.dataset.transition=id;
    card.innerHTML=`<div class="motion-scene"><div class="motion-scene-a">A</div><div class="motion-scene-b">B</div></div><span>${name}</span>`;
    card.addEventListener('click',()=>{S.style.motion.transition=id;if(id!=='none'){S.style.transition='none';S.style.elements.flashCut=false;}renderSetup();});host.append(card);
    const a=card.querySelector('.motion-scene-a'),b=card.querySelector('.motion-scene-b');
    capAnims.push(now=>{
      const p=Math.max(0,Math.min(1,((now%2.6)-.7)/M.durationSec));
      const peak=Math.sin(Math.PI*p);a.style.cssText='';b.style.cssText='';
      b.style.opacity=String(p);
      if(id==='none')b.style.opacity=String(p>=.5?1:0);
      if(id==='fade-black'){a.style.opacity=String(Math.max(0,1-p*2));b.style.opacity=String(Math.max(0,p*2-1));}
      if(id==='slide'){a.style.translate=`${-p*100}% 0`;b.style.translate=`${(1-p)*100}% 0`;b.style.opacity='1';}
      if(id==='iris'){b.style.opacity='1';b.style.clipPath=`circle(${p*145}% at 50% 50%)`;}
      if(id==='zoom-blur'){a.style.scale=String(1+p*.22*M.intensity);b.style.scale=String(1+(1-p)*.22*M.intensity);a.style.filter=b.style.filter=`blur(${peak*5*M.intensity}px)`;}
      if(id==='glitch'){a.style.translate=`${Math.sin(now*65)*peak*8*M.intensity}px 0`;b.style.filter=`hue-rotate(${peak*70*M.intensity}deg)`;}
      if(id==='light-leak')b.style.boxShadow=`inset 0 0 ${peak*55}px rgba(255,190,95,${peak*M.intensity})`;
    });
  }
  const premium=MOTION_PRESETS.some(([id])=>id===S.style.captions);
  for(const id of ['motionHighlight','motionWords','motionScale','motionPosition'])$(id).disabled=!premium;
  $('motionHelp').textContent=premium?'Deixe as palavras em branco para acompanhar cada palavra falada. Separe as escolhidas por vírgula.':'Destaque, tamanho e posição adicionais estão disponíveis nos seis novos estilos.';
  $('motionDuration').value=M.durationSec;$('motionDurationValue').value=`${Number(M.durationSec).toFixed(2)} s`;
  $('motionIntensity').value=M.intensity;$('motionIntensityValue').value=`${Math.round(M.intensity*100)}%`;
  $('motionIntensity').disabled=!['zoom-blur','glitch','light-leak'].includes(M.transition);
  $('motionHighlight').value=H.style;$('motionWords').value=(H.words||[]).join(', ');
  $('motionScale').value=T.scale;$('motionScaleValue').value=`${Math.round(T.scale*100)}%`;
  $('motionPosition').value=T.position;$('motionPositionValue').value=`${Math.round(T.position*100)}%`;
  if(H.style.startsWith('pencil-'))$('motionHelp').textContent+=' O contorno usa a cor laranja ou bege da opção escolhida.';
  const strong=$('motionWordDemo').querySelector('strong');
  strong.textContent='importante';strong.style.cssText='';const color='var(--hl-accent)';
  if(H.style==='color'||H.style==='pop')strong.style.color=color;
  if(H.style==='marker'){strong.style.background=color;strong.style.color='#101114';}
  if(H.style==='underline')strong.style.borderBottom=`3px solid ${color}`;
  if(H.style==='outline')strong.style.webkitTextStroke=`1px ${color}`;
  if(H.style.startsWith('pencil-')){
    strong.style.position='relative';
    const color=H.style.endsWith('beige')?'#D9BC94':'#F07A2B';
    const oval='M 30 78 C 26 40,120 20,190 24 C 262 28,300 52,288 82 C 276 114,150 132,78 122 C 28 114,8 92,34 66 C 50 50,96 40,150 42';
    const box='M 22 40 Q 122 26,285 31 Q 294 60,288 119 Q 164 128,24 118 Q 16 82,22 40 L 54 36';
    const second='M 22 70 C 40 22,160 16,242 36 C 312 52,295 99,217 119 C 144 141,48 128,24 99';
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
    svg.setAttribute('viewBox','0 0 312 150');svg.setAttribute('preserveAspectRatio','none');svg.setAttribute('aria-hidden','true');
    svg.style.cssText='position:absolute;left:-10%;top:-22%;width:120%;height:150%;overflow:visible;pointer-events:none';
    const paths=[];
    for(const [i,d] of [H.style.includes('box')?box:oval,...(H.style.includes('double')?[second]:[])].entries()){
      const path=document.createElementNS(svg.namespaceURI,'path');
      for(const [k,v] of Object.entries({d,fill:'none',stroke:color,'stroke-width':'2','stroke-linecap':'round','stroke-linejoin':'round','vector-effect':'non-scaling-stroke',pathLength:'1','stroke-dasharray':'1',opacity:i?'.62':'1'}))path.setAttribute(k,v);
      svg.append(path);paths.push(path);
    }
    strong.append(svg);
    capAnims.push(now=>{const p=Math.max(0,Math.min(1,((now%2.4)-.25)/.65));paths.forEach((path,i)=>{const x=Math.max(0,Math.min(1,i?(p-.58)/.42:p/(paths.length>1?.72:1)));path.setAttribute('stroke-dashoffset',String(1-x*x*(3-2*x)));});});
  }
  if(H.style==='pop')capAnims.push(now=>strong.style.scale=String(1+.055*Math.max(0,Math.sin(now*4))));
  $('motionWordDemo').style.fontSize=`${23*T.scale}px`;
  for(const card of $('optCaptions').querySelectorAll('.opt')){const item=MOTION_PRESETS.find(([id])=>id===card.dataset.id);if(item&&!card.querySelector('.opt-name')){const label=document.createElement('div');label.className='opt-name';label.textContent=item[1];card.append(label);card.tabIndex=0;card.setAttribute('role','button');card.setAttribute('aria-label',item[1]);card.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();card.click();}});}}
}
const originalRenderSetup=renderSetup;
renderSetup=function(){originalRenderSetup();if(S.tab==='style')renderMotionControls();};
const originalUpdateSummary=updateSummary;
updateSummary=function(){originalUpdateSummary();$('setupSummary').textContent+=` · transição ${MOTION_CHOICES.find(([id])=>id===S.style.motion?.transition)?.[1]||'Nenhuma'}`;};
for(const [id,group,key] of [['motionDuration','motion','durationSec'],['motionIntensity','motion','intensity'],['motionScale','typography','scale'],['motionPosition','typography','position']]){
  $(id).addEventListener('input',()=>{S.style[group][key]=Number($(id).value);$(id+'Value').value=(id==='motionDuration'?`${Number($(id).value).toFixed(2)} s`:`${Math.round(Number($(id).value)*100)}%`);if(id==='motionScale')$('motionWordDemo').style.fontSize=`${23*Number($(id).value)}px`;});
}
$('motionHighlight').addEventListener('change',()=>{S.style.highlight.style=$('motionHighlight').value;renderSetup();});
$('motionWords').addEventListener('input',()=>{S.style.highlight.words=$('motionWords').value.split(',').map(s=>s.trim()).filter(Boolean).slice(0,50);});
$('styleSetup').addEventListener('click',e=>{const legacy=e.target.closest('.opt');const flash=e.target.closest('.chk');if((legacy?.dataset.group==='transitions'&&legacy.dataset.id!=='none')||(flash?.dataset.id==='flashCut'&&!S.style.elements.flashCut)){S.style.motion={...motionDefaults,...S.style.motion,transition:'none'};}},true);
const originalRenderChips=renderChips;
renderChips=function(){
  originalRenderChips();
  const M=S.editData?.motion;
  if(S.tab!==2||!M||!M.transition||M.transition==='none')return;
  const cuts=(M.at||renderedLayout().slice(1).map(r=>r.out)).filter(Number.isFinite).sort((a,b)=>a-b);
  const trk=el('div','track',insertTracksEl);
  const label=el('div','track-label',trk);const icon=el('span','tl-chip teal',label);icon.innerHTML=ICON.video;icon.title='Transições de imagem';
  const lane=el('div','lane',trk);
  const name=MOTION_CHOICES.find(([id])=>id===M.transition)?.[1]||M.transition;
  cuts.forEach((at,i)=>{
    const half=(M.durationSec||.3)/2;
    const start=Math.max(0,at-half,i?(at+cuts[i-1])/2:0);
    const end=Math.min(S.videoDuration||Infinity,at+half,i+1<cuts.length?(at+cuts[i+1])/2:Infinity);
    const chip=el('div','chip motion-transition',lane);
    chip.style.left=`${start*S.pps}px`;chip.style.width=`${Math.max(10,(end-start)*S.pps)}px`;
    chip.textContent=name;chip.title=`${name} · ${at.toFixed(2)} s · ajuste o estilo na aba Estilo`;
  });
};
renderSetup();

const soundGroup=document.createElement('div');soundGroup.id='soundDesignGroup';soundGroup.className='setup-group motion-pack';
soundGroup.innerHTML=`<div class="group-head"><span class="group-title">Sons da edição</span><span class="group-note">Transições e palavras em destaque</span></div><div class="motion-controls"><label>Conjunto <select id="soundProfile"><option value="matheus">Matheus Auto Center · firme</option><option value="blackout">Blackout · suave</option><option value="rafaela">Rafaela Palskuski · cristalino</option></select></label><label>Presença <select id="soundMode"><option value="off">Sem som</option><option value="discreet">Discreto</option><option value="marked">Marcante</option></select></label><label>Volume <input id="soundVolume" type="range" min="0" max="1" step=".05"><output id="soundVolumeValue"></output></label></div><div class="motion-controls"><label><input id="soundTransitions" type="checkbox"> Sons de transição</label><label><input id="soundHighlights" type="checkbox"> Sons de destaque</label></div><div class="motion-controls"><button type="button" id="hearTransition">Ouvir transição</button><button type="button" id="hearHighlight">Ouvir destaque</button><button type="button" id="hearPencil">Ouvir lápis</button><button type="button" id="stopSound">Parar prévia</button></div><p class="motion-help" id="soundHelp">Escolha um conjunto e ouça antes de salvar. O som final acompanha o contorno e os cortes depois de renderizar o vídeo.</p>`;
motionGroup.after(soundGroup);
let currentSound=null;
const stopSound=()=>{if(currentSound){currentSound.pause();currentSound.currentTime=0;currentSound=null;}};
const soundConfig=()=>S.style.soundDesign||{profile:'blackout',mode:'off',volume:.65,transitions:true,highlights:true};
const soundChanged=()=>{stopSound();S.style.soundDesign={profile:$('soundProfile').value,mode:$('soundMode').value,volume:Number($('soundVolume').value),transitions:$('soundTransitions').checked,highlights:$('soundHighlights').checked};renderSoundControls();};
function renderSoundControls(){
 const c=soundConfig();$('soundProfile').value=c.profile||'blackout';$('soundMode').value=c.mode||'off';$('soundVolume').value=c.volume??.65;$('soundVolumeValue').value=Math.round((c.volume??.65)*100)+'%';$('soundTransitions').checked=c.transitions!==false;$('soundHighlights').checked=c.highlights!==false;
 for(const id of ['hearTransition','hearHighlight','hearPencil'])$(id).disabled=c.mode==='off'||c.volume===0;
 $('soundHelp').textContent=!S.style.soundDesign?'Os sons atuais estão preservados. Escolha Discreto ou Marcante para ativar um conjunto.':c.mode==='off'?'Efeitos sonoros desligados. A voz e a trilha continuam.':'Efeitos curtos e espaçados para não embolar a fala. Salve e renderize para ouvir no vídeo.';
}
for(const id of ['soundProfile','soundMode','soundVolume','soundTransitions','soundHighlights'])$(id).addEventListener('input',soundChanged);
for(const [id,kind] of [['hearTransition','transition'],['hearHighlight','highlight'],['hearPencil','pencil']])$(id).addEventListener('click',()=>{
 stopSound();const c=soundConfig();if(c.mode==='off')return;
 const audition=new Audio('/assets/sound-pack/'+c.profile+'-'+kind+'.wav');currentSound=audition;audition.volume=(c.mode==='marked'?.32:.16)*(c.volume??.65);
 audition.play().catch(error=>{if(currentSound===audition&&error.name!=='AbortError')$('soundHelp').textContent='Não foi possível tocar o som. Confira o áudio do navegador.';});
});
$('stopSound').addEventListener('click',stopSound);
const previousSoundRender=renderSetup;renderSetup=function(){previousSoundRender();if(S.tab==='style')renderSoundControls();else stopSound();};
window.addEventListener('pagehide',stopSound);

renderSetup();
