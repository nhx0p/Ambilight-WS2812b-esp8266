"""Mise en forme des couleurs : saturation, lissage, gamma, luminosité, noirs.

L'ordre des étapes compte : on sature avant de lisser (sinon on sature du flou),
et on applique le gamma après le lissage pour que la transition reste douce.
"""
from __future__ import annotations

import numpy as np

from .config import Config

# Pondérations de la luminance perçue (Rec. 601), utilisées pour la saturation.
_LUMA = np.array([0.299, 0.587, 0.114], dtype=np.float32)


class ColorProcessor:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self._smoothed: np.ndarray | None = None
        self._gamma_lut = _gamma_lut(cfg.gamma)
        self._gamma_value = cfg.gamma
        self._lit: np.ndarray | None = None     # quelles LEDs sont allumées

    def apply(self, colors: np.ndarray) -> np.ndarray:
        """(n, 3) float 0-255 en entrée, (n, 3) uint8 prêt à envoyer en sortie."""
        cfg = self.cfg
        c = colors.astype(np.float32)

        # 1. Saturation, autour du gris perçu de chaque zone.
        if abs(cfg.saturation - 1.0) > 1e-3:
            gray = (c @ _LUMA)[:, None]
            c = np.clip(gray + (c - gray) * cfg.saturation, 0.0, 255.0)

        # 2. Lissage temporel (moyenne glissante exponentielle).
        s = cfg.smoothing
        if self._smoothed is None or self._smoothed.shape != c.shape:
            self._smoothed = c.copy()
        else:
            self._smoothed *= s
            self._smoothed += c * (1.0 - s)
        c = self._smoothed.copy()

        # 3. Gamma, pour coller au rendu de l'écran.
        if abs(self._gamma_value - cfg.gamma) > 1e-3:
            self._gamma_lut = _gamma_lut(cfg.gamma)
            self._gamma_value = cfg.gamma
        c = self._gamma_lut[c.astype(np.uint8)]

        # 4. Luminosité globale et balance des blancs.
        wb = np.asarray(cfg.white_balance, dtype=np.float32) / 255.0
        c *= cfg.brightness * wb

        # 5. Seuil de noir, avec hystérésis. Sans elle, une zone qui stagne pile
        #    sur le seuil s'allume et s'éteint à chaque image : ça clignote alors
        #    que l'écran ne bouge pas. On éteint sous le seuil, mais on ne
        #    rallume qu'à 60 % au-dessus.
        if cfg.black_threshold > 0:
            peak = c.max(axis=1)
            off = cfg.black_threshold
            on = cfg.black_threshold * 1.6 + 2.0
            if self._lit is None or self._lit.shape[0] != peak.shape[0]:
                self._lit = peak >= on
            else:
                self._lit = np.where(self._lit, peak >= off, peak >= on)
            c[~self._lit] = 0.0

        # 6. Plancher lumineux : garde une lueur au lieu du noir complet.
        if cfg.min_luma > 0:
            dark = c.max(axis=1) < cfg.min_luma
            c[dark] = np.maximum(c[dark], cfg.min_luma * 0.35)

        return np.clip(c, 0, 255).astype(np.uint8)


def _gamma_lut(gamma: float) -> np.ndarray:
    """Table de 256 valeurs : bien plus rapide qu'une puissance par pixel."""
    x = np.linspace(0.0, 1.0, 256, dtype=np.float32)
    return (np.power(x, max(0.1, gamma)) * 255.0).astype(np.float32)
