"""Minimal local HTTP adapter for the Lambda handler."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs
import json
from app import lambda_handler

class Handler(BaseHTTPRequestHandler):
    def _serve(self):
        parsed = urlparse(self.path)
        event = {"httpMethod": self.command, "path": parsed.path, "queryStringParameters": {k:v[-1] for k,v in parse_qs(parsed.query).items()}, "body": self.rfile.read(int(self.headers.get("Content-Length", 0))).decode() if self.command == "POST" else None}
        result = lambda_handler(event)
        payload = result["body"].encode()
        self.send_response(result["statusCode"]); self.send_header("Content-Type", "application/json"); self.send_header("Access-Control-Allow-Origin", "*"); self.send_header("Content-Length", str(len(payload))); self.end_headers(); self.wfile.write(payload)
    do_GET = _serve
    do_POST = _serve
    def log_message(self, fmt, *args): print("%s - %s" % (self.address_string(), fmt % args))

if __name__ == "__main__":
    print("FogLine local API on http://localhost:8000")
    HTTPServer(("127.0.0.1", 8000), Handler).serve_forever()
