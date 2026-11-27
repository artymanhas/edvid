"""Monta o pacote de sons "capcut" (assets/shortform/public/sfx/capcut/) a partir da
pasta "WOW - Efeitos Sonoros" (sons REAIS — o sintético foi reprovado no Matheus).

Para cada som: corta o silêncio do começo, normaliza o pico em -1 dBFS, salva WAV 48k
e mede `hit` (segundo do pico de energia) e `onset` (quando começa). O capcut_style.py
usa `hit` pra o pico do whoosh cair EXATAMENTE no corte, e o fim do riser na revelação.
Escolhas feitas com o earshot (rank) em 25/11/2026.

    uv run python helpers/build_capcut_sfx.py
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
WOW = ROOT / "WOW - Efeitos Sonoros"
OUT = ROOT / "assets" / "shortform" / "public" / "sfx" / "capcut"

# categoria -> [(arquivo de origem, nome curto, duração máx s)]
PICK = {
    "whoosh": [("Whoosh 5 - Fast, Airy.wav", "whoosh-1", 1.0),
               ("bambo whoosh.wav", "whoosh-2", 1.0),
               ("Space Woosh.wav", "whoosh-3", 1.6),
               ("ES_Vision Transition - SFX Producer.mp3", "whoosh-4", 1.6),
               ("Movimento.wav", "whoosh-5", 1.4)],
    "impact": [("Barulho para detalhe.wav", "impact-1", 2.0),
               ("Big Drop.mp3", "impact-2", 2.2)],
    "riser":  [("Sharp Riser.wav", "riser-1", 2.4),
               ("Sudden Riser.wav", "riser-2", 2.6)],
    "shutter": [("camera shutter.wav", "shutter-1", 0.7)],
}
CLICK_SRC = ROOT / "assets" / "shortform" / "public" / "sfx" / "caption-click.mp3"  # aprovado no Matheus
SR = 48000


def load(path: Path) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(SR),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32)


def env(x: np.ndarray, win: float = 0.02) -> np.ndarray:
    n = max(1, int(SR * win))
    k = len(x) // n
    return np.sqrt((x[: k * n].reshape(k, n) ** 2).mean(1) + 1e-12)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, list[dict]] = {}
    items = [(c, *t) for c, lst in PICK.items() for t in lst]
    items.append(("click", None, "click-1", 0.6))
    for cat, src_name, short, maxd in items:
        src = CLICK_SRC if src_name is None else WOW / src_name
        x = load(src)
        e = env(x)
        on = int(np.argmax(e > e.max() * 0.08))          # 1º bloco acima de 8% do pico
        start = max(0.0, on * 0.02 - 0.01)
        dst = OUT / f"{short}.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.3f}", "-i", str(src), "-t", f"{maxd:.3f}",
                        "-af", f"afade=t=out:st={max(0.05, maxd - 0.12):.3f}:d=0.12,aresample={SR}",
                        "-ac", "2", str(dst)], check=True)
        y = load(dst)
        peak = float(np.abs(y).max() or 1)
        gain = 10 ** (-1 / 20) / peak
        tmp = dst.with_suffix(".tmp.wav")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(dst), "-af", f"volume={gain:.4f}", str(tmp)], check=True)
        shutil.move(tmp, dst)
        y = load(dst)
        ey = env(y)
        hit = float(np.argmax(ey) * 0.02 + 0.01)
        manifest.setdefault(cat, []).append({"file": f"capcut/{short}.wav", "src": src.name,
                                             "duration": round(len(y) / SR, 3), "hit": round(hit, 3)})
        print(f"  {cat:8s} {short:10s} dur {len(y)/SR:5.2f}s  hit {hit:4.2f}s  ← {src.name}")
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"ok → {OUT}")


if __name__ == "__main__":
    main()
