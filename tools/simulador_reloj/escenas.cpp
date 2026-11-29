// Escenas del simulador: pone el reloj en cada estado, llama a las mismas funciones
// que el firmware (showIdlePrompt, setStatusMessage, addChatMessage, showMessage...)
// y guarda lo que ha dibujado watch_ui.cpp como imagen PPM de 410 x 502.
// Lo compila y lo ejecuta tools/capturas_reloj.py; las funciones de los archivos
// del firmware que no son de pantalla (audio, red, táctil) son sustitutos vacíos.
#include "watch_app.h"

#include <map>
#include <string>

int sim_hora = 9;
int sim_minuto = 41;
SimEsp ESP;
SimWiFi WiFi;
static uint32_t simMillis = 0;
static const char *carpetaSalida = ".";

uint32_t millis() { return simMillis; }
void delay(uint32_t ms) { simMillis += ms; }

time_t sim_time(time_t *out) {
  const time_t now = 1764405660;  // 29/11/2025, cualquier fecha con hora sincronizada
  if (out != nullptr) {
    *out = now;
  }
  return now;
}

struct tm *sim_localtime_r(const time_t *, struct tm *result) {
  memset(result, 0, sizeof(*result));
  result->tm_hour = sim_hora;
  result->tm_min = sim_minuto;
  result->tm_mday = 29;
  result->tm_mon = 10;
  result->tm_year = 126;
  return result;
}

String &Preferences::store(const char *key) {
  static std::map<std::string, String> values;
  return values[key];
}

// --- Sustitutos de funciones de otros archivos del firmware -----------------
// Copia de watch_audio.cpp (la usa watch_ui.cpp para recortar textos).
String trimmedServerMessage(const String &value, size_t maxLen) {
  String text = sanitizeDisplayText(value, false);
  text.trim();
  text.replace("\r", " ");
  text.replace("\n", " ");
  if (utf8VisibleLength(text) <= (int)maxLen) {
    return text;
  }
  return text.substring(0, utf8SafePrefixLength(text, (int)maxLen));
}
bool readTouchPoint(TouchPoint &point) {
  point.touched = false;
  return false;
}
void markUserInteraction() {}
bool connectWiFi(bool) { return false; }
void startWiFiBackground() {}

// --- Escenas ----------------------------------------------------------------
static void guardar(const char *nombre) {
  Arduino_Canvas *canvas = static_cast<Arduino_Canvas *>(gfx);
  const uint16_t *fb = canvas->getFramebuffer();
  const int w = canvas->width();
  const int h = canvas->height();
  std::string ruta = std::string(carpetaSalida) + "/" + nombre + ".ppm";
  FILE *f = fopen(ruta.c_str(), "wb");
  if (f == nullptr) {
    fprintf(stderr, "No puedo escribir %s\n", ruta.c_str());
    exit(1);
  }
  fprintf(f, "P6\n%d %d\n255\n", w, h);
  for (int i = 0; i < w * h; i++) {
    const uint16_t c = fb[i];
    const uint8_t rgb[3] = {
      (uint8_t)(((c >> 11) & 0x1F) * 255 / 31),
      (uint8_t)(((c >> 5) & 0x3F) * 255 / 63),
      (uint8_t)((c & 0x1F) * 255 / 31),
    };
    fwrite(rgb, 1, 3, f);
  }
  fclose(f);
  printf("%s\n", nombre);
}

static void reiniciar() {
  uiMode = UI_MODE_CHAT;
  appState = STATE_IDLE;
  screenLocked = false;
  reminderOverlay = {false, "", "", "", ""};
  chatHistoryCount = 0;
  chatScrollOffset = 0;
  statusText = "";
  statusColor = RGB565_CYAN;
  batteryPercent = 85;
  batteryCharging = false;
  batteryUsbPresent = false;
  speakerVolumePercent = 70;
  sim_hora = 9;
  sim_minuto = 41;
}

// Una pregunta y su respuesta, como hace processCompletedUpload (watch_audio.cpp).
static void conversacion(const char *usuario, const char *respuesta) {
  addChatMessage(usuario, true);
  addChatMessage(respuesta, false);
}

int main(int argc, char **argv) {
  if (argc > 1) {
    carpetaSalida = argv[1];
  }
  Arduino_Canvas canvas(LCD_WIDTH, LCD_HEIGHT, nullptr);
  canvas.begin(GFX_SKIP_OUTPUT_BEGIN);
  gfx = &canvas;

  reiniciar();
  showMessage("Iniciando", RGB565_WHITE, 4);
  guardar("01_iniciando");

  reiniciar();
  showIdlePrompt();
  guardar("02_bienvenida");

  reiniciar();
  appState = STATE_RECORDING;
  setStatusMessage("Grabando...", RGB565_RED);
  guardar("03_grabando");

  reiniciar();
  appState = STATE_UPLOADING;
  setStatusMessage("Enviando audio...", RGB565_WHITE);
  guardar("04_pensando");

  reiniciar();
  conversacion("pienso para la granja uno",
               "[INFO] Granja 0001 Los Almendros. Ahora toca CC-21 (etapa 2): caben 5900 kg. "
               "\xC2\xBFQu\xC3\xA9 pienso y cu\xC3\xA1ntos kilos?");
  showIdlePrompt();
  guardar("05_tarjeta_info");

  reiniciar();
  conversacion("pienso para la granja dos",
               "[ELIGE] La 0002 tiene dos lotes: 02 (entr\xC3\xB3 12/09) o 03 (entr\xC3\xB3 03/10). "
               "\xC2\xBF" "Cu\xC3\xA1l?");
  showIdlePrompt();
  guardar("06_tarjeta_elige");

  reiniciar();
  conversacion("4000 al silo 1 y 1900 al silo 2",
               "[CONFIRMA] Granja 0001, lote 03, entrega 02/12. CC-21: 4000 kg silo 1, "
               "1900 kg silo 2. Total 5900 kg. \xC2\xBFLo confirmo?");
  showIdlePrompt();
  guardar("07_tarjeta_confirma");

  reiniciar();
  conversacion("s\xC3\xAD", "[OK] Pedido 1234 creado. 5900 kg para la 0001.");
  showIdlePrompt();
  guardar("08_tarjeta_ok");

  reiniciar();
  conversacion("pienso para la granja siete",
               "[ERROR] La granja 0007 no est\xC3\xA1 vigente. Dime otra granja o di salir.");
  showIdlePrompt();
  guardar("09_tarjeta_error");

  // Sin etiqueta = Brain contestando sin abrir ninguno de nuestros agentes (F2-09):
  // pagina gris de ayuda con lo que hay que decir.
  reiniciar();
  conversacion("\xC2\xBFQu\xC3\xA9 es el Robledal?",
               "\xC2\xBFQuieres informaci\xC3\xB3n sobre la granja El Robledal? "
               "Dime qu\xC3\xA9 necesitas saber.");
  showIdlePrompt();
  guardar("10_sin_etiqueta");

  reiniciar();
  conversacion("\xC2\xBFqu\xC3\xA9 recordatorios tengo?",
               "[INFO] Tienes 4 pendientes:\n#12 ma\xC3\xB1" "ana 09:00 revisar el silo 2\n"
               "#13 vie 05/12 18:00 llamar al veterinario\n#14 lun 08/12 07:30 vacunar el lote 03\n"
               "#15 mar 09/12 12:00 pedir pienso");
  showIdlePrompt();
  guardar("11_respuesta_larga_inicio");
  chatScrollOffset = 0;
  renderChatScreen();
  guardar("12_respuesta_larga_final");

  reiniciar();
  conversacion("pienso para la granja uno",
               "[INFO] Granja 0001 Los Almendros. Ahora toca CC-21 (etapa 2): caben 5900 kg. "
               "\xC2\xBFQu\xC3\xA9 pienso y cu\xC3\xA1ntos kilos?");
  appState = STATE_UPLOADING;
  setStatusMessage("Reproduciendo respuesta...", RGB565_CYAN);
  guardar("13_hablando");

  reiniciar();
  conversacion("av\xC3\xADsame ma\xC3\xB1" "ana a las 9 de revisar el silo 2",
               "[OK] Recordatorio creado.\nRevisar el silo 2\ndom 30/11/2025 a las 09:00 (#12).");
  sim_hora = 9;
  sim_minuto = 0;
  reminderOverlay = {true, "12", "Revisar el silo 2", "30-11-2025 09:00", "tono1"};
  renderChatScreen();
  guardar("14_recordatorio");

  reiniciar();
  reminderOverlay = {true, "13", "", "30-11-2025 07:30", "tono2"};
  renderChatScreen();
  guardar("15_recordatorio_sin_texto");

  reiniciar();
  conversacion("pienso para la granja uno", "[INFO] Granja 0001 Los Almendros. \xC2\xBFQu\xC3\xA9 pienso?");
  setStatusMessage("WiFi no conectada", RGB565_RED);
  guardar("16_error");

  reiniciar();
  setStatusMessage("Error audio \xC2\xB7 BOOT reintenta", RGB565_RED);
  guardar("17_error_audio");

  reiniciar();
  setStatusMessage("Audio corto 140 ms", RGB565_RED);
  guardar("18_audio_corto");

  reiniciar();
  conversacion("s\xC3\xAD", "[OK] Pedido 1234 creado. 5900 kg para la 0001.");
  speakerVolumePercent = 75;
  setStatusMessage("Volumen 61%", RGB565_CYAN);
  guardar("19_volumen");

  reiniciar();
  conversacion("s\xC3\xAD", "[OK] Pedido 1234 creado. 5900 kg para la 0001.");
  clearChatHistory();
  guardar("20_historial_borrado");

  reiniciar();
  conversacion("s\xC3\xAD", "[OK] Pedido 1234 creado. 5900 kg para la 0001.");
  batteryPercent = 12;
  sim_hora = 18;
  sim_minuto = 5;
  setStatusMessage("Grabacion cancelada", RGB565_YELLOW);
  guardar("21_bateria_baja_y_aviso");

  reiniciar();
  showMessage("Conectando WiFi", RGB565_WHITE, 3);
  guardar("22_conectando_wifi");
  showMessage("WiFi OK", RGB565_GREEN, 4);
  guardar("23_wifi_ok");
  showMessage("Error WiFi", RGB565_RED, 4);
  guardar("24_error_wifi");

  reiniciar();
  uiMode = UI_MODE_WIFI_LIST;
  const char *redes[] = {"HackEPS8", "HackEPS3", "eduroam", "MiFibra-2A41", "Vall Companys Invitados"};
  const int32_t rssi[] = {-48, -61, -70, -79, -84};
  wifiNetworkCount = 5;
  for (int i = 0; i < wifiNetworkCount; i++) {
    wifiNetworkSsids[i] = redes[i];
    wifiNetworkRssi[i] = rssi[i];
  }
  configuredWifiSsid = "HackEPS8";
  wifiSelectedNetworkIndex = 0;
  wifiStatusMessage = "Toca una red";
  renderCurrentUi();
  guardar("25_wifi_redes");

  uiMode = UI_MODE_WIFI_PASSWORD;
  wifiPasswordInput = "reto.vall";
  wifiStatusMessage = "Introduce la clave";
  renderCurrentUi();
  guardar("26_wifi_clave");

  // Deslizar hacia arriba desde la ultima respuesta: aparece la anterior entera.
  reiniciar();
  conversacion("pienso para la granja uno",
               "[INFO] Granja 0001 Los Almendros. \xC2\xBFQu\xC3\xA9 pienso y cu\xC3\xA1ntos kilos?");
  conversacion("s\xC3\xAD", "[OK] Pedido 1234 creado. 5900 kg para la 0001.");
  chatScrollOffset = (LCD_HEIGHT - CHAT_AREA_BOTTOM_MARGIN) - CHAT_AREA_TOP;
  setStatusMessage("Historial anterior", RGB565_CYAN);
  guardar("27_pagina_anterior");

  reiniciar();
  conversacion("av\xC3\xADsame ma\xC3\xB1" "ana a las 9 de revisar el silo 2",
               "[CONFIRMA] Revisar el silo 2\ndom 30/11/2025 a las 09:00, tono 1.\n\xC2\xBFLo creo?");
  showIdlePrompt();
  guardar("28_confirma_recordatorio");

  // Listas, con el formato de PedidoPienso/opcionales.py (listar_granjas, listar_silos).
  reiniciar();
  conversacion("\xC2\xBFqu\xC3\xA9 granjas tengo?",
               "[INFO] Granjas: 0001 Los Almendros; 0002 El Robledal; 0003 Can Rovira; 0004 La Pradera; "
               "0005 El Encinar; 0006 Mas del Sol; 0008 Can Ferrer; 0009 Los Olivos; 0011 Masia La Font.");
  showIdlePrompt();
  guardar("29_lista_granjas");
  chatScrollOffset = 0;
  renderChatScreen();
  guardar("30_lista_granjas_final");

  reiniciar();
  conversacion("silos de la granja uno",
               "[INFO] Silos de Los Almendros: silo 1: 12000 kg; silo 2: 9000 kg; silo 3: 10000 kg.");
  showIdlePrompt();
  guardar("31_lista_silos");

  // [SIGO]: nuestro agente pregunta o sigue contigo. Pagina tranquila, sin icono.
  reiniciar();
  conversacion("quiero pedir pienso", "[SIGO] \xC2\xBFPara qu\xC3\xA9 granja es el pedido?");
  showIdlePrompt();
  guardar("32_tarjeta_sigo");

  reiniciar();
  conversacion("recu\xC3\xA9rdame regar ma\xC3\xB1" "ana a las 7",
               "[SIGO] \xC2\xBF" "A las 7 de la ma\xC3\xB1" "ana o de la tarde?");
  showIdlePrompt();
  guardar("33_tarjeta_sigo_recordatorio");

  // Brain con un texto largo: se corta con "..." para que el recuadro se vea entero.
  reiniciar();
  conversacion("\xC2\xBFQu\xC3\xA9 granjas hay?",
               "\xC2\xBFQuieres ver el listado de granjas disponibles en tu cuenta o prefieres "
               "informaci\xC3\xB3n sobre una granja en concreto? Tambi\xC3\xA9n puedo explicarte "
               "c\xC3\xB3mo funciona cada tipo de granja y qu\xC3\xA9 datos guardamos de cada una.");
  showIdlePrompt();
  guardar("34_brain_texto_largo");

  // Brain despues de una respuesta nuestra (deslizando hacia arriba se ve la de antes).
  reiniciar();
  conversacion("s\xC3\xAD", "[OK] Pedido 1234 creado. 5900 kg para la 0001.");
  conversacion("hola", "\xC2\xA1Hola! \xC2\xBF" "En qu\xC3\xA9 puedo ayudarte hoy?");
  showIdlePrompt();
  guardar("35_brain_tras_pedido");
  return 0;
}
