"""Conferência final de um vídeo antes da entrega (final.mp4 / final_mlabs.mp4).

Um comando que pega os problemas que já escaparam em Reels reais:

  formato     h264 + yuv420p + Rec.709 tv, 1080x1920, fps constante, contagem de quadros
  cor         sinal "full-range dentro de tv" (preto esmagado/branco estourado, armadilha
              do Remotion) e o inverso, imagem lavada (escala tv aplicada duas vezes)
  volume      loudness integrada (-14 LUFS ±1,5) e pico real (≤ -1 dBTP)
  travadas    micro-congelamentos de 1–6 quadros (freezedetect sensível, o padrão não vê)
  preto       quadros pretos no meio do vídeo
  sincronia   voz do final vs voz do cut.mp4 aprovado, por correlação no arquivo INTEIRO
              decodificado (nunca -ss por janela: isso inventa deriva). Pega o
              deslocamento de loudnorm+adelay e deriva de fps.
  bordas      transcreve SÓ o começo e o fim (por trecho, nunca o corte inteiro, o
              Whisper pula frases) e avisa se a 1ª/última palavra encosta na borda
  fim         áudio alto nos últimos 150 ms sem cair = final cortado
  limites     >90 s não entra como Reels no Facebook; >180 s no Instagram
  quadros     folha com 6 quadros (início, 25/50/75%, fim) para olhar a imagem

Uso:
    python helpers/qa_final.py <edit>/final.mp4
    python helpers/qa_final.py final.mp4 --ref <edit>/cut.mp4      # sincronia
    python helpers/qa_final.py final.mp4 --no-asr --json
Saída: 0 = pode entregar; 1 = tem FALHA. ATENÇÃO não bloqueia, mas leia.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from fractions import Fraction
from pathlib import Path

import numpy as np

OK, WARN, FAIL = "OK", "ATENÇÃO", "FALHA"
TARGET_LUFS, LUFS_TOL, LUFS_HARD = -14.0, 1.5, 2.5
MAX_TP = -1.0
SR = 8000  # sincronia: voz cabe em 8 kHz e a correlação fica leve
# Frases que o Whisper inventa em trecho só de música (créditos de legendagem do YouTube).
HALLUCINATION = re.compile(r"legenda|amara\.org|laborat[óo]rio fantasma|inscreva-se|obrigad[oa] por assistir"
                           r"|transcri[çc][ãa]o|tradu[çc][ãa]o", re.I)  # noqa


# ---------------------------------------------------------------- utilidades
def run(args: list[str], timeout: int = 900) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                          encoding="utf-8", errors="replace")


def probe(path: Path) -> dict:
    r = run(["ffprobe", "-v", "error", "-count_packets", "-show_streams",
             "-show_format", "-of", "json", str(path)])
    if r.returncode:
        raise SystemExit(f"ffprobe falhou em {path}: {r.stderr[-400:]}")
    return json.loads(r.stdout)


def decode_audio(path: Path, sr: int = SR) -> np.ndarray:
    """Arquivo inteiro, mono, float32. Decodificar tudo evita a armadilha do -ss."""
    # aresample first_pts=0 preenche com silêncio um atraso que só existe nos
    # timestamps do contêiner (o player respeita; decodificar cru o ignoraria)
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-ac", "1",
                        "-af", "aresample=async=1:first_pts=0",
                        "-ar", str(sr), "-f", "f32le", "-"], capture_output=True)
    if r.returncode:
        return np.zeros(0, np.float32)
    return np.frombuffer(r.stdout, np.float32).copy()


class Report:
    def __init__(self) -> None:
        self.items: list[dict] = []

    def add(self, check: str, status: str, msg: str, **data) -> None:
        self.items.append({"check": check, "status": status, "msg": msg, **data})

    @property
    def failed(self) -> bool:
        return any(i["status"] == FAIL for i in self.items)


# ---------------------------------------------------------------- formato
def check_format(info: dict, rep: Report, expect: str) -> tuple[float, float]:
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    dur = float(info["format"].get("duration", 0) or 0)
    if not v:
        rep.add("formato", FAIL, "sem trilha de vídeo")
        return dur, 30.0
    probs, warns = [], []
    if v.get("codec_name") not in ("h264", "hevc"):
        probs.append(f"codec {v.get('codec_name')}")
    if v.get("pix_fmt") != "yuv420p":
        probs.append(f"pix_fmt {v.get('pix_fmt')} (precisa yuv420p)")
    rng = v.get("color_range")
    if rng == "pc":
        probs.append("color_range pc (redes leem como tv → cor errada)")
    elif rng != "tv":
        warns.append("sem marcação color_range")
    prim, trc = v.get("color_primaries"), v.get("color_transfer")
    if prim == "bt2020" or trc in ("smpte2084", "arib-std-b67"):
        probs.append(f"HDR ({prim}/{trc}) — converter para Rec.709")
    elif prim not in ("bt709", None):
        warns.append(f"primárias {prim}")
    w, h = int(v["width"]), int(v["height"])
    if expect == "vertical" and (w, h) != (1080, 1920):
        warns.append(f"{w}x{h} (Reels pede 1080x1920)")
    if expect == "horizontal" and (w, h) != (1920, 1080):
        warns.append(f"{w}x{h} (esperado 1920x1080)")
    r_fps = Fraction(v.get("r_frame_rate", "30/1"))
    avg = v.get("avg_frame_rate", "0/0")
    avg_fps = Fraction(avg) if avg != "0/0" else r_fps
    fps = float(r_fps)
    if abs(float(avg_fps) - fps) > 0.05:
        probs.append(f"fps variável (r={float(r_fps):.3f} avg={float(avg_fps):.3f})")
    frames = int(v.get("nb_read_packets") or v.get("nb_frames") or 0)
    vdur = float(v.get("duration") or dur)
    if frames and abs(frames - vdur * fps) > 2:
        probs.append(f"{frames} quadros vs {vdur * fps:.0f} esperados (quadros faltando/sobrando)")
    if not a:
        probs.append("sem áudio")
    elif int(a.get("sample_rate", 0)) not in (44100, 48000):
        warns.append(f"áudio {a.get('sample_rate')} Hz")
    if a and v:
        skew = (float(a.get("start_time") or 0) - float(v.get("start_time") or 0)) * 1000
        if abs(skew) > 1000 / fps:
            probs.append(f"áudio começa {skew:+.0f} ms em relação ao vídeo (timestamps do arquivo)")
    if a and v and abs(float(a.get("duration") or dur) - vdur) > 0.15:
        warns.append(f"áudio {float(a.get('duration') or 0):.2f}s vs vídeo {vdur:.2f}s")
    desc = f"{w}x{h} {fps:.2f}fps {v.get('codec_name')} {v.get('pix_fmt')} {rng} {dur:.2f}s"
    if probs:
        rep.add("formato", FAIL, "; ".join(probs + warns), detalhe=desc)
    elif warns:
        rep.add("formato", WARN, "; ".join(warns), detalhe=desc)
    else:
        rep.add("formato", OK, desc)
    if dur > 180:
        rep.add("limites", WARN, f"{dur:.1f}s — acima de 3 min não sai como Reels no Instagram")
    elif dur > 90:
        rep.add("limites", WARN, f"{dur:.1f}s — Facebook só aceita Reels até 90 s")
    return dur, fps


# ---------------------------------------------------------------- cor
def check_levels(path: Path, rep: Report) -> None:
    """Percentis de luma por quadro (1 a cada 30). O erro full-range-em-tv desloca a
    imagem INTEIRA para as pontas (p5≈5, p95≈235); legenda branca/contorno preto só
    mexe nos extremos (p1/p99), por isso não se usa YMIN/YMAX."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf",
                        "select='not(mod(n\,30))',scale=270:480,format=gray",
                        "-f", "rawvideo", "-"], capture_output=True)
    a = np.frombuffer(r.stdout, np.uint8)
    if a.size < 270 * 480:
        rep.add("cor", WARN, "não consegui medir os níveis")
        return
    a = a[: a.size // (270 * 480) * 270 * 480].reshape(-1, 270 * 480)
    p1, p5, p95, p99 = np.median(np.percentile(a, [1, 5, 95, 99], axis=1), axis=1)
    crushed = float(np.median((a < 10).mean(1))) * 100
    blown = float(np.median((a > 245).mean(1))) * 100
    det = f"luma p5–p95 {p5:.0f}–{p95:.0f}, preto esmagado {crushed:.1f}%, branco estourado {blown:.1f}%"
    if p5 < 9 and p95 > 232:
        rep.add("cor", FAIL, f"parece full-range marcado como tv ({det}). "
                "Aplicar scale=in_range=pc:out_range=tv antes do encode final")
    elif p1 > 30 and p99 < 215:
        rep.add("cor", WARN, f"imagem lavada/sem contraste ({det}) — escala tv aplicada duas vezes?")
    elif crushed > 3 or blown > 3:
        rep.add("cor", WARN, f"grade forte: {det} — detalhe perdido em roupa preta/branca?")
    else:
        rep.add("cor", OK, det)


# ---------------------------------------------------------------- volume
def check_loudness(path: Path, rep: Report) -> None:
    r = run(["ffmpeg", "-nostats", "-i", str(path), "-vn", "-af", "ebur128=peak=true",
             "-f", "null", "-"])
    tail = r.stderr[r.stderr.rfind("Summary:"):]
    mi = re.search(r"I:\s+(-?[\d.]+) LUFS", tail)
    mp = re.search(r"Peak:\s+(-?[\d.]+|-inf) dBFS", tail)
    if not mi:
        rep.add("volume", FAIL, "não consegui medir a loudness (sem áudio?)")
        return
    lufs = float(mi.group(1))
    tp = float(mp.group(1)) if mp and mp.group(1) != "-inf" else -99.0
    det = f"{lufs:.1f} LUFS, pico {tp:.1f} dBTP"
    off = abs(lufs - TARGET_LUFS)
    if off > LUFS_HARD or tp > -0.3:
        rep.add("volume", FAIL, det + f" (alvo {TARGET_LUFS:.0f} LUFS, pico ≤ {MAX_TP:.0f})", lufs=lufs, tp=tp)
    elif off > LUFS_TOL or tp > MAX_TP:
        rep.add("volume", WARN, det, lufs=lufs, tp=tp)
    else:
        rep.add("volume", OK, det, lufs=lufs, tp=tp)


# ---------------------------------------------------------------- travadas e preto
def check_freeze_black(path: Path, dur: float, rep: Report) -> None:
    r = run(["ffmpeg", "-nostats", "-i", str(path), "-vf",
             "freezedetect=n=-70dB:d=0.05,blackdetect=d=0.1:pix_th=0.06",
             "-an", "-f", "null", "-"])
    fs = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", r.stderr)]
    fd = [float(x) for x in re.findall(r"freeze_duration: ([\d.]+)", r.stderr)]
    micro = [(s, d) for s, d in zip(fs, fd) if d < 0.25]
    if len(micro) >= 3:
        rep.add("travadas", FAIL, f"{len(micro)} micro-travadas de 2–6 quadros (ex.: "
                + ", ".join(f"{s:.2f}s" for s, _ in micro[:5])
                + ") — cut.mp4 sem CFR no Remotion? refazer a cópia com libx264 -fps_mode cfr")
    elif micro:
        rep.add("travadas", WARN, "travada curta em " + ", ".join(f"{s:.2f}s ({d:.2f}s)" for s, d in micro))
    else:
        longs = len([d for d in fd if d >= 0.25])
        rep.add("travadas", OK, "nenhuma micro-travada" + (f" ({longs} trechos parados longos = fotos/cartela?)" if longs else ""))
    bs = [float(x) for x in re.findall(r"black_start:([\d.]+)", r.stderr)]
    be = [float(x) for x in re.findall(r"black_end:([\d.]+)", r.stderr)]
    mid = [(s, e) for s, e in zip(bs, be) if s > 0.1 and e < dur - 0.15]
    if mid:
        rep.add("preto", FAIL, "tela preta em " + ", ".join(f"{s:.2f}–{e:.2f}s" for s, e in mid))
    elif bs:
        rep.add("preto", WARN, "preto na borda do vídeo (" + ", ".join(f"{s:.2f}s" for s in bs) + ") — fade intencional?")
    else:
        rep.add("preto", OK, "sem quadros pretos")


# ---------------------------------------------------------------- sincronia
def _band(x: np.ndarray) -> np.ndarray:
    """Passa-faixa de voz barato (diferença de médias móveis) + envelope, robusto à música."""
    if x.size == 0:
        return x
    k1, k2 = 3, 40  # ~2.7 kHz e ~200 Hz em 8 kHz
    c = np.cumsum(np.concatenate([[0], x]))
    lp1 = (c[k1:] - c[:-k1]) / k1
    c2 = np.cumsum(np.concatenate([[0], x]))
    lp2 = (c2[k2:] - c2[:-k2]) / k2
    n = min(lp1.size, lp2.size)
    return (lp1[:n] - lp2[:n]).astype(np.float32)


def _xcorr_lag(a: np.ndarray, b: np.ndarray, lo: int, hi: int) -> tuple[int, float]:
    """k em [lo, hi] que maximiza sum a[i]*b[i+k]; retorna (k, correlação normalizada)."""
    n = 1 << int(np.ceil(np.log2(a.size + b.size + abs(lo) + 1)))
    cc = np.fft.irfft(np.conj(np.fft.rfft(a, n)) * np.fft.rfft(b, n), n)
    ks = np.arange(lo, hi + 1)
    vals = cc[ks % n]
    i = int(np.argmax(vals))
    k = int(ks[i])
    seg = b[max(k, 0):max(k, 0) + a.size]
    aa = a[: seg.size] if k >= 0 else a[-k:-k + seg.size]
    norm = float(np.sqrt(np.dot(aa, aa) * np.dot(seg, seg))) or 1.0
    return k, float(vals[i] / norm)


def check_sync(final: Path, ref: Path, fps: float, rep: Report) -> None:
    fa, ra = decode_audio(final), decode_audio(ref)
    if fa.size < SR or ra.size < SR:
        rep.add("sincronia", WARN, "não consegui decodificar o áudio para comparar")
        return
    fa, ra = _band(fa), _band(ra)
    # deslocamento global (permite cartela/intro antes da fala: até 3 s)
    head = ra[: min(ra.size, 20 * SR)]
    g_lag, g_c = _xcorr_lag(head, fa[: min(fa.size, head.size + 3 * SR)], -int(0.5 * SR), 3 * SR)
    if g_c < 0.15:
        rep.add("sincronia", WARN, f"voz do final não bate com {ref.name} (corr {g_c:.2f}) — referência errada?")
        return
    # janelas de 4 s ao longo do arquivo inteiro, já decodificado (sem -ss)
    win, max_lag = 4 * SR, int(0.25 * SR)
    lags = []
    for s in range(0, ra.size - win, 3 * SR):
        t = s + g_lag
        if t - max_lag < 0 or t + win + max_lag > fa.size:
            continue
        a = ra[s:s + win]
        if float(np.sqrt(np.mean(a * a))) < 1e-4:
            continue
        k, c = _xcorr_lag(a, fa[t - max_lag:t + win + max_lag], 0, 2 * max_lag)
        lag = k - max_lag  # o trecho de b começa max_lag antes
        if c > 0.3:
            lags.append((s / SR, (g_lag + lag) / SR * 1000.0))
    if len(lags) < 2:
        rep.add("sincronia", WARN, "poucos trechos confiáveis para medir (muita música por cima?)")
        return
    ms = np.array([l for _, l in lags])
    base, drift = float(np.median(ms)), float(ms.max() - ms.min())
    frame_ms = 1000.0 / fps
    det = f"voz {base:+.0f} ms vs {ref.name}, variação {drift:.0f} ms em {len(lags)} trechos"
    worst = max(lags, key=lambda p: abs(p[1] - base))
    if drift > 1.5 * frame_ms:
        rep.add("sincronia", FAIL, det + f" — deriva (pior em {worst[0]:.1f}s: {worst[1]:+.0f} ms)", offset_ms=base, drift_ms=drift)
    elif abs(base) > 1.5 * frame_ms and abs(base) < 2500:
        rep.add("sincronia", FAIL, det + " — voz deslocada da imagem (loudnorm+adelay sem aresample?)", offset_ms=base, drift_ms=drift)
    elif abs(base) >= 2500:
        rep.add("sincronia", WARN, det + " — intro antes da fala? confira se é intencional", offset_ms=base, drift_ms=drift)
    else:
        rep.add("sincronia", OK, det, offset_ms=base, drift_ms=drift)


# ---------------------------------------------------------------- fim cortado
def check_tail(final: Path, rep: Report) -> None:
    x = decode_audio(final, 16000)
    if x.size < 16000:
        return
    def rms_db(seg):
        return 20 * np.log10(max(float(np.sqrt(np.mean(seg * seg))), 1e-6))
    last = rms_db(x[-int(0.15 * 16000):])
    before = rms_db(x[-int(0.8 * 16000):-int(0.5 * 16000)])
    if last > -22 and last > before - 3:
        rep.add("fim", WARN, f"áudio ainda alto nos últimos 150 ms ({last:.0f} dBFS) — som/música cortado no fim?")
    else:
        rep.add("fim", OK, f"final cai para {last:.0f} dBFS")


# ---------------------------------------------------------------- bordas (ASR)
def check_edges(final: Path, dur: float, rep: Report, model_name: str) -> None:
    try:
        from faster_whisper import WhisperModel
    except Exception as e:  # pragma: no cover
        rep.add("bordas", WARN, f"faster-whisper indisponível ({e})")
        return
    try:
        model = WhisperModel(model_name, device="cuda", compute_type="float16")
    except Exception:
        model = WhisperModel(model_name, device="cpu", compute_type="int8")
    out: dict[str, str] = {}
    with tempfile.TemporaryDirectory() as td:
        for tag, start, length in (("início", 0.0, min(6.0, dur)), ("fim", max(0.0, dur - 7.0), min(7.0, dur))):
            wav = Path(td) / f"{tag}.wav"
            run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.3f}", "-t", f"{length:.3f}", "-i", str(final),
                 "-vn", "-ac", "1", "-ar", "16000", str(wav)])
            segs, _ = model.transcribe(str(wav), language="pt", word_timestamps=True,
                                       vad_filter=False, beam_size=5, condition_on_previous_text=False)
            segs = [s for s in segs if s.no_speech_prob < 0.6 and not HALLUCINATION.search(s.text)]
            words = [w for s in segs for w in (s.words or [])]
            text = " ".join(w.word.strip() for w in words)
            out[tag] = text
            if not words:
                rep.add("bordas", WARN, f"{tag}: nenhuma fala detectada (só música/cartela?)")
                continue
            if tag == "início":
                w0 = words[0]
                st = WARN if w0.start < 0.04 and w0.probability < 0.6 else OK
                rep.add("bordas", st, f"início ({w0.start:.2f}s): \"{text[:110]}\""
                        + (" — 1ª palavra pode estar cortada" if st == WARN else ""))
            else:
                wl = words[-1]
                gap = length - wl.end
                st = WARN if gap < 0.2 else OK
                rep.add("bordas", st, f"fim (última palavra termina {gap:.2f}s antes do fim): \"{text[-110:]}\""
                        + (" — colada no corte, pedir +0.3–0.4 s" if st == WARN else ""))
    rep.items[-1]["textos"] = out


# ---------------------------------------------------------------- folha de quadros
def frame_sheet(final: Path, dur: float, out: Path) -> Path | None:
    try:
        from PIL import Image, ImageDraw
    except Exception:
        return None
    times = [min(0.3, dur / 2), dur * .25, dur * .5, dur * .75, max(0, dur - 1.0), max(0, dur - 0.1)]
    tiles = []
    with tempfile.TemporaryDirectory() as td:
        for i, t in enumerate(times):
            p = Path(td) / f"{i}.jpg"
            run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", str(final), "-frames:v", "1",
                 "-vf", "scale=270:-2", "-q:v", "3", str(p)])
            if p.exists():
                im = Image.open(p).convert("RGB")
                ImageDraw.Draw(im).text((6, 6), f"{t:.1f}s", fill=(255, 255, 0))
                tiles.append(im)
    if not tiles:
        return None
    w, h = tiles[0].size
    sheet = Image.new("RGB", (w * len(tiles), h), (0, 0, 0))
    for i, im in enumerate(tiles):
        sheet.paste(im.resize((w, h)), (i * w, 0))
    sheet.save(out, quality=85)
    return out


# ---------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(description="Conferência final antes de entregar um vídeo")
    ap.add_argument("video", type=Path)
    ap.add_argument("--ref", type=Path, default=None,
                    help="cut.mp4 aprovado na Fase 1 (padrão: cut.mp4 na mesma pasta, se existir)")
    ap.add_argument("--format", choices=["vertical", "horizontal", "any"], default="vertical")
    ap.add_argument("--no-asr", action="store_true", help="pula a transcrição do começo/fim")
    ap.add_argument("--model", default="large-v3-turbo")
    ap.add_argument("--no-sheet", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    video = args.video.resolve()
    if not video.exists():
        raise SystemExit(f"não existe: {video}")
    ref = args.ref or (video.parent / "cut.mp4")
    rep = Report()
    info = probe(video)
    dur, fps = check_format(info, rep, args.format)
    check_levels(video, rep)
    check_loudness(video, rep)
    check_freeze_black(video, dur, rep)
    if ref.exists() and ref.resolve() != video:
        check_sync(video, ref, fps, rep)
    else:
        rep.add("sincronia", WARN, "sem cut.mp4 de referência — sincronia não medida (use --ref)")
    check_tail(video, rep)
    if not args.no_asr:
        check_edges(video, dur, rep, args.model)
    sheet = None if args.no_sheet else frame_sheet(video, dur, video.with_name(video.stem + "_qa.jpg"))

    if args.json:
        print(json.dumps({"video": str(video), "ok": not rep.failed, "sheet": str(sheet) if sheet else None,
                          "items": rep.items}, ensure_ascii=False, indent=2))
    else:
        icon = {OK: "✔", WARN: "!", FAIL: "✘"}
        print(f"Conferência: {video.name}")
        for it in rep.items:
            print(f"  {icon[it['status']]} {it['check']:<10} {it['status']:<8} {it['msg']}")
        if sheet:
            print(f"  quadros: {sheet}")
        print("RESULTADO:", "FALHA — não entregar" if rep.failed else "pode entregar (leia as ATENÇÕES)")
    sys.exit(1 if rep.failed else 0)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
