"""GPU-first Edvid helpers, validated with actual FFmpeg work, not encoder lists.

CPU color/audio filters are preserved. Unsupported source formats retain the
software decoder while still using NVENC when it is available.
"""
from __future__ import annotations
import functools
import json
import os
from pathlib import Path
import subprocess

QUALITY = {
    "draft": ("p1", "28", "ultrafast", "28"),
    "preview": ("p4", "22", "medium", "22"),
    "final": ("p5", "20", "fast", "20"),
    "composite": ("p6", "18", "fast", "18"),
    "social": ("p5", "21", "medium", "21"),
}


def probe_run(args, timeout=20):
    options = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    return subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout, **options)


@functools.lru_cache(maxsize=1)
def has_nvenc():
    if os.environ.get("EDVID_FORCE_CPU") == "1":
        return False
    try:
        # Turing rejects very small frame dimensions; probe at a real video size.
        result = probe_run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
            "-i", "color=c=gray:s=640x360:r=30", "-frames:v", "2", "-an",
            "-c:v", "h264_nvenc", "-preset", "p5", "-f", "null", "-"])
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def encoder_args(quality="final"):
    preset, cq, cpu_preset, crf = QUALITY[quality]
    if has_nvenc():
        return ["-c:v", "h264_nvenc", "-preset", preset, "-rc", "vbr", "-cq", cq, "-b:v", "0"]
    return ["-c:v", "libx264", "-preset", cpu_preset, "-crf", crf]


@functools.lru_cache(maxsize=128)
def _decode_probe(source, mtime, size):
    if not has_nvenc():
        return False
    try:
        info = probe_run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
            "stream=codec_name,pix_fmt", "-of", "json", source])
        stream = json.loads(info.stdout)["streams"][0]
        if stream.get("codec_name") not in {"h264", "hevc", "av1", "vp8", "vp9", "mpeg2video", "mpeg4", "vc1", "mjpeg"}:
            return False
        fmt = "p010le" if "10" in stream.get("pix_fmt", "") else "nv12"
        result = probe_run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-hwaccel", "cuda",
            "-hwaccel_output_format", "cuda", "-i", source, "-frames:v", "1", "-an",
            "-vf", f"hwdownload,format={fmt}", "-f", "null", "-"])
        return result.returncode == 0
    except (OSError, ValueError, IndexError, KeyError, subprocess.SubprocessError):
        return False


def can_decode(source):
    path = Path(source).resolve()
    try:
        stat = path.stat()
        return _decode_probe(str(path), stat.st_mtime_ns, stat.st_size)
    except OSError:
        return False


def decoder_args(source, resident=False):
    if not can_decode(source):
        return []
    return ["-hwaccel", "cuda"] + (["-hwaccel_output_format", "cuda"] if resident else [])


@functools.lru_cache(maxsize=1)
def cuda_scale_available():
    if not has_nvenc(): return False
    try:
        filters = probe_run(["ffmpeg", "-hide_banner", "-filters"]).stdout.decode(errors="replace")
        return "scale_cuda" in filters and "pad_cuda" in filters
    except (OSError, subprocess.SubprocessError):
        return False


def cuda_social_filter():
    return ("scale_cuda=w=1080:h=1920:force_original_aspect_ratio=decrease:force_divisible_by=2:format=nv12,"
            "pad_cuda=w=1080:h=1920:x=(ow-iw)/2:y=(oh-ih)/2:color=black,setsar=1,"
            "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv")
