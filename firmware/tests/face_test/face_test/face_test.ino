// TEST ÉCRAN : visages animés sur le TFT 1.8" ST7735, en VERTICAL (128 de large x 160 de haut).
// Les yeux sont dessinés par la bibliothèque "FluxGarage RoboEyes".
//
// Moniteur série (115200, "Nouvelle ligne"). Commandes :
//   FACE <neutral|happy|angry|sad|tired|listening|thinking|talking>
//   LOOK <N|NE|E|SE|S|SW|W|NW|C>   regarder dans une direction (C = centre)
//   LAUGH | CONFUSED | BLINK        petites animations
//   ROT                             retourne l'image de 180° (si le visage est à l'envers)
//   POS                             affiche la position des yeux (diagnostic)
//   MIRE                            image de test (sens, couleurs, bords). FACE ... pour revenir aux yeux
//   HELP
//
// Arduino IDE :
//   - Carte "Arduino Nano ESP32", Outils > Pin Numbering > "By GPIO number (legacy)"
//   - Bibliothèques : "FluxGarage RoboEyes", "Adafruit ST7735 and ST7789 Library", "Adafruit GFX Library"
//
// Câblage écran : VCC -> 3.3V, GND -> GND, SCL -> D13, SDA -> D11, CS -> D10, DC -> D9, RES -> D8.

#include <Arduino.h>
#include <SPI.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ST7735.h>

#if defined(BOARD_HAS_PIN_REMAP) && !defined(BOARD_USES_HW_GPIO_NUMBERS)
#error "Arduino IDE : Outils > Pin Numbering > choisis 'By GPIO number (legacy)', puis recompile."
#endif

// ---------- Réglages ----------
constexpr int8_t   TFT_CS  = D10;
constexpr int8_t   TFT_DC  = D9;
constexpr int8_t   TFT_RST = D8;
#define TFT_TAB INITR_BLACKTAB         // couleurs fausses ou bande parasite ? essaie INITR_GREENTAB ou INITR_REDTAB
constexpr uint8_t  TFT_ROTATION = 0;   // vertical. Visage à l'envers ? mets 2 (ou tape ROT pour essayer)
constexpr uint32_t TFT_SPI_HZ   = 27000000;  // image qui grésille ? baisse à 16000000
constexpr int      SCREEN_W = 128, SCREEN_H = 160;   // écran vertical
// (pas de noms courts W / H : la bibliothèque RoboEyes définit W = 7 pour "regarder à gauche")
constexpr uint8_t  FPS = 30;

// Taille des yeux (en pixels) dans l'écran vertical.
constexpr uint8_t EYE_W = 46, EYE_H = 56, EYE_R = 12;
constexpr int     EYE_GAP = 14;

Adafruit_ST7735 tft(TFT_CS, TFT_DC, TFT_RST);

// RoboEyes dessine en noir et blanc (0 / 1) avec clearDisplay() et display(),
// comme sur un écran OLED. Cette classe lui offre ça : il dessine dans une image
// 1 bit en mémoire, et display() l'envoie sur le TFT dans la couleur de l'humeur.
class EyeCanvas : public GFXcanvas1 {
 public:
  EyeCanvas(Adafruit_ST7735& screen, int16_t w, int16_t h) : GFXcanvas1(w, h), screen_(screen) {}
  uint16_t fg = 0x07FF;  // couleur des yeux (cyan)
  uint16_t bg = 0x0000;  // fond (noir)

  void clearDisplay() { fillScreen(0); }

  void display() {
    const uint8_t* buf = getBuffer();
    if (!buf) return;
    const int16_t w = WIDTH, h = HEIGHT;
    const int bytesPerRow = (w + 7) / 8;
    static uint16_t line[SCREEN_W];
    screen_.startWrite();
    screen_.setAddrWindow(0, 0, w, h);
    for (int16_t y = 0; y < h; y++) {
      const uint8_t* row = buf + y * bytesPerRow;
      for (int16_t x = 0; x < w; x++) line[x] = (row[x >> 3] & (0x80 >> (x & 7))) ? fg : bg;
      screen_.writePixels(line, w);
    }
    screen_.endWrite();
  }

 private:
  Adafruit_ST7735& screen_;
};

EyeCanvas canvas(tft, SCREEN_W, SCREEN_H);

// À inclure en dernier : la bibliothèque définit des noms courts (N, S, E, W, ON, OFF, DEFAULT).
#include <FluxGarage_RoboEyes.h>
RoboEyes<EyeCanvas> eyes(canvas);

uint8_t rotation = TFT_ROTATION;
bool paused = false;  // true pendant l'affichage de la mire (MIRE)
bool wander = true;   // petits regards au hasard
uint32_t wanderEveryMs = 2000, nextWander = 0;

// Position x maximale de l'oeil gauche pour que l'oeil droit reste dans l'écran.
int maxEyeX() {
  return SCREEN_W - eyes.eyeLwidthDefault - eyes.spaceBetweenDefault - eyes.eyeRwidthDefault;
}
int maxEyeY() { return SCREEN_H - eyes.eyeLheightDefault; }

// Garde les deux yeux dans l'écran, quoi qu'il arrive.
void keepEyesOnScreen() {
  eyes.eyeLxNext = constrain(eyes.eyeLxNext, 0, maxEyeX());
  eyes.eyeLyNext = constrain(eyes.eyeLyNext, 0, maxEyeY());
  eyes.eyeLx = constrain(eyes.eyeLx, 0, maxEyeX());
}
bool talking = false;

// Centre vraiment les yeux. Le setPosition(DEFAULT) de la bibliothèque calcule le centre
// avec la taille des yeux du moment (36 px au démarrage), ce qui les décale vers la droite.
void centerEyes() {
  eyes.eyeLxNext = (SCREEN_W - (2 * EYE_W + EYE_GAP)) / 2;
  eyes.eyeLyNext = (SCREEN_H - eyes.eyeLheightDefault) / 2;
}

// Mire de test : montre le sens de l'image, les couleurs et les bords de l'écran.
void drawTestPattern() {
  paused = true;
  tft.fillScreen(ST77XX_BLACK);
  tft.drawRect(0, 0, tft.width(), tft.height(), ST77XX_WHITE);           // cadre blanc = bords de l'image
  tft.fillRect(0, 0, 24, 24, ST77XX_RED);                                // rouge  = en haut à gauche
  tft.fillRect(tft.width() - 24, 0, 24, 24, ST77XX_GREEN);               // vert   = en haut à droite
  tft.fillRect(0, tft.height() - 24, 24, 24, ST77XX_BLUE);               // bleu   = en bas à gauche
  tft.setTextColor(ST77XX_WHITE);
  tft.setTextSize(2);
  tft.setCursor(tft.width() / 2 - 22, 40);
  tft.print("HAUT");
  tft.setTextSize(1);
  tft.setCursor(30, 80);
  tft.printf("%d x %d", tft.width(), tft.height());
  tft.setCursor(30, 95);
  tft.printf("rotation %d", rotation);
}
uint32_t nextTalkBounce = 0;
String line;

// Remet les yeux dans leur état de base avant d'appliquer une humeur.
void resetEyes() {
  eyes.setWidth(EYE_W, EYE_W);
  eyes.setHeight(EYE_H, EYE_H);
  eyes.setBorderradius(EYE_R, EYE_R);
  eyes.setSpacebetween(EYE_GAP);
  eyes.setMood(DEFAULT);
  eyes.setCuriosity(OFF);
  eyes.setSweat(OFF);
  eyes.setHFlicker(OFF);
  eyes.setVFlicker(OFF);
  eyes.setIdleMode(OFF);         // regards au hasard : géré par wander, plus bas
  wander = true;
  wanderEveryMs = 2000;
  centerEyes();
  talking = false;
  paused = false;
}

bool setFace(String mood) {
  mood.toLowerCase();
  if (mood == "neutral") {
    resetEyes();
    canvas.fg = tft.color565(0, 220, 255);    // cyan
  } else if (mood == "happy") {
    resetEyes();
    eyes.setMood(HAPPY);
    canvas.fg = tft.color565(255, 210, 0);    // jaune
  } else if (mood == "angry") {
    resetEyes();
    eyes.setMood(ANGRY);
    wander = false;
    canvas.fg = tft.color565(255, 40, 30);    // rouge
  } else if (mood == "sad") {
    resetEyes();
    eyes.setMood(TIRED);                      // paupières tombantes
    wander = false;
    eyes.setPosition(S);                      // regard vers le bas
    canvas.fg = tft.color565(60, 110, 255);   // bleu
  } else if (mood == "tired") {
    resetEyes();
    eyes.setMood(TIRED);
    eyes.setHeight(EYE_H - 16, EYE_H - 16);
    wanderEveryMs = 4000;
    canvas.fg = tft.color565(0, 120, 150);    // bleu-vert sombre
  } else if (mood == "listening") {
    resetEyes();
    eyes.setHeight(EYE_H + 10, EYE_H + 10);   // grands yeux attentifs
    eyes.setCuriosity(ON);
    canvas.fg = tft.color565(0, 255, 180);    // vert d'eau
  } else if (mood == "thinking") {
    resetEyes();
    wander = false;
    eyes.setPosition(NE);                     // regarde en haut à droite
    canvas.fg = tft.color565(180, 120, 255);  // violet
  } else if (mood == "talking") {
    resetEyes();
    talking = true;                           // petits sautillements, voir loop()
    canvas.fg = tft.color565(0, 220, 255);
  } else {
    return false;
  }
  return true;
}

bool look(String dir) {
  dir.toUpperCase();
  static const char* const NAMES[] = {"N", "NE", "E", "SE", "S", "SW", "W", "NW", "C"};
  static const unsigned char CODES[] = {N, NE, E, SE, S, SW, W, NW, DEFAULT};
  for (int i = 0; i < 9; i++) {
    if (dir == NAMES[i]) {
      wander = false;
      if (CODES[i] == DEFAULT) centerEyes();
      else eyes.setPosition(CODES[i]);
      return true;
    }
  }
  return false;
}

void printHelp() {
  Serial.println(F("# FACE <neutral|happy|angry|sad|tired|listening|thinking|talking>"));
  Serial.println(F("# LOOK <N|NE|E|SE|S|SW|W|NW|C> | LAUGH | CONFUSED | BLINK | ROT | MIRE | POS | HELP"));
}

void handleLine(String s) {
  s.trim();
  if (s.length() == 0) return;
  int sp = s.indexOf(' ');
  String cmd = sp < 0 ? s : s.substring(0, sp);
  String arg = sp < 0 ? "" : s.substring(sp + 1);
  arg.trim();
  cmd.toUpperCase();

  if (cmd == "FACE") {
    if (setFace(arg)) Serial.println("# face: " + arg);
    else Serial.println(F("# humeur inconnue, tape HELP"));
  } else if (cmd == "LOOK") {
    if (look(arg)) Serial.println("# look: " + arg);
    else Serial.println(F("# direction : N NE E SE S SW W NW ou C"));
  } else if (cmd == "LAUGH") {
    eyes.anim_laugh();
  } else if (cmd == "CONFUSED") {
    eyes.anim_confused();
  } else if (cmd == "BLINK") {
    eyes.blink();
  } else if (cmd == "ROT") {
    rotation = rotation == 0 ? 2 : 0;
    tft.setRotation(rotation);
    Serial.printf("# rotation %d (mets TFT_ROTATION = %d dans le code pour la garder)\n", rotation, rotation);
    if (paused) drawTestPattern();
  } else if (cmd == "POS") {
    Serial.printf("# oeil gauche x=%d (vise %d), y=%d | largeurs %d/%d, ecart %d | x max %d\n",
                  eyes.eyeLx, eyes.eyeLxNext, eyes.eyeLy, eyes.eyeLwidthCurrent,
                  eyes.eyeRwidthCurrent, eyes.spaceBetweenCurrent, maxEyeX());
  } else if (cmd == "MIRE") {
    drawTestPattern();
    Serial.println(F("# mire affichee. Tape FACE neutral pour revenir aux yeux."));
  } else {
    printHelp();
  }
}

void readSerial() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') {
      if (line.length()) handleLine(line);
      line = "";
    } else if (line.length() < 64) {
      line += c;
    }
  }
}

void setup() {
  Serial.begin(115200);

  tft.initR(TFT_TAB);
  tft.setSPISpeed(TFT_SPI_HZ);
  tft.setRotation(rotation);
  tft.fillScreen(ST77XX_BLACK);

  if (!canvas.getBuffer()) {
    Serial.println(F("# ERREUR : pas assez de memoire pour l'image"));
    while (true) delay(1000);
  }

  eyes.begin(SCREEN_W, SCREEN_H, FPS);
  eyes.setAutoblinker(ON, 3, 2);  // cligne toutes les 3 à 5 s
  setFace("neutral");

  delay(500);
  Serial.println(F("# Pret. Tape HELP pour la liste des commandes."));
}

void loop() {
  readSerial();

  // "talking" : les yeux sautillent un peu, comme quand on parle.
  if (talking && (int32_t)(millis() - nextTalkBounce) >= 0) {
    eyes.anim_laugh();
    nextTalkBounce = millis() + 700;
  }

  // Regards au hasard, calculés avec la vraie taille des yeux.
  if (wander && (int32_t)(millis() - nextWander) >= 0) {
    eyes.eyeLxNext = random(0, maxEyeX() + 1);
    eyes.eyeLyNext = random(0, maxEyeY() + 1);
    nextWander = millis() + wanderEveryMs + random(0, 3000);
  }

  if (!paused) {
    keepEyesOnScreen();
    eyes.update();
  }
}