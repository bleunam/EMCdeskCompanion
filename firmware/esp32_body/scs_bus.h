// Minimal Feetech SCS protocol (SCS0009 / SCSCL family) over a hardware UART.
// Packet: FF FF ID LEN INSTR PARAMS... CHK, CHK = ~(ID+LEN+INSTR+PARAMS).
// SCS servos are big-endian for 16-bit registers.
#pragma once
#include <Arduino.h>

class ScsBus {
 public:
  explicit ScsBus(HardwareSerial& port) : port_(port) {}

  void begin(uint32_t baud, int8_t rx, int8_t tx);
  bool swapped() const { return swapped_; }

  bool ping(uint8_t id);
  // Goal position (0..1023) reached in `ms` milliseconds. Fire and forget.
  void writePos(uint8_t id, int16_t pos, uint16_t ms);
  // Same for two servos in one broadcast packet (they start together).
  void syncWritePos(const uint8_t ids[2], const int16_t pos[2], uint16_t ms);
  bool torque(uint8_t id, bool on);
  int16_t readPos(uint8_t id);  // -1 if no answer
  bool setId(uint8_t oldId, uint8_t newId);

  // Pings `probeIds`; if none answers, swaps RX/TX and tries again.
  // Returns how many answered. `found` gets one bool per probe id.
  int detect(const uint8_t* probeIds, int n, bool* found);

 private:
  static constexpr uint8_t BROADCAST = 0xFE;
  static constexpr uint8_t INST_PING = 0x01, INST_READ = 0x02, INST_WRITE = 0x03,
                           INST_SYNC_WRITE = 0x83;
  static constexpr uint8_t REG_ID = 5, REG_TORQUE = 40, REG_GOAL_POS = 42,
                           REG_LOCK = 48, REG_PRESENT_POS = 56;

  void send(uint8_t id, uint8_t inst, const uint8_t* params, uint8_t n);
  // Reads one status packet from `id`; returns its parameter count, -1 on timeout.
  int receive(uint8_t id, uint8_t* params, uint8_t maxParams, uint16_t timeoutMs = 20);
  bool writeReg(uint8_t id, uint8_t reg, const uint8_t* data, uint8_t n);

  HardwareSerial& port_;
  uint32_t baud_ = 0;
  int8_t rx_ = -1, tx_ = -1;
  bool swapped_ = false;
  uint8_t lastSent_[16];
  uint8_t lastSentLen_ = 0;
};
