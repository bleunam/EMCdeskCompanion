// EMC Desk Companion : le corps du robot (Arduino Nano ESP32).
//
// Le PC (le brain) envoie une commande par ligne sur l'USB (115200) :
//   FACE <neutral|happy|angry|sad|tired|listening|thinking|talking>
//   MOVE <wave|nod|shake|flex|rest>
//   TALK <1|0>     le robot parle / se tait : sautillements par-dessus l'humeur, sans la changer
// L'ESP32 répond : READY au démarrage, BTN quand on appuie sur le bouton.
// Les lignes qui commencent par "#" sont des infos pour les humains ; le brain les ignore.
//
// Commandes en plus (tests, le brain ne les utilise pas) :
//   LOOK <N|NE|E|SE|S|SW|W|NW|C>   regarder dans une direction (C = centre)
//   LAUGH | CONFUSED | BLINK        petites animations
//   ROT                             retourne l'image de 180°
//   MIRE                            image de test (FACE ... pour revenir aux yeux)
//   POS                             position des yeux (diagnostic)
//   PING                            répond READY
//   SAY <texte>                     message sur le LCD pendant 4 s ("|" = ligne suivante)
//   MOUTH <nom>                     forme de bouche seule : neutre content pascontent rire
//                                   surpris sceptique fache gene endormi
//   HELP
// Avec MODE_TEST (config.h) :
//   <id> <position>                 ex : "1 512" -> servo 1 à 512 (0..1023, sans les limites)
//
// Arduino IDE : carte "Arduino Nano ESP32", Outils > Pin Numbering > "By GPIO number (legacy)".
// Bibliothèques : "FluxGarage RoboEyes", "Adafruit ST7735 and ST7789 Library", "Adafruit GFX Library",
//                 "DFRobot_RGBLCD1602".

#include "config.h"
#include "face.h"
#include "ears.h"
#include "mouth.h"

String ligne;
bool btnDernier = HIGH, btnStable = HIGH;
uint32_t btnChangement = 0;

void printHelp() {
  Serial.println(F("# FACE <neutral|happy|angry|sad|tired|listening|thinking|talking>"));
  Serial.println(F("# MOVE <wave|nod|shake|flex|rest>"));
  Serial.println(F("# TALK <1|0>"));
  Serial.println(F("# LOOK <N|NE|E|SE|S|SW|W|NW|C> | LAUGH | CONFUSED | BLINK | ROT | MIRE | POS | PING"));
  Serial.println(F("# SAY <texte> (| = ligne suivante) | MOUTH <neutre|content|pascontent|rire|surpris|sceptique|fache|gene|endormi>"));
#ifdef MODE_TEST
  Serial.println(F("# MODE_TEST : <id> <position>   ex : 1 512"));
#endif
}

void traiterLigne(String s) {
  s.trim();
  if (s.length() == 0) return;
  int sp = s.indexOf(' ');
  String cmd = sp < 0 ? s : s.substring(0, sp);
  String arg = sp < 0 ? "" : s.substring(sp + 1);
  arg.trim();
  cmd.toUpperCase();

  if (cmd == "FACE") {
    if (!faceSet(arg)) faceSet("neutral");  // humeur inconnue -> neutral
    mouthMood(arg);                         // bouche + couleur du LCD (inconnue -> neutre)
    if (arg.equalsIgnoreCase("sad")) earsPlay("rest");  // triste -> oreilles tombent vers l'avant
    else earsCenter();                                  // oreilles baissées par REST -> remontent
  } else if (cmd == "TALK") {
    bool on = arg == "1" || arg.equalsIgnoreCase("on");
    faceTalk(on);
    mouthTalk(on);
  } else if (cmd == "MOVE") {
    earsPlay(arg);                          // geste inconnu -> ignoré
  } else if (cmd == "LOOK") {
    if (!faceLook(arg)) Serial.println(F("# direction : N NE E SE S SW W NW ou C"));
  } else if (cmd == "LAUGH") {
    faceLaugh();
  } else if (cmd == "CONFUSED") {
    faceConfused();
  } else if (cmd == "BLINK") {
    faceBlink();
  } else if (cmd == "ROT") {
    faceRotate();
  } else if (cmd == "MIRE") {
    faceTestPattern();
    Serial.println(F("# mire affichee. Tape FACE neutral pour revenir aux yeux."));
  } else if (cmd == "POS") {
    facePrintPos();
  } else if (cmd == "SAY") {
    mouthSay(arg);
  } else if (cmd == "MOUTH") {
    if (!mouthShape(arg)) Serial.println(F("# bouche : neutre content pascontent rire surpris sceptique fache gene endormi"));
  } else if (cmd == "PING") {
    Serial.println("READY");
  } else if (cmd == "HELP") {
    printHelp();
  }
#ifdef MODE_TEST
  else if (isDigit(cmd[0]) && arg.length() > 0) {  // "1 512"
    int id = cmd.toInt(), position = arg.toInt();
    earsRaw(id, position);
    Serial.printf("# servo %d -> %d\n", id, constrain(position, 0, 1023));
  }
#endif
  // Toute autre ligne est ignorée (c'est ce que le protocole demande).
}

void lireSerie() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') {
      if (ligne.length()) traiterLigne(ligne);
      ligne = "";
    } else if (ligne.length() < 80) {
      ligne += c;
    }
  }
}

void lireBouton() {
  bool v = digitalRead(BTN_PIN);
  if (v != btnDernier) {
    btnDernier = v;
    btnChangement = millis();
  }
  if (millis() - btnChangement >= DEBOUNCE_MS && v != btnStable) {
    btnStable = v;
    if (btnStable == LOW) {                       // appuyé (pull-up -> LOW)
      Serial.println("BTN");
      mouthSay(MESSAGE_BOUTON, 2000);
    }
  }
}

void setup() {
  Serial.begin(115200);

  pinMode(BTN_GND, OUTPUT);
  digitalWrite(BTN_GND, LOW);
  pinMode(BTN_PIN, INPUT_PULLUP);

  mouthBegin();  // en premier : "Salut !" pendant que le reste démarre
  faceBegin();
  earsBegin();

  Serial.println("READY");
#ifdef MODE_TEST
  Serial.println(F("# MODE_TEST actif. Tape HELP."));
#endif
}

void loop() {
  lireSerie();
  lireBouton();
  earsUpdate();
  faceUpdate();
  mouthUpdate();
}
