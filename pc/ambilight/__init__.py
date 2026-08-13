"""Ambilight PC : capture de l'écran, envoi vers un ruban WS2812B piloté par
un Wemos D1 mini.

    config    les réglages, lus et écrits dans config.json
    capture   l'image de l'écran, réduite
    zones     le découpage de l'image, une zone par LED
    process   la mise en forme des couleurs
    sender    l'envoi au Wemos, en Wi-Fi ou en USB
    engine    la boucle qui enchaîne tout ça
    service   ce que l'interface pilote
    server    l'interface web servie en local
    tray      l'icône près de l'horloge
"""

__version__ = "2.0.0"
