"""HTTP-сервер прототипа. Запуск: python -m app.server"""
import base64
import json
import os
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import analytics, speech
from .agent import Session
from .knowledge import GROUPS, Knowledge

ROOT = Path(__file__).resolve().parent
KNOWLEDGE = Knowledge(ROOT.parent / "runtime" / "knowledge.json")
SESSIONS = {}
MAX_BODY = 8 * 1024 * 1024


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, body, ctype="application/json", code=200):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        pages = {"/": "index.html", "/manager": "manager.html", "/phone": "phone.html"}
        if self.path in pages:
            return self._send((ROOT / "static" / pages[self.path]).read_bytes(), "text/html")
        if self.path == "/api/summary":
            return self._send(analytics.summary(SESSIONS, KNOWLEDGE))
        self._send({"error": "not found"}, code=404)

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        if size > MAX_BODY:
            return self._send({"error": "слишком большой запрос"}, code=413)
        try:
            req = json.loads(self.rfile.read(size) or b"{}")
            if self.path == "/api/start":
                sid = uuid.uuid4().hex[:6]
                SESSIONS[sid] = Session(KNOWLEDGE, "phone" if req.get("channel") == "phone" else "chat")
                out = {"session": sid, "reply": Session.greeting, "voice": speech.available(),
                       "knowledge": KNOWLEDGE.table()}
                return self._send(out)
            if self.path != "/api/message":
                return self._send({"error": "not found"}, code=404)
            s = SESSIONS[req["session"]]
            if req.get("group") in GROUPS:
                s.group = req["group"]
            text = req.get("text", "").strip()
            if req.get("audio"):
                if not speech.available():
                    return self._send({"error": "модели речи не скачаны"}, code=503)
                text = speech.transcribe(base64.b64decode(req["audio"]))
            if not text:
                return self._send({"error": "не расслышал, повторите"}, code=422)
            reply = s.handle(text[:500])
            out = {"heard": text, "reply": reply, "group": s.group, "group_label": GROUPS.get(s.group, "пока не знаю"),
                   "knowledge": KNOWLEDGE.table(),
                   "state": s.state, "order": s.order}
            if req.get("speak") and speech.available():
                out["audio"] = base64.b64encode(speech.wav_bytes(*speech.synthesize(reply))).decode()
            self._send(out)
        except (KeyError, ValueError, RuntimeError) as e:
            self._send({"error": f"ошибка запроса: {e}"}, code=400)


def main():
    port = int(os.environ.get("PORT", 8000))
    print(f"http://127.0.0.1:{port}  (панель руководителя: /manager)")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
