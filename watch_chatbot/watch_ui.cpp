#include "watch_app.h"

// Tamano y color de la letra nativa, para dibujar tildes, enes y signos a mano.
static int uiNativeTextSize = 1;
static uint16_t uiNativeTextColor = RGB565_WHITE;

uint16_t uiColorBackground() {
  return gfx->color565(7, 12, 28);
}

uint16_t uiColorHeader() {
  return gfx->color565(10, 18, 38);
}

uint16_t uiColorPanel() {
  return gfx->color565(20, 31, 56);
}

uint16_t uiColorUserBubble() {
  // These are preblended with the dark chat background to simulate a softer,
  // translucent surface on a display without alpha blending.
  return gfx->color565(28, 66, 112);
}

uint16_t uiColorReplyBubble() {
  return gfx->color565(19, 89, 84);
}

uint16_t uiColorBubbleShadow() {
  return gfx->color565(3, 7, 18);
}

uint16_t uiColorAccentBlue() {
  return gfx->color565(79, 190, 255);
}

uint16_t uiColorAccentPink() {
  return gfx->color565(236, 125, 255);
}

uint16_t uiColorMutedText() {
  return gfx->color565(155, 184, 214);
}

// ---------------------------------------------------------------------------
// Tema claro del chat (HackEPS 2026, equipo raton8).
// Fondo blanco y letra negra: se lee mejor, sobre todo para personas mayores
// y a pleno sol. Cada estado tiene su color (verde listo, rojo grabando,
// ambar pensando, azul hablando) para entenderlo de reojo, sin leer.
// Las pantallas de WiFi siguen con los colores oscuros de arriba.
// ---------------------------------------------------------------------------

static const int kChatTextTop = 14;              // del borde de la burbuja a la primera linea
static const int kChatBubbleGap = 10;            // separacion entre burbujas
static const int kChatBubbleMaxWidthPercent = 90;
static const int kChatBubbleMinWidth = 120;
static const int kStatusBarMaxChars = 25;

// true mientras se ve la pantalla del chat; asi la bateria se redibuja con
// la cabecera clara y no con la capsula oscura de las otras pantallas.
static bool uiChatHeaderVisible = false;

// ---------------------------------------------------------------------------
// Dibujo en memoria.
// El chip de la pantalla (CO5300) pierde lineas cuando recibe trozos pequenos
// de altura impar o en filas impares: salian rayas en los circulos y huecos en
// la letra de tamano 3. Por eso el chat se dibuja primero en memoria (PSRAM) y
// se manda a la pantalla de una vez, en bloques de filas pares. Si no hay PSRAM,
// se dibuja directo como antes.
// ---------------------------------------------------------------------------
static Arduino_Canvas *uiFrame = nullptr;
static bool uiFrameTried = false;
static Arduino_GFX *uiScreen = nullptr;  // pantalla real mientras gfx apunta a la memoria

// Empieza a dibujar en memoria. Devuelve false si no hay memoria o si ya se
// estaba dibujando en ella (entonces se sigue en el mismo dibujo).
bool uiBeginFrame() {
  if (!uiFrameTried) {
    uiFrameTried = true;
    if (psramFound()) {
      Arduino_Canvas *canvas = new Arduino_Canvas(gfx->width(), gfx->height(), gfx);
      if (canvas->begin(GFX_SKIP_OUTPUT_BEGIN)) {
        uiFrame = canvas;
      } else {
        delete canvas;
      }
    }
    USBSerial.println(uiFrame != nullptr ? "UI: dibujo en memoria (PSRAM)" : "UI: sin PSRAM, dibujo directo");
  }

  if (uiFrame == nullptr || uiScreen != nullptr) {
    return false;
  }
  uiScreen = gfx;
  gfx = uiFrame;
  return true;
}

// Vuelve a la pantalla real y le manda las filas [rowStart, rowStart + rowCount).
void uiEndFrame(int rowStart, int rowCount) {
  gfx = uiScreen;
  uiScreen = nullptr;

  const int width = uiFrame->width();
  rowStart &= ~1;                   // fila de inicio par
  rowCount = (rowCount + 1) & ~1;   // numero de filas par
  rowCount = min(rowCount, (int)uiFrame->height() - rowStart);
  uint16_t *framebuffer = uiFrame->getFramebuffer();
  gfx->draw16bitRGBBitmap(0, rowStart, framebuffer + (rowStart * width), width, rowCount);
}

enum UiStatusKind {
  UI_STATUS_READY,
  UI_STATUS_OK,
  UI_STATUS_INFO,
  UI_STATUS_WARNING,
  UI_STATUS_ERROR,
  UI_STATUS_RECORDING,
  UI_STATUS_THINKING,
  UI_STATUS_SPEAKING,
  UI_STATUS_REMINDER,
};

uint16_t uiLightBackground() { return gfx->color565(255, 255, 255); }
uint16_t uiLightInk() { return gfx->color565(17, 17, 17); }
uint16_t uiLightMuted() { return gfx->color565(95, 99, 104); }
uint16_t uiLightDivider() { return gfx->color565(221, 221, 221); }
uint16_t uiLightUserBubble() { return gfx->color565(230, 232, 235); }
uint16_t uiLightReplyBubble() { return gfx->color565(212, 239, 221); }
uint16_t uiLightNumberMark() { return gfx->color565(255, 216, 74); }
uint16_t uiLightGreen() { return gfx->color565(23, 138, 76); }
uint16_t uiLightRed() { return gfx->color565(211, 47, 47); }
uint16_t uiLightAmber() { return gfx->color565(217, 130, 0); }
uint16_t uiLightBlue() { return gfx->color565(11, 127, 176); }
uint16_t uiLightReminder() { return gfx->color565(185, 131, 0); }

uint16_t uiStatusAccent(UiStatusKind kind) {
  switch (kind) {
    case UI_STATUS_ERROR:
    case UI_STATUS_RECORDING: return uiLightRed();
    case UI_STATUS_WARNING:
    case UI_STATUS_THINKING: return uiLightAmber();
    case UI_STATUS_INFO:
    case UI_STATUS_SPEAKING: return uiLightBlue();
    case UI_STATUS_REMINDER: return uiLightReminder();
    default: return uiLightGreen();
  }
}

uint16_t uiStatusTint(UiStatusKind kind) {
  switch (kind) {
    case UI_STATUS_ERROR:
    case UI_STATUS_RECORDING: return gfx->color565(253, 227, 227);
    case UI_STATUS_WARNING:
    case UI_STATUS_THINKING: return gfx->color565(255, 240, 212);
    case UI_STATUS_INFO:
    case UI_STATUS_SPEAKING: return gfx->color565(224, 241, 249);
    case UI_STATUS_REMINDER: return gfx->color565(255, 243, 207);
    default: return gfx->color565(227, 245, 234);
  }
}

// Que esta haciendo el reloj ahora. Se deduce del estado de la app y del
// mensaje de estado que ponen los otros archivos del firmware (que no se tocan).
UiStatusKind currentStatusKind() {
  if (reminderOverlay.visible) {
    return UI_STATUS_REMINDER;
  }
  if (appState == STATE_RECORDING) {
    return UI_STATUS_RECORDING;
  }
  if (statusText.length() == 0) {
    return UI_STATUS_READY;
  }
  if (statusText.startsWith("Enviando") || statusText.startsWith("Audio enviado")) {
    return UI_STATUS_THINKING;
  }
  if (statusText.startsWith("Reproduciendo")) {
    return UI_STATUS_SPEAKING;
  }
  if (statusColor == RGB565_RED) {
    return UI_STATUS_ERROR;
  }
  if (statusColor == RGB565_YELLOW) {
    return UI_STATUS_WARNING;
  }
  if (statusColor == RGB565_GREEN) {
    return UI_STATUS_OK;
  }
  return UI_STATUS_INFO;
}

String statusBarLabel(UiStatusKind kind) {
  switch (kind) {
    // «Pulsa y suelta»: quien usa emisora mantiene pulsado, y aqui mantener BOOT
    // sube el volumen y no graba (investigacion UX, efecto walkie-talkie).
    case UI_STATUS_READY: return "Pulsa y suelta BOOT";
    case UI_STATUS_RECORDING: return "Grabando";
    case UI_STATUS_THINKING: return "Pensando...";
    case UI_STATUS_SPEAKING: return "Hablando...";
    case UI_STATUS_REMINDER: return "PWR cierra el aviso";
    default: break;
  }
  if (statusText.startsWith("Volumen ")) {
    // El aviso trae el valor interno del chip; se ensena el que ve el usuario.
    return "Volumen " + String(speakerVolumePercent) + "%";
  }
  String text = singleLineStatus(statusText);
  return trimmedServerMessage(text, kStatusBarMaxChars);
}

void fillRoundRectSafe(int x, int y, int w, int h, int r, uint16_t color) {
  if (w <= 0 || h <= 0) {
    return;
  }
  r = min(r, min(w, h) / 2);
  if (r <= 0) {
    gfx->fillRect(x, y, w, h, color);
  } else {
    gfx->fillRoundRect(x, y, w, h, r, color);
  }
}

// Rectangulo redondeado con borde de 2 px (relleno de color de borde y encima el interior).
void fillBorderedRoundRect(int x, int y, int w, int h, int r, uint16_t fill, uint16_t border) {
  fillRoundRectSafe(x, y, w, h, r, border);
  fillRoundRectSafe(x + 2, y + 2, w - 4, h - 4, max(0, r - 2), fill);
}

// Texto centrado con la letra de pixeles. Cada letra ocupa 6 px por el tamano.
void drawCenteredUiText(const String& text, int y, int size, uint16_t color) {
  gfx->setFont((const GFXfont *)nullptr);
  gfx->setTextSize(size);
  gfx->setTextWrap(false);
  gfx->setTextColor(color);
  uiNativeTextSize = size;
  uiNativeTextColor = color;

  const String safeText = sanitizeDisplayText(text, false);
  const int textWidth = utf8VisibleLength(safeText) * 6 * size;
  gfx->setCursor(max(0, (gfx->width() - textWidth) / 2), y);
  printUiText(safeText);
}

// Microfono grande hecho con formas simples. scalePercent = 100 es el tamano normal.
void drawMicIcon(int cx, int cy, int scalePercent, uint16_t color, uint16_t background) {
  auto s = [scalePercent](int value) { return (value * scalePercent) / 100; };
  fillRoundRectSafe(cx - s(19), cy - s(12), s(38), s(32), s(19), color);
  fillRoundRectSafe(cx - s(15), cy - s(12), s(30), s(28), s(15), background);
  gfx->fillRect(cx - s(19), cy - s(14), s(38), s(16), background);
  fillRoundRectSafe(cx - s(11), cy - s(30), s(22), s(40), s(11), color);
  gfx->fillRect(cx - s(2), cy + s(19), s(4), s(10), color);
  fillRoundRectSafe(cx - s(12), cy + s(28), s(24), s(4), s(2), color);
}

void drawSmallMicIcon(int cx, int cy, uint16_t color) {
  fillRoundRectSafe(cx - 4, cy - 8, 8, 12, 4, color);
  gfx->fillRect(cx - 1, cy + 4, 2, 3, color);
  gfx->fillRect(cx - 5, cy + 6, 10, 2, color);
}

void drawSpeakerIcon(int cx, int cy, uint16_t color) {
  gfx->fillRect(cx - 9, cy - 5, 6, 10, color);
  gfx->fillTriangle(cx - 3, cy - 5, cx + 5, cy - 11, cx + 5, cy + 11, color);
  gfx->fillTriangle(cx - 3, cy - 5, cx + 5, cy + 11, cx - 3, cy + 5, color);
}

void drawBellIcon(int cx, int cy, uint16_t color) {
  gfx->fillCircle(cx, cy - 4, 16, color);
  gfx->fillRect(cx - 16, cy - 4, 32, 16, color);
  fillRoundRectSafe(cx - 22, cy + 10, 44, 6, 3, color);
  gfx->fillCircle(cx, cy + 21, 5, color);
  gfx->fillCircle(cx, cy - 21, 3, color);
}

void drawSmallBellIcon(int cx, int cy, uint16_t color) {
  gfx->fillCircle(cx, cy - 1, 7, color);
  gfx->fillRect(cx - 7, cy - 1, 14, 6, color);
  fillRoundRectSafe(cx - 9, cy + 4, 18, 3, 1, color);
}

void drawExclamationIcon(int cx, int cy, int height, uint16_t color) {
  const int stemHeight = (height * 3) / 4;
  fillRoundRectSafe(cx - 3, cy - (height / 2), 6, stemHeight, 2, color);
  fillRoundRectSafe(cx - 3, cy + (height / 2) - 5, 6, 6, 2, color);
}

// Cabecera: hora grande y bateria, centradas. La redibuja tambien el aviso
// de bateria del firmware cada minuto.
void drawChatHeader() {
  const int screenWidth = gfx->width();
  const uint16_t ink = uiLightInk();

  gfx->fillRect(0, 0, screenWidth, CHAT_AREA_TOP, uiLightBackground());
  gfx->drawFastHLine(0, CHAT_AREA_TOP - 1, screenWidth, uiLightDivider());

  const String clockText = currentSpainTimeText();
  String batteryLabel = "--%";
  if (batteryPercent >= 0) {
    batteryLabel = String(batteryPercent) + "%";
  }
  if (batteryCharging) {
    batteryLabel += "+";
  }

  uint16_t batteryColor = uiLightMuted();
  if (batteryPercent >= 0) {
    if (batteryPercent <= 20) {
      batteryColor = uiLightRed();
    } else if (batteryPercent <= 50) {
      batteryColor = uiLightAmber();
    } else {
      batteryColor = uiLightGreen();
    }
  } else if (batteryUsbPresent) {
    batteryColor = uiLightBlue();
  }

  const int clockWidth = clockText.length() * 18;
  const int iconWidth = 26;
  const int capWidth = 3;
  const int labelWidth = batteryLabel.length() * 12;
  const int groupWidth = clockWidth + 18 + iconWidth + capWidth + 6 + labelWidth;
  int x = (screenWidth - groupWidth) / 2;

  useUiTextStyle(ink, -1);
  gfx->setTextSize(3);
  gfx->setCursor(x, 18);
  gfx->print(clockText);
  x += clockWidth + 18;

  const int iconY = 21;
  gfx->drawRoundRect(x, iconY, iconWidth, 14, 3, ink);
  gfx->drawRoundRect(x + 1, iconY + 1, iconWidth - 2, 12, 2, ink);
  gfx->fillRect(x + iconWidth, iconY + 4, capWidth, 6, ink);

  int fillLevel = 0;
  if (batteryPercent >= 0) {
    fillLevel = map(constrain(batteryPercent, 0, 100), 0, 100, 0, iconWidth - 6);
  } else if (batteryUsbPresent) {
    fillLevel = (iconWidth - 6) / 3;
  }
  if (fillLevel > 0) {
    gfx->fillRect(x + 3, iconY + 3, fillLevel, 8, batteryColor);
  }
  x += iconWidth + capWidth + 6;

  useUiTextStyle(batteryColor, -1);
  gfx->setCursor(x, iconY);
  gfx->print(batteryLabel);
}

// Pantalla sin conversacion: explica que se puede pedir y como hablar.
void drawWelcomePanel() {
  const int cx = gfx->width() / 2;
  gfx->fillCircle(cx, 150, 58, uiLightGreen());
  drawMicIcon(cx, 152, 100, uiLightBackground(), uiLightGreen());
  drawCenteredUiText("Pide pienso", 244, 3, uiLightInk());
  drawCenteredUiText("o un aviso", 278, 3, uiLightInk());
  drawCenteredUiText("Pulsa BOOT y suelta", 326, 2, uiLightGreen());
  drawCenteredUiText("para hablar", 348, 2, uiLightGreen());
  drawCenteredUiText("Mantener: volumen", 378, 2, uiLightMuted());
}

// Grabando: pantalla entera para que se vea que el reloj esta escuchando.
void drawRecordingPanel() {
  const int cx = gfx->width() / 2;
  gfx->fillCircle(cx, 160, 86, uiStatusTint(UI_STATUS_RECORDING));
  gfx->fillCircle(cx, 160, 64, uiLightRed());
  drawMicIcon(cx, 162, 100, uiLightBackground(), uiLightRed());
  drawCenteredUiText("Te escucho", 268, 4, uiLightInk());
  drawCenteredUiText("BOOT: enviar", 322, 3, uiLightGreen());
  drawCenteredUiText("PWR: cancelar", 358, 3, uiLightRed());
}

// Enviando y esperando respuesta: que no vuelva a hablar ni a pulsar.
void drawThinkingPanel() {
  const int cx = gfx->width() / 2;
  gfx->fillCircle(cx, 160, 64, gfx->color565(240, 160, 0));
  gfx->fillCircle(cx - 24, 160, 8, uiLightBackground());
  gfx->fillCircle(cx, 160, 8, uiLightBackground());
  gfx->fillCircle(cx + 24, 160, 8, uiLightBackground());
  drawCenteredUiText("Pensando...", 268, 4, uiLightInk());
  drawCenteredUiText("Un momento", 322, 2, uiLightMuted());
}

// Error: tarjeta grande en el centro que dice que hacer. El detalle va en la barra.
void drawErrorCard() {
  const int cx = gfx->width() / 2;
  fillBorderedRoundRect(30, 150, gfx->width() - 60, 130, 12, uiLightBackground(), uiLightRed());
  gfx->fillCircle(cx, 186, 22, uiLightRed());
  drawExclamationIcon(cx, 186, 28, uiLightBackground());
  drawCenteredUiText("Algo ha fallado", 226, 3, uiLightInk());
  drawCenteredUiText("Toca BOOT y repite", 258, 2, uiLightMuted());
}

void drawChatBackdrop() {
  // Keep the conversation background flat.  The display renders many thin
  // horizontal primitives with visible banding, especially around bubbles.
  gfx->fillRect(
    0,
    CHAT_AREA_TOP,
    gfx->width(),
    gfx->height() - CHAT_AREA_TOP - CHAT_AREA_BOTTOM_MARGIN,
    uiLightBackground()
  );
}

// Curva de volumen del altavoz.
// El firmware llama aqui para saber que valor mandar al chip de audio (ES8311).
// Ese chip esta a 0 dB en el 75 %. Por encima amplifica en digital y satura
// (+6 dB al 80 %, +32 dB al 100 %); por debajo, cada paso del 5 % baja 6,4 dB.
// Probado en el reloj: +6 dB (el antiguo 80 %) es lo mas alto sin saturar.
// Curva logaritmica, como un control de volumen normal: el 100 % es +6 dB y cada
// vez que el porcentaje baja a la mitad el sonido baja 12 dB (50 % = -6 dB,
// 25 % = -18 dB, 5 % = -46 dB, que casi no se oye).
int currentSpeakerVolume() {
  const float maxDb = 6.0f;
  const float dbPerDecade = 40.0f;
  const int userPercent = constrain(speakerVolumePercent, AUDIO_VOLUME_MIN, AUDIO_VOLUME_MAX);
  const float targetDb = maxDb + (dbPerDecade * log10f((float)userPercent / 100.0f));

  // Registro del chip: 191 (0xBF) = 0 dB, y cada unidad son 0,5 dB.
  const int targetRegister = 191 + (int)lroundf(targetDb * 2.0f);
  // es8311_voice_volume_set hace registro = porcentaje * 256 / 100 - 1; se invierte.
  const int codecPercent = (((targetRegister + 1) * 100) + 255) / 256;
  return constrain(codecPercent, 1, 100);
}

String singleLineStatus(const String& text) {
  String value = sanitizeDisplayText(text, false);
  value.replace("\r", " ");
  value.replace("\n", " / ");
  value.trim();
  return trimmedServerMessage(value, 40);
}

void configureSpainTime() {
  if (timeSyncConfigured) {
    return;
  }

  configTzTime(SPAIN_TZ, "pool.ntp.org", "time.google.com", "time.windows.com");
  timeSyncConfigured = true;
  lastRenderedClockMinute = -1;
  USBSerial.println("Hora NTP configurada (Espana)");
}

String currentSpainTimeText() {
  const time_t now = time(nullptr);
  if (now < 1700000000) {
    return "--:--";
  }

  struct tm timeInfo;
  localtime_r(&now, &timeInfo);

  char buffer[6];
  snprintf(buffer, sizeof(buffer), "%02d:%02d", timeInfo.tm_hour, timeInfo.tm_min);
  return String(buffer);
}

enum UiGlyphDecoration {
  UI_GLYPH_NONE,
  UI_GLYPH_ACUTE,
  UI_GLYPH_GRAVE,
  UI_GLYPH_CIRCUMFLEX,
  UI_GLYPH_DIAERESIS,
  UI_GLYPH_TILDE,
  UI_GLYPH_CEDILLA,
};

// The built-in Arduino_GFX font is reliable on this display, but only contains
// ASCII. Keep using it and compose the few Spanish/Catalan marks it lacks.
// (uiNativeTextSize y uiNativeTextColor se declaran al principio del archivo.)

bool resolveLatin1Letter(uint8_t value, char& base, UiGlyphDecoration& decoration) {
  decoration = UI_GLYPH_NONE;

  switch (value) {
    case 0x80: base = 'A'; decoration = UI_GLYPH_GRAVE; return true;      // A grave
    case 0x81: base = 'A'; decoration = UI_GLYPH_ACUTE; return true;     // A acute
    case 0x82: base = 'A'; decoration = UI_GLYPH_CIRCUMFLEX; return true;
    case 0x83: base = 'A'; decoration = UI_GLYPH_TILDE; return true;
    case 0x84: base = 'A'; decoration = UI_GLYPH_DIAERESIS; return true;
    case 0x87: base = 'C'; decoration = UI_GLYPH_CEDILLA; return true;
    case 0x88: base = 'E'; decoration = UI_GLYPH_GRAVE; return true;
    case 0x89: base = 'E'; decoration = UI_GLYPH_ACUTE; return true;
    case 0x8A: base = 'E'; decoration = UI_GLYPH_CIRCUMFLEX; return true;
    case 0x8B: base = 'E'; decoration = UI_GLYPH_DIAERESIS; return true;
    case 0x8C: base = 'I'; decoration = UI_GLYPH_GRAVE; return true;
    case 0x8D: base = 'I'; decoration = UI_GLYPH_ACUTE; return true;
    case 0x8E: base = 'I'; decoration = UI_GLYPH_CIRCUMFLEX; return true;
    case 0x8F: base = 'I'; decoration = UI_GLYPH_DIAERESIS; return true;
    case 0x91: base = 'N'; decoration = UI_GLYPH_TILDE; return true;
    case 0x92: base = 'O'; decoration = UI_GLYPH_GRAVE; return true;
    case 0x93: base = 'O'; decoration = UI_GLYPH_ACUTE; return true;
    case 0x94: base = 'O'; decoration = UI_GLYPH_CIRCUMFLEX; return true;
    case 0x95: base = 'O'; decoration = UI_GLYPH_TILDE; return true;
    case 0x96: base = 'O'; decoration = UI_GLYPH_DIAERESIS; return true;
    case 0x99: base = 'U'; decoration = UI_GLYPH_GRAVE; return true;
    case 0x9A: base = 'U'; decoration = UI_GLYPH_ACUTE; return true;
    case 0x9B: base = 'U'; decoration = UI_GLYPH_CIRCUMFLEX; return true;
    case 0x9C: base = 'U'; decoration = UI_GLYPH_DIAERESIS; return true;
    case 0xA0: base = 'a'; decoration = UI_GLYPH_GRAVE; return true;
    case 0xA1: base = 'a'; decoration = UI_GLYPH_ACUTE; return true;
    case 0xA2: base = 'a'; decoration = UI_GLYPH_CIRCUMFLEX; return true;
    case 0xA3: base = 'a'; decoration = UI_GLYPH_TILDE; return true;
    case 0xA4: base = 'a'; decoration = UI_GLYPH_DIAERESIS; return true;
    case 0xA7: base = 'c'; decoration = UI_GLYPH_CEDILLA; return true;
    case 0xA8: base = 'e'; decoration = UI_GLYPH_GRAVE; return true;
    case 0xA9: base = 'e'; decoration = UI_GLYPH_ACUTE; return true;
    case 0xAA: base = 'e'; decoration = UI_GLYPH_CIRCUMFLEX; return true;
    case 0xAB: base = 'e'; decoration = UI_GLYPH_DIAERESIS; return true;
    case 0xAC: base = 'i'; decoration = UI_GLYPH_GRAVE; return true;
    case 0xAD: base = 'i'; decoration = UI_GLYPH_ACUTE; return true;
    case 0xAE: base = 'i'; decoration = UI_GLYPH_CIRCUMFLEX; return true;
    case 0xAF: base = 'i'; decoration = UI_GLYPH_DIAERESIS; return true;
    case 0xB1: base = 'n'; decoration = UI_GLYPH_TILDE; return true;
    case 0xB2: base = 'o'; decoration = UI_GLYPH_GRAVE; return true;
    case 0xB3: base = 'o'; decoration = UI_GLYPH_ACUTE; return true;
    case 0xB4: base = 'o'; decoration = UI_GLYPH_CIRCUMFLEX; return true;
    case 0xB5: base = 'o'; decoration = UI_GLYPH_TILDE; return true;
    case 0xB6: base = 'o'; decoration = UI_GLYPH_DIAERESIS; return true;
    case 0xB9: base = 'u'; decoration = UI_GLYPH_GRAVE; return true;
    case 0xBA: base = 'u'; decoration = UI_GLYPH_ACUTE; return true;
    case 0xBB: base = 'u'; decoration = UI_GLYPH_CIRCUMFLEX; return true;
    case 0xBC: base = 'u'; decoration = UI_GLYPH_DIAERESIS; return true;
    default: return false;
  }
}

String sanitizeDisplayText(const String& input, bool keepLineBreaks) {
  String output = "";
  output.reserve(input.length());

  for (size_t i = 0; i < input.length(); i++) {
    const uint8_t c = (uint8_t)input[i];

    if (c == '\r') {
      continue;
    }

    if (c == '\n') {
      output += keepLineBreaks ? '\n' : ' ';
      continue;
    }

    if (c == '\t') {
      output += ' ';
      continue;
    }

    if (c < 0x80) {
      if (isprint(c) || c == ' ') {
        output += (char)c;
      }
      continue;
    }

    if (c == 0xC3 && (i + 1) < input.length()) {
      char base = '\0';
      UiGlyphDecoration decoration = UI_GLYPH_NONE;
      if (resolveLatin1Letter((uint8_t)input[i + 1], base, decoration)) {
        output += (char)c;
        output += input[i + 1];
        i++;
        continue;
      }
    }

    if (c == 0xC2 && (i + 1) < input.length()) {
      const uint8_t next = (uint8_t)input[i + 1];
      if (next == 0xBF || next == 0xA1 || next == 0xB7) {
        output += (char)c;
        output += input[i + 1];
        i++;
        continue;
      }
      if (next == 0xAB || next == 0xBB) {
        // Comillas espanolas: la letra del reloj no las tiene y salian como '?'.
        output += '"';
        i++;
        continue;
      }
      if (next == 0xAC) {
        output += ' ';
        i++;
        continue;
      }
    }

    if (c == 0xE2 && (i + 2) < input.length()) {
      const uint8_t next1 = (uint8_t)input[i + 1];
      const uint8_t next2 = (uint8_t)input[i + 2];
      if (next1 == 0x80) {
        switch (next2) {
          case 0x93:
          case 0x94:
          case 0xA2:
            output += '-';
            i += 2;
            continue;
          case 0x98:
          case 0x99:
            output += '\'';
            i += 2;
            continue;
          case 0x9C:
          case 0x9D:
            output += '"';
            i += 2;
            continue;
          case 0xA6:
            output += "...";
            i += 2;
            continue;
          default:
            break;
        }
      }
    }

    output += '?';
  }

  output.replace("  ", " ");
  return output;
}

String asciiTextForNativeFont(const String& input) {
  String output = "";
  output.reserve(input.length());

  for (size_t i = 0; i < input.length(); i++) {
    const uint8_t c = (uint8_t)input[i];
    if (c < 0x80) {
      output += (char)c;
      continue;
    }

    if (c == 0xC3 && (i + 1) < input.length()) {
      char base = '\0';
      UiGlyphDecoration decoration = UI_GLYPH_NONE;
      if (resolveLatin1Letter((uint8_t)input[i + 1], base, decoration)) {
        output += base;
      } else {
        output += '?';
      }
      i++;
      continue;
    }

    if (c == 0xC2 && (i + 1) < input.length()) {
      const uint8_t next = (uint8_t)input[++i];
      output += (next == 0xB7) ? '.' : ((next == 0xBF) ? '?' : ((next == 0xA1) ? '!' : '?'));
      continue;
    }

    if (c == 0xE2 && (i + 2) < input.length()) {
      const uint8_t next1 = (uint8_t)input[++i];
      const uint8_t next2 = (uint8_t)input[++i];
      if (next1 == 0x80 && next2 == 0xA6) {
        output += "...";
      } else if (next1 == 0x80 && (next2 == 0x93 || next2 == 0x94 || next2 == 0xA2)) {
        output += '-';
      } else if (next1 == 0x80 && (next2 == 0x98 || next2 == 0x99)) {
        output += '\'';
      } else {
        output += '?';
      }
      continue;
    }

    output += '?';
  }

  return output;
}

void drawUiTextPixel(int x, int y) {
  gfx->fillRect(x, y, uiNativeTextSize, uiNativeTextSize, uiNativeTextColor);
}

void drawUiGlyphDecoration(int x, int y, UiGlyphDecoration decoration) {
  const int scale = uiNativeTextSize;

  switch (decoration) {
    case UI_GLYPH_ACUTE:
      drawUiTextPixel(x + (4 * scale), y);
      drawUiTextPixel(x + (3 * scale), y + scale);
      break;
    case UI_GLYPH_GRAVE:
      drawUiTextPixel(x + (2 * scale), y);
      drawUiTextPixel(x + (3 * scale), y + scale);
      break;
    case UI_GLYPH_CIRCUMFLEX:
      drawUiTextPixel(x + (2 * scale), y);
      drawUiTextPixel(x + scale, y + scale);
      drawUiTextPixel(x + (3 * scale), y + scale);
      break;
    case UI_GLYPH_DIAERESIS:
      drawUiTextPixel(x + scale, y);
      drawUiTextPixel(x + (4 * scale), y);
      break;
    case UI_GLYPH_TILDE:
      drawUiTextPixel(x + scale, y + scale);
      drawUiTextPixel(x + (2 * scale), y);
      drawUiTextPixel(x + (3 * scale), y);
      drawUiTextPixel(x + (4 * scale), y + scale);
      break;
    case UI_GLYPH_CEDILLA:
      drawUiTextPixel(x + (2 * scale), y + (7 * scale));
      drawUiTextPixel(x + (3 * scale), y + (8 * scale));
      break;
    case UI_GLYPH_NONE:
      break;
  }
}

void writeUiBitmapGlyph(const uint8_t rows[7]) {
  const int x = gfx->getCursorX();
  const int y = gfx->getCursorY();
  const int scale = uiNativeTextSize;

  // A space advances by the exact width of the native fixed-width font.
  gfx->write((uint8_t)' ');
  for (int row = 0; row < 7; row++) {
    for (int column = 0; column < 5; column++) {
      if ((rows[row] & (1 << (4 - column))) != 0) {
        drawUiTextPixel(x + (column * scale), y + (row * scale));
      }
    }
  }
}

void printUiText(const String& text) {
  const String safeText = sanitizeDisplayText(text, true);

  for (size_t i = 0; i < safeText.length(); i++) {
    const uint8_t value = (uint8_t)safeText[i];
    if (value < 0x80) {
      gfx->write(value);
      continue;
    }

    if (value == 0xC3 && (i + 1) < safeText.length()) {
      char base = '\0';
      UiGlyphDecoration decoration = UI_GLYPH_NONE;
      if (resolveLatin1Letter((uint8_t)safeText[i + 1], base, decoration)) {
        const int x = gfx->getCursorX();
        const int y = gfx->getCursorY();
        gfx->write((uint8_t)base);
        drawUiGlyphDecoration(x, y, decoration);
        i++;
        continue;
      }
    }

    if (value == 0xC2 && (i + 1) < safeText.length()) {
      const uint8_t next = (uint8_t)safeText[i + 1];
      if (next == 0xBF) {
        // 180-degree rotation of the native 5x7 '?' glyph, used for Spanish '\xC2\xBF'.
        const uint8_t invertedQuestion[7] = {0x04, 0x00, 0x04, 0x0C, 0x10, 0x11, 0x0E};
        writeUiBitmapGlyph(invertedQuestion);
        i++;
        continue;
      }
      if (next == 0xA1) {
        const uint8_t invertedExclamation[7] = {0x04, 0x00, 0x04, 0x04, 0x04, 0x04, 0x04};
        writeUiBitmapGlyph(invertedExclamation);
        i++;
        continue;
      }
      if (next == 0xB7) {
        const uint8_t middleDot[7] = {0x00, 0x00, 0x00, 0x04, 0x00, 0x00, 0x00};
        writeUiBitmapGlyph(middleDot);
        i++;
        continue;
      }
    }

    gfx->write((uint8_t)'?');
  }
}

String formatReminderScheduleText(const String& rawValue) {
  String value = rawValue;
  value.trim();
  if (value.length() == 0) {
    return "";
  }

  if (value.length() >= 16 && value.charAt(4) == '-' && value.charAt(7) == '-') {
    const String year = value.substring(0, 4);
    const String month = value.substring(5, 7);
    const String day = value.substring(8, 10);

    int timeStart = value.indexOf('T');
    if (timeStart < 0) {
      timeStart = value.indexOf(' ');
    }

    if (timeStart >= 0 && (timeStart + 6) <= value.length()) {
      const String hour = value.substring(timeStart + 1, timeStart + 3);
      const String minute = value.substring(timeStart + 4, timeStart + 6);
      return day + "-" + month + "-" + year + " " + hour + ":" + minute;
    }

    return day + "-" + month + "-" + year;
  }

  return sanitizeDisplayText(value, false);
}

int utf8VisibleLength(const String& value) {
  int length = 0;
  for (size_t i = 0; i < value.length(); i++) {
    const uint8_t c = (uint8_t)value[i];
    if ((c & 0xC0) != 0x80) {
      length++;
    }
  }
  return length;
}

int utf8SafePrefixLength(const String& value, int maxChars) {
  if (maxChars <= 0) {
    return 0;
  }

  int visibleChars = 0;
  int index = 0;
  while (index < (int)value.length() && visibleChars < maxChars) {
    const uint8_t c = (uint8_t)value[index];
    int step = 1;
    if ((c & 0xE0) == 0xC0) {
      step = 2;
    } else if ((c & 0xF0) == 0xE0) {
      step = 3;
    } else if ((c & 0xF8) == 0xF0) {
      step = 4;
    }

    if ((index + step) > (int)value.length()) {
      break;
    }

    index += step;
    visibleChars++;
  }

  return index;
}

// Capsula oscura de bateria, para las pantallas de WiFi y de mensajes.
void drawBatteryPill() {
  useDefaultTextStyle();
  const int x = (gfx->width() - BATTERY_WIDGET_WIDTH) / 2;
  const int y = BATTERY_WIDGET_MARGIN;

  const uint16_t widgetColor = gfx->color565(19, 32, 63);
  gfx->fillRoundRect(x, y, BATTERY_WIDGET_WIDTH, BATTERY_WIDGET_HEIGHT, 12, widgetColor);
  gfx->drawRoundRect(x, y, BATTERY_WIDGET_WIDTH, BATTERY_WIDGET_HEIGHT, 12, gfx->color565(40, 75, 120));

  String batteryLabel = "--%";
  if (batteryPercent >= 0) {
    batteryLabel = String(batteryPercent) + "%";
  }
  if (batteryCharging) {
    batteryLabel += "+";
  }

  uint16_t color = RGB565_WHITE;
  if (batteryPercent >= 0) {
    if (batteryPercent <= 20) {
      color = RGB565_RED;
    } else if (batteryPercent <= 50) {
      color = RGB565_YELLOW;
    } else {
      color = RGB565_GREEN;
    }
  } else if (batteryUsbPresent) {
    color = RGB565_CYAN;
  }

  const uint16_t outlineColor = gfx->color565(207, 229, 255);
  const int iconX = x + 4;
  const int iconY = y + 4;
  const int iconW = 32;
  const int iconH = 14;
  const int capW = 4;
  const int capH = 8;
  const int innerPadding = 2;

  gfx->drawRoundRect(iconX, iconY, iconW, iconH, 3, outlineColor);
  gfx->fillRoundRect(iconX + iconW, iconY + ((iconH - capH) / 2), capW, capH, 2, outlineColor);

  int fillLevel = 0;
  if (batteryPercent >= 0) {
    fillLevel = map(constrain(batteryPercent, 0, 100), 0, 100, 0, iconW - (innerPadding * 2));
  } else if (batteryUsbPresent) {
    fillLevel = (iconW - (innerPadding * 2)) / 3;
  }

  if (fillLevel > 0) {
    gfx->fillRoundRect(iconX + innerPadding, iconY + innerPadding, fillLevel, iconH - (innerPadding * 2), 2, color);
  }

  if (batteryCharging) {
    gfx->setTextSize(1);
    gfx->setTextColor(uiColorAccentBlue());
    gfx->setCursor(iconX + 11, iconY + 10);
    gfx->print("+");
  }

  gfx->setTextSize(2);
  gfx->setTextColor(color);

  int16_t x1, y1;
  uint16_t w, h;
  gfx->getTextBounds(batteryLabel, 0, 0, &x1, &y1, &w, &h);

  const int textX = iconX + iconW + capW + 8;
  const int textY = y + 16;

  gfx->setCursor(textX, textY);
  gfx->print(batteryLabel);
}

// El firmware llama aqui cada minuto para actualizar la bateria.
// En el chat se redibuja la cabecera clara; en el resto, la capsula oscura.
void drawBatteryIndicator() {
  if (gfx == nullptr) {
    return;
  }

  if (uiChatHeaderVisible && uiMode == UI_MODE_CHAT) {
    const bool framed = uiBeginFrame();
    drawChatHeader();
    if (framed) {
      uiEndFrame(0, CHAT_AREA_TOP);
    }
  } else {
    drawBatteryPill();
  }
}

void drawCenteredLine(const String& text, int centerY, uint16_t color, int textSize) {
  gfx->setFont((const GFXfont *)nullptr);
  gfx->setTextSize(textSize);
  gfx->setTextColor(color);
  gfx->setTextWrap(false);
  uiNativeTextSize = textSize;
  uiNativeTextColor = color;

  int16_t x1, y1;
  uint16_t w, h;
  const String measurementText = asciiTextForNativeFont(text);
  gfx->getTextBounds(measurementText, 0, 0, &x1, &y1, &w, &h);

  int x = (gfx->width() - w) / 2;
  if (x < 28) {
    x = 28;
  }

  gfx->setCursor(x, centerY);
  printUiText(text);
}



void useDefaultTextStyle() {
  gfx->setFont((const GFXfont *)nullptr);
  gfx->setTextSize(1);
  gfx->setTextWrap(false);
  gfx->setTextColor(RGB565_WHITE);
  uiNativeTextSize = 1;
  uiNativeTextColor = RGB565_WHITE;
}

void useUiTextStyle(uint16_t color, int32_t bgColor) {
  gfx->setFont((const GFXfont *)nullptr);
  gfx->setTextSize(2);
  gfx->setTextWrap(false);
  if (bgColor >= 0) {
    gfx->setTextColor(color, (uint16_t)bgColor);
  } else {
    gfx->setTextColor(color);
  }
  uiNativeTextSize = 2;
  uiNativeTextColor = color;
}

void useChatTextStyle(uint16_t color, int32_t bgColor) {
  useUiTextStyle(color, bgColor);
  gfx->setTextSize(CHAT_TEXT_SIZE);
  uiNativeTextSize = CHAT_TEXT_SIZE;
}

int splitTextIntoLines(const String& msg, String lines[], int maxLines, int maxCharsPerLine) {
  int lineCount = 0;
  String current = "";
  String word = "";

  for (size_t i = 0; i < msg.length();) {
    const uint8_t c = (uint8_t)msg[i];

    if (c == ' ' || c == '\n') {
      while (utf8VisibleLength(word) > maxCharsPerLine && lineCount < maxLines) {
        if (current.length() > 0) {
          lines[lineCount++] = current;
          current = "";
          if (lineCount >= maxLines) {
            return lineCount;
          }
        }
        const int prefixLength = utf8SafePrefixLength(word, maxCharsPerLine);
        lines[lineCount++] = word.substring(0, prefixLength);
        word.remove(0, prefixLength);
      }

      if (current.length() == 0) {
        current = word;
      } else if ((utf8VisibleLength(current) + 1 + utf8VisibleLength(word)) <= maxCharsPerLine) {
        current += " " + word;
      } else {
        if (lineCount < maxLines) {
          lines[lineCount++] = current;
        }
        current = word;
      }
      word = "";

      if (c == '\n') {
        if (current.length() > 0 && lineCount < maxLines) {
          lines[lineCount++] = current;
          current = "";
        }
      }
      i++;
    } else {
      int characterLength = 1;
      if ((c & 0xE0) == 0xC0) {
        characterLength = 2;
      } else if ((c & 0xF0) == 0xE0) {
        characterLength = 3;
      } else if ((c & 0xF8) == 0xF0) {
        characterLength = 4;
      }

      if ((i + characterLength) > msg.length()) {
        characterLength = 1;
      }
      word += msg.substring(i, i + characterLength);
      i += characterLength;
    }
  }

  if (word.length() > 0) {
    while (word.length() > maxCharsPerLine && lineCount < maxLines) {
      if (current.length() > 0) {
        lines[lineCount++] = current;
        current = "";
        if (lineCount >= maxLines) {
          return lineCount;
        }
      }
      lines[lineCount++] = word.substring(0, maxCharsPerLine);
      word.remove(0, maxCharsPerLine);
    }

    if (current.length() == 0) {
      current = word;
    } else if ((int)(current.length() + 1 + word.length()) <= maxCharsPerLine) {
      current += " " + word;
    } else {
      if (lineCount < maxLines) {
        lines[lineCount++] = current;
      }
      current = word;
    }
  }

  if (current.length() > 0 && lineCount < maxLines) {
    lines[lineCount++] = current;
  }

  return lineCount;
}

void showMessage(const String& msg, uint16_t color, int textSize) {
  uiChatHeaderVisible = false;
  gfx->fillScreen(RGB565_BLACK);

  const int maxLines = 6;
  String lines[maxLines];
  const int maxCharsPerLine = (textSize >= 3) ? 12 : 18;
  const String safeMessage = sanitizeDisplayText(msg, true);
  const int lineCount = splitTextIntoLines(safeMessage, lines, maxLines, maxCharsPerLine);
  const int lineHeight = 22 * textSize;
  const int totalHeight = lineCount * lineHeight;
  int startY = (gfx->height() - totalHeight) / 2;

  if (startY < 50) {
    startY = 50;
  }

  for (int i = 0; i < lineCount; i++) {
    const int y = startY + i * lineHeight;
    drawCenteredLine(lines[i], y, color, textSize);
  }

  drawBatteryIndicator();
}

void addChatMessage(const String& text, bool fromUser) {
  String message = sanitizeDisplayText(text, true);
  message.trim();
  if (message.length() == 0) {
    return;
  }

  if (chatHistoryCount >= CHAT_HISTORY_MAX) {
    for (int i = 1; i < CHAT_HISTORY_MAX; i++) {
      chatHistory[i - 1] = chatHistory[i];
    }
    chatHistoryCount = CHAT_HISTORY_MAX - 1;
  }

  chatHistory[chatHistoryCount].text = message;
  chatHistory[chatHistoryCount].fromUser = fromUser;
  chatHistoryCount++;
  chatScrollOffset = 0;
  saveChatHistory();
}

String encodeChatText(const String& value) {
  String encoded = "";
  encoded.reserve(value.length() + 8);

  for (size_t i = 0; i < value.length(); i++) {
    const char c = value[i];
    if (c == '\\') {
      encoded += "\\\\";
    } else if (c == '\n') {
      encoded += "\\n";
    } else if (c == '\r') {
      encoded += "\\r";
    } else if (c == '\t') {
      encoded += "\\t";
    } else {
      encoded += c;
    }
  }

  return encoded;
}

String decodeChatText(const String& value) {
  String decoded = "";
  decoded.reserve(value.length());

  for (size_t i = 0; i < value.length(); i++) {
    const char c = value[i];
    if (c == '\\' && (i + 1) < value.length()) {
      const char next = value[i + 1];
      if (next == 'n') {
        decoded += '\n';
        i++;
        continue;
      }
      if (next == 'r') {
        decoded += '\r';
        i++;
        continue;
      }
      if (next == 't') {
        decoded += '\t';
        i++;
        continue;
      }
      if (next == '\\') {
        decoded += '\\';
        i++;
        continue;
      }
    }
    decoded += c;
  }

  return decoded;
}

void saveChatHistory() {
  String serialized = "";

  for (int i = 0; i < chatHistoryCount; i++) {
    serialized += (chatHistory[i].fromUser ? 'U' : 'A');
    serialized += '\t';
    serialized += encodeChatText(chatHistory[i].text);
    serialized += '\n';
  }

  preferences.begin(CHAT_PREF_NAMESPACE, false);
  preferences.putString(CHAT_PREF_KEY, serialized);
  preferences.end();
}

void loadChatHistory() {
  chatHistoryCount = 0;
  chatScrollOffset = 0;

  preferences.begin(CHAT_PREF_NAMESPACE, true);
  String serialized = preferences.getString(CHAT_PREF_KEY, "");
  preferences.end();

  if (serialized.length() == 0) {
    return;
  }

  int start = 0;
  while (start < serialized.length() && chatHistoryCount < CHAT_HISTORY_MAX) {
    int end = serialized.indexOf('\n', start);
    if (end < 0) {
      end = serialized.length();
    }

    String line = serialized.substring(start, end);
    if (line.length() >= 3 && line[1] == '\t') {
      chatHistory[chatHistoryCount].fromUser = (line[0] == 'U');
      chatHistory[chatHistoryCount].text = decodeChatText(line.substring(2));
      chatHistoryCount++;
    }

    start = end + 1;
  }
}

void clearChatHistory() {
  chatHistoryCount = 0;
  chatScrollOffset = 0;

  preferences.begin(CHAT_PREF_NAMESPACE, false);
  preferences.remove(CHAT_PREF_KEY);
  preferences.end();

  USBSerial.println("Historial de chat eliminado (la conversacion sigue abierta en Brain)");
  // Esto solo vacia los bocadillos del reloj: en Brain sigue el mismo agente
  // hasta que el usuario dice "salir". Se avisa para que no crea que ha
  // empezado de cero. La barra corta a kStatusBarMaxChars (25) letras, asi que
  // va la forma corta; que se ha borrado ya se ve porque desaparece el chat.
  setStatusMessage("Para cambiar di \"salir\"", RGB565_GREEN);
}

// ---------------------------------------------------------------------------
// Tarjetas (investigacion UX del reloj; docs/DECISIONS.md, "Tarjetas del reloj").
// El agente empieza la respuesta con [INFO], [ELIGE], [CONFIRMA], [OK] o [ERROR].
// Aqui se quita la etiqueta y la respuesta se pinta como tarjeta: banda de color
// con icono y palabra, para saber de reojo si es un borrador, si ya esta hecho o
// si hay que corregir algo. Sin etiqueta (o con una que no conocemos), burbuja de
// siempre: si el agente cambia, el reloj no se rompe.
// ---------------------------------------------------------------------------

enum ChatCardKind {
  CHAT_CARD_NONE = 0,
  CHAT_CARD_INFO,
  CHAT_CARD_CHOOSE,
  CHAT_CARD_CONFIRM,
  CHAT_CARD_OK,
  CHAT_CARD_ERROR,
};

static const int kChatCardBandHeight = 42;  // banda de color con la palabra
static const int kChatCardBorder = 3;        // borde del color de la tarjeta

static bool cardIsDigit(char c) {
  return c >= '0' && c <= '9';
}

// Tipo de tarjeta y texto sin la etiqueta. body puede ser nullptr.
ChatCardKind chatCardKindForText(const String& text, String* body) {
  static const char *const tags[] = {"[INFO]", "[ELIGE]", "[CONFIRMA]", "[OK]", "[ERROR]"};
  static const ChatCardKind kinds[] = {
    CHAT_CARD_INFO, CHAT_CARD_CHOOSE, CHAT_CARD_CONFIRM, CHAT_CARD_OK, CHAT_CARD_ERROR
  };
  String trimmed = text;
  trimmed.trim();
  for (int i = 0; i < 5; i++) {
    if (trimmed.startsWith(tags[i])) {
      if (body != nullptr) {
        String rest = trimmed.substring(strlen(tags[i]));
        rest.trim();
        *body = rest;
      }
      return kinds[i];
    }
  }
  if (body != nullptr) {
    *body = text;
  }
  return CHAT_CARD_NONE;
}

// «10000 kg» -> «10.000 kg»: las cifras de kilos se leen de un vistazo. Solo las
// que van seguidas de «kg», asi no se tocan numeros de pedido, granjas ni fechas.
String withThousandsDots(const String& text) {
  String out = "";
  out.reserve(text.length() + 8);
  size_t i = 0;
  while (i < text.length()) {
    const char c = text[i];
    const bool startsNumber = cardIsDigit(c) &&
      (i == 0 || !(cardIsDigit(text[i - 1]) || text[i - 1] == '.' || text[i - 1] == ','));
    if (!startsNumber) {
      out += c;
      i++;
      continue;
    }
    size_t end = i;
    while (end < text.length() && cardIsDigit(text[end])) {
      end++;
    }
    size_t after = end;
    while (after < text.length() && text[after] == ' ') {
      after++;
    }
    String unit = text.substring(after, after + 2);
    unit.toLowerCase();
    const String digits = text.substring(i, end);
    if (digits.length() >= 4 && unit == "kg") {
      const int len = digits.length();
      for (int k = 0; k < len; k++) {
        if (k > 0 && ((len - k) % 3) == 0) {
          out += '.';
        }
        out += digits[k];
      }
    } else {
      out += digits;
    }
    i = end;
  }
  return out;
}

// Texto que se ve en la burbuja (sin etiqueta y con puntos de miles en las respuestas).
String chatDisplayText(int messageIndex, ChatCardKind* kind) {
  const ChatMessage& message = chatHistory[messageIndex];
  if (message.fromUser) {
    if (kind != nullptr) {
      *kind = CHAT_CARD_NONE;
    }
    return message.text;
  }
  String body;
  const ChatCardKind found = chatCardKindForText(message.text, &body);
  if (kind != nullptr) {
    *kind = found;
  }
  return withThousandsDots(body);
}

uint16_t chatCardAccent(ChatCardKind kind) {
  switch (kind) {
    case CHAT_CARD_INFO: return uiLightBlue();
    case CHAT_CARD_CHOOSE:
    case CHAT_CARD_CONFIRM: return gfx->color565(255, 212, 0);  // amarillo #FFD400
    case CHAT_CARD_OK: return uiLightGreen();
    case CHAT_CARD_ERROR: return uiLightRed();
    default: return uiLightReplyBubble();
  }
}

uint16_t chatCardTint(ChatCardKind kind) {
  switch (kind) {
    case CHAT_CARD_INFO: return gfx->color565(224, 241, 249);
    case CHAT_CARD_CHOOSE:
    case CHAT_CARD_CONFIRM: return gfx->color565(255, 247, 214);
    case CHAT_CARD_OK: return gfx->color565(227, 245, 234);
    case CHAT_CARD_ERROR: return gfx->color565(253, 227, 227);
    default: return uiLightReplyBubble();
  }
}

// Letra de la banda: negra sobre amarillo, blanca sobre azul, verde y rojo.
uint16_t chatCardBandInk(ChatCardKind kind) {
  return (kind == CHAT_CARD_CHOOSE || kind == CHAT_CARD_CONFIRM) ? uiLightInk() : uiLightBackground();
}

String chatCardLabel(ChatCardKind kind) {
  switch (kind) {
    case CHAT_CARD_INFO: return "INFO";
    case CHAT_CARD_CHOOSE: return "ELIGE";
    case CHAT_CARD_CONFIRM: return "BORRADOR";
    case CHAT_CARD_OK: return "HECHO";
    case CHAT_CARD_ERROR: return "REVISA";
    default: return "";
  }
}

int chatMaxCharsPerLine() {
  const int characterWidth = 6 * CHAT_TEXT_SIZE;
  const int maxBubbleWidth = (gfx->width() * kChatBubbleMaxWidthPercent) / 100;
  const int contentWidth = max(1, maxBubbleWidth - (CHAT_BUBBLE_TEXT_PADDING_X * 2));
  const int widthLimitedCharacters = max(1, contentWidth / characterWidth);
  return min(CHAT_BUBBLE_MAX_CHARS, widthLimitedCharacters);
}

int chatBubbleHeightForMessage(int messageIndex) {
  if (messageIndex < 0 || messageIndex >= chatHistoryCount) {
    return 0;
  }

  ChatCardKind kind = CHAT_CARD_NONE;
  const String text = chatDisplayText(messageIndex, &kind);
  String lines[CHAT_SPLIT_MAX_LINES];
  const int lineCount = splitTextIntoLines(text, lines, CHAT_SPLIT_MAX_LINES, chatMaxCharsPerLine());
  if (lineCount <= 0) {
    return kind == CHAT_CARD_NONE ? 0 : kChatCardBandHeight + kChatCardBorder;
  }

  const int band = (kind == CHAT_CARD_NONE) ? 0 : kChatCardBandHeight;
  return band + (lineCount * CHAT_LINE_HEIGHT) + CHAT_BUBBLE_PADDING_Y;
}

int chatBubbleWidthForLines(const String lines[], int lineCount) {
  int longestLine = 0;
  for (int index = 0; index < lineCount; index++) {
    longestLine = max(longestLine, utf8VisibleLength(lines[index]));
  }

  const int contentWidth = longestLine * 6 * CHAT_TEXT_SIZE;
  const int maxBubbleWidth = (gfx->width() * kChatBubbleMaxWidthPercent) / 100;
  const int minBubbleWidth = min(kChatBubbleMinWidth, maxBubbleWidth);
  const int paddedWidth = contentWidth + (CHAT_BUBBLE_TEXT_PADDING_X * 2);
  return constrain(paddedWidth, minBubbleWidth, maxBubbleWidth);
}

void fillChatBubbleClipped(
  int bubbleX,
  int bubbleY,
  int bubbleWidth,
  int bubbleBottom,
  int visibleTop,
  int visibleBottom,
  int cornerRadius,
  uint16_t color
) {
  const bool topVisible = (bubbleY >= visibleTop);
  const bool bottomVisible = (bubbleBottom <= visibleBottom);
  const int visibleHeight = visibleBottom - visibleTop;

  if (visibleHeight <= cornerRadius * 2) {
    const int visibleRadius = min(cornerRadius, visibleHeight / 2);
    gfx->fillRoundRect(bubbleX, visibleTop, bubbleWidth, visibleHeight, visibleRadius, color);
    return;
  }

  if (topVisible && bottomVisible) {
    gfx->fillRoundRect(bubbleX, bubbleY, bubbleWidth, bubbleBottom - bubbleY, cornerRadius, color);
    return;
  }

  if (!topVisible && !bottomVisible) {
    gfx->fillRect(bubbleX, visibleTop, bubbleWidth, visibleBottom - visibleTop, color);
    return;
  }

  if (bottomVisible) {
    const int roundedBottomTop = bubbleBottom - (cornerRadius * 2);
    const int bodyBottom = bubbleBottom - cornerRadius;
    if (bodyBottom > visibleTop) {
      gfx->fillRect(bubbleX, visibleTop, bubbleWidth, bodyBottom - visibleTop, color);
    }
    gfx->fillRoundRect(bubbleX, roundedBottomTop, bubbleWidth, cornerRadius * 2, cornerRadius, color);
    return;
  }

  const int bodyTop = bubbleY + cornerRadius;
  gfx->fillRoundRect(bubbleX, bubbleY, bubbleWidth, cornerRadius * 2, cornerRadius, color);
  if (visibleBottom > bodyTop) {
    gfx->fillRect(bubbleX, bodyTop, bubbleWidth, visibleBottom - bodyTop, color);
  }
}

int totalChatContentHeight() {
  int totalHeight = 0;
  for (int index = 0; index < chatHistoryCount; index++) {
    const int bubbleHeight = chatBubbleHeightForMessage(index);
    if (bubbleHeight <= 0) {
      continue;
    }

    if (totalHeight > 0) {
      totalHeight += kChatBubbleGap;
    }
    totalHeight += bubbleHeight;
  }
  return totalHeight;
}

int maxChatScrollOffset() {
  const int visibleHeight = (gfx->height() - CHAT_AREA_BOTTOM_MARGIN) - CHAT_AREA_TOP;
  return max(0, totalChatContentHeight() - visibleHeight);
}

void clampChatScrollOffset() {
  const int maxOffset = maxChatScrollOffset();
  if (chatScrollOffset < 0) {
    chatScrollOffset = 0;
  } else if (chatScrollOffset > maxOffset) {
    chatScrollOffset = maxOffset;
  }
}

void scrollChatHistoryPage() {
  scrollChatBy(CHAT_SCROLL_STEP_PX);
}

// ---------------------------------------------------------------------------
// Scroll fluido del chat, como en WhatsApp.
// El codigo del tactil (watch_hardware.cpp, que no se toca) llama a
// scrollChatBy() cuando el dedo se ha movido unos 34 px. Antes eso movia el
// chat una linea y esperaba 0,22 s. Ahora, si el dedo sigue en la pantalla,
// el chat lo sigue pixel a pixel hasta que se suelta, y despues sigue
// deslizandose con inercia y se va frenando poco a poco. Si se vuelve a tocar
// mientras se desliza, se para y vuelve a seguir al dedo.
// ---------------------------------------------------------------------------
static bool uiDragActive = false;        // true mientras el dedo arrastra el chat
static int uiFlushTop = 0;               // filas que se mandan a la pantalla
static int uiFlushRows = -1;             // -1 = la pantalla entera

static const uint32_t kDragPollMs = 12;          // cada cuanto se lee el dedo
static const float kFlingFrictionMs = 325.0f;    // cuanto dura la inercia (mas = llega mas lejos)
static const float kFlingMinSpeed = 0.04f;       // px/ms: por debajo se para
static const float kFlingMaxSpeed = 4.0f;        // px/ms: tope para un golpe muy fuerte
static const uint32_t kFlingStaleMs = 80;        // si el dedo estaba quieto al soltar, sin inercia

// Redibuja solo la zona de los mensajes: la cabecera y la barra no cambian
// mientras se arrastra, y asi cada fotograma tarda menos en llegar a la pantalla.
static void renderChatScrollFrame() {
  uiFlushTop = CHAT_AREA_TOP;
  uiFlushRows = gfx->height() - CHAT_AREA_BOTTOM_MARGIN - CHAT_AREA_TOP;
  renderChatScreen();
  uiFlushTop = 0;
  uiFlushRows = -1;
}

// Barrita gris a la derecha que dice por donde vas del historial.
static void drawChatScrollIndicator() {
  if (!uiDragActive && chatScrollOffset <= 0) {
    return;
  }
  const int viewportTop = CHAT_AREA_TOP;
  const int viewportBottom = gfx->height() - CHAT_AREA_BOTTOM_MARGIN;
  const int visibleHeight = viewportBottom - viewportTop;
  const int totalHeight = totalChatContentHeight();
  if (totalHeight <= visibleHeight) {
    return;
  }
  const int maxOffset = totalHeight - visibleHeight;
  const int trackTop = viewportTop + 6;
  const int trackHeight = visibleHeight - 12;
  const int thumbHeight = max(36, (trackHeight * visibleHeight) / totalHeight);
  const int offset = constrain(chatScrollOffset, 0, maxOffset);
  // offset 0 = lo mas reciente, abajo del todo.
  const int thumbY = trackTop + (trackHeight - thumbHeight) - (int)(((long)(trackHeight - thumbHeight) * offset) / maxOffset);
  fillRoundRectSafe(gfx->width() - 8, thumbY, 5, thumbHeight, 2, gfx->color565(170, 174, 178));
}

// Sigue al dedo y luego hace la inercia. Devuelve cuanto se ha movido en total.
static int dragChatWithFinger(int firstY) {
  uiDragActive = true;
  const int startOffset = chatScrollOffset;
  const int maxOffset = maxChatScrollOffset();

  int anchorOffset = chatScrollOffset;
  int anchorY = (int)lastTouchY;   // donde empezo el gesto (lo guarda el codigo del tactil)
  int fingerY = firstY;
  int lastDrawnOffset = -1;
  uint32_t frames = 0;
  uint32_t drawMsTotal = 0;

  while (true) {
    // 1) El dedo esta en la pantalla: el chat lo sigue.
    float velocity = 0.0f;                 // px/ms, positivo = hacia mensajes antiguos
    int previousY = fingerY;
    uint32_t previousMs = millis();
    uint32_t lastMoveMs = previousMs;
    int failedReads = 0;

    while (true) {
      const int target = constrain(anchorOffset + (fingerY - anchorY), 0, maxOffset);
      if (target != lastDrawnOffset) {
        chatScrollOffset = target;
        const uint32_t drawStart = millis();
        renderChatScrollFrame();
        drawMsTotal += millis() - drawStart;
        frames++;
        lastDrawnOffset = target;
      }

      delay(kDragPollMs);
      TouchPoint point;
      if (!readTouchPoint(point)) {
        if (++failedReads > 5) {
          break;
        }
        continue;
      }
      failedReads = 0;
      if (!point.touched) {
        break;
      }
      markUserInteraction();

      const uint32_t now = millis();
      const int y = (int)point.y;
      const uint32_t elapsed = now - previousMs;
      if (elapsed > 0) {
        const float instant = (float)(y - previousY) / (float)elapsed;
        velocity = (0.6f * instant) + (0.4f * velocity);
        if (y != previousY) {
          lastMoveMs = now;
        }
        previousY = y;
        previousMs = now;
      }
      fingerY = y;
    }

    // 2) Se ha soltado: inercia, frenando poco a poco.
    if ((millis() - lastMoveMs) > kFlingStaleMs) {
      velocity = 0.0f;
    }
    velocity = constrain(velocity, -kFlingMaxSpeed, kFlingMaxSpeed);

    float position = (float)chatScrollOffset;
    uint32_t lastFrameMs = millis();
    bool touchedAgain = false;
    while (fabsf(velocity) > kFlingMinSpeed) {
      const uint32_t now = millis();
      const float dt = (float)(now - lastFrameMs);
      lastFrameMs = now;
      position += velocity * dt;
      velocity *= expf(-dt / kFlingFrictionMs);

      if (position <= 0.0f || position >= (float)maxOffset) {
        position = constrain(position, 0.0f, (float)maxOffset);
        velocity = 0.0f;
      }
      const int target = (int)lroundf(position);
      if (target != lastDrawnOffset) {
        chatScrollOffset = target;
        const uint32_t drawStart = millis();
        renderChatScrollFrame();
        drawMsTotal += millis() - drawStart;
        frames++;
        lastDrawnOffset = target;
      } else {
        delay(4);
      }

      // Un toque durante la inercia la para y vuelve a seguir al dedo.
      TouchPoint point;
      if (readTouchPoint(point) && point.touched) {
        markUserInteraction();
        touchedAgain = true;
        anchorOffset = chatScrollOffset;
        anchorY = (int)point.y;
        fingerY = (int)point.y;
        break;
      }
    }

    if (!touchedAgain) {
      break;
    }
  }

  uiDragActive = false;
  if (frames > 0) {
    USBSerial.printf("Scroll: %lu fotogramas, %lu ms de media\n",
                     (unsigned long)frames, (unsigned long)(drawMsTotal / frames));
  }
  return chatScrollOffset - startOffset;
}

void scrollChatBy(int delta) {
  if (chatHistoryCount <= 0) {
    setStatusMessage("No hay historial", RGB565_YELLOW);
    return;
  }

  // Si el dedo sigue en la pantalla, scroll fluido.
  if (!uiDragActive && uiMode == UI_MODE_CHAT && !screenLocked) {
    TouchPoint point;
    if (readTouchPoint(point) && point.touched) {
      const int moved = dragChatWithFinger((int)point.y);
      if (chatScrollOffset == 0) {
        setStatusMessage("Chat actual", RGB565_GREEN);
      } else if (moved == 0) {
        setStatusMessage("Fin historial", RGB565_YELLOW);
      } else if (moved > 0) {
        setStatusMessage("Historial anterior", RGB565_CYAN);
      } else {
        setStatusMessage("Historial reciente", RGB565_CYAN);
      }
      return;
    }
  }

  const int previousOffset = chatScrollOffset;
  chatScrollOffset += delta;
  clampChatScrollOffset();

  if (chatScrollOffset == previousOffset) {
    if (chatScrollOffset == 0) {
      setStatusMessage("Chat actual", RGB565_GREEN);
    } else {
      setStatusMessage("Fin historial", RGB565_YELLOW);
    }
    return;
  }

  if (chatScrollOffset == 0) {
    setStatusMessage("Chat actual", RGB565_GREEN);
  } else if (delta > 0) {
    setStatusMessage("Historial anterior", RGB565_CYAN);
  } else {
    setStatusMessage("Historial reciente", RGB565_CYAN);
  }
}

// Barra de abajo: una pastilla del color del estado, con icono y texto corto.
void drawStatusBar() {
  const UiStatusKind kind = currentStatusKind();
  const uint16_t accent = uiStatusAccent(kind);
  const uint16_t tint = uiStatusTint(kind);
  const uint16_t iconInk = uiLightBackground();

  const int barX = 20;
  const int barWidth = gfx->width() - 40;
  const int barHeight = 46;
  const int barY = gfx->height() - CHAT_AREA_BOTTOM_MARGIN + 8;
  fillBorderedRoundRect(barX, barY, barWidth, barHeight, 12, tint, accent);

  const int iconX = barX + 30;
  const int iconY = barY + (barHeight / 2);
  gfx->fillCircle(iconX, iconY, 15, accent);
  switch (kind) {
    case UI_STATUS_RECORDING:
      gfx->fillCircle(iconX, iconY, 7, iconInk);
      break;
    case UI_STATUS_THINKING:
      gfx->fillCircle(iconX - 7, iconY, 3, iconInk);
      gfx->fillCircle(iconX, iconY, 3, iconInk);
      gfx->fillCircle(iconX + 7, iconY, 3, iconInk);
      break;
    case UI_STATUS_SPEAKING:
    case UI_STATUS_INFO:
      drawSpeakerIcon(iconX + 1, iconY, iconInk);
      break;
    case UI_STATUS_ERROR:
    case UI_STATUS_WARNING:
      drawExclamationIcon(iconX, iconY, 18, iconInk);
      break;
    case UI_STATUS_REMINDER:
      drawSmallBellIcon(iconX, iconY, iconInk);
      break;
    default:
      drawSmallMicIcon(iconX, iconY + 1, iconInk);
      break;
  }

  useUiTextStyle(uiLightInk(), -1);
  gfx->setCursor(barX + 56, barY + 16);
  printUiText(statusBarLabel(kind));
}

// Recordatorio a pantalla completa: hora grande, texto centrado y boton PWR.
void drawReminderOverlay() {
  if (!reminderOverlay.visible || gfx == nullptr) {
    return;
  }

  const int panelX = 16;
  const int panelY = CHAT_AREA_TOP + 8;
  const int panelWidth = gfx->width() - (panelX * 2);
  const int panelHeight = (gfx->height() - CHAT_AREA_BOTTOM_MARGIN) - 6 - panelY;
  const int cx = gfx->width() / 2;
  const uint16_t ink = uiLightInk();

  fillBorderedRoundRect(panelX, panelY, panelWidth, panelHeight, 14, uiStatusTint(UI_STATUS_REMINDER), uiLightReminder());
  drawBellIcon(cx, panelY + 40, uiLightReminder());
  drawCenteredUiText("RECORDATORIO", panelY + 74, 2, gfx->color565(138, 98, 0));

  // showReminderOverlay ya guarda la fecha como "dd-mm-aaaa hh:mm": se parte en hora y fecha.
  String schedule = reminderOverlay.scheduledAt;
  schedule.trim();
  if (schedule.length() >= 16 && schedule.charAt(2) == '-' && schedule.charAt(10) == ' ') {
    drawCenteredUiText(schedule.substring(11, 16), panelY + 100, 6, ink);
    drawCenteredUiText(schedule.substring(0, 10), panelY + 158, 2, uiLightMuted());
  } else if (schedule.length() > 0) {
    drawCenteredUiText(trimmedServerMessage(schedule, 18), panelY + 120, 3, ink);
  }

  gfx->fillRect(panelX + 24, panelY + 186, panelWidth - 48, 1, gfx->color565(230, 211, 154));

  const int maxTextLines = 3;
  String lines[maxTextLines];
  const int lineCount = splitTextIntoLines(reminderOverlay.text, lines, maxTextLines, 18);
  if (lineCount > 0) {
    for (int i = 0; i < lineCount; i++) {
      drawCenteredUiText(lines[i], panelY + 202 + (i * 30), 3, ink);
    }
  } else {
    drawCenteredUiText("Alarma", panelY + 232, 3, ink);
  }

  fillRoundRectSafe(cx - 145, panelY + 294, 290, 50, 12, gfx->color565(240, 180, 0));
  drawCenteredUiText("PWR: cerrar", panelY + 309, 3, ink);
}

void updateIdleClockDisplay() {
  if (screenLocked || appState != STATE_IDLE || statusText.length() > 0) {
    return;
  }

  const time_t now = time(nullptr);
  if (now < 1700000000) {
    return;
  }

  struct tm timeInfo;
  localtime_r(&now, &timeInfo);
  if (timeInfo.tm_min == lastRenderedClockMinute) {
    return;
  }

  lastRenderedClockMinute = timeInfo.tm_min;
  renderChatScreen();
}

bool isAsciiDigit(uint8_t c) {
  return c >= '0' && c <= '9';
}

// Escribe una linea de burbuja. Si highlightNumbers es true, las cifras
// (kilos, silos, granjas, fechas como 02/12) llevan un fondo amarillo de
// rotulador para comprobarlas de un vistazo antes de confirmar el pedido.
void printChatLine(const String& line, int x, int y, bool highlightNumbers) {
  const uint16_t ink = uiLightInk();
  useChatTextStyle(ink, -1);
  gfx->setCursor(x, y);

  if (!highlightNumbers) {
    printUiText(line);
    return;
  }

  const int charWidth = 6 * CHAT_TEXT_SIZE;
  const int glyphHeight = 8 * CHAT_TEXT_SIZE;
  size_t index = 0;
  while (index < line.length()) {
    const size_t start = index;
    if (isAsciiDigit((uint8_t)line[index])) {
      // Una cifra sigue mientras haya digitos o separadores entre digitos: 12000, 02/12, 9:30.
      size_t end = index + 1;
      while (end < line.length()) {
        const uint8_t c = (uint8_t)line[end];
        if (isAsciiDigit(c)) {
          end++;
          continue;
        }
        if ((c == '/' || c == ':' || c == '.' || c == ',') &&
            (end + 1) < line.length() && isAsciiDigit((uint8_t)line[end + 1])) {
          end += 2;
          continue;
        }
        break;
      }
      const String number = line.substring(start, end);
      const int cursorX = gfx->getCursorX();
      const int cursorY = gfx->getCursorY();
      gfx->fillRect(cursorX - 3, cursorY - 3, (number.length() * charWidth) + 3, glyphHeight + 3, uiLightNumberMark());
      useChatTextStyle(ink, -1);
      gfx->setCursor(cursorX, cursorY);
      printUiText(number);
      index = end;
    } else {
      size_t end = index;
      while (end < line.length() && !isAsciiDigit((uint8_t)line[end])) {
        end++;
      }
      printUiText(line.substring(start, end));
      index = end;
    }
  }
}

// Icono de la banda: circulo con i, ?, una marca de hecho o una X.
void drawChatCardIcon(ChatCardKind kind, int cx, int cy, uint16_t circle, uint16_t glyph) {
  gfx->fillCircle(cx, cy, 13, circle);
  switch (kind) {
    case CHAT_CARD_INFO:
      gfx->fillRect(cx - 2, cy - 2, 5, 10, glyph);
      gfx->fillRect(cx - 2, cy - 8, 5, 4, glyph);
      break;
    case CHAT_CARD_OK:
      for (int t = -2; t <= 2; t++) {
        gfx->drawLine(cx - 7, cy + t, cx - 2, cy + 5 + t, glyph);
        gfx->drawLine(cx - 2, cy + 5 + t, cx + 7, cy - 5 + t, glyph);
      }
      break;
    case CHAT_CARD_ERROR:
      for (int t = -2; t <= 2; t++) {
        gfx->drawLine(cx - 6 + t, cy - 6, cx + 6 + t, cy + 6, glyph);
        gfx->drawLine(cx + 6 + t, cy - 6, cx - 6 + t, cy + 6, glyph);
      }
      break;
    default:  // ELIGE y CONFIRMA: interrogacion
      gfx->setFont((const GFXfont *)nullptr);
      gfx->setTextSize(3);
      gfx->setTextColor(glyph);
      gfx->setCursor(cx - 8, cy - 10);
      gfx->print("?");
      break;
  }
}

void drawChatCard(
  ChatCardKind kind,
  const String lines[],
  int lineCount,
  int cardX,
  int cardY,
  int cardWidth,
  int cardBottom,
  int visibleTop,
  int visibleBottom
) {
  const uint16_t accent = chatCardAccent(kind);
  const uint16_t tint = chatCardTint(kind);
  const uint16_t bandInk = chatCardBandInk(kind);

  // Fondo del color de la tarjeta (sera el borde y la banda) y encima el interior suave.
  fillChatBubbleClipped(cardX, cardY, cardWidth, cardBottom, visibleTop, visibleBottom, 8, accent);
  const int innerTop = cardY + kChatCardBandHeight;
  const int innerBottom = cardBottom - kChatCardBorder;
  const int innerVisibleTop = max(innerTop, visibleTop);
  const int innerVisibleBottom = min(innerBottom, visibleBottom);
  if (innerVisibleBottom > innerVisibleTop) {
    fillChatBubbleClipped(
      cardX + kChatCardBorder, innerTop, cardWidth - (kChatCardBorder * 2), innerBottom,
      innerVisibleTop, innerVisibleBottom, 5, tint
    );
  }

  // Banda: icono + palabra (INFO, ELIGE, BORRADOR, HECHO, REVISA). La cabecera y la
  // barra de abajo se pintan despues y recortan lo que asome al hacer scroll.
  const int bandCenterY = cardY + (kChatCardBandHeight / 2);
  drawChatCardIcon(kind, cardX + 26, bandCenterY, bandInk, accent);
  useUiTextStyle(bandInk, -1);
  gfx->setTextSize(3);
  uiNativeTextSize = 3;
  uiNativeTextColor = bandInk;
  gfx->setCursor(cardX + 50, bandCenterY - 11);
  printUiText(chatCardLabel(kind));

  for (int lineIndex = 0; lineIndex < lineCount; lineIndex++) {
    const int textX = cardX + CHAT_BUBBLE_TEXT_PADDING_X;
    const int textY = innerTop + kChatTextTop + (lineIndex * CHAT_LINE_HEIGHT);
    const int textBottom = textY + (8 * CHAT_TEXT_SIZE);
    if (textBottom > visibleTop && textY < visibleBottom) {
      printChatLine(lines[lineIndex], textX, textY, true);
    }
  }
}

void drawChatMessages() {
  const int viewportTop = CHAT_AREA_TOP;
  const int viewportBottom = gfx->height() - CHAT_AREA_BOTTOM_MARGIN;
  const int maxCharsPerLine = chatMaxCharsPerLine();
  int cursorBottom = viewportBottom + chatScrollOffset;

  for (int index = chatHistoryCount - 1; index >= 0; index--) {
    ChatCardKind cardKind = CHAT_CARD_NONE;
    const String text = chatDisplayText(index, &cardKind);
    String lines[CHAT_SPLIT_MAX_LINES];
    const int lineCount = splitTextIntoLines(text, lines, CHAT_SPLIT_MAX_LINES, maxCharsPerLine);
    if (lineCount <= 0 && cardKind == CHAT_CARD_NONE) {
      continue;
    }

    const bool isCard = (cardKind != CHAT_CARD_NONE);
    // Las tarjetas van a todo el ancho: se leen igual sea cual sea el texto.
    const int bubbleWidth = isCard
      ? (gfx->width() * kChatBubbleMaxWidthPercent) / 100
      : chatBubbleWidthForLines(lines, lineCount);
    const bool fromUser = chatHistory[index].fromUser;
    const int bubbleX = fromUser
      ? gfx->width() - CHAT_BUBBLE_SIDE_MARGIN - bubbleWidth
      : CHAT_BUBBLE_SIDE_MARGIN;
    const int bubbleHeight = chatBubbleHeightForMessage(index);
    const int bubbleY = cursorBottom - bubbleHeight;
    const int bubbleBottom = cursorBottom;

    if (bubbleBottom < viewportTop) {
      break;
    }

    if (bubbleY > viewportBottom) {
      cursorBottom = bubbleY - kChatBubbleGap;
      continue;
    }

    const int visibleTop = max(bubbleY, viewportTop);
    const int visibleBottom = min(bubbleBottom, viewportBottom);

    if (isCard) {
      drawChatCard(cardKind, lines, lineCount, bubbleX, bubbleY, bubbleWidth, bubbleBottom,
                   visibleTop, visibleBottom);
      cursorBottom = bubbleY - kChatBubbleGap;
      continue;
    }

    const uint16_t bubbleColor = fromUser ? uiLightUserBubble() : uiLightReplyBubble();
    // A 2 px radius avoids the visibly stepped rings that large rounded
    // rectangles produce on this display, while keeping the bubble softened.
    const int cornerRadius = 2;

    fillChatBubbleClipped(
      bubbleX,
      bubbleY,
      bubbleWidth,
      bubbleBottom,
      visibleTop,
      visibleBottom,
      cornerRadius,
      bubbleColor
    );
    for (int lineIndex = 0; lineIndex < lineCount; lineIndex++) {
      const int textX = bubbleX + CHAT_BUBBLE_TEXT_PADDING_X;
      const int textY = bubbleY + kChatTextTop + (lineIndex * CHAT_LINE_HEIGHT);
      const int textBottom = textY + (8 * CHAT_TEXT_SIZE);
      // Las lineas a medias tambien se pintan: la cabecera y la barra de
      // abajo se dibujan encima y las recortan, asi el scroll no da saltos.
      if (textBottom > viewportTop && textY < viewportBottom) {
        printChatLine(lines[lineIndex], textX, textY, !fromUser);
      }
    }

    cursorBottom = bubbleY - kChatBubbleGap;
  }
}

void renderChatScreen() {
  if (screenLocked || uiMode != UI_MODE_CHAT) {
    return;
  }
  const UiStatusKind kind = currentStatusKind();
  const bool framed = uiBeginFrame();

  gfx->fillScreen(uiLightBackground());
  drawChatBackdrop();

  // Parte central: segun lo que este pasando, una pantalla grande o el chat.
  if (kind == UI_STATUS_RECORDING) {
    drawRecordingPanel();
  } else if (kind == UI_STATUS_THINKING) {
    drawThinkingPanel();
  } else if (chatHistoryCount == 0 && kind != UI_STATUS_ERROR && kind != UI_STATUS_REMINDER) {
    drawWelcomePanel();
  } else {
    drawChatMessages();
    drawChatScrollIndicator();
    if (kind == UI_STATUS_ERROR) {
      drawErrorCard();
    }
  }

  // Cabecera y barra se pintan encima para recortar las burbujas que asoman.
  gfx->fillRect(0, gfx->height() - CHAT_AREA_BOTTOM_MARGIN, gfx->width(), CHAT_AREA_BOTTOM_MARGIN, uiLightBackground());
  uiChatHeaderVisible = true;
  drawChatHeader();
  drawStatusBar();
  drawReminderOverlay();

  if (framed) {
    if (uiFlushRows > 0) {
      uiEndFrame(uiFlushTop, uiFlushRows);
    } else {
      uiEndFrame(0, gfx->height());
    }
  }
}

void setStatusMessage(const String& text, uint16_t color) {
  statusText = sanitizeDisplayText(text, false);
  statusColor = color;
  if (uiMode == UI_MODE_CHAT) {
    renderChatScreen();
  }
}

void showIdlePrompt() {
  statusText = "";
  statusColor = RGB565_CYAN;
  lastRenderedClockMinute = -1;
  renderChatScreen();
  return;
}

String maskedPassword(const String& value) {
  String masked = "";
  masked.reserve(value.length());
  for (size_t i = 0; i < value.length(); i++) {
    masked += '*';
  }
  return masked;
}

void loadWiFiCredentials() {
  const String firmwareSignature = ESP.getSketchMD5();

  preferences.begin(WIFI_PREF_NAMESPACE, false);
  const String savedFirmwareSignature = preferences.getString(WIFI_PREF_FIRMWARE_KEY, "");
  if (firmwareSignature.length() > 0 && firmwareSignature != savedFirmwareSignature) {
    // A newly uploaded sketch must use the Wi-Fi values compiled into it.
    preferences.putString(WIFI_PREF_SSID_KEY, DEFAULT_WIFI_SSID);
    preferences.putString(WIFI_PREF_PASS_KEY, DEFAULT_WIFI_PASS);
    preferences.putString(WIFI_PREF_FIRMWARE_KEY, firmwareSignature);
    USBSerial.println("Firmware nuevo: WiFi actualizada desde el sketch");
  }

  configuredWifiSsid = preferences.getString(WIFI_PREF_SSID_KEY, "");
  configuredWifiPass = preferences.getString(WIFI_PREF_PASS_KEY, "");
  preferences.end();

  configuredWifiSsid.trim();

  if (configuredWifiSsid.length() == 0) {
    configuredWifiSsid = DEFAULT_WIFI_SSID;
    configuredWifiPass = DEFAULT_WIFI_PASS;
  }
}

void saveWiFiCredentials(const String& ssid, const String& password) {
  configuredWifiSsid = ssid;
  configuredWifiPass = password;
  preferences.begin(WIFI_PREF_NAMESPACE, false);
  preferences.putString(WIFI_PREF_SSID_KEY, configuredWifiSsid);
  preferences.putString(WIFI_PREF_PASS_KEY, configuredWifiPass);
  preferences.end();
}

void scanWiFiNetworks() {
  wifiNetworkCount = 0;
  WiFi.mode(WIFI_STA);
  WiFi.disconnect(false, false);
  delay(60);

  wifiStatusMessage = "Escaneando WiFi...";
  const int found = WiFi.scanNetworks(false, true);
  USBSerial.print("WiFi scan found: ");
  USBSerial.println(found);

  for (int i = 0; i < found && wifiNetworkCount < WIFI_SCAN_MAX_RESULTS; i++) {
    const String ssid = WiFi.SSID(i);
    if (ssid.length() == 0) {
      continue;
    }

    bool duplicate = false;
    for (int j = 0; j < wifiNetworkCount; j++) {
      if (wifiNetworkSsids[j] == ssid) {
        duplicate = true;
        break;
      }
    }
    if (duplicate) {
      continue;
    }

    wifiNetworkSsids[wifiNetworkCount] = ssid;
    wifiNetworkRssi[wifiNetworkCount] = WiFi.RSSI(i);
    wifiNetworkCount++;
  }
  WiFi.scanDelete();

  wifiSelectedNetworkIndex = -1;
  for (int i = 0; i < wifiNetworkCount; i++) {
    if (wifiNetworkSsids[i] == configuredWifiSsid) {
      wifiSelectedNetworkIndex = i;
      break;
    }
  }
  wifiStatusMessage = (wifiNetworkCount > 0) ? "Toca una red" : "Sin redes";
}

void renderWiFiSelectionScreen() {
  uiChatHeaderVisible = false;
  gfx->fillScreen(uiColorBackground());
  gfx->fillRect(0, 0, gfx->width(), CHAT_AREA_TOP, uiColorHeader());
  drawBatteryIndicator();
  useDefaultTextStyle();
  gfx->setTextSize(2);
  gfx->setTextColor(RGB565_CYAN);
  gfx->setCursor(12, 34);
  gfx->print("WiFi / ");
  gfx->print(DEVICE_ID);

  gfx->setTextSize(3);
  gfx->setTextColor(RGB565_WHITE);
  gfx->setCursor(14, 64);
  gfx->print("Selecciona WiFi");

  for (int i = 0; i < wifiNetworkCount; i++) {
    const int y = WIFI_LIST_TOP + (i * WIFI_LIST_ROW_HEIGHT);
    const bool selected = (i == wifiSelectedNetworkIndex);
    const uint16_t fill = selected ? uiColorReplyBubble() : uiColorPanel();
    gfx->fillRoundRect(12, y, gfx->width() - 24, WIFI_LIST_ROW_HEIGHT - 4, 8, fill);
    gfx->drawRoundRect(12, y, gfx->width() - 24, WIFI_LIST_ROW_HEIGHT - 4, 8, RGB565_WHITE);
    useDefaultTextStyle();
    gfx->setTextSize(2);
    gfx->setTextColor(RGB565_WHITE, fill);
    gfx->setCursor(22, y + 22);
    gfx->print(asciiTextForNativeFont(trimmedServerMessage(wifiNetworkSsids[i], 20)));
    gfx->setCursor(gfx->width() - 82, y + 22);
    gfx->print(String(wifiNetworkRssi[i]));
    gfx->print(" dBm");
  }

  const int barY = gfx->height() - WIFI_ACTION_BAR_HEIGHT;
  gfx->fillRect(0, barY, gfx->width(), WIFI_ACTION_BAR_HEIGHT, uiColorHeader());
  gfx->drawFastHLine(0, barY, gfx->width(), uiColorPanel());

  const int buttonWidth = (gfx->width() - 30) / 2;
  gfx->fillRoundRect(10, barY + 8, buttonWidth, 36, 8, uiColorPanel());
  gfx->drawRoundRect(10, barY + 8, buttonWidth, 36, 8, RGB565_CYAN);
  gfx->fillRoundRect(20 + buttonWidth, barY + 8, buttonWidth, 36, 8, uiColorPanel());
  gfx->drawRoundRect(20 + buttonWidth, barY + 8, buttonWidth, 36, 8, RGB565_GREEN);

  useDefaultTextStyle();
  gfx->setTextSize(2);
  gfx->setTextColor(RGB565_CYAN);
  gfx->setCursor(26, barY + 31);
  gfx->print("Reescanear");
  gfx->setTextColor(RGB565_GREEN);
  gfx->setCursor(30 + buttonWidth, barY + 31);
  if (configuredWifiSsid.length() > 0) {
    gfx->print("Usar guardada");
  } else {
    gfx->print("Sin guardada");
  }

  gfx->setTextColor(RGB565_YELLOW);
  gfx->setCursor(14, barY - 10);
  gfx->print(asciiTextForNativeFont(trimmedServerMessage(wifiStatusMessage, 28)));
}

String wifiKeyboardRowText(int rowIndex) {
  if (wifiKeyboardSymbols) {
    switch (rowIndex) {
      case 0: return "1234567890";
      case 1: return "!@#$%^&*()";
      case 2: return "-_=+[]{}\\";
      default: return "/?.,:;<>|";
    }
  }

  switch (rowIndex) {
    case 0: return "1234567890";
    case 1: return wifiKeyboardUppercase ? "QWERTYUIOP" : "qwertyuiop";
    case 2: return wifiKeyboardUppercase ? "ASDFGHJKL" : "asdfghjkl";
    default: return wifiKeyboardUppercase ? "ZXCVBNM.-_" : "zxcvbnm.-_";
  }
}

void renderWiFiPasswordScreen() {
  uiChatHeaderVisible = false;
  gfx->fillScreen(uiColorBackground());
  gfx->fillRect(0, 0, gfx->width(), CHAT_AREA_TOP, uiColorHeader());
  drawBatteryIndicator();
  useDefaultTextStyle();
  gfx->setTextSize(2);
  gfx->setTextColor(RGB565_CYAN);
  gfx->setCursor(12, 34);
  gfx->print("WiFi / ");
  gfx->print(DEVICE_ID);

  gfx->setTextSize(3);
  gfx->setTextColor(RGB565_WHITE);
  gfx->setCursor(14, 64);
  gfx->print("Clave WiFi");

  gfx->setTextSize(2);
  gfx->setCursor(14, 96);
  gfx->print("SSID: ");
  if (wifiSelectedNetworkIndex >= 0 && wifiSelectedNetworkIndex < wifiNetworkCount) {
    gfx->print(asciiTextForNativeFont(trimmedServerMessage(wifiNetworkSsids[wifiSelectedNetworkIndex], 24)));
  } else {
    gfx->print(asciiTextForNativeFont(trimmedServerMessage(configuredWifiSsid, 24)));
  }

  gfx->fillRoundRect(12, 112, gfx->width() - 24, 44, 8, uiColorPanel());
  gfx->drawRoundRect(12, 112, gfx->width() - 24, 44, 8, RGB565_WHITE);
  gfx->setCursor(20, 140);
  gfx->print(maskedPassword(wifiPasswordInput));

  gfx->setTextColor(RGB565_YELLOW);
  gfx->setCursor(14, 170);
  gfx->print(asciiTextForNativeFont(trimmedServerMessage(wifiStatusMessage, 28)));

  const int keyboardWidth = gfx->width() - 24;
  for (int row = 0; row < 4; row++) {
    const String rowText = wifiKeyboardRowText(row);
    const int count = rowText.length();
    const int keyWidth = (keyboardWidth - ((count - 1) * WIFI_KEY_GAP)) / count;
    const int y = WIFI_KEYBOARD_TOP + (row * (WIFI_KEY_HEIGHT + WIFI_KEY_GAP));
    for (int col = 0; col < count; col++) {
      const int x = 12 + (col * (keyWidth + WIFI_KEY_GAP));
      gfx->fillRoundRect(x, y, keyWidth, WIFI_KEY_HEIGHT, 6, uiColorPanel());
      gfx->drawRoundRect(x, y, keyWidth, WIFI_KEY_HEIGHT, 6, RGB565_WHITE);
      useDefaultTextStyle();
      gfx->setTextSize(2);
      gfx->setTextColor(RGB565_WHITE, uiColorPanel());
      gfx->setCursor(x + (keyWidth / 2) - 6, y + 28);
      gfx->print(rowText[col]);
    }
  }

  const int actionY = WIFI_KEYBOARD_TOP + (4 * (WIFI_KEY_HEIGHT + WIFI_KEY_GAP)) + 4;
  const int actionCount = 6;
  const char *labels[actionCount] = {"Redes", "Shift", wifiKeyboardSymbols ? "ABC" : "Sym", "Esp", "<-", "OK"};
  const uint16_t colors[actionCount] = {RGB565_CYAN, RGB565_YELLOW, RGB565_WHITE, RGB565_WHITE, RGB565_RED, RGB565_GREEN};
  const int actionWidth = (gfx->width() - 24 - ((actionCount - 1) * WIFI_KEY_GAP)) / actionCount;
  for (int i = 0; i < actionCount; i++) {
    const int x = 12 + (i * (actionWidth + WIFI_KEY_GAP));
    gfx->fillRoundRect(x, actionY, actionWidth, 42, 6, uiColorPanel());
    gfx->drawRoundRect(x, actionY, actionWidth, 42, 6, colors[i]);
    useDefaultTextStyle();
    gfx->setTextSize(2);
    gfx->setTextColor(colors[i], uiColorPanel());
    gfx->setCursor(x + 8, actionY + 26);
    gfx->print(labels[i]);
  }
}

void renderCurrentUi() {
  if (uiMode == UI_MODE_WIFI_LIST) {
    renderWiFiSelectionScreen();
  } else if (uiMode == UI_MODE_WIFI_PASSWORD) {
    renderWiFiPasswordScreen();
  } else {
    renderChatScreen();
  }
}

void startWiFiSelection() {
  uiMode = UI_MODE_WIFI_LIST;
  wifiSelectedNetworkIndex = -1;
  wifiPasswordInput = configuredWifiPass;
  wifiKeyboardUppercase = false;
  wifiKeyboardSymbols = false;
  wifiStatusMessage = "Configuracion WiFi";
  wifiUiTouchDown = false;
  scanWiFiNetworks();
  renderCurrentUi();
}

bool connectSelectedWifi() {
  String ssid = configuredWifiSsid;
  if (wifiSelectedNetworkIndex >= 0 && wifiSelectedNetworkIndex < wifiNetworkCount) {
    ssid = wifiNetworkSsids[wifiSelectedNetworkIndex];
  }

  ssid.trim();
  if (ssid.length() == 0) {
    wifiStatusMessage = "Selecciona una red";
    renderCurrentUi();
    return false;
  }

  saveWiFiCredentials(ssid, wifiPasswordInput);
  wifiBackgroundStarted = false;
  wifiStatusMessage = "Conectando...";
  renderCurrentUi();

  const bool connected = connectWiFi(false);
  if (connected) {
    wifiStatusMessage = "WiFi OK";
    uiMode = UI_MODE_CHAT;
    showIdlePrompt();
    return true;
  }

  wifiStatusMessage = "Clave o WiFi incorrecta";
  uiMode = UI_MODE_WIFI_PASSWORD;
  renderCurrentUi();
  return false;
}

void maybeAutoConnectConfiguredWifi() {
  if (uiMode != UI_MODE_CHAT || appState != STATE_IDLE) {
    return;
  }
  if (WiFi.status() == WL_CONNECTED || wifiConnectAttemptInProgress) {
    return;
  }
  if (configuredWifiSsid.length() == 0) {
    startWiFiSelection();
    return;
  }
  if ((millis() - lastWifiConnectAttemptMs) < WIFI_CONNECT_RETRY_MS) {
    return;
  }

  lastWifiConnectAttemptMs = millis();
  wifiConnectAttemptInProgress = true;
  startWiFiBackground();
  wifiConnectAttemptInProgress = false;
}

bool handleWifiUiTouch() {
  const uint32_t now = millis();
  if ((now - lastTouchPollMs) < TOUCH_POLL_MS) {
    return true;
  }
  lastTouchPollMs = now;

  TouchPoint touchPoint;
  if (!readTouchPoint(touchPoint)) {
    return true;
  }

  if (!touchPoint.touched) {
    if (wifiUiTouchDown) {
      const int dx = (int)wifiUiLastX - (int)wifiUiTouchStartX;
      const int dy = (int)wifiUiLastY - (int)wifiUiTouchStartY;
      const bool isTap = abs(dx) <= TOUCH_HOLD_MOVE_TOLERANCE_PX && abs(dy) <= TOUCH_HOLD_MOVE_TOLERANCE_PX;
      wifiUiTouchDown = false;
      if (!isTap) {
        return true;
      }

      const int x = wifiUiLastX;
      const int y = wifiUiLastY;
      markUserInteraction();

      if (uiMode == UI_MODE_WIFI_LIST) {
        const int barY = gfx->height() - WIFI_ACTION_BAR_HEIGHT;
        const int buttonWidth = (gfx->width() - 30) / 2;

        if (y >= WIFI_LIST_TOP && y < barY - 4) {
          const int index = (y - WIFI_LIST_TOP) / WIFI_LIST_ROW_HEIGHT;
          if (index >= 0 && index < wifiNetworkCount) {
            wifiSelectedNetworkIndex = index;
            wifiPasswordInput = (wifiNetworkSsids[index] == configuredWifiSsid) ? configuredWifiPass : "";
            wifiStatusMessage = "Introduce la clave";
            uiMode = UI_MODE_WIFI_PASSWORD;
            renderCurrentUi();
            return true;
          }
        }

        if (y >= barY + 8 && y <= barY + 44) {
          if (x >= 10 && x <= (10 + buttonWidth)) {
            scanWiFiNetworks();
            renderCurrentUi();
            return true;
          }
          if (x >= (20 + buttonWidth) && x <= (20 + (buttonWidth * 2))) {
            if (configuredWifiSsid.length() > 0) {
              wifiSelectedNetworkIndex = -1;
              wifiPasswordInput = configuredWifiPass;
              uiMode = UI_MODE_WIFI_PASSWORD;
              wifiStatusMessage = "Usando red guardada";
              renderCurrentUi();
            }
            return true;
          }
        }
      } else if (uiMode == UI_MODE_WIFI_PASSWORD) {
        const int actionY = WIFI_KEYBOARD_TOP + (4 * (WIFI_KEY_HEIGHT + WIFI_KEY_GAP)) + 4;
        if (y >= actionY && y <= actionY + 42) {
          const int actionCount = 6;
          const int actionWidth = (gfx->width() - 24 - ((actionCount - 1) * WIFI_KEY_GAP)) / actionCount;
          const int index = (x - 12) / (actionWidth + WIFI_KEY_GAP);
          if (index >= 0 && index < actionCount) {
            switch (index) {
              case 0:
                uiMode = UI_MODE_WIFI_LIST;
                wifiStatusMessage = "Selecciona una red";
                renderCurrentUi();
                return true;
              case 1:
                wifiKeyboardUppercase = !wifiKeyboardUppercase;
                renderCurrentUi();
                return true;
              case 2:
                wifiKeyboardSymbols = !wifiKeyboardSymbols;
                renderCurrentUi();
                return true;
              case 3:
                wifiPasswordInput += " ";
                renderCurrentUi();
                return true;
              case 4:
                if (wifiPasswordInput.length() > 0) {
                  wifiPasswordInput.remove(wifiPasswordInput.length() - 1);
                }
                renderCurrentUi();
                return true;
              case 5:
                connectSelectedWifi();
                return true;
            }
          }
        }

        if (y >= WIFI_KEYBOARD_TOP && y < actionY - 4) {
          const int row = (y - WIFI_KEYBOARD_TOP) / (WIFI_KEY_HEIGHT + WIFI_KEY_GAP);
          if (row >= 0 && row < 4) {
            const String rowText = wifiKeyboardRowText(row);
            const int count = rowText.length();
            const int keyWidth = ((gfx->width() - 24) - ((count - 1) * WIFI_KEY_GAP)) / count;
            for (int col = 0; col < count; col++) {
              const int keyX = 12 + (col * (keyWidth + WIFI_KEY_GAP));
              if (x >= keyX && x <= (keyX + keyWidth)) {
                wifiPasswordInput += rowText[col];
                renderCurrentUi();
                return true;
              }
            }
          }
        }
      }
    }
    return true;
  }

  if (!wifiUiTouchDown) {
    wifiUiTouchDown = true;
    wifiUiTouchStartX = touchPoint.x;
    wifiUiTouchStartY = touchPoint.y;
  }
  wifiUiLastX = touchPoint.x;
  wifiUiLastY = touchPoint.y;
  return true;
}


