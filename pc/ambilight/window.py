"""Ouvre l'interface dans une fenêtre d'application, pas dans un onglet.

Windows sait déjà afficher une page web dans une fenêtre autonome : c'est le
mode `--app` d'Edge (ou de Chrome). Pas de barre d'adresse, pas d'onglets, une
entrée à part dans la barre des tâches — ça se comporte comme un vrai logiciel,
sans embarquer de moteur de rendu dans le projet.

Si aucun des deux n'est installé, on retombe sur le navigateur par défaut.
"""
from __future__ import annotations

import ctypes
import os
import subprocess
import webbrowser
from pathlib import Path

# Doit correspondre au <title> de index.html : c'est comme ça qu'on retrouve la
# fenêtre quand on redemande à l'ouvrir. Le titre complet, pas juste
# « Ambilight » : un dossier du même nom ouvert dans l'Explorateur porte ce
# titre-là, et on se retrouverait à donner le focus à l'Explorateur.
WINDOW_TITLE = "Ambilight — Wemos D1 mini"
# Les fenêtres Edge et Chrome ont toutes cette classe : deuxième garde-fou.
WINDOW_CLASS = "Chrome_WidgetWin"
WINDOW_SIZE = (1180, 780)

_CANDIDATES = (
    r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
    r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
    r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
    r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
    r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe",
)


def open_window(url: str) -> None:
    """Affiche l'interface : ramène la fenêtre existante, ou en ouvre une."""
    if focus_existing():
        return

    browser = find_browser()
    if browser is None:
        webbrowser.open(url)        # au pire, un onglet vaut mieux que rien
        return

    width, height = WINDOW_SIZE
    subprocess.Popen(
        [str(browser), f"--app={url}", f"--window-size={width},{height}",
         "--no-first-run", "--no-default-browser-check"],
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        close_fds=True,
    )


def find_browser() -> Path | None:
    for candidate in _CANDIDATES:
        path = Path(os.path.expandvars(candidate))
        if path.is_file():
            return path
    return None


def focus_existing() -> bool:
    """Ramène la fenêtre au premier plan si elle est déjà ouverte.

    On la reconnaît à son titre, celui de la page. Sans ça, chaque clic sur
    « Ouvrir l'interface » empilerait une fenêtre de plus.
    """
    user32 = ctypes.windll.user32
    found: list[int] = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def visit(hwnd, _param):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        title = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, title, length + 1)
        if not title.value.startswith(WINDOW_TITLE):
            return True
        name = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, name, 256)
        if name.value.startswith(WINDOW_CLASS):
            found.append(hwnd)
            return False                     # inutile de continuer
        return True

    try:
        user32.EnumWindows(visit, 0)
        if not found:
            return False
        user32.ShowWindow(found[0], 9)       # SW_RESTORE : sort de la reduction
        user32.SetForegroundWindow(found[0])
        return True
    except Exception:
        return False
