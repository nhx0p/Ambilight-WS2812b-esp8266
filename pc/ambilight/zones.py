"""Découpage de l'écran en zones : une zone d'image par LED du ruban."""
from __future__ import annotations

import numpy as np

from .config import Config, Segment

# Rectangle en coordonnées normalisées (0 à 1) : x0, y0, x1, y1
Rect = tuple[float, float, float, float]


def _segment_rects(seg: Segment, depth: float, inset: float) -> list[Rect]:
    """Rectangles d'un côté, dans le sens horaire depuis le coin bas gauche."""
    n = seg.count
    rects: list[Rect] = []

    if seg.side == "left":
        x0, x1 = inset, inset + depth
        for k in range(n):                          # de bas en haut
            rects.append((x0, 1.0 - (k + 1) / n, x1, 1.0 - k / n))

    elif seg.side == "right":
        x0, x1 = 1.0 - inset - depth, 1.0 - inset
        for k in range(n):                          # de haut en bas
            rects.append((x0, k / n, x1, (k + 1) / n))

    elif seg.side == "top":
        y0, y1 = inset, inset + depth
        for k in range(n):                          # de gauche à droite
            rects.append((k / n, y0, (k + 1) / n, y1))

    else:                                           # "bottom"
        y0, y1 = 1.0 - inset - depth, 1.0 - inset
        for k in range(n):                          # de droite à gauche
            rects.append((1.0 - (k + 1) / n, y0, 1.0 - k / n, y1))

    if seg.reverse:
        rects.reverse()
    return rects


def build_rects(cfg: Config) -> list[Rect]:
    """Un rectangle par LED, dans l'ordre du câblage et décalage appliqué."""
    rects: list[Rect] = []
    for seg in cfg.segments:
        rects.extend(_segment_rects(seg, cfg.depth, cfg.inset))

    offset = cfg.led_offset % len(rects) if rects else 0
    if offset:
        rects = rects[-offset:] + rects[:-offset]
    return rects


class ZoneSampler:
    """Réduit une image à une couleur moyenne par LED."""

    def __init__(self, cfg: Config):
        self.rects = build_rects(cfg)
        self._shape: tuple[int, int] | None = None
        self._slices: list[tuple[slice, slice]] = []

    def _prepare(self, h: int, w: int) -> None:
        """Convertit une fois pour toutes les rectangles en tranches de pixels."""
        self._shape = (h, w)
        self._slices = []
        for x0, y0, x1, y1 in self.rects:
            px0, py0 = int(x0 * w), int(y0 * h)
            px1 = min(max(px0 + 1, int(x1 * w)), w)
            py1 = min(max(py0 + 1, int(y1 * h)), h)
            self._slices.append((slice(py0, py1), slice(px0, px1)))

    def sample(self, frame: np.ndarray) -> np.ndarray:
        """Tableau (nb_leds, 3) en float32, valeurs de 0 à 255."""
        h, w = frame.shape[:2]
        if self._shape != (h, w):
            self._prepare(h, w)

        out = np.empty((len(self._slices), 3), dtype=np.float32)
        for i, (rows, cols) in enumerate(self._slices):
            out[i] = frame[rows, cols].reshape(-1, 3).mean(axis=0)
        return out
