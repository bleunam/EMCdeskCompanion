#include "scs_bus.h"

void ScsBus::begin(uint32_t baud, int8_t rx, int8_t tx) {
  baud_ = baud;
  rx_ = rx;
  tx_ = tx;
  swapped_ = false;
  port_.end();
  port_.begin(baud_, SERIAL_8N1, rx_, tx_);
}

void ScsBus::send(uint8_t id, uint8_t inst, const uint8_t* params, uint8_t n) {
  while (port_.available()) port_.read();  // drop stale status packets

  uint8_t len = n + 2;
  uint8_t sum = id + len + inst;
  uint8_t i = 0;
  lastSent_[i++] = 0xFF;
  lastSent_[i++] = 0xFF;
  lastSent_[i++] = id;
  lastSent_[i++] = len;
  lastSent_[i++] = inst;
  for (uint8_t k = 0; k < n && i < sizeof(lastSent_) - 1; k++) {
    lastSent_[i++] = params[k];
    sum += params[k];
  }
  lastSent_[i++] = ~sum;
  lastSentLen_ = i;
  port_.write(lastSent_, lastSentLen_);
  port_.flush();
}

int ScsBus::receive(uint8_t id, uint8_t* params, uint8_t maxParams, uint16_t timeoutMs) {
  uint8_t buf[16];
  uint8_t have = 0;
  uint32_t deadline = millis() + timeoutMs;

  while ((int32_t)(deadline - millis()) > 0) {
    if (!port_.available()) continue;
    uint8_t b = port_.read();

    // Header sync: FF FF
    if (have < 2) {
      if (b == 0xFF) buf[have++] = b;
      else have = 0;
      continue;
    }
    if (have == 2 && b == 0xFF) continue;  // tolerate extra FF
    buf[have++] = b;
    if (have < 4) continue;

    uint8_t len = buf[3];
    if (len < 2 || 4 + len > sizeof(buf)) { have = 0; continue; }
    if (have < 4 + len) continue;

    // Full packet in buf[0 .. 4+len-1]
    uint8_t total = 4 + len;
    have = 0;

    // Some adapters echo our own bytes back: skip that copy.
    if (total == lastSentLen_ && memcmp(buf, lastSent_, total) == 0) continue;

    uint8_t sum = 0;
    for (uint8_t k = 2; k < total - 1; k++) sum += buf[k];
    if ((uint8_t)~sum != buf[total - 1]) continue;
    if (buf[2] != id) continue;

    // buf[4] = error byte, then params
    uint8_t nParams = len - 2;
    for (uint8_t k = 0; k < nParams && k < maxParams; k++) params[k] = buf[5 + k];
    return nParams;
  }
  return -1;
}

bool ScsBus::writeReg(uint8_t id, uint8_t reg, const uint8_t* data, uint8_t n) {
  uint8_t p[12];
  p[0] = reg;
  for (uint8_t k = 0; k < n && k < sizeof(p) - 1; k++) p[1 + k] = data[k];
  send(id, INST_WRITE, p, n + 1);
  uint8_t dummy[2];
  return receive(id, dummy, sizeof(dummy)) >= 0;
}

bool ScsBus::ping(uint8_t id) {
  send(id, INST_PING, nullptr, 0);
  uint8_t dummy[2];
  return receive(id, dummy, sizeof(dummy)) >= 0;
}

void ScsBus::writePos(uint8_t id, int16_t pos, uint16_t ms) {
  uint8_t p[7] = {REG_GOAL_POS,
                  (uint8_t)(pos >> 8), (uint8_t)pos,
                  (uint8_t)(ms >> 8),  (uint8_t)ms,
                  0, 0};  // speed 0 = use time
  send(id, INST_WRITE, p, sizeof(p));
}

void ScsBus::syncWritePos(const uint8_t ids[2], const int16_t pos[2], uint16_t ms) {
  // SYNC WRITE: start reg, data length per servo, then [id, data...] per servo.
  uint8_t p[2 + 2 * 7];
  uint8_t i = 0;
  p[i++] = REG_GOAL_POS;
  p[i++] = 6;
  for (int s = 0; s < 2; s++) {
    p[i++] = ids[s];
    p[i++] = pos[s] >> 8;
    p[i++] = pos[s] & 0xFF;
    p[i++] = ms >> 8;
    p[i++] = ms & 0xFF;
    p[i++] = 0;
    p[i++] = 0;
  }
  send(BROADCAST, INST_SYNC_WRITE, p, i);
}

bool ScsBus::torque(uint8_t id, bool on) {
  uint8_t v = on ? 1 : 0;
  if (id == BROADCAST) {
    uint8_t p[2] = {REG_TORQUE, v};
    send(BROADCAST, INST_WRITE, p, 2);  // broadcast never answers
    return true;
  }
  return writeReg(id, REG_TORQUE, &v, 1);
}

int16_t ScsBus::readPos(uint8_t id) {
  uint8_t p[2] = {REG_PRESENT_POS, 2};
  send(id, INST_READ, p, 2);
  uint8_t r[2];
  if (receive(id, r, 2) < 2) return -1;
  return (int16_t)((r[0] << 8) | r[1]);
}

bool ScsBus::setId(uint8_t oldId, uint8_t newId) {
  uint8_t unlock = 0, lock = 1;
  if (!writeReg(oldId, REG_LOCK, &unlock, 1)) return false;
  writeReg(oldId, REG_ID, &newId, 1);  // the answer may already come from newId
  delay(10);
  writeReg(newId, REG_LOCK, &lock, 1);
  return ping(newId);
}

int ScsBus::detect(const uint8_t* probeIds, int n, bool* found) {
  for (int attempt = 0; attempt < 2; attempt++) {
    int count = 0;
    for (int k = 0; k < n; k++) {
      found[k] = ping(probeIds[k]);
      if (found[k]) count++;
    }
    if (count > 0) return count;
    // Nothing answered: try with RX and TX swapped.
    swapped_ = !swapped_;
    port_.end();
    if (swapped_) port_.begin(baud_, SERIAL_8N1, tx_, rx_);
    else          port_.begin(baud_, SERIAL_8N1, rx_, tx_);
  }
  // Still nothing after both tries: we're back on the original wiring.
  return 0;
}
