# Firmware ESP32 : le corps du robot

Le PC fait tout le calcul (voix, IA, vault). L'Arduino Nano ESP32 reçoit des ordres courts par USB, dessine les yeux sur l'écran TFT (vertical), bouge les 2 oreilles (servos SCS0009 via la carte Waveshare) et signale le bouton.

```
firmware/
  esp32_body/          le programme final (ouvrir esp32_body.ino : chaque fichier = un onglet)
    esp32_body.ino     chef d'orchestre : setup, loop, commandes du PC, bouton
    config.h           TOUS les réglages : broches, écran, limites des oreilles, pas, MODE_TEST
    face.cpp/.h        l'écran (repris de tests/face_test, bibliothèque RoboEyes)
    ears.cpp/.h        les oreilles : gestes en %, pas d'envoi limité
  tests/
    face_test/         test de l'écran seul
    servo_test/        test des servos seuls ("1 512") + changementIDservo
  tools/
    body_console.py    tester le robot depuis le PC, sans le brain
```

## Protocole (contrat avec le brain, `brain/body.py` sur `main`)

USB série, 115200 bauds, une commande par ligne.

| PC → ESP32 | Valeurs |
|---|---|
| `FACE <mood>` | `neutral` `happy` `angry` `sad` `tired` `listening` `thinking` `talking` (inconnu → `neutral`) |
| `MOVE <gesture>` | `wave` `nod` `shake` `flex` `rest` (inconnu → ignoré) |
| `TALK <1\|0>` | le robot parle / se tait : sautillements par-dessus l'humeur, sans la changer. Tout `FACE` remet à 0 (sauf `FACE talking`) |

| ESP32 → PC | Quand |
|---|---|
| `READY` | au démarrage (et en réponse à `PING`) |
| `BTN` | appui sur le bouton |
| `# ...` | infos pour les humains ; le brain les ignore |

Commandes en plus (le brain ne les utilise pas) : `LOOK <N|NE|E|SE|S|SW|W|NW|C>`, `LAUGH`, `CONFUSED`, `BLINK`, `ROT` (image retournée de 180°), `MIRE` (image de test), `POS`, `PING`, `HELP`.

Avec `MODE_TEST` activé dans `config.h` : `<id> <position>`, par exemple `1 512`. La position va de 0 à 1023 **sans** les limites HAUT/BAS, pour pouvoir les chercher.

## Les oreilles

Dans `config.h`, chaque oreille a 3 positions brutes (0..1023) :

| | Gauche (ID 1) | Droite (ID 2) |
|---|---|---|
| CENTRE (repos) | 512 | 512 |
| HAUT (levée au max) | 400 | 620 |
| BAS (baissée au max) | 620 | 400 |

Ces valeurs sont des **suppositions** (droite montée en miroir) : à vérifier sur le robot. Les gestes ne sortent jamais de HAUT/BAS.

Les gestes sont écrits en % dans `ears.cpp` : 100 = HAUT, 0 = CENTRE, -100 = BAS. Si on change HAUT/BAS, les gestes suivent tout seuls.

| Geste | Mouvement | Déclenché par `set_mood` |
|---|---|---|
| `nod` | les deux oreilles battent ensemble | `happy` |
| `shake` | les oreilles alternent | `angry` |
| `wave` | l'oreille gauche s'agite seule | — |
| `flex` | dressées 1,5 s puis retour | — |
| `rest` | baissées, restent en bas jusqu'au prochain `FACE` autre que `sad` | `sad` |

**Pas d'envoi** : toutes les `PAS_MS` (20 ms), une oreille avance d'au plus `PAS` (10) unités vers sa cible. Aucun grand saut n'est envoyé d'un coup : vitesse max d'environ 500 unités/s, soit environ 150°/s. Plus lent : baisser `PAS`.

### Trouver HAUT et BAS

1. Dans `config.h`, enlever les `//` devant `#define MODE_TEST`, puis téléverser.
2. Taper `1 512`, puis `1 480`, `1 450`… jusqu'à ce que l'oreille gauche soit levée au max sans forcer sur le boîtier : c'est `GAUCHE_HAUT`.
3. Faire pareil dans l'autre sens pour `GAUCHE_BAS`, puis avec `2 ...` pour l'oreille droite.
4. Reporter les valeurs dans `config.h`, remettre les `//` devant `MODE_TEST`, téléverser.

## Câblage

| Nano ESP32 | Vers | Note |
|---|---|---|
| 3V3 | TFT VCC | **pas** VBUS ni VIN |
| GND | TFT GND | |
| D13 (SCK) | TFT SCL | |
| D11 (COPI) | TFT SDA | |
| D10 | TFT CS | |
| D9 | TFT DC | |
| D8 | TFT RES | |
| D2 | Bouton patte 1 | `INPUT_PULLUP` |
| D3 | Bouton patte 4 (diagonale) | sortie LOW = masse du bouton |
| D1 (TX) | Waveshare TX (UART) | testé : marche sans inverser |
| D0 (RX) | Waveshare RX (UART) | |
| GND (2e broche) | Waveshare GND (UART) | masse commune obligatoire |

Alimentation des servos : 4 piles AA (4,8–6 V) → interrupteur → bornier vert DC+/DC− de la Waveshare. **Jamais 9 ou 12 V.** Cavaliers jaunes sur A.

Ordre : allumer = USB puis piles ; éteindre = piles puis USB.

## Installer et flasher (Arduino IDE)

1. **Carte** : Arduino Nano ESP32.
2. **Outils → Pin Numbering → By GPIO number (legacy)**. Sinon la compilation s'arrête avec un message qui le rappelle.
3. **Bibliothèques** : *FluxGarage RoboEyes*, *Adafruit ST7735 and ST7789 Library* (avec *Adafruit GFX* et *Adafruit BusIO*).
4. Ouvrir `firmware/esp32_body/esp32_body.ino`, Téléverser.
5. Moniteur série à 115200, fin de ligne « Nouvelle ligne » : on voit `READY`. Taper `HELP`.

Le warning `"DEFAULT" redefined` vient de la bibliothèque RoboEyes : il est sans danger.

Vérifié : compile pour la Nano ESP32 (core 2.0.18, RoboEyes 1.1.1, Adafruit ST7735 1.12.0), en mode normal et en `MODE_TEST`. Pas encore testé sur le robot complet.

## Tester depuis le PC

```powershell
pip install pyserial
python firmware/tools/body_console.py
```

Taper `happy`, `nod`, `demo` (tous les visages puis tous les gestes) ou une commande brute (`LOOK NE`). Fermer le Moniteur série d'Arduino avant : un seul programme peut ouvrir le port.

## Brancher sur le brain

Le brain ouvre le port donné par `BODY_PORT` dans `.env` (sous Windows : `COMx`). Fermer la console et le Moniteur série avant de lancer le brain. `MODE_TEST` peut rester activé : le brain n'envoie jamais de ligne commençant par un chiffre.
