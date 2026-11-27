"""Open the installed Edvid editor for a chosen folder, with both chat engines."""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser


def choose_folder():
    try:
        import tkinter as tk
        from tkinter import filedialog
        window = tk.Tk(); window.withdraw()
        folder = filedialog.askdirectory(title="Edvid — escolha a pasta dos vídeos ou do projeto")
        window.destroy()
        return folder
    except Exception:
        if os.name != "nt":
            return input("Pasta dos vídeos ou do projeto: ").strip()
        code = "[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); Add-Type -AssemblyName System.Windows.Forms; $edvidDialog = New-Object System.Windows.Forms.FolderBrowserDialog; $edvidDialog.Description = 'Edvid — escolha a pasta dos vídeos ou do projeto'; if ($edvidDialog.ShowDialog() -eq 'OK') { [Console]::Write($edvidDialog.SelectedPath) }"
        result = subprocess.run(["powershell.exe", "-NoProfile", "-STA", "-Command", code], capture_output=True, text=True, encoding="utf-8",
                                creationflags=subprocess.CREATE_NO_WINDOW)
        return result.stdout.strip()


def main():
    parser = argparse.ArgumentParser(description="Abrir Edvid com Codex e Claude Code")
    parser.add_argument("--root", type=Path)
    args = parser.parse_args()
    value = str(args.root) if args.root else choose_folder()
    if not value: return
    source = Path(value).expanduser().resolve(strict=True)
    if not source.is_dir(): raise SystemExit("Escolha uma pasta.")
    existing = source.name.lower().startswith("edit") or any((source / name).is_file() for name in ("state.json", "edl.json", "project.md"))
    root = source if existing else source / "edit"
    root.mkdir(exist_ok=True)
    if not (root / "state.json").exists():
        (root / "state.json").write_text(json.dumps({"project": source.name, "phase": 1, "video": "cut.mp4", "fps": 30,
            "message": "Converse com Codex ou Claude Code para começar."}, ensure_ascii=False, indent=2), encoding="utf-8")
    skill = Path(__file__).resolve().parent.parent
    for port in range(4820, 4860):
        with socket.socket() as probe:
            try: probe.bind(("127.0.0.1", port))
            except OSError: continue
        break
    else: raise SystemExit("Feche uma das janelas do editor antes de abrir outro projeto.")
    out = (root / ".edvid-preview.log").open("a", encoding="utf-8")
    options = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
    process = subprocess.Popen([sys.executable, str(skill / "helpers/preview_server.py"), "--root", str(root), "--port", str(port)],
        cwd=skill, stdin=subprocess.DEVNULL, stdout=out, stderr=out, **options)
    out.close()
    url = f"http://127.0.0.1:{port}"
    for _ in range(60):
        if process.poll() is not None: raise SystemExit("Não foi possível abrir o editor. Confira .edvid-preview.log na pasta do projeto.")
        try:
            with urllib.request.urlopen(url + "/api/chat/state", timeout=1): pass
            webbrowser.open(url)
            return
        except OSError: time.sleep(.2)
    process.terminate()
    raise SystemExit("O editor demorou para iniciar. Tente novamente.")


if __name__ == "__main__":
    main()
