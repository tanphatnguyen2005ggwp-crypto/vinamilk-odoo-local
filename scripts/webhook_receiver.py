#!/usr/bin/env python3
"""Webhook receiver cục bộ (stdlib http.server) phục vụ minh chứng A4.7 Odoo 18."""

import argparse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path

DEFAULT_LOG = Path(__file__).resolve().parent.parent / "logs" / "webhook_demo.log"


class WebhookHandler(BaseHTTPRequestHandler):
    log_file: Path = DEFAULT_LOG

    def _write_log(self, status_code: int, raw_body: str, parsed_json):
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        entry = {
            "received_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
            "method": self.command,
            "path": self.path,
            "client_address": f"{self.client_address[0]}:{self.client_address[1]}",
            "response_status": status_code,
            "headers": {k: v for k, v in self.headers.items()},
            "payload": parsed_json if parsed_json is not None else raw_body,
        }
        with self.log_file.open("a", encoding="utf-8") as fh:
            fh.write("=== WEBHOOK EVENT ===\n")
            fh.write(json.dumps(entry, ensure_ascii=False, indent=2) + "\n\n")

    def do_GET(self):
        body = json.dumps({"status": "ready", "http_code": 200}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0") or "0")
        raw_bytes = self.rfile.read(length) if length > 0 else b""
        raw_text = raw_bytes.decode("utf-8", errors="replace")
        try:
            parsed = json.loads(raw_text) if raw_text.strip() else {}
        except json.JSONDecodeError:
            parsed = None

        self._write_log(200, raw_text, parsed)

        resp = json.dumps(
            {
                "status": "ok",
                "http_code": 200,
                "message": "Webhook received by Vinamilk A4.7 local receiver",
            },
            ensure_ascii=False,
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(resp)))
        self.end_headers()
        self.wfile.write(resp)

    def log_message(self, fmt, *args):
        print(f"[webhook_receiver] {self.address_string()} - {fmt % args}", flush=True)


def main():
    parser = argparse.ArgumentParser(description="Local HTTP Webhook Receiver for Odoo 18 A4.7")
    parser.add_argument("--host", default="0.0.0.0", help="Bind address (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=18090, help="Listen port (default: 18090)")
    parser.add_argument("--log-file", type=Path, default=DEFAULT_LOG, help="Output log file path")
    args = parser.parse_args()

    WebhookHandler.log_file = args.log_file.resolve()
    WebhookHandler.log_file.parent.mkdir(parents=True, exist_ok=True)
    server = HTTPServer((args.host, args.port), WebhookHandler)
    print(
        f"Listening on http://{args.host}:{args.port} -> logging to {WebhookHandler.log_file}",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
