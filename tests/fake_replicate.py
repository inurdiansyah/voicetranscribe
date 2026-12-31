"""Server palsu API Replicate untuk tes (tanpa token/biaya)."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

STATE = {"preds": {}, "cancelled": [], "token": "r8_testtoken_1234", "files": 0, "slow": 0.0, "throttle": 0}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def _auth(self):
        if self.headers.get("Authorization") != f"Bearer {STATE['token']}":
            self._send(401, {"title": "Unauthenticated", "detail": "bad token", "status": 401}); return False
        return True

    def do_GET(self):
        if not self._auth(): return
        if self.path == "/v1/account": return self._send(200, {"username": "tester"})
        if self.path.startswith("/v1/models/"): return self._send(200, {"latest_version": {"id": "v123"}})
        if self.path.startswith("/v1/predictions/"):
            p = STATE["preds"].get(self.path.rsplit("/", 1)[1])
            if not p: return self._send(404, {"detail": "nf"})
            age = time.time() - p["t"]
            if p["id"] in STATE["cancelled"]: p["status"] = "canceled"
            elif age > 1.2 + STATE["slow"]:
                p["status"] = "succeeded"
                p["output"] = {"detected_language": "id", "segments": [
                    {"start": 0.0, "end": 4.2, "text": " Selamat pagi semuanya."},
                    {"start": 65.5, "end": 70, "text": "Kita mulai rapat.", "speaker": "SPEAKER_01"}]}
            elif age > 0.4: p["status"] = "processing"
            return self._send(200, {k: v for k, v in p.items() if k != "t"})
        self._send(404, {})

    def do_POST(self):
        if not self._auth(): return
        n = int(self.headers.get("Content-Length") or 0); body = self.rfile.read(n)
        if self.path == "/v1/files":
            STATE["files"] += 1
            return self._send(201, {"urls": {"get": "http://fake/f.mp3"}})
        if self.path == "/v1/predictions":
            if STATE["throttle"] > 0:                      # simulasi batas laju akun saldo < $5
                STATE["throttle"] -= 1
                return self._send(429, {"detail": "Request was throttled.", "status": 429, "retry_after": 1})
            j = json.loads(body); STATE["last_input"] = j
            pid = f"p{len(STATE['preds'])+1}"
            STATE["preds"][pid] = {"id": pid, "status": "starting", "t": time.time()}
            return self._send(201, {"id": pid, "status": "starting"})
        if self.path.endswith("/cancel"):
            STATE["cancelled"].append(self.path.split("/")[-2]); return self._send(200, {})
        self._send(404, {})


def start(port=0):
    srv = HTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_port}/v1"
