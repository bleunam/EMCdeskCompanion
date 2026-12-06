# Firmware ESP32 : le corps du robot

Le PC fait tout le calcul (voix, IA, vault). L'Arduino Nano ESP32 reçoit des ordres courts par USB, dessine les yeux sur l'écran TFT (horizontal, broches à droite vu de face), la bouche sur le LCD 1602 RGB, bouge les 2 oreilles (servos SCS0009 via la carte Waveshare) et signale le bouton.

```
firmware/
  esp32_body/          le programme final (ouvrir esp32_body.ino : chaque fichier = un onglet)
    esp32_body.ino     chef d'orchestre : setup, loop, commandes du PC, bouton
    config.h           TOUS les réglages : broches, couleurs des humeurs, écran, LCD, oreilles, MODE_TEST
    face.cpp/.h        l'écran (repris de tests/face_test, bibliothèque RoboEyes)
    ears.cpp/.h        les oreilles : gestes en %, pas d'envoi limité
    mouth.cpp/.h       la bouche sur le LCD (repris de tests/lcd_test) : formes, parole, messages
  tests/
    face_test/         test de l'écran seul
    lcd_test/          test du LCD seul (les bouches, défilement, parole)
    servo_test/        test des servos seuls ("1 512") + changementIDservo
  tools/
    body_console.py    tester le robot depuis le PC, sans le brain
```

## Protocole (contrat avec le brain, `brain/body.py` sur `main`)

USB série, 115200 bauds, une commande par ligne.

| PC → ESP32 | Valeurs |
|---|---|
| `FACE <mood>` | `neutral` `happy` `angry` `sad` `tired` `listening` `thinking` `talking` (inconnu → `neutral`). `sad` baisse aussi les oreilles vers l'avant, les autres les remontent |
| `MOVE <gesture>` | `wave` `nod` `shake` `flex` `rest` (inconnu → ignoré) |
| `TALK <1\|0>` | le robot parle / se tait : les yeux sautillent et la bouche s'anime par-dessus l'humeur, sans la changer. Tout `FACE` remet à 0 (sauf `FACE talking`) |
| `SAY <texte>` | *(prêt côté ESP32, pas encore envoyé par le brain)* message sur le LCD pendant 4 s, puis retour à la bouche |

| ESP32 → PC | Quand |
|---|---|
| `READY` | au démarrage (et en réponse à `PING`) |
| `BTN` | appui sur le bouton |
| `# ...` | infos pour les humains ; le brain les ignore |

Commandes en plus (le brain ne les utilise pas) : `LOOK <N|NE|E|SE|S|SW|W|NW|C>`, `LAUGH`, `CONFUSED`, `BLINK`, `ROT` (image retournée de 180°), `MIRE` (image de test), `POS`, `MOUTH <nom>` (voir La bouche), `PING`, `HELP`.

Avec `MODE_TEST` activé dans `config.h` : `<id> <position>`, par exemple `1 512`. La position va de 0 à 1023 **sans** les limites HAUT/BAS, pour pouvoir les chercher.

## La bouche (LCD 1602 RGB)

Les yeux sont sur le TFT, la bouche est sur le LCD. Elle suit toute seule le `FACE` envoyé par le brain : rien à changer côté brain.

| `FACE` | Bouche | Fond du LCD (= couleur des yeux) |
|---|---|---|
| `neutral` | neutre (trait) | cyan |
| `happy` | content (sourire) | jaune |
| `angry` | fâché (dents) | rouge |
| `sad` | pas content | bleu |
| `tired` | endormi (zZz) | bleu-vert sombre |
| `listening` | surpris (bouche ronde) | vert d'eau |
| `thinking` | sceptique (en coin) | violet |
| `talking` | neutre + parole | cyan |

Ce que fait la bouche :
- **Transition** : en changeant d'humeur, la bouche se ferme 0,12 s avant d'afficher la nouvelle.
- **Fondu** : le fond passe doucement d'une couleur à l'autre en 0,4 s.
- **Parole** (`TALK 1` ou `FACE talking`) : la bouche alterne au hasard entre la bouche de l'humeur et 3 ouvertures (petite, moyenne, grande), toutes les 0,11 à 0,22 s. En colère, il parle donc avec sa bouche fâchée.
- **Démarrage** : « Hi there! / Waking up... » pendant 2,5 s.
- **Bouton** : « I'm listening » pendant 2 s (en plus du `BTN` envoyé au brain).

Commandes pour tester :

| Commande | Effet |
|---|---|
| `MOUTH <nom>` | une bouche seule, sans changer la couleur : `neutre` `content` `pascontent` `rire` `surpris` `sceptique` `fache` `gene` `endormi` (`rire` et `gene` n'ont pas d'humeur : seulement par `MOUTH`) |
| `SAY <texte>` | texte pendant 4 s. Coupé tout seul en 2 lignes de 16 caractères, ou là où on met `\|` : `SAY TikTok x4 !\|Pose ce tel` |
| `TALK 1` / `TALK 0` | la bouche (et les yeux) parlent / s'arrêtent |

Le LCD n'a pas d'accents : `SAY` les enlève (é → e, ç → c).

Pour changer les dessins, il suffit de modifier les tableaux `FORMES` et `PAROLE` dans `mouth.cpp` : 2 lignes de 16 caractères, avec `#` (case pleine), `_` (moitié basse), `-` (moitié haute) et `o` (trait en haut + trait en bas). Les messages, les durées et l'adresse du LCD sont dans `config.h`. Les couleurs des humeurs (tableau `COULEURS`) servent aux yeux **et** au LCD.

### Idées pour le brain (côté coéquipier)

`SAY` est prêt mais le brain ne l'envoie pas encore. Pour l'utiliser, il suffirait d'ajouter dans `brain/body.py` une méthode `say(text)` qui envoie `SAY <texte>`. Exemples : `SAY TikTok x4 !|Serieux ?` sur un événement téléphone, `SAY 3 promesses|aujourd'hui` au briefing du matin.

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
| `rest` | les deux oreilles tombent doucement vers l'avant (≈ 0,75 s) et restent en bas jusqu'au prochain `FACE` autre que `sad` | `sad` (et `FACE sad` tout seul, même sans `MOVE rest`) |

**Pas d'envoi** : toutes les `PAS_MS` (20 ms), une oreille avance d'au plus `PAS` (10) unités vers sa cible. Aucun grand saut n'est envoyé d'un coup : vitesse max d'environ 500 unités/s, soit environ 150°/s. Plus lent : baisser `PAS`.

### Trouver HAUT et BAS

1. Dans `config.h`, enlever les `//` devant `#define MODE_TEST`, puis téléverser.
2. Taper `1 512`, puis `1 480`, `1 450`… jusqu'à ce que l'oreille gauche soit levée au max sans forcer sur le boîtier : c'est `GAUCHE_HAUT`.
3. Faire pareil dans l'autre sens pour `GAUCHE_BAS`, puis avec `2 ...` pour l'oreille droite.
4. Reporter les valeurs dans `config.h`, remettre les `//` devant `MODE_TEST`, téléverser.

**BAS = oreille baissée vers l'avant** (c'est là que vont les oreilles quand le robot est triste). Si elles tombent vers l'arrière, échanger les valeurs HAUT et BAS de cette oreille dans `config.h`.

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
| A4 (SDA) | LCD SDA | I2C, adresse RGB `0x2D` (texte : `0x3E`, géré par la bibliothèque) |
| A5 (SCL) | LCD SCL | |
| 3V3 | LCD VCC | |
| GND | LCD GND | |

Alimentation des servos : 4 piles AA (4,8–6 V) → interrupteur → bornier vert DC+/DC− de la Waveshare. **Jamais 9 ou 12 V.** Cavaliers jaunes sur A.

Ordre : allumer = USB puis piles ; éteindre = piles puis USB.

## Installer et flasher (Arduino IDE)

1. **Carte** : Arduino Nano ESP32.
2. **Outils → Pin Numbering → By GPIO number (legacy)**. Sinon la compilation s'arrête avec un message qui le rappelle.
3. **Bibliothèques** : *FluxGarage RoboEyes*, *Adafruit ST7735 and ST7789 Library* (avec *Adafruit GFX* et *Adafruit BusIO*), *DFRobot_RGBLCD1602*.
4. Ouvrir `firmware/esp32_body/esp32_body.ino`, Téléverser.
5. Moniteur série à 115200, fin de ligne « Nouvelle ligne » : on voit `READY`. Taper `HELP`.

Le warning `"DEFAULT" redefined` vient de la bibliothèque RoboEyes : il est sans danger.

Vérifié : compile pour la Nano ESP32 (core 2.0.18, RoboEyes 1.1.1, Adafruit ST7735 1.12.0, DFRobot_RGBLCD1602 2.0.1), en mode normal et en `MODE_TEST`. Pas encore testé sur le robot complet.

LCD vide : vérifier SDA/SCL (A4/A5). Texte OK mais le fond ne change pas de couleur : mauvaise adresse RGB. Notre module est en `0x2D` ; d'autres versions utilisent `0x60` ou `0x6B` (`LCD_RGB_ADDR` dans `config.h`).

## Tester depuis le PC

```powershell
pip install pyserial
python firmware/tools/body_console.py
```

Taper `happy`, `nod`, `demo` (tous les visages puis tous les gestes) ou une commande brute (`LOOK NE`, `SAY Coucou|toi`, `MOUTH rire`). Fermer le Moniteur série d'Arduino avant : un seul programme peut ouvrir le port.

## Brancher sur le brain

Le brain ouvre le port donné par `BODY_PORT` dans `.env` (sous Windows : `COMx`). Fermer la console et le Moniteur série avant de lancer le brain. `MODE_TEST` peut rester activé : le brain n'envoie jamais de ligne commençant par un chiffre.
