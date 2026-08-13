// ============================================================
//  Ambilight - reglages du firmware (Wemos D1 mini)
//
//  MODELE. Copie ce fichier en "config.h" dans le meme dossier, puis remplis
//  tes valeurs. Le vrai config.h n'est pas publie sur GitHub : il contient
//  ton mot de passe Wi-Fi.
//
//      copy config.example.h config.h
// ============================================================
#pragma once

// ---------- Wi-Fi ----------
// A REMPLIR : le nom de ta box (tel qu'il apparait dans la liste des reseaux
// de ton telephone) et son mot de passe (souvent sur l'etiquette collee
// dessous). Garde les guillemets.
// L'ESP8266 ne capte QUE le 2,4 GHz : si ta box diffuse deux reseaux, prends
// celui qui n'a pas "5G" dans le nom.
#define WIFI_SSID       "TON_RESEAU_WIFI"
#define WIFI_PASSWORD   "TON_MOT_DE_PASSE"

// Nom mDNS : le PC pourra viser "ambilight.local" au lieu d'une IP.
#define MDNS_NAME       "ambilight"

// IP fixe : vivement conseille, la latence est bien plus reguliere qu'en DHCP.
// Mets 0 pour laisser la box attribuer l'adresse.
// Valeurs d'exemple : choisis une adresse libre de TON reseau, en dehors de la
// plage distribuee par la box, et mets l'adresse de la box en passerelle.
#define USE_STATIC_IP   1
#define STATIC_IP       192, 168, 1, 210
#define STATIC_GATEWAY  192, 168, 1, 1
#define STATIC_SUBNET   255, 255, 255, 0

// ---------- Ruban ----------
// Doit etre EXACTEMENT le total affiche par l'interface PC (onglet Ruban).
#define NUM_LEDS        72
#define LED_PIN         4          // GPIO4 = broche D2 du Wemos D1 mini
#define LED_TYPE        WS2812B
#define COLOR_ORDER     GRB        // WS2812B = GRB ; passe en RGB si R et V sont inverses

// Limite de courant, en mA sous 5 V : c'est le garde-fou de l'alimentation.
// Compte environ 60 mA par LED en blanc plein. Alim 3 A -> 2500, alim 5 A -> 4000.
#define MAX_MILLIAMPS   2500

// Luminosite maximale du ruban (0-255). Le PC a son propre reglage par-dessus.
#define MAX_BRIGHTNESS  255

// ---------- Reseau ----------
#define UDP_PORT        21324      // meme port que WLED, donc compatible Hyperion & co
#define IDLE_TIMEOUT_MS 4000       // sans paquet pendant ce delai, extinction en fondu

// ---------- Liaison USB (mode Adalight, optionnel) ----------
// A 1, le firmware accepte aussi les couleurs par le cable USB. Utile si le
// Wi-Fi sature. Le PC doit alors etre regle sur "USB (Adalight)".
#define ENABLE_SERIAL   1
#define SERIAL_BAUD     500000

// ---------- Demarrage ----------
// Balayage arc-en-ciel a l'allumage : pratique pour verifier le cablage.
#define BOOT_ANIMATION  1
