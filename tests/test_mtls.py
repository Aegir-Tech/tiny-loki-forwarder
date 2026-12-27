from pathlib import Path
import json
import ssl
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from tiny_loki_forwarder.config import parse_config, TLSConfig
from tiny_loki_forwarder.loki import push_events
from tiny_loki_forwarder.tailer import Event


def base_config():
    return {"loki_push_url": "https://localhost:3100/loki/api/v1/push",
            "state_path": "/tmp/state.json",
            "sources": [{"labels": {"service": "example"}, "include": ["/tmp/example.log"]}]}


def test_tls_config_requires_https_and_certificate_pair():
    for tls, url in [({"crt_file": "client.pem"}, "https://localhost"),
                     ({"crt_file": "client.pem", "key_file": "client.key"}, "http://localhost")]:
        raw = base_config()
        raw.update(tls=tls, loki_push_url=url)
        try:
            parse_config(raw)
        except ValueError:
            pass
        else:
            raise AssertionError("incomplete or plaintext TLS configuration accepted")


def test_real_mtls_push_checks_server_and_client_identity():
    with tempfile.TemporaryDirectory() as name:
        root = Path(name)
        def openssl(*args):
            subprocess.run(["openssl", *args], cwd=root, check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", "ca.key",
                "-out", "ca.pem", "-subj", "/CN=Example Test CA", "-days", "1")
        for identity in ("server", "client"):
            openssl("req", "-newkey", "rsa:2048", "-nodes", "-keyout", identity+".key",
                    "-out", identity+".csr", "-subj", "/CN="+identity)
            (root / "extensions").write_text("subjectAltName=DNS:localhost\nextendedKeyUsage=" +
                                           ("serverAuth" if identity == "server" else "clientAuth")+"\n")
            openssl("x509", "-req", "-in", identity+".csr", "-CA", "ca.pem", "-CAkey", "ca.key",
                    "-CAcreateserial", "-out", identity+".pem", "-days", "1", "-extfile", "extensions")
        received = []
        redirected = []
        class PlainHandler(BaseHTTPRequestHandler):
            def do_POST(self):
                redirected.append(self.rfile.read(int(self.headers.get("Content-Length", "0"))))
                self.send_response(204)
                self.end_headers()
            def do_GET(self):
                redirected.append(b"GET")
                self.send_response(204)
                self.end_headers()
            def log_message(self, *args):
                pass
        plain = HTTPServer(("127.0.0.1", 0), PlainHandler)
        plain_worker = threading.Thread(target=plain.serve_forever, daemon=True)
        plain_worker.start()
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                if self.path == "/redirect":
                    self.send_response(302)
                    self.send_header("Location", f"http://127.0.0.1:{plain.server_port}/push")
                    self.end_headers()
                    return
                received.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                self.send_response(204)
                self.end_headers()
            def log_message(self, *args):
                pass
        server = HTTPServer(("127.0.0.1", 0), Handler)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(root/"server.pem", root/"server.key")
        context.load_verify_locations(root/"ca.pem")
        context.verify_mode = ssl.CERT_REQUIRED
        server.socket = context.wrap_socket(server.socket, server_side=True)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        raw = base_config()
        raw["tls"] = {"ca_file": str(root/"ca.pem"), "crt_file": str(root/"client.pem"),
                      "key_file": str(root/"client.key")}
        tls = parse_config(raw).tls
        events = [Event(labels={"service": "example"}, line="hello", timestamp_ns="1")]
        try:
            url = f"https://localhost:{server.server_port}/loki/api/v1/push"
            push_events(url, events, tls=tls)
            assert len(received) == 1
            for bad_url, client in [(url, None),
                                    (url, TLSConfig(ca_file=str(root/"ca.pem"))),
                                    (f"https://localhost:{server.server_port}/redirect", tls),
                                    (f"https://127.0.0.1:{server.server_port}/loki/api/v1/push", tls)]:
                try:
                    push_events(bad_url, events, tls=client)
                except (OSError, ValueError):
                    pass
                else:
                    raise AssertionError("unverified TLS connection accepted")
            assert len(received) == 1, "rejected clients reached the handler"
            assert not redirected, "TLS redirect reached plaintext endpoint"
            push_events(f"http://127.0.0.1:{plain.server_port}/push", events)
            assert len(redirected) == 1, "explicit legacy HTTP compatibility broken"
        finally:
            server.shutdown()
            server.server_close()
            worker.join()
            plain.shutdown()
            plain.server_close()
            plain_worker.join()
