"""Local GitHub App webhook ingress for the CUSTOSZ V12 runtime."""
from __future__ import annotations
import json, os, sqlite3, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from webhook_receiver import GitHubWebhookReceiver, WebhookHTTPHandler

DB = Path(os.environ.get("LOUKSNA_GITHUB_WEBHOOK_DB", "/var/lib/custosz/github-webhooks.sqlite3"))
SECRET_FILE = Path(os.environ.get("LOUKSNA_GITHUB_WEBHOOK_SECRET_FILE", "/var/lib/custosz/secrets/github-app-webhook.secret"))
MAX_BODY = 2_000_000
secret = SECRET_FILE.read_bytes().strip()
receiver = GitHubWebhookReceiver(DB, secret, max_payload_bytes=MAX_BODY)
bridge = WebhookHTTPHandler(receiver)
with sqlite3.connect(DB) as db:
    db.execute("""CREATE TABLE IF NOT EXISTS github_webhook_attempts(
      attempt_id INTEGER PRIMARY KEY AUTOINCREMENT,delivery_id TEXT NOT NULL,event TEXT NOT NULL,
      payload_sha256 TEXT NOT NULL,duplicate INTEGER NOT NULL,received_at REAL NOT NULL)""")
    db.execute("CREATE INDEX IF NOT EXISTS ix_github_webhook_attempts_delivery ON github_webhook_attempts(delivery_id,attempt_id)")

class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def _send(self, status: int, obj: dict) -> None:
        body = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers(); self.wfile.write(body)
    def do_GET(self) -> None:
        if self.path != "/healthz": self._send(404, {"error": "NOT_FOUND"}); return
        self._send(200, {"status": "PASS", "receiver": "READY"})
    def do_POST(self) -> None:
        if self.path != "/github/webhooks": self._send(404, {"error": "NOT_FOUND"}); return
        try:
            length = int(self.headers.get("Content-Length", "-1"))
        except ValueError:
            self._send(400, {"error": "CONTENT_LENGTH_INVALID"}); return
        if length < 0 or length > MAX_BODY:
            self._send(413, {"error": "PAYLOAD_TOO_LARGE_OR_MISSING"}); return
        body = self.rfile.read(length)
        if len(body) != length:
            self._send(400, {"error": "BODY_LENGTH_MISMATCH"}); return
        status, result = bridge.handle(self.command, self.path, dict(self.headers.items()), body)
        if status == 202:
            with sqlite3.connect(DB) as db:
                db.execute("INSERT INTO github_webhook_attempts(delivery_id,event,payload_sha256,duplicate,received_at) VALUES(?,?,?,?,?)",
                  (result["delivery_id"],result["event"],result["payload_sha256"],int(bool(result.get("duplicate"))),time.time()))
        # Accepted deliveries remain pending until the V12 reconciler verifies
        # their remote correlation and commits the corresponding durable event.
        # HTTP acceptance is not equivalent to semantic processing.
        # Do not log payloads, signatures, or credentials.
        if status == 202:
            print(json.dumps({"event":"WEBHOOK_ACCEPTED","delivery_id":result.get("delivery_id"),
              "event_type":result.get("event"),"payload_sha256":result.get("payload_sha256"),
              "duplicate":result.get("duplicate")},sort_keys=True), flush=True)
        self._send(status, result)
    def log_message(self, fmt: str, *args) -> None:
        return

if __name__ == "__main__":
    host = os.environ.get("LOUKSNA_GITHUB_WEBHOOK_BIND", "127.0.0.1")
    port = int(os.environ.get("LOUKSNA_GITHUB_WEBHOOK_PORT", "39751"))
    ThreadingHTTPServer((host, port), Handler).serve_forever()
