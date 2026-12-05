// Pins and tunables for the EMC Desk Companion body (Arduino Nano ESP32).
// Wiring reference: firmware/README.md
#pragma once
#include <Arduino.h>

// Library pin numbers are GPIO numbers, and Serial0.begin() does not translate
// Arduino pin numbers. Arduino IDE: Tools > Pin Numbering > "By GPIO number (legacy)".
#if defined(BOARD_HAS_PIN_REMAP) && !defined(BOARD_USES_HW_GPIO_NUMBERS)
#error "Arduino IDE: Tools > Pin Numbering > choose 'By GPIO number (legacy)', then compile again."
#endif

// ---------- Serial link to the laptop (USB-C) ----------
constexpr uint32_t USB_BAUD = 115200;  // ignored by native USB, kept for the protocol doc

// ---------- TFT 1.8" ST7735 (hardware SPI: SCL=D13, SDA=D11) ----------
constexpr int8_t TFT_CS  = D10;
constexpr int8_t TFT_DC  = D9;
constexpr int8_t TFT_RST = D8;
// Wrong colours or a garbage stripe on one edge? Try INITR_GREENTAB or INITR_REDTAB.
#define TFT_TAB INITR_BLACKTAB
constexpr uint8_t  TFT_ROTATION = 1;          // 1 = landscape 160x128, 3 = landscape flipped
constexpr uint32_t TFT_SPI_HZ   = 27000000;   // lower to 16000000 if the image is noisy
constexpr uint16_t FRAME_MS     = 33;         // ~30 fps

// ---------- Pause / talk button (legs 1 and 4, diagonal) ----------
constexpr int8_t   BTN_PIN    = D2;  // INPUT_PULLUP
constexpr int8_t   BTN_GND    = D3;  // driven LOW, acts as the button's ground
constexpr uint16_t DEBOUNCE_MS = 50;

// ---------- Bus servos SCS0009 through the Waveshare adapter (UART on D0/D1) ----------
constexpr int8_t   BUS_RX   = D0;
constexpr int8_t   BUS_TX   = D1;
constexpr uint32_t BUS_BAUD = 1000000;  // SCS0009 factory default
// If no servo answers with this wiring, the firmware tries the swapped pins by itself.

// ---------- Ears ----------
constexpr uint8_t EAR_LEFT_ID  = 1;
constexpr uint8_t EAR_RIGHT_ID = 2;
// Raw servo position (0..1023, about 300 degrees) where each ear is straight.
// Find it with: SERVO TORQUE ALL OFF, place the ear by hand, SERVO READ 1.
constexpr int16_t EAR_CENTER[2] = {511, 511};
// +1 or -1 so that "up" is up on both sides (the ears are mounted mirrored).
constexpr int8_t  EAR_DIR[2]    = {+1, -1};
// Raw units for a full "up" (+100) or "down" (-100). 150 raw ~ 45 degrees.
constexpr int16_t EAR_RANGE     = 150;
// Hard limits, never sent beyond these.
constexpr int16_t EAR_MIN = 100;
constexpr int16_t EAR_MAX = 923;
