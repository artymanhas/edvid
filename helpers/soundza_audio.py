"""Soundza direto no Edvid: conectar, buscar faixas/SFX e baixar para a edição.

Não depende do Lume nem de um MCP instalado. Use `--help` e references/soundza.md.
Credenciais ficam apenas no .env da skill; arquivos de mídia ficam no projeto.
"""
from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import math
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import uuid
import webbrowser
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urljoin, urlparse

import requests

ROOT = Path(__file__).resolve().parents[1]
API = "https://api.soundza.com/v1"
MAX_BYTES = 100 * 1024 * 1024


class SoundzaError(RuntimeError):
    pass


def emit(value):
    print(json.dumps(value, ensure_ascii=False), flush=True)


def now():
    return datetime.now(timezone.utc).isoformat()


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def load_key(root=ROOT):
    key = os.environ.get("SOUNDZA_API_KEY", "").strip()
    if key:
        return key
    env = Path(root) / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            match = re.match(r"^\s*(?:export\s+)?SOUNDZA_API_KEY\s*=\s*(.*?)\s*$", line)
            if match:
                return match[1].strip().strip("\"'")
    return ""


def save_key(key, root=ROOT):
    if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{16,512}", key):
        raise SoundzaError("O Soundza devolveu uma chave inválida; nada foi gravado.")
    env = Path(root) / ".env"
    text = env.read_text(encoding="utf-8-sig") if env.exists() else ""
    lines = text.splitlines()
    matching = [i for i, line in enumerate(lines) if re.match(r"^\s*(?:export\s+)?SOUNDZA_API_KEY\s*=", line)]
    if len(matching) > 1:
        raise SoundzaError("Há mais de uma configuração Soundza no .env. Revise antes de conectar.")
    if matching:
        lines[matching[0]] = "SOUNDZA_API_KEY=" + key
    else:
        lines.append("SOUNDZA_API_KEY=" + key)
    temp = env.with_name(".env.soundza." + uuid.uuid4().hex + ".tmp")
    try:
        temp.write_text("\n".join(lines) + "\n", encoding="utf-8")
        os.chmod(temp, 0o600)
        os.replace(temp, env)
    finally:
        temp.unlink(missing_ok=True)


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", value):
        raise SoundzaError("Escolha um identificador ou slug válido do Soundza.")
    return value


class Client:
    def __init__(self, key=None, root=ROOT):
        self.root = Path(root)
        self.key = load_key(root) if key is None else key
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "Edvid-Soundza/1.0", "Accept": "application/json"})

    def headers(self):
        return {"Authorization": "Bearer " + self.key} if self.key else {}

    def json(self, route, params=None):
        response = self.session.get(API + route, params=params, headers=self.headers(), timeout=(10, 45), allow_redirects=False)
        try:
            if response.status_code == 401:
                raise SoundzaError("Conecte sua conta gratuita: execute soundza_audio.py connect.")
            if response.status_code == 429:
                raise SoundzaError("Limite temporário do Soundza. Aguarde " + str(response.headers.get("Retry-After", "alguns")) + " segundos e tente novamente.")
            if response.status_code != 200:
                raise SoundzaError(f"Soundza respondeu {response.status_code}. Tente novamente mais tarde.")
            return response.json()
        finally:
            response.close()

    def search(self, query, kind="music", count=5, min_duration=None, max_duration=None, vocals="none"):
        if kind not in ("music", "sfx") or not isinstance(count, int) or not 1 <= count <= 20:
            raise SoundzaError("Tipo ou quantidade de resultados inválidos.")
        query = str(query).strip()
        if not 1 <= len(query) <= 200:
            raise SoundzaError("Descreva a busca em até 200 caracteres.")
        minimum = (60.0 if kind == "music" else 0.05) if min_duration is None else float(min_duration)
        maximum = (None if kind == "music" else 8.0) if max_duration is None else float(max_duration)
        if not math.isfinite(minimum) or minimum <= 0 or (maximum is not None and (not math.isfinite(maximum) or maximum < minimum)):
            raise SoundzaError("Escolha durações válidas para a busca.")
        sound_type = "music" if kind == "music" else "sound_effect"
        params = {"q": query, "type": sound_type, "min_duration": minimum, "per_page": min(count * 3, 50)}
        if maximum is not None:
            params["max_duration"] = maximum
        if kind == "music":
            params["form"] = "track"
            if vocals != "any":
                params["vocals"] = vocals
        result = self.json("/sounds/search", params)
        sounds = []
        for sound in result.get("sounds", []):
            duration = float(sound.get("duration") or 0)
            form = str(sound.get("form") or "track").lower()
            if str(sound.get("type", "")).lower() != sound_type or duration < minimum or (maximum is not None and duration > maximum):
                continue
            if kind == "music" and form != "track":
                continue
            sounds.append({k: sound.get(k) for k in ("id", "title", "url", "description", "duration", "bpm", "key", "form", "vocals", "tags", "creator", "license", "preview_files")})
        return {"provider": "Soundza", "authenticated": bool(self.key), "query": query, "type": kind, "search_id": result.get("search_id"), "relaxed_filters": result.get("relaxed_filters", []), "sounds": sounds[:count]}

    def connect(self, no_browser=False):
        response = self.session.post(API + "/auth/device", json={"client_name": "Edvid", "project_kind": "video_tool", "project": "Busca de trilhas completas e efeitos sonoros para editar vídeos no Edvid"}, timeout=(10, 30), allow_redirects=False)
        try:
            if response.status_code not in (200, 201):
                raise SoundzaError("O Soundza não iniciou a conexão. Tente novamente mais tarde.")
            device = response.json()
        finally:
            response.close()
        url = device.get("verification_uri_complete", "")
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.hostname != "soundza.com" or parsed.username or parsed.password:
            raise SoundzaError("O endereço de autorização recebido não pertence ao Soundza.")
        secret = device.get("device_code")
        if not secret:
            raise SoundzaError("O Soundza não retornou o código de conexão.")
        interval = max(5, int(device.get("interval", 5)))
        expires = max(1, min(600, int(device.get("expires_in", 600))))
        emit({"status": "awaiting_user", "url": url, "code": device.get("user_code"), "expiresIn": expires})
        if not no_browser:
            webbrowser.open(url)
        deadline = time.monotonic() + expires
        while time.monotonic() < deadline:
            time.sleep(interval)
            response = self.session.post(API + "/auth/token", json={"device_code": secret}, timeout=(10, 30), allow_redirects=False)
            try:
                data = response.json()
                if response.status_code == 200 and data.get("access_token"):
                    save_key(data["access_token"], self.root)
                    self.key = data["access_token"]
                    emit({"status": "connected", "provider": "Soundza", "saved": True})
                    return
                error = data.get("error")
                code = error.get("code") if isinstance(error, dict) else error
                if code == "authorization_pending":
                    continue
                if code == "slow_down" or response.status_code == 429:
                    interval = max(interval + 5, int(data.get("interval", interval + 5)))
                    continue
                if code in ("access_denied", "expired_token"):
                    raise SoundzaError("Conexão recusada ou expirada. Inicie uma nova conexão quando quiser.")
                raise SoundzaError("O Soundza não concluiu a conexão. A chave anterior foi preservada.")
            finally:
                response.close()
        raise SoundzaError("O prazo da conexão terminou. Execute connect novamente para receber outro link.")

    def registry(self):
        path = self.root / ".soundza" / "downloads.json"
        if not path.exists():
            return {"sounds": {}}
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data.get("sounds"), dict):
            raise SoundzaError("O registro Soundza precisa ser revisado antes de outro download.")
        return data

    def fetch(self, sound_id, output, search_id=None, edit_data=None):
        if not self.key:
            raise SoundzaError("O download exige conectar a conta gratuita: soundza_audio.py connect.")
        sound_id = identifier(sound_id)
        output = Path(output).resolve()
        if output.suffix.lower() not in (".mp3", ".wav", ".flac"):
            raise SoundzaError("Escolha uma saída MP3, WAV ou FLAC.")
        if output.exists():
            raise SoundzaError("O arquivo de destino já existe. Escolha outro nome para preservar a edição.")
        if edit_data:
            validate_attachment(edit_data, output)
        registry = self.registry()
        if sound_id not in registry["sounds"] and len(registry["sounds"]) >= 500:
            raise SoundzaError("O limite local de 500 áudios Soundza foi atingido. Revise a biblioteca antes de baixar outros.")
        sound = self.json("/sounds/" + quote(sound_id, safe=""))
        sound = sound.get("sound", sound)
        if not isinstance(sound, dict) or not sound.get("id"):
            raise SoundzaError("O Soundza não retornou os dados deste áudio.")
        if edit_data and str(sound.get("type", "")).lower() != "music":
            raise SoundzaError("Somente música pode ser anexada como trilha. Baixe efeitos sem --attach.")
        ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
        if not ffmpeg or not ffprobe:
            raise SoundzaError("FFmpeg e FFprobe precisam estar disponíveis no Edvid para validar o áudio.")
        output.parent.mkdir(parents=True, exist_ok=True)
        temp = output.with_name(output.stem + ".soundza-" + uuid.uuid4().hex + ".download")
        converted = output.with_name(output.stem + ".soundza-" + uuid.uuid4().hex + output.suffix)
        try:
            self.download(sound_id, temp, search_id)
            original = probe(temp, ffprobe)
            if original["duration"] > 3600:
                raise SoundzaError("Escolha um áudio com até uma hora.")
            codec = {".mp3": ["-c:a", "libmp3lame", "-b:a", "320k"], ".wav": ["-c:a", "pcm_s24le"], ".flac": ["-c:a", "flac"]}[output.suffix.lower()]
            process = subprocess.run([ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", str(temp), "-vn", "-ar", "48000", "-ac", "2", *codec, str(converted)], capture_output=True, timeout=180)
            if process.returncode:
                raise SoundzaError("Não foi possível preparar o áudio baixado para o Edvid.")
            measured = probe(converted, ffprobe)
            digest = hashlib.sha256(converted.read_bytes()).hexdigest()
            # Hard link fails if another process created the target meanwhile.
            os.link(converted, output)
            metadata = {"provider": "Soundza", "id": sound["id"], "title": sound.get("title"), "source": sound.get("url"), "type": sound.get("type"), "creator": sound.get("creator"), "license": sound.get("license"), "attribution": sound.get("attribution"), "tags": sound.get("tags"), "downloadedAt": now(), "sha256": digest, **measured}
            atomic_json(output.with_name(output.name + ".soundza.json"), metadata)
            registry["sounds"][sound_id] = {"title": sound.get("title"), "lastDownloadedAt": now(), "path": str(output), "source": sound.get("url")}
            atomic_json(self.root / ".soundza" / "downloads.json", registry)
            if edit_data:
                attach_soundtrack(edit_data, output)
            return {"status": "downloaded", "file": str(output), "metadata": str(output) + ".soundza.json", "attached": bool(edit_data), **measured}
        finally:
            temp.unlink(missing_ok=True)
            converted.unlink(missing_ok=True)

    def download(self, sound_id, output, search_id=None):
        url = API + "/sounds/" + quote(sound_id, safe="") + "/file"
        params = {"search_id": search_id} if search_id else None
        for hop in range(6):
            parsed = urlparse(url)
            if parsed.scheme != "https" or parsed.username or parsed.password or (parsed.port and parsed.port != 443):
                raise SoundzaError("O provedor enviou um endereço de download inválido.")
            addresses = socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)
            if not addresses or any(not ipaddress.ip_address(entry[4][0]).is_global for entry in addresses):
                raise SoundzaError("O endereço de download não é público.")
            # A chave é enviada apenas ao host oficial, nunca ao CDN redirecionado.
            headers = self.headers() if parsed.hostname == "api.soundza.com" else {}
            response = requests.get(url, params=params, headers=headers, timeout=(10, 90), allow_redirects=False, stream=True)
            params = None
            try:
                if response.status_code in (301, 302, 303, 307, 308):
                    location = response.headers.get("Location")
                    if not location:
                        raise SoundzaError("O provedor não informou o arquivo para download.")
                    url = urljoin(url, location)
                    continue
                if response.status_code in (401, 403):
                    raise SoundzaError("O download não foi autorizado. Confira a conexão com o Soundza.")
                if response.status_code == 429:
                    raise SoundzaError("O limite de downloads do Soundza foi atingido. Aguarde para baixar mais.")
                if response.status_code != 200:
                    raise SoundzaError(f"Não foi possível baixar o arquivo ({response.status_code}).")
                if int(response.headers.get("Content-Length", 0)) > MAX_BYTES:
                    raise SoundzaError("O áudio ultrapassa o limite de 100 MB.")
                size = 0
                with Path(output).open("xb") as stream:
                    for chunk in response.iter_content(1024 * 128):
                        size += len(chunk)
                        if size > MAX_BYTES:
                            raise SoundzaError("O áudio ultrapassa o limite de 100 MB.")
                        stream.write(chunk)
                if size < 32:
                    raise SoundzaError("O provedor devolveu um arquivo vazio ou incompleto.")
                return
            finally:
                response.close()
        raise SoundzaError("O provedor redirecionou o download muitas vezes.")

    def audit(self, since):
        result = self.json("/removals", {"since": since})
        return {"provider": "Soundza", "since": since, "removals": result, "action": "Review removed IDs against .soundza/downloads.json; no local files were deleted."}


def probe(file, executable=None):
    process = subprocess.run([executable or "ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,codec_name,sample_rate,channels", "-of", "json", str(file)], capture_output=True, text=True, timeout=30)
    if process.returncode:
        raise SoundzaError("O arquivo recebido não contém um áudio válido.")
    data = json.loads(process.stdout)
    audio = next((item for item in data.get("streams", []) if item.get("codec_type") == "audio"), None)
    duration = float(data.get("format", {}).get("duration", 0))
    if not audio or not math.isfinite(duration) or duration <= 0:
        raise SoundzaError("O arquivo recebido não contém um áudio válido.")
    return {"duration": round(duration, 4), "codec": audio.get("codec_name"), "sampleRate": int(audio.get("sample_rate") or 0), "channels": audio.get("channels")}


def validate_attachment(edit_data, audio):
    edit_data = Path(edit_data).resolve()
    if not edit_data.is_file():
        raise SoundzaError("O edit-data.json da edição ainda não existe.")
    try:
        relative = Path(audio).resolve().relative_to(edit_data.parent)
    except ValueError:
        raise SoundzaError("Salve a trilha dentro da pasta public que contém o edit-data.json.") from None
    data = json.loads(edit_data.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or not isinstance(data.get("soundtrack", {}), dict):
        raise SoundzaError("A configuração de trilha do projeto não é válida.")
    return edit_data, relative, data


def attach_soundtrack(edit_data, audio):
    path, relative, data = validate_attachment(edit_data, audio)
    if not Path(audio).is_file():
        raise SoundzaError("Baixe o áudio antes de ativar a trilha.")
    backup = path.with_name(path.stem + ".before-soundza-" + uuid.uuid4().hex[:8] + path.suffix)
    shutil.copy2(path, backup)
    soundtrack = dict(data.get("soundtrack", {}))
    soundtrack.update({"enabled": True, "file": relative.as_posix()})
    soundtrack.setdefault("volume", 0.0445)
    data["soundtrack"] = soundtrack
    atomic_json(path, data)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Soundza direto no Edvid — músicas completas e efeitos sonoros")
    sub = parser.add_subparsers(dest="command", required=True)
    connect = sub.add_parser("connect", help="Conectar sua conta Soundza gratuita uma vez")
    connect.add_argument("--no-browser", action="store_true")
    status = sub.add_parser("status", help="Conferir a conexão sem mostrar a chave")
    status.add_argument("--verify", action="store_true")
    search = sub.add_parser("search", help="Buscar faixas completas ou efeitos")
    search.add_argument("query")
    search.add_argument("--type", choices=["music", "sfx"], default="music")
    search.add_argument("--count", type=int, default=5)
    search.add_argument("--min-duration", type=float)
    search.add_argument("--max-duration", type=float)
    search.add_argument("--vocals", choices=["none", "backing", "lead", "any"], default="none")
    search.add_argument("--save", type=Path, help="Salvar os resultados dentro da pasta edit do projeto")
    download = sub.add_parser("download", help="Baixar o áudio selecionado e validar para o Edvid")
    download.add_argument("id")
    download.add_argument("--out", type=Path, required=True)
    download.add_argument("--search-id")
    download.add_argument("--attach", type=Path, help="Ativar a música no edit-data.json escolhido")
    audit = sub.add_parser("audit", help="Listar retiradas do catálogo para revisar arquivos salvos")
    audit.add_argument("--since", required=True)
    args = parser.parse_args()
    client = Client()
    try:
        if args.command == "connect":
            client.connect(args.no_browser)
        elif args.command == "status":
            verified = False
            if args.verify and client.key:
                client.search("pop", count=1)
                verified = True
            emit({"provider": "Soundza", "configured": bool(client.key), "verified": verified})
        elif args.command == "search":
            result = client.search(args.query, args.type, args.count, args.min_duration, args.max_duration, args.vocals)
            if args.save:
                atomic_json(args.save, result)
            emit(result)
        elif args.command == "download":
            emit(client.fetch(args.id, args.out, args.search_id, args.attach))
        else:
            emit(client.audit(args.since))
    except (SoundzaError, requests.RequestException, OSError, ValueError, subprocess.TimeoutExpired) as error:
        message = str(error) if isinstance(error, SoundzaError) else "A conexão ou o processamento de áudio falhou. Confira a internet, o destino e as ferramentas do Edvid."
        if client.key:
            message = message.replace(client.key, "[chave protegida]")
        emit({"status": "error", "message": message})
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
