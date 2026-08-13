"""L'icône près de l'horloge : allumer, éteindre, ouvrir l'interface.

C'est le seul morceau d'interface resté en Python, parce qu'une page web ne
peut pas se poser dans la zone de notification de Windows. Si pystray n'est pas
installé, l'application tourne quand même : il ne reste alors que la fenêtre
de réglages.
"""
from __future__ import annotations

import os
from pathlib import Path

from .window import open_window

try:
    import pystray
    from PIL import Image, ImageDraw
    AVAILABLE = True
except Exception:                       # pragma: no cover - dépend de la machine
    AVAILABLE = False

STARTUP_DIR = Path(os.path.expandvars(
    r"%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"))
STARTUP_FILE = STARTUP_DIR / "Ambilight.vbs"
LAUNCHER = Path(__file__).resolve().parent.parent / "Ambilight.vbs"

# L'icône ne suit pas les 60 images par seconde : une mise à jour toutes les
# 20 images suffit largement et ne coûte rien.
ICON_EVERY = 20


class Tray:
    def __init__(self, service, url: str):
        self.service = service
        self.url = url
        self.icon = pystray.Icon("ambilight", _draw_icon(None), "Ambilight",
                                 menu=self._menu())
        self._tick = 0
        service.subscribe(on_frame=self._on_frame, on_status=self._on_status)

    def run(self) -> None:
        """Bloque jusqu'à ce qu'on quitte (doit tourner sur le thread principal)."""
        self.icon.run()

    def stop(self) -> None:
        self.icon.stop()

    # -- Menu -------------------------------------------------------------
    def _brightness_item(self, pct: int):
        """Une entrée de luminosité. Le `pct` est capturé par cette fonction :
        pystray refuse les lambdas à arguments par défaut."""
        return pystray.MenuItem(f"{pct} %",
                                lambda: self._set_brightness(pct),
                                checked=lambda item: self._is_brightness(pct),
                                radio=True)

    def _menu(self):
        brightness = pystray.Menu(*[self._brightness_item(p)
                                    for p in (25, 50, 75, 100)])
        return pystray.Menu(
            pystray.MenuItem("Ouvrir l'interface", self._open, default=True),
            pystray.MenuItem("Ambilight actif", self._toggle,
                             checked=lambda item: self.service.engine.running),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Luminosité", brightness),
            pystray.MenuItem("Lancer au démarrage de Windows", self._toggle_startup,
                             checked=lambda item: STARTUP_FILE.exists()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quitter", self._quit),
        )

    def _open(self) -> None:
        open_window(self.url)

    def _toggle(self) -> None:
        self.service.toggle()

    def _quit(self) -> None:
        self.service.quit()

    def _set_brightness(self, pct: int) -> None:
        self.service.update_config({"brightness": pct / 100})
        self.service.save()

    def _is_brightness(self, pct: int) -> bool:
        return abs(self.service.cfg.brightness * 100 - pct) < 13

    def _toggle_startup(self) -> None:
        if STARTUP_FILE.exists():
            STARTUP_FILE.unlink()
            self._notify("Lancement automatique desactive.")
        else:
            STARTUP_DIR.mkdir(parents=True, exist_ok=True)
            STARTUP_FILE.write_text(
                f'CreateObject("WScript.Shell").Run """{LAUNCHER}""", 0, False\n',
                encoding="utf-8")
            self._notify("Lancement automatique active.")

    def _notify(self, message: str) -> None:
        try:
            self.icon.notify(message, "Ambilight")
        except Exception:
            pass

    # -- Retours du moteur ------------------------------------------------
    def _on_frame(self, colors) -> None:
        self._tick += 1
        if self._tick % ICON_EVERY:
            return
        average = colors.mean(axis=0)
        self.icon.icon = _draw_icon(tuple(int(v) for v in average))

    def _on_status(self, status) -> None:
        if status.get("error"):
            self.icon.title = f"Ambilight — {status['error']}"
        elif status.get("running"):
            self.icon.title = f"Ambilight — {self.service.cfg.led_count} LEDs"
        else:
            self.icon.title = "Ambilight — arrêté"
            self.icon.icon = _draw_icon(None)
        self.icon.update_menu()


def _draw_icon(color: tuple[int, int, int] | None):
    """Un point coloré, entouré d'un halo de la même couleur.

    `color` à None veut dire « à l'arrêt » : le point passe en gris.
    """
    image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    if color is None:
        draw.ellipse((16, 16, 48, 48), fill=(120, 126, 140, 255))
        return image

    r, g, b = color
    if max(r, g, b) < 70:               # évite une icône quasi noire
        r, g, b = 70, 90, 130
    draw.ellipse((2, 2, 62, 62), fill=(r, g, b, 90))
    draw.ellipse((16, 16, 48, 48), fill=(r, g, b, 255))
    return image
