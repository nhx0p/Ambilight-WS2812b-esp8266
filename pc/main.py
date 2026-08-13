"""Point d'entrée de l'Ambilight PC.

    python main.py                  arrière-plan, icône près de l'horloge
    python main.py --settings       idem, et ouvre l'interface dans le navigateur
    python main.py --headless       sans icône ni navigateur (console)
    python main.py --test chase     motif de test (chase | sides | white | rgb)

L'interface est une page web servie en local : http://127.0.0.1:8720
"""
from __future__ import annotations

import argparse
import signal
import sys
import threading

from ambilight import tray as tray_module
from ambilight.window import open_window
from ambilight.config import Config
from ambilight.engine import TEST_PATTERNS
from ambilight.server import DEFAULT_PORT, WebServer
from ambilight.service import AmbilightService


def main() -> int:
    parser = argparse.ArgumentParser(description="Ambilight PC vers Wemos D1 mini")
    parser.add_argument("--settings", action="store_true",
                        help="ouvre l'interface web au lancement")
    parser.add_argument("--headless", action="store_true",
                        help="ni icone ni navigateur")
    parser.add_argument("--test", choices=TEST_PATTERNS,
                        help="affiche un motif de test au lieu de l'ecran")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT,
                        help=f"port de l'interface web (defaut {DEFAULT_PORT})")
    args = parser.parse_args()

    service = AmbilightService(Config.load())
    server = WebServer(service, args.port)

    # Le port sert aussi de verrou : s'il est pris, une instance tourne déjà.
    # On ouvre alors son interface, parce que relancer l'application veut dire
    # « montre-la moi » : se fermer sans rien afficher donne l'impression que
    # rien ne se lance.
    if not server.start():
        print(f"[ambilight] deja lance -> {server.url}")
        open_window(server.url)
        return 0

    finished = threading.Event()
    service.on_quit = finished.set

    if args.test:
        service.set_test(args.test)
    if args.test or service.cfg.autostart_engine:
        service.start()

    if args.headless:
        return _wait_in_console(service, server, finished)

    if args.settings:
        open_window(server.url)

    if tray_module.AVAILABLE:
        return _run_with_tray(service, server)

    # Sans pystray il n'y a pas d'icone pres de l'horloge, et rien ne montre
    # que l'application tourne : on ouvre l'interface, puis on explique.
    open_window(server.url)
    _tell("pystray n'est pas installe : pas d'icone pres de l'horloge.\n\n"
          f"L'Ambilight tourne quand meme, son interface est ici :\n{server.url}\n\n"
          "Pour retrouver l'icone, relance run.bat.")
    return _wait_in_console(service, server, finished)


def _tell(message: str) -> None:
    """Un message qui arrive vraiment jusqu'a l'utilisateur.

    Lance par pythonw — le cas normal, sans console — `print` ecrit dans le
    vide : on passe alors par une boite de dialogue Windows. Elle est bloquante,
    donc a reserver aux situations ou l'utilisateur doit vraiment agir.
    """
    print(f"[ambilight] {message}")
    if sys.stdout is None:                       # aucune console attachee
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, message, "Ambilight", 0x40)
        except Exception:
            pass


def _run_with_tray(service, server) -> int:
    icon = tray_module.Tray(service, server.url)
    # `service.quit()` a déjà arrêté le moteur : il ne reste qu'à fermer
    # l'icône, ce qui rend la main à `icon.run()` et termine le programme.
    service.on_quit = icon.stop
    icon.run()
    server.stop()
    return 0


def _wait_in_console(service, server, finished: threading.Event) -> int:
    print(f"[ambilight] interface : {server.url}")
    print(f"[ambilight] {service.cfg.led_count} LEDs - Ctrl+C pour arreter")
    signal.signal(signal.SIGINT, lambda *_: finished.set())
    try:
        finished.wait()
    except KeyboardInterrupt:
        pass
    service.stop()
    server.stop()
    print("[ambilight] arrete.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
