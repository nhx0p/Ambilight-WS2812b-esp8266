"""Le moteur : capture -> zones -> couleurs -> envoi, en boucle dans un thread.

Il ne connaît rien de l'interface. Il se contente d'appeler deux fonctions
qu'on lui donne : `on_frame` avec les couleurs envoyées (pour l'aperçu) et
`on_status` quand l'état change (fps, backend, erreur).
"""
from __future__ import annotations

import threading
import time

import numpy as np

from .capture import BlackBarCropper, ScreenCapture
from .config import Config
from .process import ColorProcessor
from .sender import make_sender
from .zones import ZoneSampler

TEST_PATTERNS = ("chase", "sides", "white", "rgb")

# Quand l'image ne bouge plus, inutile de réenvoyer la même chose 60 fois par
# seconde : chaque trame reçue déclenche un FastLED.show() sur le Wemos, et
# c'est pendant ce show() que le Wi-Fi peut décaler le signal des LEDs et faire
# apparaître un éclair. On réémet quand même à ce rythme-là pour que le
# firmware ne croie pas le PC parti (il éteint après IDLE_TIMEOUT_MS, 4 s) :
# une seconde laisse trois occasions d'être entendu si un paquet se perd.
KEEPALIVE_SECONDS = 1.0


class AmbilightEngine:
    def __init__(self, cfg: Config, on_frame=None, on_status=None):
        self.cfg = cfg
        self.on_frame = on_frame or (lambda colors: None)
        self.on_status = on_status or (lambda **kw: None)

        self._thread: threading.Thread | None = None
        self._running = False
        self._reopen_capture = True     # la capture doit être (ré)ouverte
        self._rebuild_zones = True      # le mapping des zones doit être refait
        self._test: str | None = None
        self._test_step = 0

    # -- Pilotage ---------------------------------------------------------
    @property
    def running(self) -> bool:
        return self._running

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._reopen_capture = True
        self._rebuild_zones = True
        self._thread = threading.Thread(target=self._loop, name="ambilight",
                                        daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 2.0) -> None:
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout)
            self._thread = None

    def apply_config(self, cfg: Config, reopen_capture: bool = False) -> None:
        """Prise en compte à chaud. `reopen_capture` seulement si l'écran ou le
        framerate ont changé : rouvrir la capture prend une bonne seconde."""
        self.cfg = cfg
        self._rebuild_zones = True
        if reopen_capture:
            self._reopen_capture = True

    def set_test(self, pattern: str | None) -> None:
        self._test = pattern if pattern in TEST_PATTERNS else None
        self._test_step = 0

    # -- Boucle -----------------------------------------------------------
    def _loop(self) -> None:
        cap = None
        sender = None
        sampler = None
        processor = None
        cropper = BlackBarCropper()

        try:
            sender = make_sender(self.cfg)
        except Exception as e:
            self._running = False
            self.on_status(error=f"Connexion impossible : {e}", running=False)
            return

        self.on_status(running=True, target=sender.target, error="")
        frames = 0
        last_stats = time.perf_counter()
        backend = "-"
        last_sent: np.ndarray | None = None     # dernière trame réellement émise
        last_sent_at = 0.0

        try:
            while self._running:
                loop_start = time.perf_counter()
                cfg = self.cfg

                if self._reopen_capture:
                    if cap is not None:
                        cap.close()
                    try:
                        cap = ScreenCapture(cfg.monitor, cfg.fps, cfg.capture_width)
                    except Exception as e:
                        self.on_status(error=f"Capture impossible : {e}")
                        break
                    backend = cap.backend
                    cropper.reset()
                    self._reopen_capture = False

                if self._rebuild_zones or sampler is None:
                    sampler = ZoneSampler(cfg)
                    if processor is None:
                        processor = ColorProcessor(cfg)
                    self._rebuild_zones = False
                processor.cfg = cfg

                if self._test:
                    colors = self._test_frame(cfg)
                else:
                    frame = cap.grab()
                    if frame is None:
                        time.sleep(0.01)
                        continue
                    if cfg.crop_black_bars:
                        frame = cropper.apply(frame)
                    colors = processor.apply(sampler.sample(frame))

                now = time.perf_counter()
                unchanged = (last_sent is not None
                             and now - last_sent_at < KEEPALIVE_SECONDS
                             and np.array_equal(colors, last_sent))
                if not unchanged:
                    try:
                        sender.send(colors)
                        last_sent, last_sent_at = colors, now
                    except Exception as e:
                        self.on_status(error=f"Envoi echoue : {e}")
                        time.sleep(0.5)

                self.on_frame(colors)

                frames += 1
                now = time.perf_counter()
                if now - last_stats >= 1.0:
                    self.on_status(fps=frames / (now - last_stats), backend=backend)
                    frames, last_stats = 0, now

                # Régulation : on dort le temps qu'il reste dans le budget image.
                budget = 1.0 / cfg.fps
                elapsed = time.perf_counter() - loop_start
                if elapsed < budget:
                    time.sleep(budget - elapsed)
        finally:
            self._running = False
            if sender is not None:
                try:
                    sender.send(np.zeros((self.cfg.led_count, 3), dtype=np.uint8))
                    sender.close()
                except Exception:
                    pass
            if cap is not None:
                cap.close()
            self.on_status(running=False, fps=0.0)

    # -- Motifs de test ---------------------------------------------------
    def _test_frame(self, cfg: Config) -> np.ndarray:
        n = cfg.led_count
        out = np.zeros((n, 3), dtype=np.uint8)
        step = self._test_step
        self._test_step += 1

        if self._test == "chase":
            # Une LED blanche qui défile : montre où commence le ruban et dans
            # quel sens il tourne.
            out[step % n] = (255, 255, 255)
            if n > 1:
                out[(step - 1) % n] = (60, 60, 60)      # petite traîne

        elif self._test == "sides":
            palette = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 200, 0)]
            i = 0
            for k, seg in enumerate(cfg.segments):
                out[i:i + seg.count] = palette[k % len(palette)]
                i += seg.count

        elif self._test == "white":
            out[:] = (255, 255, 255)

        elif self._test == "rgb":
            out[:] = [(255, 0, 0), (0, 255, 0), (0, 0, 255)][(step // 30) % 3]

        return out
