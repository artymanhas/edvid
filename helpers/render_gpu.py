"""Render an Edvid Remotion project using the local GPU where supported.

Old Remotion packages are upgraded together only when this helper is used on
that project. Existing source components, cuts and outputs are not rewritten.
"""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from gpu_runtime import has_nvenc

TARGET_VERSION = "4.0.539"
MIN_NVENC_VERSION = (4, 0, 484)


def version(value):
    match = re.search(r"(\d+)\.(\d+)\.(\d+)", str(value))
    return tuple(map(int, match.groups())) if match else (0, 0, 0)


def backup(path, directory):
    if path.is_file():
        directory.mkdir(exist_ok=True)
        shutil.copy2(path, directory / path.name)


def npm_command(args, cwd):
    # Run the installed official npm JS entry point; no .cmd/shell interpolation.
    node = shutil.which("node")
    npm = shutil.which("npm")
    if not node or not npm:
        raise RuntimeError("Node.js e npm precisam estar instalados para a Fase 2.")
    for base in (Path(npm).parent, Path(node).parent):
        cli = base / "node_modules/npm/bin/npm-cli.js"
        if cli.is_file():
            subprocess.run([node, str(cli), *args], cwd=cwd, check=True)
            return
    raise RuntimeError("Não encontrei a instalação oficial do npm ao lado do Node.js.")


def prepare(project):
    manifest = project / "package.json"
    data = json.loads(manifest.read_text(encoding="utf-8-sig"))
    dependency = next((data.get(section, {}).get("remotion") for section in ("dependencies", "devDependencies")
                       if data.get(section, {}).get("remotion")), None)
    if not dependency:
        raise ValueError("Esta pasta não contém um projeto Remotion.")
    old = version(dependency) < MIN_NVENC_VERSION
    config = project / "remotion.config.ts"
    original = config.read_text(encoding="utf-8-sig") if config.exists() else "import {Config} from '@remotion/cli/config';\n"
    additions = []
    if "setChromiumOpenGlRenderer" not in original:
        additions.append("Config.setChromiumOpenGlRenderer('angle');")
    if "setHardwareAcceleration" not in original:
        additions.append("Config.setHardwareAcceleration('if-possible');")
    if old or additions:
        saved = project / (".edvid-gpu-backup-" + time.strftime("%Y%m%d-%H%M%S") + "-" + str(time.time_ns() % 1000000))
        saved.mkdir()
        for path in (manifest, project / "package-lock.json", config):
            backup(path, saved)
        if old:
            # Keep every Remotion package on one exact, tested release.
            # This helper does not perform an unbounded upgrade to future releases.
            for section in ("dependencies", "devDependencies", "optionalDependencies"):
                for name in data.get(section, {}):
                    if name == "remotion" or name.startswith("@remotion/"):
                        data[section][name] = TARGET_VERSION
            manifest.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if additions:
            config.write_text(original.rstrip() + "\n\n// Edvid: use a placa compatível, mantendo fallback em outras máquinas.\n" + "\n".join(additions) + "\n", encoding="utf-8")
        print(f"Backup da configuração: {saved.name}", flush=True)
    installed_manifest = project / "node_modules/remotion/package.json"
    installed = json.loads(installed_manifest.read_text(encoding="utf-8"))["version"] if installed_manifest.exists() else "0.0.0"
    if old or version(installed) != version(data.get("dependencies", {}).get("remotion") or data.get("devDependencies", {}).get("remotion")) or not (project / "node_modules/@remotion/cli/remotion-cli.js").exists():
        npm_command(["install", "--no-audit", "--no-fund"], project)


def render(project, composition, output, extra=None, prepare_only=False):
    project = project.resolve()
    if output.resolve().exists() and not prepare_only:
        raise FileExistsError(f"O arquivo de saída já existe: {output}")
    prepare(project)
    if prepare_only:
        return
    extra = extra or []
    if any(arg == "--crf" or arg.startswith("--crf=") for arg in extra):
        raise ValueError("CRF não é compatível com NVENC. Use --video-bitrate para controlar a qualidade.")
    node = shutil.which("node")
    cli = project / "node_modules/@remotion/cli/remotion-cli.js"
    if not node or not cli.exists():
        raise RuntimeError("A instalação do Remotion não foi concluída.")
    gpu = has_nvenc()
    args = [node, str(cli), "render", composition, str(output.resolve()), "--codec=h264",
            "--gl=angle", "--hardware-acceleration=" + ("required" if gpu else "disable"),
            "--color-space=bt709", "--log=verbose"]
    if not any(arg.startswith("--concurrency") for arg in extra):
        args += ["--concurrency=" + str(max(1, min(4, (os.cpu_count() or 4) // 3)))]
    if not any(arg.startswith("--video-bitrate") for arg in extra):
        args += ["--video-bitrate=16M"]
    args += extra
    output.parent.mkdir(parents=True, exist_ok=True)
    print("Render visual: ANGLE + " + ("NVENC obrigatório, validado no driver" if gpu else "codificação de CPU; NVENC indisponível"), flush=True)
    log_path = output.with_suffix(".gpu.log")
    with log_path.open("w", encoding="utf-8") as log:
        result = subprocess.run(args, cwd=project, stdout=log, stderr=subprocess.STDOUT)
    if result.returncode:
        lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        print("\n".join(lines[-20:])[-2500:], flush=True)
        raise RuntimeError(f"O render falhou. Diagnóstico completo: {log_path}")
    print(f"Render concluído: {output}\nDiagnóstico GPU: {log_path}", flush=True)


def main():
    parser = argparse.ArgumentParser(description="Render visual Edvid com GPU local")
    parser.add_argument("project", type=Path, help="pasta remotion da edição")
    parser.add_argument("composition", nargs="?", default="Reels")
    parser.add_argument("-o", "--output", type=Path)
    parser.add_argument("--prepare-only", action="store_true")
    args, extra = parser.parse_known_args()
    project = args.project.resolve()
    output = args.output.resolve() if args.output else project / "out/render.mp4"
    render(project, args.composition, output, extra, args.prepare_only)


if __name__ == "__main__":
    main()
