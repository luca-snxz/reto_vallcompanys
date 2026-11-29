// Print de Arduino, lo que usa Arduino GFX (print de texto y números).
#pragma once

#include <stdarg.h>

#include "WString.h"

class __FlashStringHelper;

class Print {
 public:
  virtual ~Print() {}
  virtual size_t write(uint8_t c) = 0;
  virtual size_t write(const uint8_t *buffer, size_t size) {
    size_t n = 0;
    while (size--) {
      n += write(*buffer++);
    }
    return n;
  }
  size_t write(const char *text) { return text ? write((const uint8_t *)text, strlen(text)) : 0; }
  size_t write(const char *buffer, size_t size) { return write((const uint8_t *)buffer, size); }
  virtual int availableForWrite() { return 0; }
  virtual void flush() {}

  size_t print(const String &s) { return write(s.c_str(), s.length()); }
  size_t print(const char *s) { return write(s); }
  size_t print(const __FlashStringHelper *s) { return write(reinterpret_cast<const char *>(s)); }
  size_t print(char c) { return write((uint8_t)c); }
  size_t print(int n) { return print(String(n)); }
  size_t print(unsigned int n) { return print(String(n)); }
  size_t print(long n) { return print(String(n)); }
  size_t print(unsigned long n) { return print(String(n)); }
  size_t print(double n) { return print(String(n)); }
  size_t println() { return write("\r\n"); }
  template <typename T>
  size_t println(const T &value) { return print(value) + println(); }
  size_t printf(const char *format, ...) {
    char buffer[256];
    va_list args;
    va_start(args, format);
    vsnprintf(buffer, sizeof(buffer), format, args);
    va_end(args);
    return write(buffer);
  }
};
