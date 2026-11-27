"""Looks de cor (LUT .cube) + igualar cor entre takes — o "ajuste de cor" estilo CapCut.

Três coisas:

  1. LOOKS (LUT 3D gerada aqui, sem arquivo de terceiros). Cada look é uma
     função numpy sobre RGB Rec.709 0..1, assada num .cube 33³ e aplicada com
     `lut3d` do ffmpeg (interp tetraédrica). A INTENSIDADE (0..1) é assada na
     própria LUT (identidade + k·(look − identidade)), e a PELE é protegida:
     nos tons de pele o look só mexe no tom (claro/escuro), nunca na cor.
     Looks: ver LOOKS abaixo (`python helpers/looks.py --list`).

  2. MATCH — iguala os takes entre si: mede a cor média dos meios-tons de cada
     trecho do EDL e aplica um ganho R/G/B pequeno (±6% na cor, ±10% na luz)
     pra todos ficarem iguais à mediana. Acaba com "um plano amarelado e o
     outro azulado" no mesmo vídeo.

  3. GRAMÁTICA do campo `grade` do EDL (render.py usa `segment_filters`):
        "auto"                          → o auto-grade antigo (grade.py)
        "lut:rose-editorial@0.6"        → look com 60% de intensidade
        "match+lut:neutro-claro@0.8"    → iguala takes e depois aplica o look
        "auto+match+lut:moda-punch@0.5" → os três, nessa ordem
        "neutral_punch+lut:filme-suave" → preset do grade.py + look
     Qualquer outra coisa segue como antes (preset ou filtro ffmpeg cru).

Uso:
    python helpers/looks.py --list
    python helpers/looks.py --cube rose-editorial --intensity 0.6 -o rose60.cube
    python helpers/looks.py --sheet video.mp4 -o looks.png [--at 3.2] [--intensity 0.7]
        → folha com o MESMO frame em todos os looks (usa grade.py --candidates)
"""
from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
from pathlib import Path

import numpy as np

CACHE = Path(__file__).resolve().parent.parent / "assets" / "luts" / "_cache"
N = 33

# ---------------------------------------------------------------- color math


def _luma(rgb: np.ndarray) -> np.ndarray:
    return rgb[..., 0] * 0.2126 + rgb[..., 1] * 0.7152 + rgb[..., 2] * 0.0722


def _hsv_hs(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    mx = rgb.max(-1)
    mn = rgb.min(-1)
    d = mx - mn
    s = np.where(mx > 1e-6, d / np.maximum(mx, 1e-6), 0.0)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    h = np.zeros_like(mx)
    dd = np.maximum(d, 1e-6)
    h = np.where(mx == r, ((g - b) / dd) % 6, h)
    h = np.where(mx == g, (b - r) / dd + 2, h)
    h = np.where(mx == b, (r - g) / dd + 4, h)
    return (h * 60.0) % 360.0, s


def skin_weight(rgb: np.ndarray) -> np.ndarray:
    """0..1: quanto o pixel parece pele (matiz ~5–45°, saturação 0.12–0.65, nem muito escuro)."""
    h, s = _hsv_hs(rgb)
    y = _luma(rgb)
    dh = np.minimum(np.abs(h - 24.0), 360 - np.abs(h - 24.0))
    wh = np.clip(1 - (dh - 14.0) / 14.0, 0, 1)            # cheio até ±14°, some em ±28°
    ws = np.clip((s - 0.08) / 0.08, 0, 1) * np.clip((0.75 - s) / 0.12, 0, 1)
    wy = np.clip((y - 0.12) / 0.12, 0, 1)
    return wh * ws * wy


def _contrast(rgb, amount, pivot=0.45):
    """S-curve suave na luma (cor acompanha), amount 1.0 = nada."""
    y = _luma(rgb)[..., None]
    t = np.clip(y, 0, 1)
    # curva logística normalizada em torno do pivot
    k = (amount - 1.0) * 6.0
    if abs(k) < 1e-6:
        return rgb
    f = lambda v: 1 / (1 + np.exp(-k * (v - pivot)))
    y2 = (f(t) - f(0.0)) / (f(1.0) - f(0.0))
    return rgb * (y2 / np.maximum(t, 1e-4))


def _vibrance(rgb, amount):
    """Satura mais o que está pouco saturado (CapCut 'vivid' sem estourar)."""
    y = _luma(rgb)[..., None]
    _, s = _hsv_hs(np.clip(rgb, 0, 1))
    w = (1 - s)[..., None]
    return y + (rgb - y) * (1 + amount * w)


def _saturation(rgb, amount):
    y = _luma(rgb)[..., None]
    return y + (rgb - y) * amount


def _split(rgb, shadows=(0, 0, 0), highlights=(0, 0, 0)):
    y = _luma(rgb)[..., None]
    ws = np.clip(1 - y / 0.5, 0, 1)
    wh = np.clip((y - 0.5) / 0.5, 0, 1)
    return rgb + ws * np.array(shadows) + wh * np.array(highlights)


def _fade(rgb, black=0.0, white=1.0):
    return black + rgb * (white - black)


def _gamma(rgb, g):
    return np.clip(rgb, 0, 1) ** (1.0 / g)


def _hue_desat(rgb, center, width, amount):
    """Tira saturação de uma faixa de matiz (ex.: verdes de fundo)."""
    h, _ = _hsv_hs(np.clip(rgb, 0, 1))
    d = np.minimum(np.abs(h - center), 360 - np.abs(h - center))
    w = np.clip(1 - d / width, 0, 1)[..., None]
    y = _luma(rgb)[..., None]
    return rgb + (y - rgb) * w * amount


# ---------------------------------------------------------------- the looks
# Cada look: (descrição, função(rgb)->rgb). Tom de pele é protegido depois.
# Preferências da Blackout (preferencias.md): "neutro claro" aprovado; "dourado
# forte" recusado; iPhone já vem claro → nenhum look clareia o meio.

LOOKS: dict[str, tuple[str, callable]] = {
    "neutro-claro": (
        "limpo e leve: contraste mínimo, cor um tiquinho mais viva, brancos suaves (base aprovada)",
        lambda c: _fade(_vibrance(_contrast(c, 1.05), 0.08), 0.0, 0.985),
    ),
    "rose-editorial": (
        "rosé discreto nos claros, sombras levemente quentes, verdes do fundo apagados — cara de editorial de moda",
        lambda c: _fade(
            _hue_desat(_split(_vibrance(_contrast(c, 1.06), 0.06), (0.012, 0.0, 0.004), (0.022, 0.004, 0.012)),
                       120, 50, 0.35),
            0.018, 0.985),
    ),
    "moda-punch": (
        "o 'vivid' do CapCut: mais contraste e cor viva sem estourar pele",
        lambda c: _vibrance(_contrast(c, 1.14), 0.22),
    ),
    "quente-suave": (
        "levemente quente/dourado, bem menos que o 'dourado forte' recusado",
        lambda c: _split(_vibrance(_contrast(c, 1.06), 0.05), (0.012, 0.004, -0.010), (0.018, 0.010, -0.014)),
    ),
    "frio-clean": (
        "branco mais branco, leve azul nas sombras — loja clean/minimal",
        lambda c: _split(_contrast(c, 1.07), (-0.010, 0.0, 0.016), (-0.004, 0.0, 0.010)),
    ),
    "filme-suave": (
        "pretos lavados, claros comprimidos, cor contida — cara de filme/Instagram",
        lambda c: _fade(_saturation(_split(_contrast(c, 1.04), (0.014, 0.006, 0.0), (0.006, 0.004, -0.004)), 0.90),
                        0.045, 0.96),
    ),
    "pb-moda": (
        "preto e branco com contraste de revista (pra detalhe/abertura, não pro vídeo todo)",
        lambda c: np.repeat(_luma(_contrast(c, 1.18))[..., None], 3, -1),
    ),
}


def lut_array(name: str, intensity: float = 1.0, protect_skin: float = 0.85) -> np.ndarray:
    if name not in LOOKS:
        raise KeyError(f"look desconhecido '{name}'. Existem: {', '.join(LOOKS)}")
    g = np.linspace(0, 1, N)
    b, gg, r = np.meshgrid(g, g, g, indexing="ij")          # .cube: R varia mais rápido
    rgb = np.stack([r, gg, b], -1).reshape(-1, 3)
    look = np.clip(LOOKS[name][1](rgb.copy()), 0, 1)
    if protect_skin > 0 and name != "pb-moda":
        # na pele: mantém só a mudança de LUZ do look, com a cor original
        y_in = _luma(rgb)[..., None]
        y_lk = _luma(look)[..., None]
        tone_only = np.clip(rgb * (y_lk / np.maximum(y_in, 1e-4)), 0, 1)
        w = (skin_weight(rgb) * protect_skin)[..., None]
        look = look * (1 - w) + tone_only * w
    k = float(np.clip(intensity, 0, 1))
    return np.clip(rgb + k * (look - rgb), 0, 1)


def cube_path(name: str, intensity: float = 1.0, protect_skin: float = 0.85) -> Path:
    """Gera (com cache) o .cube e devolve o caminho."""
    CACHE.mkdir(parents=True, exist_ok=True)
    tag = f"{name}_{intensity:.2f}_{protect_skin:.2f}"
    p = CACHE / f"{tag}.cube"
    if not p.exists():
        arr = lut_array(name, intensity, protect_skin)
        lines = [f'TITLE "edvid {tag}"', f"LUT_3D_SIZE {N}", "DOMAIN_MIN 0 0 0", "DOMAIN_MAX 1 1 1"]
        lines += [f"{v[0]:.6f} {v[1]:.6f} {v[2]:.6f}" for v in arr]
        p.write_text("\n".join(lines) + "\n", encoding="ascii")
    return p


def _ff_path(p: Path) -> str:
    # dentro de um filtro ffmpeg: barras normais, ':' do drive escapado, aspas simples
    s = p.resolve().as_posix().replace(":", r"\:")
    return f"'{s}'"


def lut_filter(name: str, intensity: float = 1.0, protect_skin: float = 0.85) -> str:
    return f"format=rgb24,lut3d=file={_ff_path(cube_path(name, intensity, protect_skin))}:interp=tetrahedral,format=yuv420p"


# ---------------------------------------------------------------- match


def _sample_rgb(src: Path, start: float, dur: float, n: int = 6) -> np.ndarray:
    """Média R,G,B dos meios-tons (luma 0.18–0.85) de n frames pequenos."""
    w, h = 72, 128
    acc = []
    for k in range(n):
        t = start + dur * (k + 0.5) / n
        out = subprocess.run(
            ["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(src), "-frames:v", "1",
             "-vf", f"scale={w}:{h}:flags=area,format=rgb24", "-f", "rawvideo", "-"],
            capture_output=True).stdout
        if len(out) == w * h * 3:
            acc.append(np.frombuffer(out, np.uint8).reshape(-1, 3) / 255.0)
    if not acc:
        return np.array([0.5, 0.5, 0.5])
    px = np.concatenate(acc)
    y = _luma(px)
    m = (y > 0.18) & (y < 0.85)
    mid = px[m] if m.sum() > 50 else px
    # balanço de branco só nas áreas quase neutras (parede, branco, cinza): roupa colorida
    # em cena não pode "puxar" a correção. Luz = meios-tons; cor = neutros reescalados.
    _, sat = _hsv_hs(mid)
    neu = mid[sat < 0.18]
    if len(neu) < 60:
        neu = mid[sat < np.quantile(sat, 0.25)]
    yl = float(_luma(mid).mean())
    c = neu.mean(0)
    return c * (yl / max(float(_luma(c)), 1e-4))


def match_filters(segs: list[tuple[Path, float, float]], ref_index: int | None = None) -> list[str]:
    means = [_sample_rgb(s, a, d) for s, a, d in segs]
    if not means:
        return []
    M = np.array(means)
    ref = M[ref_index] if ref_index is not None else np.median(M, 0)
    ref_y = float(_luma(ref))
    out = []
    for m in M:
        y = float(_luma(m))
        gy = float(np.clip(ref_y / max(y, 1e-3), 0.90, 1.10))           # luz
        chroma = (ref / max(ref_y, 1e-3)) / (m / max(y, 1e-3))          # cor
        chroma = np.clip(chroma, 0.94, 1.06)
        g = gy * chroma
        if np.all(np.abs(g - 1) < 0.008):
            out.append("")
        else:
            out.append(f"colorchannelmixer=rr={g[0]:.4f}:gg={g[1]:.4f}:bb={g[2]:.4f}")
    return out


# ---------------------------------------------------------------- grammar


def is_composite(grade_field: str | None) -> bool:
    if not grade_field:
        return False
    toks = grade_field.split("+")
    return any(t.startswith("lut:") or t == "match" for t in toks) and all(
        t == "auto" or t == "match" or t.startswith("lut:") or ("=" not in t and "," not in t) for t in toks)


def _parse_lut(tok: str) -> str:
    body = tok[4:]
    name, _, k = body.partition("@")
    return lut_filter(name, float(k) if k else 1.0)


def segment_filters(grade_field: str, segs: list[tuple[Path, float, float]]) -> list[str]:
    """Um filtro por trecho, na ordem dos tokens. Só chamar se is_composite()."""
    from grade import auto_grade_for_clip, get_preset  # mesmo diretório
    per = [[] for _ in segs]
    for tok in grade_field.split("+"):
        if tok == "auto":
            for i, (s, a, d) in enumerate(segs):
                per[i].append(auto_grade_for_clip(s, start=a, duration=d, verbose=False)[0])
        elif tok == "match":
            for i, f in enumerate(match_filters(segs)):
                per[i].append(f)
        elif tok.startswith("lut:"):
            f = _parse_lut(tok)
            for p in per:
                p.append(f)
        else:
            f = get_preset(tok)
            for p in per:
                p.append(f)
    return [",".join(x for x in p if x) for p in per]


def single_filter(grade_field: str) -> str:
    """Versão sem 'auto'/'match' (um filtro só, ex.: pra grade.py --candidates)."""
    from grade import get_preset
    parts = []
    for tok in grade_field.split("+"):
        if tok.startswith("lut:"):
            parts.append(_parse_lut(tok))
        elif tok not in ("auto", "match"):
            parts.append(get_preset(tok))
    return ",".join(p for p in parts if p)


# ---------------------------------------------------------------- CLI


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--cube")
    ap.add_argument("--sheet", type=Path, help="vídeo: folha com o mesmo frame em todos os looks")
    ap.add_argument("--looks", help="lista separada por vírgula (padrão: todos)")
    ap.add_argument("--intensity", type=float, default=0.8)
    ap.add_argument("--at", type=float)
    ap.add_argument("-o", "--output", type=Path)
    a = ap.parse_args()
    if a.list:
        for k, (d, _) in LOOKS.items():
            print(f"  {k:16s} {d}")
        return
    if a.cube:
        p = cube_path(a.cube, a.intensity)
        if a.output:
            a.output.write_bytes(p.read_bytes())
        print(a.output or p)
        return
    if a.sheet:
        names = a.looks.split(",") if a.looks else list(LOOKS)
        spec = ";".join(["original="] + [f"{n}={lut_filter(n, a.intensity)}" for n in names])
        here = Path(__file__).resolve().parent
        cmd = [sys.executable, str(here / "grade.py"), str(a.sheet), "-o", str(a.output or "looks.png"),
               "--candidates", spec]
        if a.at is not None:
            cmd += ["--frame", str(a.at)]
        subprocess.run(cmd, check=True)
        return
    ap.print_help()


if __name__ == "__main__":
    main()
