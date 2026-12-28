"""Single-user loopback UI. Trusted synthetic contracts only."""

import json
import secrets
from http.server import BaseHTTPRequestHandler, HTTPServer

from grainwitness import require, unique
from gw_page import PAGE
from gw_trace import assess

LIMIT = 65536


def evaluate(data):
    require(
        isinstance(data, dict) and data.get("trusted") is True, "Review the SQL first."
    )
    for key, lo, hi in (
        ("budget", 1, 10000),
        ("seed", 0, 2147483647),
        ("max_rows", 0, 8),
    ):
        require(type(data.get(key)) is int and lo <= data[key] <= hi, f"Invalid {key}")
    require(data.get("backend") in ("sqlite", "duckdb"), "Unknown backend")
    require(
        all(isinstance(data.get(k), str) for k in ("schema", "reference", "candidate")),
        "Missing SQL or contract",
    )
    case = json.loads(data["schema"], object_pairs_hook=unique)
    require(
        isinstance(case, dict)
        and set(case) <= {"tables", "rules"}
        and "tables" in case,
        "Provide tables and optional rules.",
    )
    case.update(reference=data["reference"], candidate=data["candidate"])
    event = {
        "content": {
            "role": "model",
            "parts": [
                {
                    "functionCall": {
                        "name": "execute_sql",
                        "args": {"sql": case["candidate"]},
                    }
                }
            ],
        }
    }
    return assess(
        case,
        event,
        backend=data["backend"],
        seed=data["seed"],
        budget=data["budget"],
        max_rows=data["max_rows"],
        timeout=10,
    )


def display(value):
    # JS numbers lose precision for large SQL integers. Keep downloads exact.
    if isinstance(value, list):
        return [display(v) for v in value]
    if isinstance(value, dict):
        return {k: display(v) for k, v in value.items()}
    if type(value) is int:
        return str(value)
    return value


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(3)
        super().setup()

    def log_message(self, *args):
        pass

    def send(self, status, body, mime="application/json", nonce=""):
        blob = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        )
        self.send_header("Content-Length", str(len(blob)))
        self.end_headers()
        self.wfile.write(blob)

    def valid_host(self):
        return self.headers.get_all("Host") == [self.server.host]

    def do_GET(self):
        if self.path != "/" or not self.valid_host():
            return self.send(404, "{}")
        nonce = secrets.token_hex(16)
        self.send(200, PAGE.replace("__NONCE__", nonce), "text/html", nonce)

    def do_POST(self):
        if (
            not self.valid_host()
            or self.path != "/check"
            or self.headers.get_all("Origin") != ["http://" + self.server.host]
            or self.headers.get_all("X-Studio") != [self.server.token]
            or self.headers.get_content_type() != "application/json"
            or "Transfer-Encoding" in self.headers
        ):
            return self.send(403, '{"error":"Use the private launch link."}')
        try:
            require(
                len(self.headers.get_all("Content-Length", [])) == 1,
                "Expected one length",
            )
            size = int(self.headers["Content-Length"])
            if not 0 < size <= LIMIT:
                return self.send(413, '{"error":"Expected 1 to 65536 bytes."}')
            raw = self.rfile.read(size)
            require(len(raw) == size, "Incomplete body")
            result = evaluate(json.loads(raw, object_pairs_hook=unique))
            self.send(
                200,
                json.dumps(
                    {
                        "report": display(result),
                        "download": json.dumps(result, indent=2),
                    }
                ),
            )
        except (ValueError, RecursionError, OverflowError) as exc:
            self.send(400, json.dumps({"error": str(exc)[:300]}))


def server():
    app = HTTPServer(("127.0.0.1", 0), Handler)
    app.host = f"127.0.0.1:{app.server_port}"
    app.token = secrets.token_urlsafe(32)
    return app


def main():
    with server() as app:
        print(
            "Private local session. Trusted SQL only. Never expose this port. Ctrl+C to stop."
        )
        print(f"http://{app.host}/#{app.token}", flush=True)
        try:
            app.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
