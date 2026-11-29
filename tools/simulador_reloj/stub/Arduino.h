// Lo mínimo de Arduino para compilar watch_ui.cpp y Arduino GFX en el PC
// (tools/capturas_reloj.py). No es el firmware: solo sirve para sacar capturas.
#pragma once

#include <ctype.h>
#include <math.h>
#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include <algorithm>
#include <string>

#define PROGMEM
#define PGM_P const char *
#define pgm_read_byte(addr) (*(const uint8_t *)(addr))
#define pgm_read_word(addr) (*(const uint16_t *)(addr))
#define pgm_read_dword(addr) (*(const uint32_t *)(addr))
#define pgm_read_pointer(addr) (*(void *const *)(addr))
class __FlashStringHelper;
#define F(s) (reinterpret_cast<const __FlashStringHelper *>(s))

#define HIGH 1
#define LOW 0
#define INPUT 0
#define OUTPUT 1
#define INPUT_PULLUP 2

typedef bool boolean;
typedef uint8_t byte;

using std::max;
using std::min;

template <typename T, typename L, typename H>
static inline T constrain(T value, L low, H high) {
  return value < (T)low ? (T)low : (value > (T)high ? (T)high : value);
}

static inline long map(long x, long inMin, long inMax, long outMin, long outMax) {
  return (x - inMin) * (outMax - outMin) / (inMax - inMin) + outMin;
}

uint32_t millis();
void delay(uint32_t ms);
static inline void yield() {}
static inline void pinMode(int, int) {}
static inline void digitalWrite(int, int) {}
static inline int digitalRead(int) { return HIGH; }
static inline bool psramFound() { return false; }  // sin PSRAM: se dibuja directo en la pantalla falsa

#include "WString.h"
#include "Print.h"
