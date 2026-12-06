"""Live agent board: a local, read-only page that follows a run's pipeline.log (stdlib only)."""
from __future__ import annotations

import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

PAGE = Path(__file__).parent / "report" / "templates" / "board.html"


def read_events(log: Path, offset: int) -> tuple[list[dict], int]:
    """Complete JSON lines after byte `offset`; a half-written last line waits for the next poll."""
    if not log.exists():
        return [], 0
    with open(log, "rb") as f:
        f.seek(offset)
        data = f.read()
    cut = data.rfind(b"\n") + 1
    events = [json.loads(line) for line in data[:cut].splitlines() if line.strip()]
    return events, offset + cut


def serve(run_dir: Path, out_dir: Path, port: int) -> None:
    def load(path: Path, default):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return default

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 (http.server API)
            url = urlparse(self.path)
            if url.path == "/events":
                offset = int(parse_qs(url.query).get("offset", ["0"])[0])
                events, new = read_events(run_dir / "pipeline.log", offset)
                run = load(run_dir / "run.json", {})
                # The log keeps every attempt in this run dir; show only the latest invocation.
                events = [e for e in events if e.get("ts", "") >= run.get("start", "")]
                body = {"offset": new, "events": events, "run": run,
                        "now": time.strftime("%Y-%m-%dT%H:%M:%S"),  # same clock as the log's timestamps
                        "cards": load(run_dir / "cards.json", {}).get("cards", []),
                        "shipped": [t["candidate"] for t in
                                    load(out_dir / "dataset" / "MANIFEST.json", {}).get("tasks", [])],
                        "has_report": (out_dir / "evidence" / "report.html").exists()}
                self._send(json.dumps(body).encode(), "application/json")
            elif url.path == "/report" and (out_dir / "evidence" / "report.html").exists():
                self._send((out_dir / "evidence" / "report.html").read_bytes(), "text/html; charset=utf-8")
            elif url.path == "/":
                self._send(PAGE.read_bytes(), "text/html; charset=utf-8")
            else:
                self.send_error(404)

        def _send(self, body: bytes, ctype: str) -> None:
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):  # keep the terminal quiet
            pass

    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
