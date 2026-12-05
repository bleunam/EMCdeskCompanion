// Ear gestures on the two bus servos, played as non-blocking keyframes.
#pragma once
#include <Arduino.h>
#include "scs_bus.h"

class Ears {
 public:
  explicit Ears(ScsBus& bus) : bus_(bus) {}

  // Sends both ears to neutral.
  void begin();
  // wave, nod, shake, flex, rest. Returns false for an unknown name.
  bool play(const String& gesture);
  // Raw position for one servo id (calibration). Stops any gesture.
  void raw(uint8_t id, int16_t pos);
  void update(uint32_t now);
  bool busy() const { return steps_ != nullptr; }

  struct Step {
    int8_t left, right;  // -100 (down) .. +100 (up), 0 = straight
    uint16_t ms;         // travel time to this pose, the next step starts after it
  };

 private:
  void go(int8_t left, int8_t right, uint16_t ms);
  static int16_t toRaw(int side, int8_t v);

  ScsBus& bus_;
  const Step* steps_ = nullptr;
  uint8_t count_ = 0, index_ = 0;
  uint32_t nextAt_ = 0;
};
