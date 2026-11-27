"""Encode a social-sized copy of the delivered Reel.

Preserves the grade master and creates an SDR Rec.709 social copy:
1080×1920, H.264 high, NVENC CQ 21 (CPU CRF 21 fallback), AAC 128k,
faststart. Compatible sources use NVDEC and CUDA resize/padding as well.

Usage:
    uv run python helpers/encode_social.py <edit>/final.mp4
    uv run python helpers/encode_social.py <edit>/final.mp4 -o <edit>/final-social.mp4
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import uuid
from pathlib import Path
from gpu_runtime import encoder_args, decoder_args, cuda_scale_available, can_decode, cuda_social_filter


def probe_field(path: Path, key: str) -> str:
    out = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", f"stream={key}",
            "-of", "default=nw=1:nk=1", str(path),
        ],
        capture_output=True, text=True, check=False,
    )
    return (out.stdout or "").strip()


def encode(src: Path, dest: Path) -> None:
    if src.resolve() == dest.resolve():
        raise ValueError("A copia social deve ter um caminho diferente do original")
    if dest.exists():
        raise FileExistsError(f"Destino ja existe: {dest}")
    primaries = probe_field(src, "color_primaries")
    transfer = probe_field(src, "color_transfer")
    if primaries == "bt2020" or transfer in {"smpte2084", "arib-std-b67"}:
        raise ValueError("Converta HDR/BT.2020 para Rec.709 na Fase 1 antes desta exportacao")
    dest.parent.mkdir(parents=True, exist_ok=True)
    gpu_filters = cuda_scale_available() and can_decode(src)
    temporary = dest.with_name(dest.stem + ".encoding-" + uuid.uuid4().hex + ".mp4")
    cpu_filter = ("scale=1080:1920:force_original_aspect_ratio=decrease,"
                  "pad=1080:1920:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p,"
                  "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv")
    def command(use_gpu_filters):
        return [
        "ffmpeg", "-n", *decoder_args(src, resident=use_gpu_filters), "-i", str(src),
        "-map", "0:v:0", "-map", "0:a:0?",
        *encoder_args("social"),
        "-profile:v", "high", "-level", "4.2",
        "-pix_fmt", "cuda" if use_gpu_filters else "yuv420p",
        "-vf", cuda_social_filter() if use_gpu_filters else cpu_filter,
        "-colorspace", "bt709", "-color_primaries", "bt709",
        "-color_trc", "bt709", "-color_range", "tv",
        "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart",
        str(temporary),
    ]
    try:
        proc = subprocess.run(command(gpu_filters), capture_output=True, text=True)
        if proc.returncode and gpu_filters:
            temporary.unlink(missing_ok=True)
            print("Filtro CUDA incompatível com esta fonte; preservando filtros de cor no CPU e codificação NVENC.")
            proc = subprocess.run(command(False), capture_output=True, text=True)
            gpu_filters = False
        if proc.returncode:
            sys.stderr.write(proc.stderr[-2000:])
            raise SystemExit(proc.returncode)
        if dest.exists():
            raise FileExistsError(f"Destino foi criado durante a exportação: {dest}")
        temporary.rename(dest)
        print("Exportação: " + ("NVDEC + escala/padding CUDA + NVENC" if gpu_filters else "filtros de CPU + " + encoder_args("social")[1]))
    finally:
        temporary.unlink(missing_ok=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="social encode of final.mp4")
    ap.add_argument("src", type=Path, help="edit/final.mp4")
    ap.add_argument("-o", "--output", type=Path, default=None)
    args = ap.parse_args()
    src = args.src.resolve()
    if not src.exists():
        raise SystemExit(f"não achei {src}")
    dest = args.output.resolve() if args.output else src.with_name("final-social.mp4")
    encode(src, dest)
    src_kb = src.stat().st_size / 1024
    dst_kb = dest.stat().st_size / 1024
    print(
        f"encode_social {dest.name}  "
        f"{src_kb:.0f}k → {dst_kb:.0f}k  "
        f"{probe_field(dest, 'width')}x{probe_field(dest, 'height')}  "
        f"{probe_field(dest, 'codec_name')}"
    )


if __name__ == "__main__":
    main()
