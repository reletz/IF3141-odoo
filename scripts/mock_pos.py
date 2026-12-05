#!/usr/bin/env python3
"""Independent, read-only POS simulator using only the Python standard library."""

import argparse
import json
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit


def create_server(host, port, data_path):
    class Handler(BaseHTTPRequestHandler):
        def respond(self, status, body):
            payload = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self):
            url = urlsplit(self.path)
            if url.path == "/health":
                self.respond(200, {"status": "ok"})
                return
            if url.path != "/transactions":
                self.respond(404, {"error": "Endpoint tidak dikenal."})
                return
            try:
                params = parse_qs(url.query)
                start = date.fromisoformat(params["date_from"][0])
                end = date.fromisoformat(params["date_to"][0])
                if start > end:
                    raise ValueError("date_from harus sebelum/sama dengan date_to.")
            except (KeyError, ValueError, IndexError) as exc:
                self.respond(400, {"error": "Gunakan date_from dan date_to berformat YYYY-MM-DD.", "detail": str(exc)})
                return
            try:
                # Reload for every request so late-arrival/invalid fixtures can be demonstrated.
                rows = json.loads(Path(data_path).read_text(encoding="utf-8"))["transactions"]
                selected = []
                for row in rows:
                    try:
                        row_date = date.fromisoformat(row["date"])
                    except (KeyError, TypeError, ValueError):
                        selected.append(row)  # Let Odoo report malformed source records.
                        continue
                    if start <= row_date <= end:
                        selected.append(row)
                self.respond(200, {"transactions": selected})
            except (OSError, ValueError, KeyError, TypeError):
                self.respond(500, {"error": "Dataset POS tidak dapat dibaca."})

    return ThreadingHTTPServer((host, port), Handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8081)
    parser.add_argument("--data", type=Path, default=Path(__file__).resolve().parents[1] / "docs/demo-data/f01_pos.json")
    args = parser.parse_args()
    server = create_server(args.host, args.port, args.data)
    print("Mock POS listening on http://%s:%s (source: %s)" % (args.host, args.port, args.data), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
