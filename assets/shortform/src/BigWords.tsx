// Palavra GIGANTE na tela (o texto-efeito do CapCut): 1–3 palavras ocupando a largura,
// entrando com soco de escala, letra por letra, de baixo pra cima ou "carimbo".
// edit-data.json → bigWords: [{
//   text, start, end,                     // segundos
//   anim?: 'slam'|'pop'|'letters'|'rise'|'stamp'   (padrão slam)
//   font?: 'poppins'|'serif'|'script'     (Poppins 900 itálico | Playfair 900 itálico | Great Vibes)
//   color?: 'white'|'accent'|'#hex'       (white = degradê branco igual à palavra grande da legenda)
//   y?: 0..1 (centro vertical; padrão .40 — acima da legenda empilhada)
//   size?: px (padrão: cabe na largura segura de 940px, até 260px)
//   outline?: '#hex' (contorno), shadow?: boolean (padrão true)
// }]
// Ordem de camada: acima do vídeo/transições, abaixo da legenda.
import React from 'react';
import {AbsoluteFill, Easing, interpolate, Sequence, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {loadFont as loadPoppins} from '@remotion/google-fonts/Poppins';
import {loadFont as loadPlayfair} from '@remotion/google-fonts/PlayfairDisplay';
import {loadFont as loadGreatVibes} from '@remotion/google-fonts/GreatVibes';
import editData from '../public/edit-data.json';

const POPPINS = loadPoppins('italic', {weights: ['900']}).fontFamily;
const PLAYFAIR = loadPlayfair('italic', {weights: ['900']}).fontFamily;
const SCRIPT = loadGreatVibes('normal', {weights: ['400']}).fontFamily;

export type BigWord = {
  text: string; start: number; end: number;
  anim?: 'slam' | 'pop' | 'letters' | 'rise' | 'stamp';
  font?: 'poppins' | 'serif' | 'script';
  color?: string; y?: number; size?: number; outline?: string; shadow?: boolean;
};

const WHITE_GRAD: React.CSSProperties = {
  backgroundImage: 'linear-gradient(180deg, #ffffff 0%, #ffffff 46%, #d6d6d6 100%)',
  WebkitBackgroundClip: 'text', backgroundClip: 'text',
  WebkitTextFillColor: 'transparent', color: 'transparent',
};
const GOLD_GRAD: React.CSSProperties = {
  backgroundImage: 'linear-gradient(180deg, #f6e3a8 0%, #d9b45a 50%, #a8802f 100%)',
  WebkitBackgroundClip: 'text', backgroundClip: 'text',
  WebkitTextFillColor: 'transparent', color: 'transparent',
};

const fitSize = (text: string, font: string, max = 260, safe = 940) => {
  // largura média por caractere (em fração do corpo), medida a olho por fonte
  const per = font === 'script' ? 0.40 : font === 'serif' ? 0.56 : 0.60; // medido no render de 25/11
  const longest = Math.max(...text.split('\n').map((l) => l.length), 1);
  return Math.min(max, Math.floor(safe / (longest * per)));
};

const Word: React.FC<{w: BigWord; total: number}> = ({w, total}) => {
  const f = useCurrentFrame();
  const {fps, height} = useVideoConfig();
  const anim = w.anim ?? 'slam';
  const fontKey = w.font ?? 'poppins';
  const family = fontKey === 'serif' ? PLAYFAIR : fontKey === 'script' ? SCRIPT : POPPINS;
  const size = w.size ?? fitSize(w.text, fontKey);
  const accent = (editData as {captions?: {accent?: string}}).captions?.accent ?? '#e3aaa3';
  const color = w.color ?? 'white';
  const fill: React.CSSProperties =
    color === 'white' ? WHITE_GRAD : color === 'gold' ? GOLD_GRAD : {color: color === 'accent' ? accent : color};
  const shadow = w.shadow === false ? undefined : 'drop-shadow(0 10px 22px rgba(0,0,0,.55)) drop-shadow(0 2px 4px rgba(0,0,0,.45))';
  const outro = interpolate(f, [total - Math.round(fps * 0.16), total], [1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});

  let scale = 1, ty = 0, rot = 0, opacity = outro, blur = 0;
  if (anim === 'slam') {
    // entra grande e "bate" no lugar
    const s = spring({frame: f, fps, config: {damping: 11, stiffness: 220, mass: 0.6}});
    scale = interpolate(s, [0, 1], [2.4, 1]);
    blur = interpolate(f, [0, 4], [10, 0], {extrapolateRight: 'clamp'});
    opacity = Math.min(outro, interpolate(f, [0, 2], [0, 1], {extrapolateRight: 'clamp'}));
  } else if (anim === 'pop') {
    const s = spring({frame: f, fps, config: {damping: 8, stiffness: 260, mass: 0.5}});
    scale = s;
  } else if (anim === 'rise') {
    const e = interpolate(f, [0, Math.round(fps * 0.28)], [0, 1], {extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic)});
    ty = (1 - e) * 120; opacity = Math.min(outro, e);
  } else if (anim === 'stamp') {
    const s = spring({frame: f, fps, config: {damping: 14, stiffness: 300, mass: 0.7}});
    scale = interpolate(s, [0, 1], [1.6, 1]); rot = interpolate(s, [0, 1], [-9, -4]);
    opacity = Math.min(outro, interpolate(f, [0, 2], [0, 1], {extrapolateRight: 'clamp'}));
  }

  const style: React.CSSProperties = {
    fontFamily: family, fontWeight: fontKey === 'script' ? 400 : 900, fontStyle: fontKey === 'script' ? 'normal' : 'italic',
    fontSize: size, lineHeight: 0.98, letterSpacing: fontKey === 'poppins' ? '-0.02em' : 0, textAlign: 'center',
    whiteSpace: 'pre', paddingBottom: '0.08em', ...fill,
    WebkitTextStroke: w.outline ? `4px ${w.outline}` : undefined,
  };
  const letters = anim === 'letters';
  return (
    <AbsoluteFill style={{alignItems: 'center', justifyContent: 'flex-start', pointerEvents: 'none'}}>
      <div style={{
        position: 'absolute', top: (w.y ?? 0.4) * height, transform: `translateY(-50%) translateY(${ty}px) scale(${scale}) rotate(${rot}deg)`,
        opacity, filter: [shadow, blur ? `blur(${blur}px)` : ''].filter(Boolean).join(' ') || undefined,
      }}>
        {letters ? (
          <div style={{display: 'flex', justifyContent: 'center'}}>
            {[...w.text].map((ch, i) => {
              if (ch === ' ') return <span key={i} style={{display: 'inline-block', width: size * 0.3}} />;
              const d = i * 1.2;                                   // 1,2 frame entre letras
              const s = spring({frame: f - d, fps, config: {damping: 13, stiffness: 320, mass: 0.45}});
              return <span key={i} style={{...style, display: 'inline-block', transform: `translateY(${(1 - s) * 70}px)`, opacity: Math.min(1, Math.max(0, (f - d) / 2))}}>{ch}</span>;
            })}
          </div>
        ) : <div style={style}>{w.text}</div>}
      </div>
    </AbsoluteFill>
  );
};

// ---------------------------------------------------------------- extras do pacote capcut
// swatchGroups: [{end, y?, items:[{at, color, label}]}] — bolinhas de cor que estouram na hora de cada cor falada
// arrows:       [{start, end, dir:'down'|'up', y?, label?}] — seta pulsando ("toque aqui embaixo" / "link na bio")
// bursts:       [{at, y?, x?, color?}] — explosão de brilhos (preço, revelação)
type Swatch = {at: number; color: string; label: string};
type SwatchGroup = {end: number; y?: number; items: Swatch[]};
type Arrow = {start: number; end: number; dir?: 'down' | 'up'; y?: number; label?: string};
type Burst = {at: number; y?: number; x?: number; color?: string};

const SwatchRow: React.FC<{g: SwatchGroup}> = ({g}) => {
  const f = useCurrentFrame();
  const {fps, width, height} = useVideoConfig();
  const n = g.items.length;
  const D = 150, gap = 70;
  const total = n * D + (n - 1) * gap;
  const endF = Math.round(g.end * fps);
  const out = interpolate(f, [endF - 6, endF], [1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  return <AbsoluteFill style={{pointerEvents: 'none', opacity: out}}>
    {g.items.map((it, i) => {
      const a = Math.round(it.at * fps);
      const s = spring({frame: f - a, fps, config: {damping: 9, stiffness: 240, mass: 0.5}});
      if (f < a) return null;
      const x = (width - total) / 2 + i * (D + gap);
      return <div key={i} style={{position: 'absolute', left: x, top: (g.y ?? 0.3) * height, width: D, textAlign: 'center',
        transform: `scale(${s}) translateY(${(1 - s) * 40}px)`}}>
        <div style={{width: D, height: D, borderRadius: '50%', background: it.color,
          boxShadow: '0 0 0 7px rgba(255,255,255,.95), 0 14px 30px rgba(0,0,0,.45), inset 0 -18px 30px rgba(0,0,0,.25), inset 0 12px 20px rgba(255,255,255,.18)'}} />
        <div style={{marginTop: 22, fontFamily: POPPINS, fontWeight: 900, fontStyle: 'italic', fontSize: 40, ...WHITE_GRAD,
          filter: 'drop-shadow(0 4px 10px rgba(0,0,0,.6))', whiteSpace: 'nowrap', marginLeft: -40, marginRight: -40}}>{it.label}</div>
      </div>;
    })}
  </AbsoluteFill>;
};

const ArrowEl: React.FC<{a: Arrow; total: number}> = ({a, total}) => {
  const f = useCurrentFrame();
  const {fps, height} = useVideoConfig();
  const inn = spring({frame: f, fps, config: {damping: 12, stiffness: 200}});
  const out = interpolate(f, [total - 6, total], [1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const down = (a.dir ?? 'down') === 'down';
  const bob = Math.sin((f / fps) * Math.PI * 3.2) * 22;
  const chev = (k: number) => {
    const ph = ((f / fps) * 2.4 - k * 0.22) % 1;
    const op = Math.max(0.15, 1 - Math.abs(ph - 0.5) * 2);
    return <svg key={k} width={130} height={70} viewBox="0 0 130 70" style={{display: 'block', margin: '-14px auto', opacity: op,
      transform: down ? undefined : 'rotate(180deg)', filter: 'drop-shadow(0 6px 10px rgba(0,0,0,.55))'}}>
      <polyline points="12,12 65,58 118,12" fill="none" stroke="url(#gArr)" strokeWidth={15} strokeLinecap="round" strokeLinejoin="round" />
      <defs><linearGradient id="gArr" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#fff6dc" /><stop offset="1" stopColor="#d9b45a" /></linearGradient></defs>
    </svg>;
  };
  const chevs = [0, 1, 2].map(chev);
  return <AbsoluteFill style={{pointerEvents: 'none', alignItems: 'center'}}>
    <div style={{position: 'absolute', top: (a.y ?? 0.74) * height, transform: `translateY(-50%) translateY(${down ? bob : -bob}px) scale(${inn})`,
      opacity: out, textAlign: 'center'}}>
      {!down ? chevs : null}
      {a.label ? <div style={{fontFamily: POPPINS, fontWeight: 900, fontStyle: 'italic', fontSize: 64, ...GOLD_GRAD, padding: '10px 0',
        filter: 'drop-shadow(0 6px 14px rgba(0,0,0,.65))', whiteSpace: 'nowrap'}}>{a.label}</div> : null}
      {down ? chevs : null}
    </div>
  </AbsoluteFill>;
};

const BurstEl: React.FC<{b: Burst}> = ({b}) => {
  const f = useCurrentFrame();
  const {fps, width, height} = useVideoConfig();
  const t = f / fps;
  const N = 28;
  const cx = (b.x ?? 0.5) * width, cy = (b.y ?? 0.76) * height;
  return <AbsoluteFill style={{pointerEvents: 'none'}}>
    {Array.from({length: N}, (_, i) => {
      const ang = (i / N) * Math.PI * 2 + (i % 3) * 0.37;
      const sp = 520 + ((i * 97) % 380);                       // px/s determinístico
      const r = sp * t * (1 - t * 0.55);
      const x = cx + Math.cos(ang) * r, y = cy + Math.sin(ang) * r * 0.8 + 260 * t * t;
      const sz = 10 + ((i * 53) % 14);
      const op = Math.max(0, 1 - t / 0.9);
      const star = i % 4 === 0;
      return <div key={i} style={{position: 'absolute', left: x - sz / 2, top: y - sz / 2, width: sz, height: sz, opacity: op,
        background: b.color ?? (i % 2 ? '#f6dc9c' : '#ffffff'), borderRadius: star ? 2 : '50%',
        transform: star ? `rotate(${45 + t * 400}deg)` : undefined, boxShadow: '0 0 12px rgba(255,220,140,.9)'}} />;
    })}
  </AbsoluteFill>;
};

export const BigWords: React.FC = () => {
  const {fps} = useVideoConfig();
  const d = editData as {bigWords?: BigWord[]; swatchGroups?: SwatchGroup[]; arrows?: Arrow[]; bursts?: Burst[]};
  const items = (d.bigWords ?? []).filter((w) => w.text && w.end > w.start);
  const F = (s: number) => Math.round(s * fps);
  return <>
    {items.map((w, i) => {
      const dur = Math.max(1, Math.round((w.end - w.start) * fps));
      return <Sequence key={'w' + i} from={F(w.start)} durationInFrames={dur} layout="none"><Word w={w} total={dur} /></Sequence>;
    })}
    {(d.swatchGroups ?? []).map((g, i) => {
      const a = Math.min(...g.items.map((it) => it.at));
      return <Sequence key={'s' + i} from={0} durationInFrames={Math.max(1, F(g.end) + 1)} layout="none">{F(a) >= 0 ? <SwatchRow g={g} /> : null}</Sequence>;
    })}
    {(d.arrows ?? []).map((a, i) => {
      const dur = Math.max(1, F(a.end) - F(a.start));
      return <Sequence key={'a' + i} from={F(a.start)} durationInFrames={dur} layout="none"><ArrowEl a={a} total={dur} /></Sequence>;
    })}
    {(d.bursts ?? []).map((b, i) => (
      <Sequence key={'b' + i} from={F(b.at)} durationInFrames={Math.round(fps * 1.0)} layout="none"><BurstEl b={b} /></Sequence>
    ))}
  </>;
};
