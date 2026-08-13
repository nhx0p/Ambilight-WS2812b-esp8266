"""Capture de l'écran.

On prend dxcam quand il est là (Desktop Duplication API, quelques dixièmes de
milliseconde par image), sinon mss qui marche partout mais coûte plus cher.
Dans les deux cas on renvoie une image numpy RGB (H, W, 3) en uint8, déjà
réduite : inutile d'analyser 4 millions de pixels pour allumer 72 LEDs.
"""
from __future__ import annotations

import numpy as np

try:
    import dxcam  # type: ignore
    _HAS_DXCAM = True
except Exception:                       # pragma: no cover - dépend de la machine
    _HAS_DXCAM = False

try:
    import mss  # type: ignore
    _HAS_MSS = True
except Exception:                       # pragma: no cover - dépend de la machine
    _HAS_MSS = False


class ScreenCapture:
    def __init__(self, monitor: int = 0, target_fps: int = 60, target_width: int = 240):
        self.monitor = monitor
        self.target_fps = target_fps
        self.target_width = target_width
        self.backend = "none"
        self._cam = None
        self._sct = None
        self._mon = None
        self._last: np.ndarray | None = None
        self._step = 1                  # pas de sous-échantillonnage
        self._source_width = -1
        self._open()

    def _open(self) -> None:
        if _HAS_DXCAM and self._open_dxcam():
            return
        if _HAS_MSS:
            self._sct = mss.mss()
            monitors = self._sct.monitors      # [0] = tous les écrans réunis
            index = min(self.monitor + 1, len(monitors) - 1)
            self._mon = monitors[index]
            self.backend = "mss"
            return
        raise RuntimeError("Aucun backend de capture (installe dxcam ou mss).")

    def _open_dxcam(self) -> bool:
        try:
            # processor_backend="numpy" évite d'avoir à installer OpenCV :
            # dxcam >= 0.3 s'en sert par défaut pour la conversion des couleurs.
            try:
                self._cam = dxcam.create(output_idx=self.monitor, output_color="RGB",
                                         processor_backend="numpy")
            except TypeError:                  # dxcam < 0.3 : pas ce paramètre
                self._cam = dxcam.create(output_idx=self.monitor, output_color="RGB")
            if self._cam is None:
                return False
            self._cam.start(target_fps=self.target_fps, video_mode=True)
            self.backend = "dxcam"
            return True
        except Exception:
            self._cam = None
            return False

    def grab(self) -> np.ndarray | None:
        """Image réduite en RGB, ou None tant que rien n'est encore arrivé."""
        if self.backend == "dxcam":
            frame = self._cam.get_latest_frame()
            if frame is None:
                frame = self._last          # dxcam ne renvoie rien si l'écran est figé
        else:
            frame = np.asarray(self._sct.grab(self._mon))[:, :, 2::-1]   # BGRA -> RGB

        if frame is None:
            return None
        self._last = frame

        # Un simple pas de sous-échantillonnage suffit largement ici, et c'est
        # bien plus rapide qu'un vrai redimensionnement.
        width = frame.shape[1]
        if self._source_width != width:
            self._step = max(1, width // max(32, self.target_width))
            self._source_width = width

        return np.ascontiguousarray(frame[::self._step, ::self._step, :3])

    def close(self) -> None:
        if self._cam is not None:
            for method in ("stop", "release"):
                try:
                    getattr(self._cam, method)()
                except Exception:
                    pass
            # `release()` est indispensable : dxcam garde ses cameras dans un
            # registre et, sans liberation explicite, il rend la meme camera
            # deja arretee au lieu d'en ouvrir une neuve. On se retrouve alors
            # avec une capture qui ne renvoie plus jamais d'image.
            self._cam = None
        if self._sct is not None:
            try:
                self._sct.close()
            except Exception:
                pass
            self._sct = None

    @staticmethod
    def list_monitors() -> list[str]:
        """Noms lisibles des écrans, pour la liste déroulante de l'interface."""
        if _HAS_DXCAM:
            try:
                lines = str(dxcam.output_info()).strip().splitlines()
                names = [f"Écran {i} — {line.strip()}" for i, line in enumerate(lines)]
                if names:
                    return names
            except Exception:
                pass
        if _HAS_MSS:
            try:
                with mss.mss() as sct:
                    return [f"Écran {i} — {m['width']}x{m['height']}"
                            for i, m in enumerate(sct.monitors[1:])]
            except Exception:
                pass
        return ["Écran 0"]


# Une vraie bande noire de film ne dépasse pas ce quart de l'image. Au-delà,
# c'est que l'image est simplement sombre, pas letterboxée.
MAX_BAR_RATIO = 0.25


def _bar_bounds(profile: np.ndarray, threshold: int) -> tuple[int, int]:
    """Bornes de l'image utile sur un axe, bandes noires retirées.

    `profile` donne le pixel le PLUS clair de chaque ligne (ou colonne) : une
    bande noire de film est noire de bout en bout, alors qu'une rangée sombre
    d'un bureau contient presque toujours un pixel clair (texte, icône, bord de
    fenêtre). Prendre le maximum plutôt que la moyenne évite de confondre les
    deux.

    Si la bande supposée est trop épaisse, on ne rogne rien du tout sur cet
    axe. C'est le point important : rogner « un peu quand même » donnait un
    cadrage qui suivait le contenu, et les 72 zones sautaient à chaque
    ajustement — de vrais flashs sur le ruban.
    """
    size = int(profile.size)
    active = np.nonzero(profile > threshold)[0]
    if active.size == 0:
        return 0, size                      # image entièrement noire
    low, high = int(active[0]), int(active[-1]) + 1

    limit = int(size * MAX_BAR_RATIO)
    if low > limit or size - high > limit:
        return 0, size                      # trop épais : ce n'est pas du letterbox
    return low, high


class BlackBarCropper:
    """Détection des bandes noires des films, mais stabilisée.

    Recalculer le cadrage à chaque image fait sauter toutes les zones dès qu'une
    scène sombre oscille autour du seuil : le ruban clignote alors que rien ne
    bouge à l'écran. On ne change donc de cadrage que si le nouveau est
    nettement différent *et* qu'il tient plusieurs images d'affilée.
    """

    # threshold : une ligne dont le pixel le plus clair reste sous ce niveau
    #   compte comme de la bande noire. Assez haut pour absorber le bruit de
    #   compression d'un vrai letterbox, assez bas pour qu'une image sombre
    #   mais vivante n'y tombe pas.
    # hold_frames : un letterbox ne change qu'entre deux vidéos. Attendre trois
    #   quarts de seconde ne coûte rien et supprime tout risque de va-et-vient.
    def __init__(self, threshold: int = 24, hold_frames: int = 45,
                 min_change: float = 0.02):
        self.threshold = threshold
        self.hold_frames = hold_frames
        self.min_change = min_change
        self._applied: tuple[int, int, int, int] | None = None
        self._candidate: tuple[int, int, int, int] | None = None
        self._streak = 0
        self._shape: tuple[int, int] | None = None

    def reset(self) -> None:
        self._applied = None
        self._candidate = None
        self._streak = 0

    def _differs(self, a, b, h: int, w: int) -> bool:
        tol_y = max(2, int(h * self.min_change))
        tol_x = max(2, int(w * self.min_change))
        return (abs(a[0] - b[0]) > tol_y or abs(a[1] - b[1]) > tol_y
                or abs(a[2] - b[2]) > tol_x or abs(a[3] - b[3]) > tol_x)

    def apply(self, frame: np.ndarray) -> np.ndarray:
        if frame.size == 0:
            return frame
        h, w = frame.shape[:2]
        if self._shape != (h, w):       # changement de résolution : on repart de zéro
            self._shape = (h, w)
            self.reset()

        luma = frame.max(axis=2)
        y0, y1 = _bar_bounds(luma.max(axis=1), self.threshold)
        x0, x1 = _bar_bounds(luma.max(axis=0), self.threshold)
        measured = (y0, y1, x0, x1) if (y1 - y0 >= 8 and x1 - x0 >= 8) else (0, h, 0, w)

        if self._applied is None:
            self._applied = measured
        elif self._differs(measured, self._applied, h, w):
            # Le cadrage mesuré s'écarte : on attend qu'il se confirme.
            if self._candidate is None or self._differs(measured, self._candidate, h, w):
                self._candidate = measured
                self._streak = 1
            else:
                self._streak += 1
                if self._streak >= self.hold_frames:
                    self._applied, self._candidate, self._streak = self._candidate, None, 0
        else:
            self._candidate = None
            self._streak = 0

        y0, y1, x0, x1 = self._applied
        y0, x0 = max(0, y0), max(0, x0)
        y1, x1 = min(h, y1), min(w, x1)
        if y1 - y0 < 8 or x1 - x0 < 8:
            return frame
        return frame[y0:y1, x0:x1]
