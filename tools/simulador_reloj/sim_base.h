// Sustituye los #include del ESP32 de watch_app.h para compilar watch_ui.cpp en el PC.
// Solo declara lo que watch_app.h y watch_ui.cpp nombran; no hace nada de hardware.
#pragma once

#include <Arduino.h>

#include "Arduino_GFX.h"
#include "canvas/Arduino_Canvas.h"

// La hora la fija cada escena (sim_hora / sim_minuto), sin depender del PC.
extern int sim_hora;
extern int sim_minuto;
time_t sim_time(time_t *out);
struct tm *sim_localtime_r(const time_t *when, struct tm *result);
#define time(x) sim_time(x)
#define localtime_r(a, b) sim_localtime_r(a, b)
static inline void configTzTime(const char *, const char *, const char *, const char *) {}

class Arduino_CO5300;
typedef void *TaskHandle_t;
typedef void *es8311_handle_t;
typedef void *es7210_handle_t;
typedef int es8311_mic_gain_t;
typedef enum { ES7210_GAIN_0DB, ES7210_GAIN_24DB } es7210_gain_t;
typedef enum { I2S_SLOT_MODE_MONO, I2S_SLOT_MODE_STEREO } i2s_slot_mode_t;
#define ES8311_ADDRRES_0 0x18
#define ES7210_ADDRESS_00 0x40

class HWCDC : public Print {
 public:
  void begin(unsigned long) {}
  size_t write(uint8_t c) override { fputc(c, stderr); return 1; }
  using Print::write;
};
class I2SClass {};
class File {};
class HTTPClient {};

// Preferences: en memoria, para que guardar y cargar el historial no falle.
class Preferences {
 public:
  bool begin(const char *, bool = false) { return true; }
  void end() {}
  size_t putString(const char *key, const String &value) { store(key) = value; return value.length(); }
  String getString(const char *key, const String &fallback = String()) {
    String &value = store(key);
    return value.length() > 0 ? value : fallback;
  }
  bool remove(const char *key) { store(key) = String(); return true; }

 private:
  String &store(const char *key);
};

class SimEsp {
 public:
  String getSketchMD5() { return "simulador"; }
};
extern SimEsp ESP;

#define WL_CONNECTED 3
#define WIFI_STA 1
class SimWiFi {
 public:
  int status() { return 0; }
  void mode(int) {}
  void disconnect(bool, bool) {}
  int scanNetworks(bool, bool) { return 0; }
  String SSID(int) { return String(); }
  int32_t RSSI(int) { return 0; }
  void scanDelete() {}
};
extern SimWiFi WiFi;

#include "pin_config.h"
