from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class Replay(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/":
            return self.send_error(404)
        data = (Path(__file__).parent / "examples" / "sessions-hd.html").read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)


ThreadingHTTPServer(("127.0.0.1", 18766), Replay).serve_forever()
