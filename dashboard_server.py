"""Serve the local React app and its analytics, draft, and campaign API."""

import argparse
import csv
import json
import re
import threading
import uuid
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from analytics import build_analytics


FRONTEND_DIST = Path(__file__).resolve().parent / "frontend" / "dist"
PROJECT_ROOT = Path(__file__).resolve().parent
ACTION_LOCK = threading.Lock()
JOBS = {}


def start_job(action):
    job_id = uuid.uuid4().hex
    JOBS[job_id] = {"id": job_id, "state": "queued", "progress": None, "result": None, "error": None}

    def run():
        job = JOBS[job_id]
        job["state"] = "running"
        try:
            with ACTION_LOCK:
                if action == "generate":
                    from generate import generate_drafts
                    result = generate_drafts(progress_callback=lambda progress: job.update(progress=progress))
                else:
                    from send import send_pending
                    result = send_pending(confirm=True, progress_callback=lambda progress: job.update(progress=progress))
            job.update(state="succeeded", result=result)
        except Exception as exc:
            job.update(state="failed", error=str(exc))

    threading.Thread(target=run, daemon=True, name=f"dashboard-{action}-{job_id[:8]}").start()
    return job_id


class DashboardHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(FRONTEND_DIST), **kwargs)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/api/analytics":
            try:
                payload = json.dumps(build_analytics(), ensure_ascii=False).encode("utf-8")
            except (OSError, csv.Error, ValueError):
                self.send_error(500, "Analytics data could not be read")
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        if path == "/api/drafts":
            try:
                with (PROJECT_ROOT / "output" / "emails.csv").open(newline="", encoding="utf-8-sig") as handle:
                    rows = list(csv.DictReader(handle))
            except FileNotFoundError:
                rows = []
            except (OSError, csv.Error):
                self.send_error(500, "Drafts could not be read")
                return
            self._send_json(200, {"drafts": rows})
            return
        if path == "/api/send-preview":
            try:
                from send import get_send_preview
                self._send_json(200, get_send_preview())
            except (OSError, csv.Error, ValueError) as exc:
                self._send_json(500, {"error": str(exc)})
            return
        job_match = re.fullmatch(r"/api/jobs/([0-9a-f]{32})", path)
        if job_match:
            job = JOBS.get(job_match.group(1))
            if not job:
                self._send_json(404, {"error": "Job not found"})
            else:
                self._send_json(200, job)
            return
        if path.startswith("/api/"):
            self.send_error(404, "API endpoint not found")
            return
        if path == "/":
            self.path = "/index.html"
        super().do_GET()

    def do_POST(self):
        path = urlsplit(self.path).path
        if path not in {"/api/generate", "/api/send"}:
            self.send_error(404, "API endpoint not found")
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > 4096:
                self._send_json(413, {"error": "Request is too large"})
                return
            request = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(request, dict):
                raise ValueError("Request body must be a JSON object")
        except (ValueError, json.JSONDecodeError):
            self._send_json(400, {"error": "Invalid JSON request body"})
            return

        if path == "/api/send" and request.get("confirm") is not True:
            self._send_json(400, {"error": "Explicit send confirmation is required"})
            return
        job_id = start_job("generate" if path == "/api/generate" else "send")
        self._send_json(202, {"job_id": job_id, "state": "queued"})

    def _send_json(self, status, data):
        payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def main():
    parser = argparse.ArgumentParser(description="Run the local outreach analytics API")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    server = ThreadingHTTPServer(("127.0.0.1", args.port), DashboardHandler)
    print(f"Dashboard API running at http://127.0.0.1:{args.port} (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping dashboard server...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
