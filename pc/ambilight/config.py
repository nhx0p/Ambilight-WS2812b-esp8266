"""Réglages de l'Ambilight : valeurs par défaut, lecture et écriture du config.json.

Tout ce qui se règle depuis l'interface web passe par ici. Un seul objet
`Config` circule dans l'application : l'interface le modifie, le moteur le relit
à chaque image.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.json"

SIDES = ("left", "top", "right", "bottom")


@dataclass
class Segment:
    """Un côté de l'écran, décrit dans l'ordre où le ruban est câblé.

    Le sens « naturel » d'un côté est le sens horaire en partant du coin bas
    gauche : la gauche monte, le haut va vers la droite, la droite descend et le
    bas revient vers la gauche. `reverse` inverse ce parcours quand le ruban a
    été collé dans l'autre sens.
    """

    side: str
    count: int
    reverse: bool = False


@dataclass
class Config:
    # --- Liaison avec le Wemos ---
    transport: str = "udp"          # "udp" (Wi-Fi) ou "serial" (USB / Adalight)
    host: str = "ambilight.local"   # IP fixe du Wemos, ou son nom mDNS
    port: int = 21324
    serial_port: str = "COM3"
    serial_baud: int = 500000

    # --- Ruban ---
    segments: list[Segment] = field(default_factory=lambda: [
        Segment("left", 19),        # 19 LEDs à gauche, de bas en haut
        Segment("top", 34),         # 34 LEDs en haut, de gauche à droite
        Segment("right", 19),       # 19 LEDs à droite, de haut en bas
    ])
    led_offset: int = 0             # fait tourner tout le mapping de N LEDs

    # --- Capture d'écran ---
    monitor: int = 0                # 0 = écran principal
    fps: int = 60
    capture_width: int = 240        # largeur de l'image réduite analysée
    depth: float = 0.14             # épaisseur de la bande lue, en fraction d'écran
    inset: float = 0.0              # marge ignorée sur le bord extérieur
    crop_black_bars: bool = True    # ignore les bandes noires des films 21:9

    # --- Rendu des couleurs ---
    brightness: float = 1.0         # 0 à 1
    gamma: float = 2.2
    saturation: float = 1.25        # 1.0 = couleurs telles quelles
    smoothing: float = 0.55         # 0 = instantané, 0.95 = très doux
    min_luma: int = 0               # plancher lumineux, évite le noir total
    black_threshold: int = 6        # en dessous, la LED s'éteint
    white_balance: list[int] = field(default_factory=lambda: [255, 255, 255])

    # --- Comportement au lancement ---
    autostart_engine: bool = True   # démarre l'ambilight sans rien cliquer

    @property
    def led_count(self) -> int:
        return sum(s.count for s in self.segments)

    # -- Chargement / sauvegarde ------------------------------------------
    @staticmethod
    def load(path: Path = CONFIG_PATH) -> "Config":
        """Relit le config.json. S'il manque ou s'il est cassé, on repart des
        valeurs par défaut plutôt que de planter au démarrage."""
        cfg = Config()
        try:
            with open(path, "r", encoding="utf-8") as f:
                cfg.update(json.load(f))
        except (OSError, json.JSONDecodeError):
            cfg.save(path)
        return cfg

    def save(self, path: Path = CONFIG_PATH) -> None:
        tmp = path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2, ensure_ascii=False)
        tmp.replace(path)               # écriture atomique : jamais de fichier tronqué

    # -- Mise à jour depuis l'interface -----------------------------------
    def update(self, data: dict) -> None:
        """Applique un dictionnaire partiel (ce que le navigateur envoie).

        Les clés inconnues sont ignorées et chaque valeur est ramenée dans une
        plage raisonnable : l'interface n'est pas la seule source possible, un
        config.json bricolé à la main ne doit pas casser le moteur.
        """
        known = {f.name for f in fields(self)}
        for key, value in data.items():
            if key not in known or key == "segments":
                continue
            setattr(self, key, value)

        if "segments" in data:
            self.segments = [
                Segment(side=s.get("side", "top"),
                        count=int(s.get("count", 0)),
                        reverse=bool(s.get("reverse", False)))
                for s in data["segments"]
            ]
        self.clamp()

    def clamp(self) -> None:
        """Remet chaque réglage dans ses bornes."""
        self.transport = "serial" if self.transport == "serial" else "udp"
        self.host = str(self.host).strip() or "ambilight.local"
        self.port = _clamp_int(self.port, 1, 65535)
        self.serial_baud = _clamp_int(self.serial_baud, 9600, 2_000_000)

        self.segments = [s for s in self.segments if s.count > 0] or [Segment("top", 30)]
        for s in self.segments:
            if s.side not in SIDES:
                s.side = "top"
            s.count = _clamp_int(s.count, 1, 500)
            s.reverse = bool(s.reverse)
        self.led_offset = _clamp_int(self.led_offset, -500, 500)

        self.monitor = max(0, int(self.monitor))
        self.fps = _clamp_int(self.fps, 10, 144)
        self.capture_width = _clamp_int(self.capture_width, 64, 640)
        self.depth = _clamp_float(self.depth, 0.02, 0.45)
        self.inset = _clamp_float(self.inset, 0.0, 0.25)
        self.crop_black_bars = bool(self.crop_black_bars)

        self.brightness = _clamp_float(self.brightness, 0.0, 1.0)
        self.gamma = _clamp_float(self.gamma, 1.0, 3.5)
        self.saturation = _clamp_float(self.saturation, 0.5, 2.5)
        self.smoothing = _clamp_float(self.smoothing, 0.0, 0.95)
        self.min_luma = _clamp_int(self.min_luma, 0, 80)
        self.black_threshold = _clamp_int(self.black_threshold, 0, 60)

        wb = list(self.white_balance) + [255, 255, 255]
        self.white_balance = [_clamp_int(v, 0, 255) for v in wb[:3]]
        self.autostart_engine = bool(self.autostart_engine)

    def to_dict(self) -> dict:
        return asdict(self)


def _clamp_int(value, low: int, high: int) -> int:
    try:
        return max(low, min(high, int(value)))
    except (TypeError, ValueError):
        return low


def _clamp_float(value, low: float, high: float) -> float:
    try:
        return max(low, min(high, float(value)))
    except (TypeError, ValueError):
        return low
