// Animated robot eyes on the 1.8" ST7735 TFT (drawn off-screen, then pushed in one go).
#pragma once
#include <Arduino.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ST7735.h>

class Face {
 public:
  Face();
  void begin();
  // neutral, happy, angry, sad, tired, listening, thinking, talking. False if unknown.
  bool setMood(const String& mood);
  const String& mood() const { return mood_; }
  // Look direction, -100..100 on each axis. Held for a few seconds, then free again.
  void look(int x, int y);
  void update(uint32_t now);

 private:
  struct Params {
    float w, h, r;          // eye size and corner radius (px)
    float lookX, lookY;     // offset (px)
    float angry, sad, tired, happy, squint;  // eyelid shapes, 0..1
    float cr, cg, cb;       // colour
  };
  void targetFor(const String& mood, Params& p);
  void drawEye(int side, float blink, float talk);
  void render(uint32_t now);

  Adafruit_ST7735 tft_;
  GFXcanvas16 canvas_;
  String mood_ = "neutral";
  Params cur_{}, tgt_{};
  bool talking_ = false;
  bool wander_ = true;           // small random glances when idle
  float wanderX_ = 0, wanderY_ = 0;
  uint32_t nextWander_ = 0, lookUntil_ = 0;
  uint32_t nextBlink_ = 0, blinkStart_ = 0;
  bool blinking_ = false;
  uint32_t lastFrame_ = 0;
};
