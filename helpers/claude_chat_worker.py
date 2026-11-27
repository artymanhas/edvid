"""Isolated official Claude Agent SDK runtime, JSON-lines IPC to Edvid."""
import asyncio
import json
import os
import sys
import threading
import uuid


def emit(value):
    print(json.dumps(value, ensure_ascii=False), flush=True)


async def run(config):
    from claude_agent_sdk import (ClaudeSDKClient, ClaudeAgentOptions, PermissionResultAllow,
        PermissionResultDeny, AssistantMessage, ResultMessage, SystemMessage)
    from claude_agent_sdk.types import StreamEvent, TextBlock, ToolUseBlock
    loop = asyncio.get_running_loop()
    pending = {}
    client = None
    def control(value):
        if value.get("type") == "permission_response":
            future = pending.get(value.get("id"))
            if future and not future.done(): future.set_result(value)
        elif value.get("type") == "interrupt" and client:
            for future in pending.values():
                if not future.done(): future.set_result({"allow": False})
            asyncio.create_task(client.interrupt())
    def read_controls():
        buffer = b""
        while True:
            chunk = os.read(0, 65536)
            if not chunk: return
            buffer += chunk
            while b"\n" in buffer:
                line, buffer = buffer.split(b"\n", 1)
                try: value = json.loads(line)
                except ValueError: continue
                try: loop.call_soon_threadsafe(control, value)
                except RuntimeError: return
    threading.Thread(target=read_controls, daemon=True).start()
    async def permission(tool, data, context):
        identifier = uuid.uuid4().hex
        future = loop.create_future(); pending[identifier] = future
        questions = []
        if tool == "AskUserQuestion":
            questions = [{"id": q.get("question", str(i)), "question": q.get("question", ""),
                          "options": q.get("options", [])} for i, q in enumerate(data.get("questions", []))]
        detail = data.get("command") or data.get("file_path") or json.dumps(data, ensure_ascii=False, indent=2)[:12000]
        emit({"type": "permission", "id": identifier, "detail": f"{tool}\n{detail}", "questions": questions})
        try: answer = await future
        finally: pending.pop(identifier, None)
        if not answer.get("allow"):
            return PermissionResultDeny(message="O usuário não aprovou esta ação no editor.")
        updated = dict(data)
        if questions:
            updated["answers"] = answer.get("answers", {})
        return PermissionResultAllow(updated_input=updated)
    options = ClaudeAgentOptions(cwd=config["root"], cli_path=config["cli"],
        permission_mode="default", can_use_tool=permission, include_partial_messages=True,
        setting_sources=["user", "project", "local"], max_turns=50,
        tools=["Read", "Write", "Edit", "Bash", "Glob", "Grep", "AskUserQuestion"],
        system_prompt={"type": "preset", "preset": "claude_code"},
        resume=config.get("sessionId"), extra_args={"no-chrome": None})
    part, saw_stream = "answer", False
    async with ClaudeSDKClient(options=options) as client:
        emit({"type": "activity", "text": "Claude Code está trabalhando…"})
        await client.query(config["prompt"])
        async for message in client.receive_response():
            if isinstance(message, SystemMessage) and message.subtype == "init":
                if message.data.get("session_id"):
                    emit({"type": "session", "sessionId": message.data["session_id"]})
            elif isinstance(message, StreamEvent):
                event = message.event
                if event.get("type") == "message_start":
                    part = event.get("message", {}).get("id", uuid.uuid4().hex)
                    saw_stream = False
                elif event.get("type") == "content_block_delta" and event.get("delta", {}).get("type") == "text_delta":
                    saw_stream = True
                    emit({"type": "text", "part": part, "text": event["delta"]["text"]})
            elif isinstance(message, AssistantMessage):
                if not saw_stream:
                    text = "\n".join(block.text for block in message.content if isinstance(block, TextBlock))
                    if text: emit({"type": "text", "part": part, "text": text, "replace": True})
                for block in message.content:
                    if isinstance(block, ToolUseBlock):
                        emit({"type": "activity", "text": "Executando uma etapa do projeto…"})
            elif isinstance(message, ResultMessage):
                if message.session_id: emit({"type": "session", "sessionId": message.session_id})
                emit({"type": "done", "error": (message.result or message.subtype) if message.is_error else None})
                return
    emit({"type": "done", "error": "O Claude Code encerrou sem confirmar o resultado."})


if __name__ == "__main__":
    try:
        config = json.loads(sys.stdin.readline())
        asyncio.run(run(config))
    except Exception as error:
        emit({"type": "done", "error": f"{type(error).__name__}: {error}"[:1400]})
