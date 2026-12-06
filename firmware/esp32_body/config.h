// RÉGLAGES du corps du robot (Arduino Nano ESP32). C'est le seul fichier à modifier pour régler.
// Câblage : firmware/README.md
#pragma once
#include <Arduino.h>

// Arduino IDE : Outils > Pin Numbering > "By GPIO number (legacy)".
#if defined(BOARD_HAS_PIN_REMAP) && !defined(BOARD_USES_HW_GPIO_NUMBERS)
#error "Arduino IDE : Outils > Pin Numbering > choisis 'By GPIO number (legacy)', puis recompile."
#endif

// ---------- Mode test ----------
// Enlève les // pour activer les commandes de réglage ("1 512" = servo 1 à la position 512).
// #define MODE_TEST

// ---------- Écran TFT 1.8" ST7735, horizontal 160 x 128 (broches à droite, vu de face) ----------
constexpr int8_t   TFT_CS  = D10;
constexpr int8_t   TFT_DC  = D9;
constexpr int8_t   TFT_RST = D8;
#define TFT_TAB INITR_BLACKTAB          // couleurs fausses ou bande parasite ? INITR_GREENTAB ou INITR_REDTAB
constexpr uint8_t  TFT_ROTATION = 1;    // 1 = horizontal, 3 = horizontal retourné (la commande ROT bascule)
                                        // (0 / 2 = vertical : remettre alors SCREEN_W = 128, SCREEN_H = 160)
constexpr uint32_t TFT_SPI_HZ   = 27000000;  // image qui grésille ? baisse à 16000000
constexpr int      SCREEN_W = 160, SCREEN_H = 128;
constexpr uint8_t  FPS = 30;

// ---------- Couleurs des humeurs (yeux sur le TFT ET fond du LCD) ----------
struct CouleurHumeur {
  const char* humeur;
  uint8_t r, g, b;
};
constexpr CouleurHumeur COULEURS[] = {
  {"neutral",   0,   220, 255},  // cyan (première ligne = couleur par défaut)
  {"happy",     255, 210, 0},    // jaune
  {"angry",     255, 40,  30},   // rouge
  {"sad",       60,  110, 255},  // bleu
  {"tired",     0,   120, 150},  // bleu-vert sombre
  {"listening", 0,   255, 180},  // vert d'eau
  {"thinking",  180, 120, 255},  // violet
  {"talking",   0,   220, 255},  // cyan
};
inline const CouleurHumeur& couleurHumeur(const String& humeur) {
  for (const CouleurHumeur& c : COULEURS)
    if (humeur.equalsIgnoreCase(c.humeur)) return c;
  return COULEURS[0];
}

// Taille des yeux (pixels)
constexpr uint8_t EYE_W = 46, EYE_H = 56, EYE_R = 12;
constexpr int     EYE_GAP = 14;

// ---------- LCD 1602 RGB DFRobot (la bouche), I2C : SDA = A4, SCL = A5, VCC = 3V3 ----------
constexpr uint8_t  LCD_RGB_ADDR    = 0x2D;   // rétroéclairage RGB de notre module (testé : couleurs OK). Autres versions : 0x60 ou 0x6B
constexpr uint16_t LCD_FONDU_MS    = 400;    // fondu de la couleur du fond entre deux humeurs
constexpr uint16_t LCD_TRANSITION_MS = 120;  // bouche "fermée" entre deux humeurs
constexpr uint16_t LCD_PAROLE_MIN_MS = 110;  // parole : durée d'une forme de bouche, au hasard
constexpr uint16_t LCD_PAROLE_MAX_MS = 220;  //          entre MIN et MAX
constexpr uint16_t LCD_MESSAGE_MS  = 4000;   // durée d'un SAY sans durée précisée
// Textes : 16 caractères par ligne, sans accents (le LCD ne les a pas).
#define MESSAGE_DEMARRAGE_1 "Hi there!"
#define MESSAGE_DEMARRAGE_2 "Waking up..."
#define MESSAGE_BOUTON      "I'm listening"

// ---------- Bouton (pattes 1 et 4, en diagonale) ----------
constexpr int8_t   BTN_PIN     = D2;  // entrée avec pull-up
constexpr int8_t   BTN_GND     = D3;  // sortie LOW = masse du bouton
constexpr uint16_t DEBOUNCE_MS = 50;

// ---------- Servos SCS0009 via la carte Waveshare (UART D0/D1) ----------
constexpr int8_t   BUS_RX   = D0;
constexpr int8_t   BUS_TX   = D1;
constexpr uint32_t BUS_BAUD = 1000000;

// ---------- Oreilles ----------
// Pour chaque oreille, 3 positions brutes (0..1023, 512 = milieu du servo) :
//   CENTRE = oreille droite (repos), HAUT = oreille levée au max, BAS = oreille baissée au max.
// HAUT peut être plus petit ou plus grand que BAS : ça dépend du sens de montage.
// Le code ne dépasse JAMAIS HAUT ni BAS. Les gestes sont en % (100 % = HAUT, -100 % = BAS).
// Trouver les valeurs : activer MODE_TEST, taper "1 450", "1 480"... jusqu'à la limite du boîtier.
constexpr uint8_t ID_GAUCHE = 1;
constexpr uint8_t ID_DROITE = 2;
constexpr int16_t GAUCHE_CENTRE = 512, GAUCHE_HAUT = 400, GAUCHE_BAS = 620;
constexpr int16_t DROITE_CENTRE = 512, DROITE_HAUT = 620, DROITE_BAS = 400;  // montée en miroir

// Pas d'envoi : à chaque envoi, une oreille avance d'au plus PAS unités.
// Vitesse max = PAS / PAS_MS unités par ms (10 / 20 ms = 500 unités/s, environ 150°/s).
constexpr int16_t  PAS    = 10;
constexpr uint16_t PAS_MS = 20;
