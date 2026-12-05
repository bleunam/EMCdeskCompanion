// L'ÉCRAN : code de tests/face_test, rangé dans des fonctions.
#include "face.h"
#include "config.h"
#include <SPI.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ST7735.h>

static Adafruit_ST7735 tft(TFT_CS, TFT_DC, TFT_RST);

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

static EyeCanvas canvas(tft, SCREEN_W, SCREEN_H);

// À inclure en dernier : la bibliothèque définit des noms courts (N, S, E, W, ON, OFF, DEFAULT).
#include <FluxGarage_RoboEyes.h>
static RoboEyes<EyeCanvas> eyes(canvas);

static uint8_t  rotation = TFT_ROTATION;
static bool     paused = false;   // true pendant la mire
static bool     wander = true;    // petits regards au hasard
static uint32_t wanderEveryMs = 2000, nextWander = 0;
static bool     talking = false;
static uint32_t nextTalkBounce = 0;

// Position x maximale de l'oeil gauche pour que l'oeil droit reste dans l'écran.
static int maxEyeX() {
  return SCREEN_W - eyes.eyeLwidthDefault - eyes.spaceBetweenDefault - eyes.eyeRwidthDefault;
}
static int maxEyeY() { return SCREEN_H - eyes.eyeLheightDefault; }

static void keepEyesOnScreen() {
  eyes.eyeLxNext = constrain(eyes.eyeLxNext, 0, maxEyeX());
  eyes.eyeLyNext = constrain(eyes.eyeLyNext, 0, maxEyeY());
  eyes.eyeLx = constrain(eyes.eyeLx, 0, maxEyeX());
}

// Centre vraiment les yeux (setPosition(DEFAULT) de la bibliothèque les décale à droite).
static void centerEyes() {
  eyes.eyeLxNext = (SCREEN_W - (2 * EYE_W + EYE_GAP)) / 2;
  eyes.eyeLyNext = (SCREEN_H - eyes.eyeLheightDefault) / 2;
}

// Remet les yeux dans leur état de base avant d'appliquer une humeur.
static void resetEyes() {
  eyes.setWidth(EYE_W, EYE_W);
  eyes.setHeight(EYE_H, EYE_H);
  eyes.setBorderradius(EYE_R, EYE_R);
  eyes.setSpacebetween(EYE_GAP);
  eyes.setMood(DEFAULT);
  eyes.setCuriosity(OFF);
  eyes.setSweat(OFF);
  eyes.setHFlicker(OFF);
  eyes.setVFlicker(OFF);
  eyes.setIdleMode(OFF);  // regards au hasard : gérés par wander
  wander = true;
  wanderEveryMs = 2000;
  centerEyes();
  talking = false;
  paused = false;
}

void faceBegin() {
  tft.initR(TFT_TAB);
  tft.setSPISpeed(TFT_SPI_HZ);
  tft.setRotation(rotation);
  tft.fillScreen(ST77XX_BLACK);

  if (!canvas.getBuffer()) {
    Serial.println(F("# ERREUR : pas assez de memoire pour l'image"));
    return;
  }
  eyes.begin(SCREEN_W, SCREEN_H, FPS);
  eyes.setAutoblinker(ON, 3, 2);  // cligne toutes les 3 à 5 s
  faceSet("neutral");
}

bool faceSet(String mood) {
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
    talking = true;                           // petits sautillements, voir faceUpdate()
    canvas.fg = tft.color565(0, 220, 255);
  } else {
    return false;
  }
  return true;
}

// Parole par-dessus l'humeur : ne remet PAS les yeux à zéro, l'humeur (couleur, forme) reste.
// FACE <humeur> remet talking à false : le brain renvoie TALK 1 après un FACE si le robot parle.
void faceTalk(bool on) {
  talking = on;
  nextTalkBounce = millis();
}

bool faceLook(String dir) {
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

void faceLaugh() { eyes.anim_laugh(); }
void faceConfused() { eyes.anim_confused(); }
void faceBlink() { eyes.blink(); }

void faceRotate() {
  rotation = rotation == 0 ? 2 : 0;
  tft.setRotation(rotation);
  Serial.printf("# rotation %d (mets TFT_ROTATION = %d dans config.h pour la garder)\n", rotation, rotation);
  if (paused) faceTestPattern();
}

void faceTestPattern() {
  paused = true;
  tft.fillScreen(ST77XX_BLACK);
  tft.drawRect(0, 0, tft.width(), tft.height(), ST77XX_WHITE);  // cadre blanc = bords de l'image
  tft.fillRect(0, 0, 24, 24, ST77XX_RED);                       // rouge = en haut à gauche
  tft.fillRect(tft.width() - 24, 0, 24, 24, ST77XX_GREEN);      // vert  = en haut à droite
  tft.fillRect(0, tft.height() - 24, 24, 24, ST77XX_BLUE);      // bleu  = en bas à gauche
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

void facePrintPos() {
  Serial.printf("# oeil gauche x=%d (vise %d), y=%d | largeurs %d/%d, ecart %d | x max %d\n",
                eyes.eyeLx, eyes.eyeLxNext, eyes.eyeLy, eyes.eyeLwidthCurrent,
                eyes.eyeRwidthCurrent, eyes.spaceBetweenCurrent, maxEyeX());
}

void faceUpdate() {
  if (paused || !canvas.getBuffer()) return;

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

  keepEyesOnScreen();
  eyes.update();
}
