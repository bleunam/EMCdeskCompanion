# Firmware ESP32 : le corps du robot

Le PC fait tout le calcul (voix, IA, vault). L'Arduino Nano ESP32 reçoit des ordres courts par USB, dessine les yeux sur l'écran TFT, bouge les 2 oreilles (servos SCS0009 via la carte Waveshare) et signale le bouton.

```
firmware/
  esp32_body/          le sketch Arduino (ouvrir esp32_body.ino)
    config.h           broches et réglages (calibration des oreilles ici)
    face.cpp/.h        yeux animés sur le TFT
    ears.cpp/.h        gestes des oreilles (chorégraphies modifiables)
    scs_bus.cpp/.h     protocole des servos Feetech SCS
  tools/
    body_console.py    tester le robot depuis le PC, sans le brain
```

## Protocole (contrat avec le brain, cf. `docs/design.md` §5.7 sur `main`)

USB série, 115200 bauds, une commande par ligne.

| PC → ESP32 | Valeurs |
|---|---|
| `FACE <mood>` | `neutral` `happy` `angry` `sad` `tired` `listening` `thinking` `talking` (inconnu → `neutral`) |
| `MOVE <gesture>` | `wave` `nod` `shake` `flex` `rest` (inconnu → ignoré) |

| ESP32 → PC | Quand |
|---|---|
| `READY` | au démarrage (et en réponse à `PING`) |
| `BTN` | appui sur le bouton |
| `# ...` | infos lisibles (servos trouvés, etc.) ; le brain les ignore |

Commandes en plus, pour les tests et la calibration (le brain ne les utilise pas) :

| Commande | Effet |
|---|---|
| `PING` | répond `READY` |
| `LOOK <x> <y>` | les yeux regardent quelque part, -100..100, pendant 5 s |
| `EAR <id> <0-1023>` | position brute d'un servo |
| `SERVO SCAN` | cherche les servos 1 et 2 (essaie aussi TX/RX inversés) |
| `SERVO READ <id>` | affiche la position actuelle d'un servo |
| `SERVO TORQUE <id\|ALL> <ON\|OFF>` | coupe/remet le couple (OFF = on peut tourner l'oreille à la main) |
| `SERVO SETID <ancien> <nouveau>` | change l'ID d'un servo (**un seul servo branché**) |
| `HELP` | liste des commandes |

Ce que font les oreilles (proposition, à ajuster dans `ears.cpp`) :

| Geste | Mouvement | Déclenché par `set_mood` |
|---|---|---|
| `nod` | les deux oreilles battent ensemble | `happy` |
| `shake` | les oreilles alternent | `angry` |
| `wave` | l'oreille gauche s'agite seule | — |
| `flex` | dressées 1,2 s puis retour | — |
| `rest` | baissées, restent en bas | `sad` |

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
| D1 (TX) | Waveshare TX (UART) | si inversé : le firmware s'en rend compte tout seul |
| D0 (RX) | Waveshare RX (UART) | |
| GND (2e broche) | Waveshare GND (UART) | masse commune obligatoire |

Alimentation des servos : 4 piles AA (4,8–6 V) → interrupteur → bornier vert DC+/DC− de la Waveshare. **Jamais 9 ou 12 V.** Cavaliers jaunes sur A. Servo n°1 sur la prise D·V·G, servo n°2 chaîné derrière.

Carte d'accueil (Nano Connector Carrier) : interrupteur sur 3V3, pas de carte microSD, rien dans la prise Grove TX/RX (elle partage D0/D1).

Ordre : allumer = USB puis piles ; éteindre = piles puis USB.

## Installer et flasher (Arduino IDE)

1. **Carte** : Outils → Carte → *Arduino ESP32 Boards* → **Arduino Nano ESP32** (installer « Arduino ESP32 Boards » dans le gestionnaire de cartes si besoin).
2. **Numérotation des broches** : Outils → Pin Numbering → **By GPIO number (legacy)**. Obligatoire : sinon la compilation s'arrête avec un message qui le rappelle.
3. **Bibliothèques** (Croquis → Inclure une bibliothèque → Gérer) : **Adafruit ST7735 and ST7789 Library** (accepter d'installer aussi *Adafruit GFX* et *Adafruit BusIO*). Rien d'autre : le protocole des servos est dans le sketch.
4. Ouvrir `firmware/esp32_body/esp32_body.ino`, choisir le port, Téléverser.
5. Moniteur série à 115200 : on doit voir `# servos: ...` puis `READY`.

Vérifié : le sketch compile pour la Nano ESP32 (core *Arduino ESP32 Boards* 2.0.18, Adafruit ST7735 1.12.0). Pas encore testé sur le vrai matériel.

Si le téléversement échoue : double-cliquer sur le bouton reset de la Nano (la LED clignote en vert), re-choisir le port, réessayer.

## Tester depuis le PC

```powershell
pip install pyserial
python firmware/tools/body_console.py
```

Taper `happy`, `nod`, `demo` (tous les visages et tous les gestes) ou une commande brute (`SERVO SCAN`). Appuyer sur le bouton affiche `<< BTN`. Fermer le Moniteur série d'Arduino avant : un seul programme peut ouvrir le port.

## Premier démarrage : à faire dans l'ordre

1. **Écran seul** (piles éteintes) : flasher, les yeux doivent apparaître et cligner.
   - Couleurs inversées (rouge ↔ bleu) ou bande de pixels parasites sur un bord : dans `config.h`, changer `TFT_TAB` en `INITR_GREENTAB` puis `INITR_REDTAB`.
   - Image à l'envers : `TFT_ROTATION = 3`.
   - Image bruitée : baisser `TFT_SPI_HZ` à `16000000`.
2. **Bouton** : appuyer → `BTN` dans la console.
3. **Servo n°1 seul** (n°2 débranché), piles allumées : avant de relier TX/RX, mesurer au multimètre TX et RX de la Waveshare : **3,3 V max**. Puis `SERVO SCAN` → `id1 ok`.
   - `wiring TX/RX swapped` : normal, le firmware a inversé les broches tout seul ; rien à recâbler.
   - Rien ne répond (`wiring ?`) : piles allumées ? masse commune (GND UART) branchée ? cavaliers sur la bonne position (voir la doc Waveshare de la carte) ?
4. **Donner l'ID 2 au servo n°2** : débrancher le n°1, brancher le n°2 seul, `SERVO SCAN` (il répond en `id1`, ID d'usine), puis `SERVO SETID 1 2`. Rebrancher les deux, `SERVO SCAN` → `id1 ok, id2 ok`.
5. **Calibrer les oreilles** : `SERVO TORQUE ALL OFF`, mettre chaque oreille droite à la main, `SERVO READ 1` et `SERVO READ 2`. Reporter les valeurs dans `EAR_CENTER` (`config.h`), re-flasher.
   - Une oreille monte quand l'autre descend sur `nod` : changer son signe dans `EAR_DIR`.
   - Mouvements trop grands ou trop petits : `EAR_RANGE` (150 ≈ 45°). `EAR_MIN`/`EAR_MAX` sont des butées de sécurité.
6. `demo` dans la console : tous les visages, puis tous les gestes.

## Brancher sur le brain

Le brain (sur `main`) ouvre le port donné par `BODY_PORT` dans `.env`. Sous Windows c'est `COMx` (voir `python firmware/tools/body_console.py` ou le Gestionnaire de périphériques). Fermer la console et le Moniteur série avant de lancer le brain.
