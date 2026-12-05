#include "ears.h"
#include "config.h"

namespace {
using Step = Ears::Step;

// Edit these to change the choreography. Values: -100 down .. 0 straight .. +100 up.
const Step NOD[]   = {{60, 60, 180}, {0, 0, 180}, {60, 60, 180}, {0, 0, 220}};
const Step SHAKE[] = {{60, -60, 160}, {-60, 60, 200}, {60, -60, 200}, {-60, 60, 200}, {0, 0, 200}};
const Step WAVE[]  = {{80, 0, 180}, {-20, 0, 180}, {80, 0, 180}, {-20, 0, 180}, {80, 0, 180}, {0, 0, 250}};
const Step FLEX[]  = {{100, 100, 250}, {100, 100, 1200}, {0, 0, 400}};
const Step REST[]  = {{-70, -70, 700}};  // stays down until the next gesture

struct Named {
  const char* name;
  const Step* steps;
  uint8_t count;
};
#define G(n, a) {n, a, sizeof(a) / sizeof(a[0])}
const Named GESTURES[] = {G("nod", NOD), G("shake", SHAKE), G("wave", WAVE),
                          G("flex", FLEX), G("rest", REST)};
#undef G
}  // namespace

int16_t Ears::toRaw(int side, int8_t v) {
  int32_t raw = EAR_CENTER[side] + (int32_t)EAR_DIR[side] * v * EAR_RANGE / 100;
  return (int16_t)constrain(raw, EAR_MIN, EAR_MAX);
}

void Ears::go(int8_t left, int8_t right, uint16_t ms) {
  const uint8_t ids[2] = {EAR_LEFT_ID, EAR_RIGHT_ID};
  const int16_t pos[2] = {toRaw(0, left), toRaw(1, right)};
  bus_.syncWritePos(ids, pos, ms);
}

void Ears::begin() {
  steps_ = nullptr;
  go(0, 0, 500);
}

bool Ears::play(const String& gesture) {
  for (const auto& g : GESTURES) {
    if (gesture == g.name) {
      steps_ = g.steps;
      count_ = g.count;
      index_ = 0;
      nextAt_ = millis();
      update(nextAt_);
      return true;
    }
  }
  return false;
}

void Ears::raw(uint8_t id, int16_t pos) {
  steps_ = nullptr;
  bus_.writePos(id, constrain(pos, EAR_MIN, EAR_MAX), 300);
}

void Ears::update(uint32_t now) {
  if (!steps_ || (int32_t)(now - nextAt_) < 0) return;
  if (index_ >= count_) {
    steps_ = nullptr;
    return;
  }
  const Step& s = steps_[index_++];
  go(s.left, s.right, s.ms);
  nextAt_ = now + s.ms;
}
