"""Project-scoped Codex/Claude chat for the local Edvid preview.

Credentials stay in the installed clients. No shell command is built from chat
text. Only one engine may work on a project at a time; approvals are explicit.
"""
from __future__ import annotations

import json
import os
import queue
import secrets
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

PROVIDERS = {"codex": "Codex", "claude": "Claude Code"}


class ProjectLease:
    """OS-released project lock, also shared by different preview processes."""
    def __init__(self, root):
        self.file = (root / ".edvid-agent.lock").open("a+b")
        self.file.seek(0, 2)
        if not self.file.tell():
            self.file.write(b"0"); self.file.flush()
        self.file.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.file.close()
            raise ValueError("Este projeto já está sendo editado em outra janela. Aguarde a conclusão.") from None

    def close(self):
        self.file.close()


def spawn(args, **kwargs):
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    return subprocess.Popen(args, **kwargs)


def executable(name):
    # Windows npm .cmd/.ps1 shims cannot be executed without a shell. Resolve
    # the installed native Claude executable instead of interpolating a shell.
    found = shutil.which(name)
    if name == "claude" and os.name == "nt":
        candidates = [Path(os.environ.get("APPDATA", "")) / "npm/node_modules/@anthropic-ai/claude-code/bin/claude.exe",
                      Path.home() / ".local/bin/claude.exe"]
        if found and Path(found).suffix.lower() == ".exe":
            candidates.insert(0, Path(found))
        return next((str(p) for p in candidates if p.is_file()), None)
    return found


class CodexRPC:
    def __init__(self, exe, root, notify, server_request):
        self.notify, self.server_request = notify, server_request
        self.pending, self.lock, self.write_lock = {}, threading.Lock(), threading.Lock()
        self.counter = 0
        self.proc = spawn([exe, "app-server", "--listen", "stdio://"], cwd=root,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          text=True, encoding="utf-8")
        threading.Thread(target=self._read, daemon=True).start()
        self.call("initialize", {"clientInfo": {"name": "edvid_local_chat", "title": "Edvid", "version": "1.0.0"}})
        self.write({"method": "initialized", "params": {}})

    def write(self, value):
        with self.write_lock:
            self.proc.stdin.write(json.dumps(value, ensure_ascii=False) + "\n")
            self.proc.stdin.flush()

    def call(self, method, params, timeout=90):
        with self.lock:
            self.counter += 1
            identifier = self.counter
            reply = queue.Queue()
            self.pending[identifier] = reply
        try:
            self.write({"id": identifier, "method": method, "params": params})
            value = reply.get(timeout=timeout)
            if "error" in value:
                raise RuntimeError(value["error"].get("message", "Falha no Codex"))
            return value.get("result", {})
        except queue.Empty:
            raise RuntimeError("O Codex demorou para responder. Tente novamente.") from None
        finally:
            with self.lock:
                self.pending.pop(identifier, None)

    def _read(self):
        try:
            for line in self.proc.stdout:
                try:
                    value = json.loads(line)
                except ValueError:
                    continue
                if "method" in value:
                    if "id" in value:
                        self.server_request(value)
                    else:
                        self.notify(value)
                else:
                    with self.lock:
                        target = self.pending.get(value.get("id"))
                    if target:
                        target.put(value)
        finally:
            with self.lock:
                for target in self.pending.values():
                    target.put({"error": {"message": "A conexão com o Codex foi encerrada."}})
            self.notify({"method": "edvid/disconnected", "params": {}})

    def close(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()


class ChatBridge:
    def __init__(self, root, skill_dir=None, runtime=None):
        self.root = Path(root).resolve()
        self.skill = Path(skill_dir or Path(__file__).resolve().parent.parent).resolve()
        self.runtime = Path(runtime or self.skill / ".chat-venv")
        self.token = secrets.token_urlsafe(32)
        self.lock = threading.RLock()
        self.path = self.root / ".edvid-chat.json"
        self.revision, self.busy, self.provider = 0, False, None
        self.progress, self.approvals = "", {}
        self.rpc, self.worker, self.turn_id = None, None, None
        self.codex_model = None
        self.lease = None
        self.cancelled, self.done = threading.Event(), threading.Event()
        self.parts, self.current_message = {}, None
        self.sessions = {p: {"sessionId": None, "messages": []} for p in PROVIDERS}
        self.clients = {p: {"label": label, "installed": bool(executable(p)), "authenticated": None}
                        for p, label in PROVIDERS.items()}
        self.last_status = 0.0
        self._load()

    def _load(self):
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
            for p in PROVIDERS:
                session = value.get("sessions", {}).get(p, {})
                if isinstance(session.get("messages"), list):
                    self.sessions[p] = {"sessionId": session.get("sessionId"), "messages": session["messages"]}
                    for message in self.sessions[p]["messages"]:
                        if message.get("status") == "running":
                            message["status"] = "interrupted"
        except (OSError, ValueError, TypeError):
            pass

    def _save(self):
        # Called under the manager lock. Atomic and separate from edit/state data.
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"version": 1, "sessions": self.sessions}, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def refresh_status(self):
        with self.lock:
            if time.monotonic() - self.last_status < 30:
                return
            self.last_status = time.monotonic()
        for provider in PROVIDERS:
            exe = executable(provider)
            status = {"label": PROVIDERS[provider], "installed": bool(exe), "authenticated": False}
            if exe:
                args = [exe, "auth", "status"] if provider == "claude" else [exe, "login", "status"]
                try:
                    proc = spawn(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
                    out, _ = proc.communicate(timeout=12)
                    status["authenticated"] = bool(json.loads(out).get("loggedIn")) if provider == "claude" else proc.returncode == 0
                except subprocess.TimeoutExpired:
                    proc.kill(); proc.communicate()
                    status["detail"] = "Verificação de login demorou; tente enviar uma mensagem."
                except (OSError, ValueError):
                    status["detail"] = "Não foi possível verificar o login."
            if provider == "claude":
                status["runtimeReady"] = self.runtime_python().is_file()
            with self.lock:
                self.clients[provider] = status
                self.revision += 1

    def runtime_python(self):
        return self.runtime / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

    def snapshot(self):
        with self.lock:
            return json.loads(json.dumps({"token": self.token, "revision": self.revision, "busy": self.busy,
                "activeProvider": self.provider, "progress": self.progress, "providers": self.clients,
                "sessions": self.sessions, "approvals": [a["public"] for a in self.approvals.values()]}, ensure_ascii=False))

    def send(self, provider, text, context=None):
        if provider not in PROVIDERS:
            raise ValueError("Escolha Codex ou Claude Code.")
        if not isinstance(text, str) or not text.strip() or len(text) > 20000:
            raise ValueError("Escreva uma mensagem de até 20 mil caracteres.")
        if not executable(provider):
            raise ValueError(f"{PROVIDERS[provider]} não está instalado.")
        if provider == "claude" and not self.runtime_python().is_file():
            raise ValueError("Instale o suporte ao Claude com helpers/install_chat.py.")
        with self.lock:
            if self.busy:
                raise ValueError("Aguarde a IA terminar ou clique em Interromper.")
            self.lease = ProjectLease(self.root)
            self._load()
            self.busy, self.provider, self.progress = True, provider, "Conectando…"
            self.cancelled.clear(); self.done.clear()
            self.parts, self.turn_id = {}, None
            messages = self.sessions[provider]["messages"]
            messages.append({"id": uuid.uuid4().hex, "role": "user", "text": text.strip(), "status": "completed", "at": time.time()})
            self.current_message = {"id": uuid.uuid4().hex, "role": "assistant", "text": "", "status": "running", "at": time.time()}
            messages.append(self.current_message)
            self.revision += 1
            try:
                self._save()
            except OSError:
                self.busy = False
                self.lease.close(); self.lease = None
                raise ValueError("Não foi possível salvar a conversa nesta pasta.") from None
            threading.Thread(target=self._run, args=(provider, text.strip(), context or {}), daemon=True).start()

    def prompt(self, text, context):
        # UI fields are context, never authorization. The selected project is
        # fixed by the server's --root, not accepted from the HTTP payload.
        clean = {key: context[key] for key in ("phase", "time", "selection") if key in context}
        os_context = ""
        os_base = self.skill.parent
        client_roots = sorted(p.resolve() for p in os_base.glob("*-os") if p.is_dir())
        if client_roots:
            selected = next((p for p in client_roots if self.root.is_relative_to(p)), None)
            destination = str(selected) if selected else "identifique pelo pedido; se houver dúvida, pergunte antes de adotar padrões"
            os_context = f"""Repositório local das OS dos clientes: {os_base}
OS deste projeto: {destination}.
Antes de editar, leia o AGENTS.md desse repositório e, somente na OS pertinente,
AGENTS.md, CLAUDE.md, _contexto/empresa.md, preferencias.md, estrategia.md, agora.md
(os quatro dentro de _contexto), tarefas.md e marca/design-guide.md, quando existirem.
Consulte templates e projetos anteriores apenas quando forem relevantes ao pedido.
Priorize os arquivos atuais e as instruções do usuário. Não misture padrões de clientes.
Não leia todas as OS, nem .env ou credenciais, para recuperar preferências. Não altere
as memórias ou guias da OS sem autorização; registre o trabalho em project.md da edição.
"""
        return f"""Você está na conversa integrada do Edvid. Responda em português do Brasil.
Projeto de edição: {self.root}
Skill instalada: {self.skill / 'SKILL.md'}
Perfil GPU local: {self.skill / 'references/gpu.md'}. Consulte antes de renderizar;
use helpers/render_gpu.py na Fase 2 para aproveitar a placa compatível.
{os_context}
Antes de editar, leia essa skill, project.md e state.json quando existirem. Confira
preview_edits.json e preview_style.json em cada pedido e aplique escolhas salvas.
Os vídeos de origem ficam na pasta do projeto ou na pasta acima. Preserve originais;
salve entregas e dados de edição dentro do projeto. Não altere a instalação da skill.
O preview já está aberto: não inicie outro servidor, nem use ferramentas exclusivas
de outro aplicativo. Atualize state.json apenas quando os arquivos estiverem prontos.
Confirme a estratégia antes de executar um novo corte. Aguarde a aprovação do corte
antes da fase visual. Não prometa render ou alteração antes de verificar o resultado.
Não delegue para outros agentes. Não envie mensagens nem publique conteúdo externo.
Cada IA tem seu histórico; project.md e os arquivos são a memória comum do projeto.
Ao terminar, registre decisões e arquivos criados em project.md, sem dados de login.
Contexto atual do editor: {json.dumps(clean, ensure_ascii=False)}

Pedido do usuário:
{text}"""

    def _run(self, provider, text, context):
        try:
            if provider == "codex":
                self._codex(self.prompt(text, context))
            else:
                self._claude(self.prompt(text, context))
            if self.current_message["status"] == "running":
                raise RuntimeError("A IA encerrou sem confirmar a conclusão da resposta.")
        except Exception as error:
            with self.lock:
                self.current_message["status"] = "interrupted" if self.cancelled.is_set() else "failed"
                self.current_message["error"] = str(error)[:1200]
        finally:
            with self.lock:
                self.busy, self.progress = False, ""
                for item in self.approvals.values():
                    if item.get("event"):
                        item["answer"] = {"allow": False}; item["event"].set()
                self.approvals.clear()
                self.revision += 1
                try:
                    self._save()
                finally:
                    if self.lease:
                        self.lease.close(); self.lease = None

    def _text(self, part, text, replace=False):
        with self.lock:
            self.parts[part] = text if replace else self.parts.get(part, "") + text
            self.current_message["text"] = "\n\n".join(self.parts.values())
            self.revision += 1

    def _activity(self, value):
        with self.lock:
            self.progress = value
            self.revision += 1

    def _finish(self, status, error=None):
        with self.lock:
            self.current_message["status"] = status
            if error:
                self.current_message["error"] = str(error)[:1200]
            self.revision += 1
        self.done.set()

    def _codex(self, prompt):
        if self.rpc is None or self.rpc.proc.poll() is not None:
            self.rpc = CodexRPC(executable("codex"), self.root, self._codex_event, self._codex_request)
            catalog = self.rpc.call("model/list", {}).get("data", [])
            chosen = next((model for model in catalog if model.get("isDefault")), catalog[0] if catalog else {})
            self.codex_model = chosen.get("model") or chosen.get("id")
            if not self.codex_model:
                raise RuntimeError("O Codex não informou um modelo disponível para esta conexão.")
            with self.lock:
                self.clients["codex"]["model"] = self.codex_model
        sid = self.sessions["codex"]["sessionId"]
        if sid:
            self.rpc.call("thread/resume", {"threadId": sid, "model": self.codex_model, "cwd": str(self.root), "approvalPolicy": "on-request", "sandbox": "workspace-write"})
        else:
            result = self.rpc.call("thread/start", {"model": self.codex_model, "cwd": str(self.root), "approvalPolicy": "on-request", "sandbox": "workspace-write"})
            sid = result["thread"]["id"]
            with self.lock:
                self.sessions["codex"]["sessionId"] = sid
                self._save()
        if self.cancelled.is_set():
            self._finish("interrupted"); return
        self._activity("Codex está trabalhando…")
        result = self.rpc.call("turn/start", {"threadId": sid, "input": [{"type": "text", "text": prompt}]})
        self.turn_id = result.get("turn", {}).get("id")
        while not self.done.wait(.3):
            if self.rpc.proc.poll() is not None:
                raise RuntimeError("A conexão com o Codex foi encerrada.")
            if self.cancelled.is_set() and self.turn_id:
                self.rpc.call("turn/interrupt", {"threadId": sid, "turnId": self.turn_id}, timeout=10)
                if not self.done.wait(10):
                    self.rpc.close(); self.rpc = None
                    self._finish("interrupted")

    def _codex_event(self, event):
        if not self.busy or self.provider != "codex":
            return
        method, data = event.get("method"), event.get("params", {})
        if data.get("threadId") and data["threadId"] != self.sessions["codex"]["sessionId"]:
            return
        if method == "item/agentMessage/delta":
            self._text(data.get("itemId", "answer"), data.get("delta", ""))
        elif method == "item/completed" and data.get("item", {}).get("type") == "agentMessage":
            item = data["item"]
            self._text(item.get("id", "answer"), item.get("text", ""), replace=True)
        elif method == "item/started":
            kind = data.get("item", {}).get("type")
            self._activity({"commandExecution": "Executando uma etapa do projeto…", "fileChange": "Atualizando arquivos…",
                            "agentMessage": "Respondendo…"}.get(kind, "Codex está trabalhando…"))
        elif method == "turn/completed":
            turn = data.get("turn", {})
            status = {"completed": "completed", "interrupted": "interrupted"}.get(turn.get("status"), "failed")
            error = (turn.get("error") or {}).get("message")
            self._finish(status, error)
        elif method == "serverRequest/resolved":
            with self.lock:
                for key, item in list(self.approvals.items()):
                    if item.get("rpcId") == data.get("requestId"):
                        self.approvals.pop(key, None)
        elif method == "edvid/disconnected" and not self.done.is_set():
            self._finish("failed", "A conexão com o Codex foi encerrada.")

    def _codex_request(self, event):
        method, data, rid = event["method"], event.get("params", {}), event["id"]
        known = {"item/commandExecution/requestApproval", "item/fileChange/requestApproval", "item/permissions/requestApproval",
                 "item/tool/requestUserInput", "tool/requestUserInput", "mcpServer/elicitation/request",
                 "execCommandApproval", "applyPatchApproval"}
        if method not in known:
            self.rpc.write({"id": rid, "error": {"code": -32601, "message": "Pedido não suportado pelo editor."}})
            return
        public = {"id": uuid.uuid4().hex, "kind": "permission", "title": "O Codex precisa da sua aprovação",
                  "detail": data.get("command") or data.get("reason") or data.get("message") or "Confirme esta ação no projeto."}
        if method in ("item/tool/requestUserInput", "tool/requestUserInput"):
            public.update(kind="input", title="O Codex precisa de uma resposta", questions=data.get("questions", []))
        elif method == "item/permissions/requestApproval":
            public["detail"] += "\n" + json.dumps(data.get("permissions", {}), ensure_ascii=False, indent=2)
        elif method == "mcpServer/elicitation/request":
            public.update(kind="form", schema=data.get("requestedSchema", {}), url=data.get("url"))
        with self.lock:
            self.approvals[public["id"]] = {"public": public, "rpcId": rid, "method": method, "params": data}
            self.revision += 1
        self._activity("Aguardando sua resposta no editor…")

    def respond(self, identifier, allow=False, answers=None):
        with self.lock:
            item = self.approvals.get(identifier)
            if not item:
                raise ValueError("Esse pedido já foi encerrado.")
            if item.get("event"):
                item["answer"] = {"allow": bool(allow), "answers": answers or {}}
                item["event"].set()
            else:
                method, data = item["method"], item["params"]
                if method in ("item/tool/requestUserInput", "tool/requestUserInput"):
                    result = {"answers": {str(key): {"answers": [str(value)]} for key, value in (answers or {}).items()}}
                elif method == "item/permissions/requestApproval":
                    result = {"permissions": data.get("permissions", {}) if allow else {}, "scope": "turn"}
                elif method == "mcpServer/elicitation/request":
                    if allow and data.get("mode") in ("url", "openai/url"):
                        raise ValueError("Conclua o fluxo no aplicativo de origem; não é possível confirmá-lo aqui.")
                    result = {"action": "accept" if allow else "decline", "content": answers if allow else None}
                else:
                    legacy = method in ("execCommandApproval", "applyPatchApproval")
                    result = {"decision": ("approved" if allow else "denied") if legacy else ("accept" if allow else "decline")}
                self.rpc.write({"id": item["rpcId"], "result": result})
            self.approvals.pop(identifier, None)
            self.revision += 1

    def _claude(self, prompt):
        env = os.environ.copy()
        env.pop("CLAUDECODE", None)
        self.worker = spawn([str(self.runtime_python()), str(Path(__file__).with_name("claude_chat_worker.py"))],
                            cwd=self.root, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            text=True, encoding="utf-8")
        self._worker_write({"root": str(self.root), "cli": executable("claude"), "prompt": prompt,
                            "sessionId": self.sessions["claude"]["sessionId"]})
        try:
            for line in self.worker.stdout:
                try:
                    item = json.loads(line)
                except ValueError:
                    continue
                kind = item.get("type")
                if kind == "text":
                    self._text(item.get("part", "answer"), item.get("text", ""), item.get("replace", False))
                elif kind == "session":
                    with self.lock:
                        self.sessions["claude"]["sessionId"] = item["sessionId"]
                        self._save()
                elif kind == "activity":
                    self._activity(item.get("text", "Claude Code está trabalhando…"))
                elif kind == "permission":
                    self._claude_permission(item)
                elif kind == "done":
                    self._finish("interrupted" if self.cancelled.is_set() else ("failed" if item.get("error") else "completed"), item.get("error"))
                    break
        finally:
            if self.worker.poll() is None:
                self.worker.stdin.close()
                try:
                    self.worker.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.worker.terminate(); self.worker.wait(timeout=5)
            self.worker = None

    def _worker_write(self, value):
        with self.lock:
            if self.worker and self.worker.poll() is None:
                self.worker.stdin.write(json.dumps(value, ensure_ascii=False) + "\n")
                self.worker.stdin.flush()

    def _claude_permission(self, value):
        public = {"id": value["id"], "kind": "input" if value.get("questions") else "permission",
                  "title": "O Claude Code precisa de uma resposta" if value.get("questions") else "O Claude Code precisa da sua aprovação",
                  "detail": value.get("detail", ""), "questions": value.get("questions", [])}
        event = threading.Event()
        item = {"public": public, "event": event, "answer": {"allow": False}}
        with self.lock:
            self.approvals[public["id"]] = item
            self.revision += 1
        self._activity("Aguardando sua resposta no editor…")
        # This worker reader waits while the HTTP threads remain responsive.
        while not event.wait(.25):
            if self.cancelled.is_set() or self.worker.poll() is not None:
                break
        self._worker_write({"type": "permission_response", "id": value["id"], **item["answer"]})

    def interrupt(self):
        self.cancelled.set()
        with self.lock:
            for item in self.approvals.values():
                if item.get("event"):
                    item["answer"] = {"allow": False}; item["event"].set()
            if self.worker:
                self._worker_write({"type": "interrupt"})
                worker = self.worker
                def stop_if_stuck():
                    try: worker.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        worker.terminate()
                threading.Thread(target=stop_if_stuck, daemon=True).start()
            self.progress = "Interrompendo…"
            self.revision += 1

    def reset(self, provider):
        with self.lock:
            if self.busy:
                raise ValueError("Interrompa a resposta antes de iniciar uma nova conversa.")
            if provider not in PROVIDERS:
                raise ValueError("IA inválida.")
            lease = ProjectLease(self.root)
            # Keep history for review; a new session begins after this marker.
            self.sessions[provider]["sessionId"] = None
            self.sessions[provider]["messages"].append({"id": uuid.uuid4().hex, "role": "system", "text": "Nova conversa iniciada. Os arquivos do projeto foram preservados.", "status": "completed", "at": time.time()})
            self.revision += 1
            try:
                self._save()
            finally:
                lease.close()

    def close(self):
        if self.busy:
            self.interrupt()
        if self.rpc:
            self.rpc.close()
        if self.worker and self.worker.poll() is None:
            self.worker.terminate()
