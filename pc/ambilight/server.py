"""Le petit serveur qui sert l'interface web et la relie au moteur.

Tout tient dans la bibliothèque standard : pas de framework, pas de dépendance
en plus. Le navigateur récupère la page, puis garde une connexion ouverte
(Server-Sent Events) sur laquelle on lui pousse les couleurs en direct.

Il joue aussi le rôle de verrou : si le port est déjà pris, c'est qu'une autre
instance de l'Ambilight tourne déjà, et le lanceur se contente d'ouvrir la page.
"""
from __future__ import annotations

import json
import mimetypes
import queue
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
DEFAULT_PORT = 8720

# L'aperçu du navigateur n'a pas besoin des 60 images par seconde du ruban.
PREVIEW_FPS = 25


class WebServer:
    def __init__(self, service, port: int = DEFAULT_PORT):
        self.service = service
        self.port = port
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/"

    def start(self) -> bool:
        """Démarre le serveur. Renvoie False si le port est déjà occupé."""
        handler = _make_handler(self.service)
        try:
            self._httpd = _Server(("127.0.0.1", self.port), handler)
        except OSError:
            return False
        self._thread = threading.Thread(target=self._httpd.serve_forever,
                                        name="ambilight-web", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    # Volontairement à False : sous Windows, réutiliser l'adresse permettrait à
    # une deuxième instance de voler le port au lieu d'échouer. On veut échouer.
    allow_reuse_address = False

    def handle_error(self, request, client_address):
        # Un onglet fermé coupe la connexion en plein flux : c'est normal,
        # inutile de cracher une trace dans une application sans console.
        pass


def _make_handler(service):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "Ambilight"

        # -- Routage ------------------------------------------------------
        def do_GET(self):                                   # noqa: N802
            path = self.path.split("?", 1)[0]
            if path == "/api/state":
                self._send_json(service.snapshot())
            elif path == "/api/events":
                self._stream_events()
            else:
                self._send_file(path)

        def do_POST(self):                                  # noqa: N802
            body = self._read_json()
            path = self.path.split("?", 1)[0]

            if path == "/api/config":
                service.update_config(body)
            elif path == "/api/command":
                self._run_command(body.get("command", ""), body.get("value"))
            else:
                self.send_error(404)
                return
            self._send_json(service.snapshot())

        def _run_command(self, command: str, value) -> None:
            if command == "start":
                service.start()
            elif command == "stop":
                service.stop()
            elif command == "toggle":
                service.toggle()
            elif command == "test":
                service.set_test(value or None)
            elif command == "save":
                service.save()
            elif command == "quit":
                threading.Timer(0.3, service.quit).start()  # le temps de répondre

        # -- Flux temps réel ----------------------------------------------
        def _stream_events(self) -> None:
            outbox: queue.Queue[str] = queue.Queue(maxsize=4)
            last_frame = 0.0

            def on_frame(colors):
                nonlocal last_frame
                now = time.monotonic()
                if now - last_frame < 1.0 / PREVIEW_FPS:
                    return
                last_frame = now
                _offer(outbox, json.dumps({"type": "frame",
                                           "colors": colors.tobytes().hex()}))

            def on_status(_status):
                # On renvoie l'état complet : le nombre de LEDs ou le mapping
                # ont pu changer en même temps que le statut.
                _offer(outbox, json.dumps({"type": "status", **service.snapshot()}))

            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()

            service.subscribe(on_frame=on_frame, on_status=on_status)
            try:
                while True:
                    try:
                        payload = outbox.get(timeout=10.0)
                    except queue.Empty:
                        payload = None                       # ping anti-timeout
                    chunk = f"data: {payload}\n\n" if payload else ": ping\n\n"
                    self.wfile.write(chunk.encode("utf-8"))
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass                                          # onglet fermé
            finally:
                service.unsubscribe(on_frame=on_frame, on_status=on_status)

        # -- Fichiers de l'interface --------------------------------------
        def _send_file(self, path: str) -> None:
            name = "index.html" if path == "/" else path.lstrip("/")
            target = (WEB_DIR / name).resolve()
            if not target.is_file() or WEB_DIR.resolve() not in target.parents:
                self.send_error(404)
                return
            data = target.read_bytes()
            ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        # -- Utilitaires ---------------------------------------------------
        def _read_json(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            if not length:
                return {}
            try:
                return json.loads(self.rfile.read(length))
            except (ValueError, UnicodeDecodeError):
                return {}

        def _send_json(self, payload: dict) -> None:
            data = json.dumps(payload).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass            # pas de journal : l'appli tourne sans console

    return Handler


def _offer(outbox: "queue.Queue[str]", payload: str) -> None:
    """Dépose un message, ou l'abandonne si le client n'arrive pas à suivre.

    Mieux vaut perdre une image d'aperçu que ralentir le moteur.
    """
    try:
        outbox.put_nowait(payload)
    except queue.Full:
        pass
