#include <Wire.h>
#include "DFRobot_RGBLCD1602.h"

// Adresse du rétroéclairage RGB : 0x2D pour notre module (couleurs testées). Autres versions : 0x60 ou 0x6B
DFRobot_RGBLCD1602 lcd(0x2D, 16, 2);

// Briques personnalisées (5x8 pixels)
byte BAS[8]   = {0x00,0x00,0x00,0x00,0x1F,0x1F,0x1F,0x1F}; // '_'
byte HAUT[8]  = {0x1F,0x1F,0x1F,0x1F,0x00,0x00,0x00,0x00}; // '-'
byte PLEIN[8] = {0x1F,0x1F,0x1F,0x1F,0x1F,0x1F,0x1F,0x1F}; // '#'

struct Bouche {
  const char* nom;
  const char* l0;   // ligne du haut  (16 caractères)
  const char* l1;   // ligne du bas   (16 caractères)
  uint8_t r, g, b;  // couleur du fond
};

//                 "0123456789012345"
Bouche bouches[] = {
  {"Content",      " ##          ## ",
                   "   ##########   ",   0, 255,  80},
  {"Pas content",  "   ##########   ",
                   " ##          ## ",   0,  80, 255},
  {"Neutre",       "                ",
                   "  ____________  ", 255, 255, 255},
  {"Rire",         " ############## ",
                   "   ##########   ", 255, 200,   0},
  {"Surpris",      "     #----#     ",
                   "     #____#     ",   0, 255, 255},
  {"Sceptique",    "            ##  ",
                   "  __________    ", 255, 120,   0},
  {"Fache",        " ############## ",
                   " #_#_#_#_#_#_#_ ", 255,   0,   0},
  {"Gene",         "                ",
                   "  -_-_-_-_-_-_  ", 255,  80, 160},
  {"Endormi",      "           zZz  ",
                   "    ________    ",  60,   0, 120},
};
const int NB = sizeof(bouches) / sizeof(bouches[0]);

// Animation "parle" : alterne bouche fermée / ouverte
Bouche parleFerme  = {"Parle", "                ", "    ________    ", 255, 255, 255};
Bouche parleOuvert = {"Parle", "     #----#     ", "     #____#     ", 255, 255, 255};

int  actuelle   = 0;
bool modeAuto   = true;
bool modeParle  = false;
bool parleEtat  = false;
unsigned long dernierChangement = 0;

void dessinerLigne(uint8_t ligne, const char* motif) {
  lcd.setCursor(0, ligne);
  bool fin = false;
  for (uint8_t i = 0; i < 16; i++) {
    char c = fin ? ' ' : motif[i];
    if (c == '\0') { fin = true; c = ' '; }
    if      (c == '#') lcd.write((uint8_t)2);
    else if (c == '_') lcd.write((uint8_t)0);
    else if (c == '-') lcd.write((uint8_t)1);
    else               lcd.write((uint8_t)c);
  }
}

void afficher(const Bouche& b) {
  lcd.setRGB(b.r, b.g, b.b);
  dessinerLigne(0, b.l0);
  dessinerLigne(1, b.l1);
}

void menu() {
  Serial.println("--- Bouches ---");
  for (int i = 0; i < NB; i++) {
    Serial.print(i + 1); Serial.print(" = "); Serial.println(bouches[i].nom);
  }
  Serial.println("p = parle (animation)");
  Serial.println("a = defilement automatique");
}

void setup() {
  Serial.begin(115200);
  lcd.init();
  lcd.customSymbol(0, BAS);
  lcd.customSymbol(1, HAUT);
  lcd.customSymbol(2, PLEIN);
  afficher(bouches[0]);
  delay(1500);
  menu();
}

void loop() {
  // Commandes depuis le moniteur série
  if (Serial.available()) {
    char c = Serial.read();
    if (c >= '1' && c <= '0' + NB) {
      modeAuto = false; modeParle = false;
      actuelle = c - '1';
      afficher(bouches[actuelle]);
      Serial.print("-> "); Serial.println(bouches[actuelle].nom);
    } else if (c == 'p') {
      modeAuto = false; modeParle = true;
      Serial.println("-> Parle");
    } else if (c == 'a') {
      modeAuto = true; modeParle = false;
      Serial.println("-> Automatique");
    } else if (c == '?') {
      menu();
    }
  }

  unsigned long maintenant = millis();

  // Défilement automatique toutes les 2,5 s
  if (modeAuto && maintenant - dernierChangement > 2500) {
    dernierChangement = maintenant;
    actuelle = (actuelle + 1) % NB;
    afficher(bouches[actuelle]);
  }

  // Animation de parole toutes les 180 ms
  if (modeParle && maintenant - dernierChangement > 180) {
    dernierChangement = maintenant;
    parleEtat = !parleEtat;
    afficher(parleEtat ? parleOuvert : parleFerme);
  }
}