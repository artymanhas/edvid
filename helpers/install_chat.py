"""Install the optional Claude SDK in a separate runtime; no API keys needed."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

SDK_VERSION = "0.2.174"


def main():
    parser = argparse.ArgumentParser(description="Configurar Codex e Claude Code no editor Edvid")
    parser.add_argument("--runtime", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    runtime = (args.runtime or root / ".chat-venv").resolve()
    uv = shutil.which("uv")
    if not uv:
        raise SystemExit("O uv precisa estar instalado, conforme a instalação do Edvid.")
    python = runtime / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.exists():
        subprocess.run([uv, "venv", "--python", sys.executable, str(runtime)], check=True)
    subprocess.run([uv, "pip", "install", "--python", str(python), f"claude-agent-sdk=={SDK_VERSION}"], check=True)
    print("Suporte à conversa configurado. Codex e Claude usam o login dos aplicativos instalados.")


if __name__ == "__main__":
    main()
