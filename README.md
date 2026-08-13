# Ambilight maison — Wemos D1 mini + ruban WS2812B

Un rétroéclairage qui suit ce qui se passe à l'écran : le PC regarde l'image,
calcule une couleur par LED et l'envoie en Wi-Fi (ou en USB) à un Wemos D1 mini
qui pilote le ruban collé derrière l'écran.

**📺 Tutoriel vidéo : <https://youtu.be/7ZyG8OXP-w0>**

Ce dépôt reprend le montage de la vidéo, avec un logiciel PC réécrit :
l'interface est une page web servie en local, et l'ambilight tourne en tâche de
fond derrière une icône près de l'horloge.

Montage de référence : **19 LEDs à gauche + 34 en haut + 19 à droite = 72 LEDs**,
data sur GPIO4 (D2).

---

## 1. Ce qu'il faut acheter

Les deux pièces principales, ce sont celles de la vidéo :

| Pièce | Lien | Détail |
|---|---|---|
| **Ruban LED WS2812B** | <https://fr.aliexpress.com/item/1005004289391906.html> | 5 V, adressable. Prends la densité qui va bien à ton écran (voir plus bas) |
| **Wemos D1 mini** (ESP8266) | <https://fr.aliexpress.com/item/1005006018009983.html> | La carte Wi-Fi qui pilote le ruban. Prends la version avec puce CH340 |

Et le reste, à trouver n'importe où :

| Pièce | Pourquoi |
|---|---|
| Alimentation 5 V, 3 A minimum | Le Wemos ne peut pas alimenter le ruban par l'USB |
| Condensateur 1000 µF / 6,3 V ou plus | Absorbe les appels de courant au démarrage |
| Résistance 330 à 470 Ω | Protège la première LED sur la ligne de données |
| Câble USB micro-B | Pour programmer le Wemos (et pour le mode USB si tu le choisis) |
| Ruban adhésif double face / serre-câbles | Pour fixer proprement le ruban derrière l'écran |
| Level shifter 74AHCT125 *(optionnel)* | Seulement si les LEDs scintillent : passe la data de 3,3 V à 5 V |

### Combien de LEDs pour ton écran ?

Mesure les trois côtés (en cm), multiplie par la densité du ruban et arrondis :

| Densité | LEDs par cm | Écran 27" (60 × 34 cm) |
|---|---|---|
| 30 LED/m | 0,3 | 18 + 18 + 10 ≈ 46 |
| 60 LED/m | 0,6 | 36 + 20 + 20 ≈ 76 |
| 144 LED/m | 1,44 | trop dense, et trop gourmand |

Le **60 LED/m** est le bon compromis. Compte environ **60 mA par LED** en blanc
plein pour dimensionner l'alimentation : 72 LEDs ≈ 4,3 A dans le pire des cas
(en pratique on n'y arrive jamais, et le firmware plafonne le courant).

---

## 2. Câblage

```
   Alim 5V ──┬── 5V   ruban WS2812B
             └── 5V   Wemos D1 mini
   Alim GND ─┬── GND  ruban
             └── GND  Wemos            ← GND commun OBLIGATOIRE

   Wemos GPIO4 (D2) ──[ 330 Ω ]── DIN du ruban
```

À respecter :

- **Le GND commun n'est pas optionnel.** Sans lui, rien ne s'allume ou tout
  clignote n'importe comment.
- Le **condensateur** se pose entre 5 V et GND, au plus près du ruban.
- La **résistance** se pose en série sur la data, au plus près de la première LED.
- Le ruban a un **sens** : la flèche imprimée doit partir du Wemos. À l'envers,
  aucune LED ne s'allume.
- Le Wemos sort du 3,3 V sur la data, ce qui passe très bien sur un fil court.
  Si des LEDs scintillent au hasard, ajoute un level shifter 74AHCT125.
- Si les dernières LEDs tirent vers l'orange, c'est une chute de tension :
  **injecte le 5 V à l'autre bout du ruban** aussi.
- N'alimente pas le Wemos par l'USB **et** par l'alim 5 V en même temps.
  Choisis-en une (l'alim externe, en général).

---

## 3. Flasher le Wemos

### Préparer l'IDE Arduino

1. Installe l'[IDE Arduino](https://www.arduino.cc/en/software).
2. **Fichier → Préférences → URL de gestionnaire de cartes supplémentaires**,
   colle :
   `http://arduino.esp8266.com/stable/package_esp8266com_index.json`
3. **Outils → Type de carte → Gestionnaire de cartes** → cherche `esp8266`
   → Installer.
4. **Croquis → Inclure une bibliothèque → Gérer les bibliothèques** →
   cherche `FastLED` → Installer (3.5 ou plus récent).

### Régler et téléverser

5. Crée ton fichier de réglages à partir du modèle fourni :

   ```bash
   copy firmware\AmbilightWemos\config.example.h firmware\AmbilightWemos\config.h
   ```

6. **Mets le nom et le mot de passe de ta box.** C'est l'étape qu'on oublie, et
   sans elle le Wemos ne se connecte à rien. Ouvre
   `firmware/AmbilightWemos/AmbilightWemos.ino`, va dans l'onglet **`config.h`**
   et remplace les deux lignes du haut :

   ```c
   #define WIFI_SSID       "TON_RESEAU_WIFI"      // <- le nom de ta box
   #define WIFI_PASSWORD   "TON_MOT_DE_PASSE"     // <- son mot de passe
   ```

   - Le **nom du réseau** est celui que tu vois dans la liste des Wi-Fi de ton
     téléphone. Il s'écrit **exactement** pareil : majuscules, tirets, espaces.
   - Le **mot de passe** est celui de ta box, souvent imprimé sur une étiquette
     collée dessous (« clé de sécurité », « WPA key »).
   - Les guillemets `"` doivent rester.
   - **Le réseau doit être en 2,4 GHz** : l'ESP8266 ne capte pas le 5 GHz. Si ta
     box diffuse deux réseaux, prends celui sans « 5G » dans le nom. Si elle n'en
     diffuse qu'un en 5 GHz, active le 2,4 GHz dans son interface d'administration.

7. Toujours dans `config.h`, ajuste le reste :

   | Réglage | À mettre |
   |---|---|
   | `NUM_LEDS` | le nombre total de LEDs de ton ruban |
   | `MAX_MILLIAMPS` | la capacité de ton alim, avec une marge (alim 3 A → 2500) |
   | `STATIC_IP` | une IP libre de ton réseau, hors de la plage DHCP de la box |

8. Branche le Wemos en USB. **Outils → Type de carte → LOLIN(WEMOS) D1 R2 &
   mini**, et **Outils → Port → COMx**.
   *Pas de port dans la liste ?* Il manque le pilote **CH340** :
   <https://www.wch-ic.com/downloads/CH341SER_ZIP.html>
9. Clique sur **Téléverser** (la flèche).

> Ton mot de passe Wi-Fi est écrit en clair dans `config.h`. Ce fichier est
> exclu du dépôt par le `.gitignore` : ne le publie jamais, et ne le montre pas
> dans une capture d'écran.

### Vérifier que ça a marché

Au démarrage, le ruban raconte ce qu'il fait :

| Ce que tu vois | Ce que ça veut dire |
|---|---|
| Balayage arc-en-ciel | Le firmware tourne, toutes les LEDs répondent |
| Première LED bleue qui clignote | Connexion Wi-Fi en cours |
| **Vert × 2** | Wi-Fi connecté, le Wemos attend les couleurs |
| **Rouge × 3** | Wi-Fi impossible — nom du réseau ou mot de passe faux, ou réseau en 5 GHz |

Depuis le PC, `ping ambilight.local` (ou l'IP fixe) doit répondre.

### En ligne de commande

Si tu préfères éviter l'IDE, `arduino-cli` est livré avec :

```bash
arduino-cli compile --fqbn esp8266:esp8266:d1_mini firmware/AmbilightWemos
```

```bash
arduino-cli upload -p COM3 --fqbn esp8266:esp8266:d1_mini firmware/AmbilightWemos
```

Remplace `COM3` par le port de ton Wemos, celui affiché dans **Outils → Port**.

---

## 4. Installer le logiciel PC

Il faut **Python 3.10 ou plus** ([python.org](https://www.python.org/downloads/),
en cochant *Add Python to PATH*).

Ensuite, un seul geste : **double-clic sur `pc/run.bat`**. Il crée
l'environnement Python, installe les dépendances et lance l'application.

Au premier lancement, ouvre l'interface et renseigne l'**adresse du Wemos**
(l'IP fixe de `config.h`, ou `ambilight.local`).

### Au quotidien

| Fichier | Ce qu'il fait |
|---|---|
| **`pc/Ambilight.vbs`** | Lance tout en arrière-plan, sans aucune fenêtre |
| **`pc/Reglages.vbs`** | Pareil, et ouvre la fenêtre de réglages |

Une **icône apparaît près de l'horloge** : elle prend la couleur moyenne de
l'écran quand ça tourne, et devient grise à l'arrêt.

| Sur l'icône | Effet |
|---|---|
| Double-clic | Ouvre la fenêtre de réglages (ou la ramène devant) |
| Clic droit | Menu : marche/arrêt, luminosité, démarrage auto, quitter |

**Lancer avec Windows** : clic droit sur l'icône → *Lancer au démarrage de
Windows*. Ça dépose simplement `Ambilight.vbs` dans ton dossier Démarrage.

Fermer l'onglet du navigateur n'arrête rien : l'ambilight continue en tâche de
fond. Pour tout arrêter, clic droit sur l'icône → *Quitter*.

### En ligne de commande

Les commandes ci-dessous sont écrites pour **PowerShell** (le terminal par
défaut de Windows 11). Le `.\` devant le chemin n'est pas décoratif :
PowerShell refuse d'exécuter un programme du dossier courant sans lui.

Place-toi d'abord dans le dossier `pc` :

```bash
cd "$env:USERPROFILE\Desktop\Ambilight\pc"
```

```bash
.\.venv\Scripts\python.exe main.py              # arrière-plan avec l'icône
```

```bash
.\.venv\Scripts\python.exe main.py --settings   # + ouvre la fenêtre
```

```bash
.\.venv\Scripts\python.exe main.py --headless   # console seule, sans icône
```

```bash
.\.venv\Scripts\python.exe main.py --test chase # motif (chase|sides|white|rgb)
```

---

## 5. L'interface

Elle s'ouvre dans **sa propre fenêtre**, sans barre d'adresse ni onglets, avec
son entrée à part dans la barre des tâches. Techniquement c'est une page servie
par l'application elle-même sur `http://127.0.0.1:8720`, affichée par Edge (ou
Chrome) en *mode application* : aucun moteur de rendu à installer, et rien
d'accessible depuis l'extérieur de ton PC.

Fermer cette fenêtre **n'arrête pas** l'ambilight, qui continue en tâche de
fond. Pour la rouvrir : double-clic sur l'icône près de l'horloge.

L'aperçu de gauche montre en direct l'écran, les zones réellement analysées et
la couleur que reçoit chaque LED.

| Onglet | Ce qu'on y règle |
|---|---|
| **Connexion** | Wi-Fi ou USB, adresse du Wemos, écran capturé, images/s |
| **Ruban** | Les côtés, leur nombre de LEDs, leur sens, le décalage global |
| **Image** | Profondeur des zones, luminosité, saturation, lissage, gamma, seuil de noir, balance des blancs |
| **Test** | Les quatre motifs qui servent à calibrer |

Tout s'applique **immédiatement** au ruban. Le bouton *Sauvegarder* écrit les
réglages dans `pc/config.json` pour les retrouver au prochain démarrage.

---

## 6. Calibrer le mapping, en 3 minutes

C'est l'étape qui fait toute la différence entre « ça éclaire » et « c'est le
prolongement de l'écran ».

1. **Test → Défilement.** Une LED blanche parcourt le ruban.
2. Repère **où elle démarre** et **dans quel sens** elle tourne.
3. Onglet **Ruban** : mets les segments dans cet ordre-là, en partant de la LED
   reliée à GPIO4.
   - Ruban qui part **en bas à gauche et monte** → `Gauche 19 / Haut 34 / Droite 19`
   - Ruban qui part **en haut à gauche et descend** → coche *inverser* sur le
     côté concerné.
4. **Test → Couleurs par côté** : rouge = segment 1, vert = 2, bleu = 3. Chaque
   couleur doit tomber sur le bon côté de l'écran.
5. Bon ordre mais décalé de quelques LEDs dans les coins ? Ajuste
   **Décalage global**.
6. **Test → Cycle RVB** : si le rouge sort vert, change `COLOR_ORDER` dans
   `config.h` (`GRB` ↔ `RGB`) et reflashe.
7. **Test → Blanc fixe** : si le blanc tire au bleu ou au vert, corrige avec la
   **balance des blancs**.
8. Clique sur **Sauvegarder**.

---

## 7. Réglages conseillés

| Réglage | Valeur | Ce que ça change |
|---|---|---|
| Profondeur de zone | 12 à 18 % | Part de l'écran moyennée par LED |
| Lissage | 50 à 65 % | Plus haut = plus doux, mais plus en retard |
| Saturation | 1,2 à 1,4 | Couleurs plus franches une fois projetées sur le mur |
| Gamma | 2,2 | Correspond au rendu d'un écran classique |
| Seuil de noir | 5 à 10 | Éteint complètement les LEDs sur les scènes noires |
| Images/s | 60 | 30 suffit largement en Wi-Fi si ça saccade |

Un mur **blanc ou gris clair** derrière l'écran change tout : sur un mur coloré,
les couleurs sont teintées et le rendu est nettement moins joli.

---

## 8. Dépannage

| Symptôme | Cause probable |
|---|---|
| Rien ne s'allume | GND commun manquant, ruban à l'envers, ou mauvaise broche (`LED_PIN 4` = D2) |
| Rouge et vert inversés | Mets `COLOR_ORDER` à `RGB` dans `config.h`, puis reflashe |
| **Flashs blancs au hasard** | Voir la section dédiée juste en dessous |
| LEDs qui scintillent | Fil de data trop long, résistance absente, ou level shifter nécessaire |
| Dernières LEDs orangées | Chute de tension : injecte le 5 V en fin de ruban |
| Ça saccade | Passe à 30 images/s, mets une IP fixe, ou passe en USB |
| « Envoi échoué » | Mauvaise adresse : teste `ping ambilight.local` |
| Les LEDs se figent puis s'éteignent | Normal : extinction en fondu après 4 s sans données |
| Écran noir sur un jeu | Passe le jeu en *fenêtré sans bordure* |
| Écran noir sur Netflix / Prime | Protection DRM : la capture ne reçoit que du noir. Regarde dans un navigateur (Firefox / Chrome en désactivant l'accélération matérielle) |
| L'interface ne s'ouvre pas | L'application ne tourne pas : double-clic sur `Ambilight.vbs` |
| Double-clic sur `Ambilight.vbs` : rien ne se passe | Elle tourne déjà. Le second lancement ouvre simplement l'interface, sans démarrer un deuxième exemplaire. Cherche l'icône près de l'horloge (parfois cachée derrière la flèche `^`) |
| Ça tourne mais aucune icône près de l'horloge | Il manque `pystray` : ferme tout et relance `run.bat`, qui réinstalle les dépendances |

### Les flashs blancs

Le ruban s'illumine brutalement une fraction de seconde, alors que l'image ne
le justifie pas. Trois causes possibles, dans l'ordre où il faut les écarter.

**1. Le PC envoie vraiment un éclair.** C'était le cas quand la détection des
bandes noires se déclenchait à tort : elle rognait jusqu'à la moitié de l'écran,
toutes les zones se retrouvaient à lire un petit carré central, et chaque
réajustement faisait sauter les 72 LEDs d'un coup. Corrigé. En attendant, tu
peux toujours décocher **Ignorer les bandes noires** dans l'onglet *Image* pour
vérifier si les flashs disparaissent.

**2. Le signal de données est abîmé.** C'est la cause la plus fréquente sur un
WS2812B piloté par un ESP8266. Le Wemos sort du 3,3 V alors que le ruban attend
du 5 V, et la pile Wi-Fi peut décaler le signal pendant son émission : une LED
lit un bit de travers et se met au blanc. Pour trancher, **arrête d'abord
l'ambilight** (clic droit sur l'icône → décoche *Ambilight actif*), sinon les
deux se disputent le ruban, puis :

```bash
cd "$env:USERPROFILE\Desktop\Ambilight\pc"; .\.venv\Scripts\python.exe diagnostic.py couleur 80 80 80
```

Le flux envoyé est alors **rigoureusement constant** pendant une minute. Des
flashs quand même ? Ce n'est ni la capture ni le traitement d'image. Les
remèdes, du plus simple au plus efficace : passer les **images/s à 30**,
raccourcir le fil de données, vérifier la résistance de 330 Ω au plus près de
la première LED, puis ajouter un **level shifter 74AHCT125**.

**3. Le Wemos redémarre.** Si tu vois le balayage arc-en-ciel du démarrage,
c'est une coupure d'alimentation : alimentation trop juste, ou 5 V injecté d'un
seul côté d'un ruban trop long.

À savoir : quand l'image ne bouge plus, le PC cesse d'envoyer et se contente
d'un rappel une fois par seconde. Le Wemos rafraîchit donc le ruban 60 fois
moins souvent sur une image fixe, ce qui réduit d'autant les occasions de
flasher.

### Les deux outils de diagnostic

Depuis PowerShell, après `cd "$env:USERPROFILE\Desktop\Ambilight\pc"` :

```bash
.\.venv\Scripts\python.exe diagnostic.py capture
```

Affiche seconde par seconde ce que la capture voit vraiment. Si le centre tombe
à zéro alors que tu vois l'image, le contenu est protégé.

```bash
.\.venv\Scripts\python.exe diagnostic.py couleur 255 0 0
```

Envoie une couleur strictement constante pendant une minute. Des flashs quand
même ? Le problème est matériel (data, alimentation ou Wi-Fi), pas logiciel.
Pense à arrêter l'ambilight avant, sinon les deux pilotent le ruban en même
temps.

---

## 9. Comment c'est fait

```
Ambilight/
├── firmware/AmbilightWemos/     ← code Arduino du Wemos
│   ├── AmbilightWemos.ino
│   └── config.h                 ← Wi-Fi, nb de LEDs, broche, courant max
└── pc/
    ├── main.py                  ← point d'entrée
    ├── run.bat                  ← installe tout et lance
    ├── Ambilight.vbs            ← lancement silencieux au quotidien
    ├── diagnostic.py            ← les deux outils de dépannage
    ├── config.json              ← réglages sauvegardés
    ├── ambilight/               ← le moteur, en Python
    │   ├── capture.py           ← image de l'écran (dxcam, sinon mss)
    │   ├── zones.py             ← découpage en une zone par LED
    │   ├── process.py           ← saturation, lissage, gamma, noirs
    │   ├── sender.py            ← envoi UDP ou série
    │   ├── engine.py            ← la boucle qui enchaîne tout
    │   ├── service.py           ← ce que l'interface pilote
    │   ├── server.py            ← serveur web local
    │   ├── window.py            ← la fenêtre de l'application
    │   └── tray.py              ← icône près de l'horloge
    └── web/                     ← l'interface, en HTML / CSS / JS
        ├── index.html
        ├── style.css
        └── app.js
```

Le Python fait le travail de calcul (60 fois par seconde : capturer, moyenner,
corriger, envoyer) et expose une petite API locale. L'interface est une page web
classique, qui reçoit les couleurs en direct par un flux *Server-Sent Events* et
les redessine dans un canvas. Aucune dépendance graphique lourde : le moteur
n'a besoin que de numpy.

### Protocoles

**UDP, port 21324** — le format maison :

```
'A' 'M' 'B' | version(1) | offset_hi | offset_lo | R G B | R G B | ...
```

Le firmware comprend aussi les formats **WLED DRGB** (`0x02`) et **DNRGB**
(`0x04`) : n'importe quel logiciel compatible WLED (Hyperion, Prismatik en UDP,
xLights…) peut donc piloter le ruban.

**USB (Adalight), 500000 bauds** :

```
'A' 'd' 'a' | count_hi | count_lo | count_hi^count_lo^0x55 | R G B | ...
```

Compatible Prismatik et Hyperion en mode Adalight.

---

## 10. Le montage de référence

Les valeurs par défaut du dépôt, à adapter au tien :

| Élément | Valeur |
|---|---|
| Ruban | 72 LEDs — 19 gauche + 34 haut + 19 droite, data sur GPIO4 (D2) |
| Liaison | Wi-Fi (UDP), port 21324, 60 images/s |
| Adresse du Wemos | IP fixe à choisir dans ton réseau, ou `ambilight.local` |
| Port USB | celui que l'IDE Arduino affiche dans **Outils → Port** |

### Ce qui ne doit pas être publié

Deux fichiers restent sur ta machine, exclus par le `.gitignore` :

| Fichier | Pourquoi |
|---|---|
| `firmware/AmbilightWemos/config.h` | Contient ton **mot de passe Wi-Fi en clair** |
| `pc/config.json` | Tes réglages personnels, recréé au premier lancement |

Le modèle `config.example.h` est là pour ça : après un clone, il suffit de le
copier en `config.h` et d'y mettre ses propres valeurs.

```bash
copy firmware\AmbilightWemos\config.example.h firmware\AmbilightWemos\config.h
```

Évite aussi de laisser traîner le **nom de ton réseau Wi-Fi** dans le README ou
dans une capture d'écran : un SSID est référencé dans des bases publiques de
géolocalisation.
