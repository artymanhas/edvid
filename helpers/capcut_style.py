"""Preset "capcut": ritmo de CapCut num projeto do edvid (Fase 2), TUDO na batida da música.

Lê a trilha, acha BPM + grade de batidas + o drop, e escreve no edit-data.json:
  motion.cuts  → uma transição DIFERENTE por corte (paleta do nível, sem repetir em seguida)
  punches      → zoom de ênfase (soco) nas batidas fortes, +tremida no nível forte
  bigWords     → palavra gigante (as que você passar, ou preço/"chegou"/"promo" achados na legenda)
  sfxCues      → sons reais (pacote sfx/capcut): whoosh no chicote, shutter no flash,
                 impacto no soco, riser antes da palavra gigante, clique nas letras
  soundtrack.startFrom → (opcional, --drop-em) a música começa de modo que o DROP caia no segundo X
Faz backup (edit-data.capcut-bak-*.json). Nada é renderizado aqui: depois é a Fase 2 normal.

Uso:
  uv run python helpers/capcut_style.py plan --edit-dir <projeto remotion> --nivel medio
        [--musica public/music/x.mp3] [--palavras "CHEGOU@1.2,R$ 39,90@6.4"] [--drop-em 1.2] [--dry-run]
  uv run python helpers/capcut_style.py mix --edit-dir <projeto> --video final_sem_sfx.mp4 -o final.mp4
        → mistura os sfxCues via ffmpeg (pra quem mixa o áudio fora do Remotion, ex.: Blackout)
  uv run python helpers/capcut_style.py beats <musica>   → só mostra BPM/drop/batidas

Níveis: leve (elegante, Blackout "luxo discreto"), medio (padrão CapCut), forte (energia máxima).
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SR = 22050
HOP = 256

NIVEIS = {
    "leve": dict(
        palette=["blur-dissolve", "whip-left", "dip-white", "whip-right", "zoom-in", "push-left"],
        dur=0.30, intensity=0.45, punch_every=8, punch_scale=1.06, shake=0, sfx=0.75, max_words=1),
    "medio": dict(
        palette=["whip-left", "flash", "zoom-in", "whip-right", "spin-zoom", "push-up", "rgb-split", "whip-down"],
        dur=0.26, intensity=0.62, punch_every=4, punch_scale=1.10, shake=0, sfx=1.0, max_words=2),
    "forte": dict(
        palette=["whip-left", "flash", "spin", "zoom-in", "rgb-split", "whip-right", "shake", "stretch", "glitch", "zoom-out"],
        dur=0.24, intensity=0.85, punch_every=2, punch_scale=1.14, shake=14, sfx=1.2, max_words=3),
}
# som de cada transição
SFX_OF = {
    "whip": "whoosh", "push": "whoosh", "spin": "whoosh", "stretch": "whoosh", "zoom": "whoosh", "slide": "whoosh",
    "flash": "shutter", "dip": "shutter", "rgb": "impact", "shake": "impact", "glitch": "impact",
}
VOL = {"whoosh": 0.42, "shutter": 0.38, "impact": 0.40, "riser": 0.30, "click": 0.42}
AUTO_WORDS = re.compile(r"^(r\$|chegou|chegaram|promo|promoção|novidade|novidades|lançamento|black|oferta|hoje|últimas|só)$", re.I)


# ------------------------------------------------------------------ áudio / batida

def decode(path: Path) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32)


def onset_env(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Fluxo espectral (geral) e energia de grave (bumbo), por quadro de HOP amostras."""
    n = 1024
    frames = 1 + (len(x) - n) // HOP
    if frames < 8:
        return np.zeros(1), np.zeros(1)
    idx = np.arange(n)[None, :] + HOP * np.arange(frames)[:, None]
    win = np.hanning(n).astype(np.float32)
    spec = np.abs(np.fft.rfft(x[idx] * win, axis=1))
    logs = np.log1p(spec * 10)
    flux = np.maximum(0, np.diff(logs, axis=0, prepend=logs[:1])).sum(1)
    freqs = np.fft.rfftfreq(n, 1 / SR)
    bass = spec[:, (freqs > 35) & (freqs < 150)].sum(1)
    return flux / (flux.max() + 1e-9), bass / (bass.max() + 1e-9)


def beat_grid(path: Path) -> dict:
    x = decode(path)
    flux, bass = onset_env(x)
    fr = SR / HOP
    # BPM por autocorrelação (70–180), preferindo a faixa 95–135 (moda/pop)
    ac = np.correlate(flux - flux.mean(), flux - flux.mean(), "full")[len(flux) - 1:]
    lags = np.arange(len(ac))
    bpm_of = lambda lag: 60 * fr / lag
    lo, hi = int(60 * fr / 180), int(60 * fr / 70)
    cand = lags[lo:hi]
    score = ac[lo:hi] * np.exp(-0.5 * ((np.log2(bpm_of(cand) / 118)) / 0.6) ** 2)
    lag = int(cand[np.argmax(score)])
    bpm = bpm_of(lag)
    period = 60 / bpm
    # fase: a que mais soma fluxo+grave sobre a grade
    combo = flux + 1.5 * bass
    best, phase = -1, 0.0
    for ph in np.linspace(0, period, 48, endpoint=False):
        t = np.arange(ph, len(x) / SR, period)
        v = combo[np.clip((t * fr).astype(int), 0, len(combo) - 1)].sum()
        if v > best:
            best, phase = v, ph
    beats = np.arange(phase, len(x) / SR - 0.05, period)
    strength = np.array([bass[max(0, int(b * fr) - 2): int(b * fr) + 3].max(initial=0) for b in beats])
    # compasso: qual das 4 posições tem o bumbo mais forte → "1" do compasso
    down = int(np.argmax([strength[k::4].mean() if len(strength[k::4]) else 0 for k in range(4)]))
    # drop: maior salto de energia de grave (janela de 2 compassos antes vs depois)
    rms = np.array([np.sqrt((x[int(b * SR): int((b + period) * SR)] ** 2).mean() + 1e-12) for b in beats])
    # candidatos: saltos de energia no "1" do compasso; o DROP = a primeira entrada forte
    # (pausas/quebras no fim da faixa dão saltos maiores, mas não servem pra abrir Reels)
    cands = []
    for i in range(8, len(beats) - 8):
        if (i - down) % 4:
            continue
        j = rms[i:i + 8].mean() / (rms[i - 8:i].mean() + 1e-9)
        if j >= 1.4:
            cands.append((i, float(j)))
    tops = []
    for i, j in sorted(cands, key=lambda c: -c[1]):
        if all(abs(i - k) >= 16 for k, _ in tops):
            tops.append((i, j))
    tops = sorted(tops[:4])
    drop_i, jump = tops[0] if tops else (0, 0.0)
    return {"bpm": round(float(bpm), 1), "period": float(period), "beats": [round(float(b), 3) for b in beats],
            "strength": [round(float(s), 3) for s in strength], "downbeat_index": down,
            "drop": round(float(beats[drop_i]), 3) if len(beats) else 0.0, "drop_jump": round(float(jump), 2),
            "drops": [{"t": round(float(beats[i]), 2), "salto": round(j, 2)} for i, j in tops],
            "duration": round(len(x) / SR, 2)}


# ------------------------------------------------------------------ plano

def norm(s: str) -> str:
    return unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode().lower().strip(" .,!?:;")


def load_json(p: Path, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def sfx_pack() -> dict:
    return load_json(ROOT / "assets" / "shortform" / "public" / "sfx" / "capcut" / "manifest.json", {})


def plan(edit_dir: Path, nivel: str, musica: Path | None, palavras: str | None, drop_em: float | None,
         dry: bool, paleta: str | None = None, sem_zoom: bool = False) -> None:
    pub = edit_dir / "public"
    ed_path = pub / "edit-data.json"
    ed = load_json(ed_path, None)
    if ed is None:
        sys.exit(f"não achei {ed_path}")
    cfg = dict(NIVEIS[nivel])
    if paleta:  # transições escolhidas pelo Eduardo, nessa ordem (ver a vitrine)
        cfg["palette"] = [p.strip() for p in paleta.split(",") if p.strip()]
    fps = ed.get("fps", 30)
    dur = float(ed.get("durationSec") or 0)
    segs = load_json(pub / "segments.json", {"segments": []})["segments"]
    cuts = [float(s["start"]) for s in segs[1:] if 0.3 < float(s["start"]) < dur - 0.3]
    words = load_json(pub / "captions.json", [])

    # música
    if musica is None and ed.get("soundtrack", {}).get("file"):
        musica = pub / ed["soundtrack"]["file"]
    grid = beat_grid(musica) if musica and musica.exists() else None
    offset = 0.0  # segundo da música que toca em t=0 do vídeo
    if grid:
        if drop_em is not None:
            offset = max(0.0, grid["drop"] - drop_em)
        else:
            offset = float(ed.get("soundtrack", {}).get("startFrom") or 0)
        beats = [b - offset for b in grid["beats"] if 0 <= b - offset < dur]
        k0 = next((i for i, b in enumerate(grid["beats"]) if b - offset >= 0), 0)
        down_idx = [i for i in range(len(beats)) if (i + k0 - grid["downbeat_index"]) % 4 == 0]
        print(f"música: {musica.name}  {grid['bpm']} BPM  drop {grid['drop']}s (salto {grid['drop_jump']}x)"
              f"  começa em {offset:.2f}s")
    else:
        beats, down_idx = [], []
        print("sem música: transições nos cortes, zooms a cada ~2s")

    # 1. transições por corte
    pal = cfg["palette"]
    mcuts, last = [], None
    for i, t in enumerate(cuts):
        k = pal[i % len(pal)]
        if k == last:
            k = pal[(i + 1) % len(pal)]
        last = k
        mcuts.append({"at": round(t, 3), "transition": k, "durationSec": cfg["dur"], "intensity": cfg["intensity"]})

    # 2. palavras gigantes
    big: list[dict] = []
    if palavras:
        for item in [p.strip() for p in re.split(r",(?=[^,]*@)", palavras) if p.strip()]:
            txt, _, at = item.rpartition("@")
            if not txt:
                txt, at = at, ""
            t = float(at) if at else next((w["startMs"] / 1000 for w in words if norm(w["text"]) == norm(txt.split()[0])), None)
            if t is None:
                print(f"  aviso: não achei '{txt}' na legenda e veio sem @tempo — pulei")
                continue
            big.append({"text": txt.upper() if not txt.startswith("R$") else txt, "start": round(t, 3)})
    else:
        for i, w in enumerate(words):
            tx = w["text"].strip()
            if AUTO_WORDS.match(norm(tx)) or tx.startswith("R$"):
                txt = tx
                if norm(tx) == "r$" and i + 1 < len(words):       # "R$" "39,90"
                    txt = f"R$ {words[i + 1]['text'].strip()}"
                big.append({"text": txt.upper() if not txt.startswith("R$") else txt.rstrip(".,!"),
                            "start": round(w["startMs"] / 1000, 3)})
        big = big[: cfg["max_words"]]
    for b in big:
        b.update({"end": round(min(dur, b["start"] + 1.1), 3), "anim": "letters" if len(b["text"]) <= 7 else "slam",
                  "font": "poppins", "color": "gold" if b["text"].startswith("R$") else "white", "y": 0.36})
        # cola o começo na batida mais próxima (até 0.12s)
        if beats:
            nb = min(beats, key=lambda x: abs(x - b["start"]))
            if abs(nb - b["start"]) < 0.12:
                b["start"] = round(nb, 3)

    # 3. zooms de ênfase nas batidas fortes (longe das transições)
    busy = [c["at"] for c in mcuts]
    punches = []
    src = [beats[i] for i in down_idx] if beats else list(np.arange(1.0, dur - 0.5, 2.0))
    step = max(1, cfg["punch_every"] // 4) if beats else 1
    if beats and cfg["punch_every"] < 4:
        src = beats[::cfg["punch_every"]]
    period = grid["period"] if grid else 0.5
    for t in src[::step]:
        # "1" do compasso ocupado por uma transição → tenta o "3" (meio compasso depois)
        for tt in (t, t + 2 * period):
            if tt < 0.4 or tt > dur - 0.6 or any(abs(tt - c) < 0.35 for c in busy):
                continue
            punches.append({"at": round(tt, 3), "dur": 0.45, "scale": cfg["punch_scale"]})
            break
    for b in big:  # soco junto da palavra gigante
        punches.append({"at": b["start"], "dur": 0.55, "scale": cfg["punch_scale"] + 0.03, "shake": cfg["shake"]})
    if grid and drop_em is not None and 0 < drop_em < dur:
        punches.append({"at": round(drop_em, 3), "dur": 0.6, "scale": cfg["punch_scale"] + 0.05, "shake": max(8, cfg["shake"])})
    if sem_zoom:
        punches = [p for p in punches if p.get("shake")]
    punches.sort(key=lambda p: p["at"])

    # 4. sons
    pack = sfx_pack()
    rot = {k: 0 for k in pack}

    def pick(cat):
        lst = pack.get(cat) or []
        if not lst:
            return None
        it = lst[rot[cat] % len(lst)]
        rot[cat] += 1
        return it

    cues = []
    def add(cat, at_hit, mult=1.0):
        it = pick(cat)
        if not it:
            return
        at = at_hit - it["hit"]
        if at < 0:
            return
        cues.append({"at": round(at, 3), "src": it["file"], "volume": round(VOL[cat] * cfg["sfx"] * mult, 3), "_cat": cat,
                     "_hit": round(at_hit, 3)})
    for c in mcuts:
        cat = SFX_OF.get(c["transition"].split("-")[0])
        if cat:
            add(cat, c["at"])
    for b in big:
        add("riser", b["start"], 0.8)
        add("click" if b["anim"] == "letters" else "impact", b["start"], 0.9)
    for p in punches:
        if p.get("shake"):
            add("impact", p["at"], 0.9)
    # tira sons colados (<0.22s entre impactos) mantendo os da palavra gigante
    cues.sort(key=lambda c: c["_hit"])
    kept = []
    for c in cues:
        hits = [k for k in kept if k["_cat"] != "riser"]       # riser convive com o impacto que ele prepara
        if c["_cat"] != "riser" and hits and c["_hit"] - hits[-1]["_hit"] < 0.22:
            continue
        kept.append(c)
    cues = [{k: v for k, v in c.items() if not k.startswith("_")} for c in kept]

    # 5. escreve
    out = dict(ed)
    out["motion"] = {**(ed.get("motion") or {}), "cuts": mcuts}
    out["punches"] = punches
    out["bigWords"] = big
    out["sfxCues"] = [c for c in (ed.get("sfxCues") or []) if not str(c.get("src", "")).startswith("capcut/")] + cues
    if out.get("soundDesign"):
        out["soundDesign"] = {**out["soundDesign"], "transitions": False}  # os whooshes já vêm do capcut
    if grid and offset:
        out.setdefault("soundtrack", {})["startFrom"] = round(offset, 3)
    out["capcut"] = {"nivel": nivel, "bpm": grid["bpm"] if grid else None, "musicaOffset": round(offset, 3),
                     "geradoEm": time.strftime("%Y-%m-%d %H:%M")}

    print(f"\nnível {nivel}: {len(mcuts)} transições, {len(punches)} zooms, {len(big)} palavras gigantes, {len(cues)} sons")
    for c in mcuts:
        print(f"  corte {c['at']:6.2f}s  {c['transition']}")
    for b in big:
        print(f"  palavra {b['start']:6.2f}s  {b['text']} ({b['anim']})")
    if dry:
        print("\n(--dry-run: nada gravado)")
        return
    # pacote de sons no projeto
    dst = pub / "sfx" / "capcut"
    if not dst.exists():
        shutil.copytree(ROOT / "assets" / "shortform" / "public" / "sfx" / "capcut", dst)
    bak = edit_dir / f"edit-data.capcut-bak-{time.strftime('%Y%m%d-%H%M%S')}.json"
    shutil.copy2(ed_path, bak)
    ed_path.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\ngravado {ed_path}\nbackup  {bak}")


# ------------------------------------------------------------------ mix

def mix(edit_dir: Path, video: Path, out: Path, loudnorm: bool) -> None:
    pub = edit_dir / "public"
    ed = load_json(pub / "edit-data.json", {})
    cues = [c for c in ed.get("sfxCues", []) if str(c.get("src", "")).startswith("capcut/")]
    if not cues:
        sys.exit("nenhum sfxCue capcut no edit-data.json")
    args = ["ffmpeg", "-y", "-v", "error", "-i", str(video)]
    parts = []
    for i, c in enumerate(cues, start=1):
        args += ["-i", str(pub / "sfx" / c["src"])]
        ms = int(round(float(c["at"]) * 1000))                      # adelay em MILISSEGUNDOS
        parts.append(f"[{i}:a]aresample=48000,volume={c.get('volume', 0.4)},adelay={ms}|{ms}[s{i}]")
    n = len(cues) + 1
    labels = "[0:a]" + "".join(f"[s{i}]" for i in range(1, n))
    tail = f"{labels}amix=inputs={n}:normalize=0:duration=first,alimiter=limit=0.95"
    if loudnorm:
        tail += ",loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000"
    graph = ";".join(parts + [tail + "[a]"])
    args += ["-filter_complex", graph, "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
             "-ar", "48000", "-movflags", "+faststart", str(out)]
    subprocess.run(args, check=True)
    print(f"ok → {out}  ({len(cues)} sons)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--edit-dir", type=Path, required=True)
    p.add_argument("--nivel", choices=list(NIVEIS), default="medio")
    p.add_argument("--musica", type=Path)
    p.add_argument("--palavras")
    p.add_argument("--drop-em", type=float)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--paleta", help="transições separadas por vírgula, na ordem (ex.: whip-left,flash,zoom-in)")
    p.add_argument("--sem-zoom", action="store_true", help="sem os zooms de ênfase nas batidas")
    m = sub.add_parser("mix")
    m.add_argument("--edit-dir", type=Path, required=True)
    m.add_argument("--video", type=Path, required=True)
    m.add_argument("-o", "--output", type=Path, required=True)
    m.add_argument("--loudnorm", action="store_true")
    b = sub.add_parser("beats")
    b.add_argument("musica", type=Path)
    a = ap.parse_args()
    if a.cmd == "plan":
        plan(a.edit_dir, a.nivel, a.musica, a.palavras, a.drop_em, a.dry_run, a.paleta, a.sem_zoom)
    elif a.cmd == "mix":
        mix(a.edit_dir, a.video, a.output, a.loudnorm)
    else:
        g = beat_grid(a.musica)
        print(json.dumps({k: v for k, v in g.items() if k not in ("beats", "strength")}, indent=1))
        print("primeiras batidas:", g["beats"][:12])


if __name__ == "__main__":
    main()
