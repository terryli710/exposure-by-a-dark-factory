"""HTTP/1.1 transport on $PORT (stdlib, threaded, keep-alive, chunked bodies)."""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .api import handle
from .dashboard import Html
from .service import Service


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 256
    allow_reuse_address = True


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True
    server_version = "exposure/1"
    sys_version = ""
    svc = None

    def log_message(self, fmt, *args):
        pass

    def _body(self):
        te = (self.headers.get("Transfer-Encoding") or "").lower()
        if "chunked" in te:
            chunks = []
            while True:
                line = self.rfile.readline(65537)
                size = int(line.split(b";", 1)[0].strip(), 16)
                if size == 0:
                    while self.rfile.readline(65537) not in (b"\r\n", b"\n", b""):
                        pass
                    break
                chunks.append(self.rfile.read(size))
                self.rfile.readline(65537)
            return b"".join(chunks)
        length = self.headers.get("Content-Length")
        if length is None:
            return b""
        n = int(length.strip())
        if n < 0:
            raise ValueError("negative length")
        return self.rfile.read(n)

    def _serve(self):
        try:
            raw = self._body()
        except Exception:
            self.close_connection = True
            self._send(422, json.dumps({"error": {"code": "validation_failed",
                                                  "message": "body could not be read"}}))
            return
        status, payload, text = handle(self.svc, self.command, self.path,
                                       list(self.headers.items()), raw)
        if text is None and payload is not None:
            text = json.dumps(payload)
        self._send(status, text)

    def _send(self, status, text):
        """Send status line, headers and body in one write."""
        self.send_response_only(status)
        self.send_header("Date", self.date_time_string())
        data = b"" if status == 204 or text is None else text.encode("utf-8")
        if data:
            ctype = "text/html; charset=utf-8" if isinstance(text, Html) else "application/json"
            self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        if self.close_connection:
            self.send_header("Connection", "close")
        self._headers_buffer.append(b"\r\n")
        if self.command != "HEAD":
            self._headers_buffer.append(data)
        self.wfile.write(b"".join(self._headers_buffer))
        self._headers_buffer = []
        self.wfile.flush()

    do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = do_HEAD = do_OPTIONS = _serve


def main():
    port = int(os.environ.get("PORT", "8080"))
    data_dir = os.environ.get("DATA_DIR", "/data")
    Handler.svc = Service(data_dir)
    server = _Server(("0.0.0.0", port), Handler)
    sys.stderr.write(f"exposure listening on {port}\n")
    server.serve_forever()


if __name__ == "__main__":
    main()
