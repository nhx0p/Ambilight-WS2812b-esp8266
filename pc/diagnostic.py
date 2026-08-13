"""Deux outils pour quand quelque chose cloche, à lancer dans une console.

    python diagnostic.py capture          que voit vraiment la capture d'écran ?
    python diagnostic.py couleur          envoie une couleur strictement fixe
    python diagnostic.py couleur 255 0 0  ... en rouge

« capture » sert quand le ruban reste noir sur une série ou un jeu : si le
centre de l'image tombe à zéro alors qu'on voit l'image à l'œil, c'est que le
contenu est protégé (DRM) ou passe par une surcouche matérielle.

« couleur » sert quand le ruban scintille : le flux envoyé est rigoureusement
constant, donc si des flashs apparaissent quand même, le problème est dans le
matériel (données, alimentation, Wi-Fi) et pas dans le logiciel.

Pas besoin d'arrêter l'Ambilight à la main : « couleur » s'en charge et le
remet en route en partant. Deux programmes qui pilotent le ruban en même temps
donnent des sautes de couleur qu'on prendrait pour une panne.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request

import numpy as np

from ambilight.capture import ScreenCapture
from ambilight.config import Config
from ambilight.sender import make_sender
from ambilight.server import DEFAULT_PORT


def diagnostiquer_capture(duree: float) -> None:
    cfg = Config.load()
    cap = ScreenCapture(cfg.monitor, cfg.fps, cfg.capture_width)
    print(f"[diag] backend={cap.backend}  ecran={cfg.monitor}  duree={duree:.0f}s")
    print("[diag] lance maintenant ta serie ou ton jeu en plein ecran.\n")
    print(f"{'t':>4} | {'global':>6} | {'centre':>6} | {'bords':>6} | etat")
    print("-" * 56)

    debut = time.time()
    prochain = 0.0
    try:
        while time.time() - debut < duree:
            frame = cap.grab()
            ecoule = time.time() - debut
            if frame is None or ecoule < prochain:
                time.sleep(0.05)
                continue
            prochain = ecoule + 1.0

            h, w = frame.shape[:2]
            total = float(frame.mean())
            centre = float(frame[h // 4:3 * h // 4, w // 4:3 * w // 4].mean())
            bords = float(np.concatenate([
                frame[:, :w // 8].reshape(-1, 3),
                frame[:, -w // 8:].reshape(-1, 3),
                frame[:h // 8, :].reshape(-1, 3),
            ]).mean())

            if centre < 1.5 and total < 1.5:
                etat = "ECRAN NOIR CAPTURE  <-- probleme"
            elif centre < 1.5:
                etat = "centre noir (contenu protege ?)"
            else:
                etat = "image captee normalement"
            print(f"{ecoule:4.0f} | {total:6.1f} | {centre:6.1f} | {bords:6.1f} | {etat}",
                  flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        cap.close()
    print("\n[diag] termine.")


def _appli(commande: str | None = None) -> dict | None:
    """Parle à l'Ambilight s'il tourne. Renvoie None s'il n'y a personne.

    Sans commande, on se contente de lire son état.
    """
    base = f"http://127.0.0.1:{DEFAULT_PORT}/api"
    if commande is None:
        requete = urllib.request.Request(base + "/state")
    else:
        requete = urllib.request.Request(
            base + "/command",
            data=json.dumps({"command": commande}).encode(),
            headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(requete, timeout=3) as reponse:
            return json.load(reponse)
    except (urllib.error.URLError, OSError, ValueError):
        return None


def envoyer_couleur_fixe(rgb: list[int], duree: float) -> None:
    # Le test ne veut rien dire si l'Ambilight pilote le ruban en meme temps :
    # une trame de rappel par seconde suffit a faire croire a un defaut.
    etat = _appli()
    ambilight_tournait = bool(etat and etat["status"]["running"])
    if ambilight_tournait:
        _appli("stop")
        print("[test] ambilight mis en pause le temps du test")
        time.sleep(0.5)

    cfg = Config.load()
    sender = make_sender(cfg)
    frame = np.zeros((cfg.led_count, 3), np.uint8)
    frame[:] = rgb

    print(f"[test] {cfg.led_count} LEDs -> {sender.target}")
    print(f"[test] couleur constante {tuple(rgb)} pendant {duree:.0f} s")
    print("[test] regarde le ruban : il ne doit STRICTEMENT rien se passer.\n")

    envoyees = 0
    debut = time.time()
    try:
        while time.time() - debut < duree:
            sender.send(frame)
            envoyees += 1
            time.sleep(1 / 60)
    except KeyboardInterrupt:
        pass
    finally:
        sender.send(np.zeros_like(frame))
        sender.close()
        if ambilight_tournait:
            _appli("start")
            print("[test] ambilight redemarre")

    print(f"\n[test] {envoyees} images identiques envoyees.")
    print("[test] des flashs ? -> materiel : data, alimentation ou Wi-Fi")
    print("[test] aucun flash ? -> le probleme venait du traitement d'image")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sous = parser.add_subparsers(dest="outil", required=True)

    capture = sous.add_parser("capture", help="analyse ce que voit la capture")
    capture.add_argument("duree", nargs="?", type=float, default=90.0)

    couleur = sous.add_parser("couleur", help="envoie une couleur fixe au ruban")
    couleur.add_argument("rgb", nargs="*", type=int, default=[80, 80, 80])
    couleur.add_argument("--duree", type=float, default=60.0)

    args = parser.parse_args()
    if args.outil == "capture":
        diagnostiquer_capture(args.duree)
    else:
        rgb = (args.rgb + [80, 80, 80])[:3]
        envoyer_couleur_fixe([max(0, min(255, v)) for v in rgb], args.duree)
    return 0


if __name__ == "__main__":
    sys.exit(main())
