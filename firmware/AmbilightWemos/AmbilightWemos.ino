// ============================================================
//  Ambilight - Firmware Wemos D1 mini (ESP8266) + ruban WS2812B
//
//  Cablage :
//    - Alim 5V externe -> 5V et GND du ruban, ET 5V/GND du Wemos
//    - GPIO4 (D2)      -> DIN du ruban, via une resistance de 330 a 470 ohms
//    - GND commun obligatoire entre l'alim, le Wemos et le ruban
//
//  Protocoles acceptes sur le port UDP :
//    1) AMBI (le notre) : 'A','M','B', version, offset_hi, offset_lo, RGB...
//    2) WLED DRGB       : [0x02][timeout] RGB...
//    3) WLED DNRGB      : [0x04][timeout][idx_hi][idx_lo] RGB...
//  Et par USB (si ENABLE_SERIAL) : Adalight, 'A','d','a', hi, lo, checksum, RGB...
//
//  Tous les reglages sont dans config.h. Bibliotheques : FastLED >= 3.5,
//  coeur ESP8266 >= 3.0.
// ============================================================

#include <ESP8266WiFi.h>
#include <WiFiUdp.h>
#include <ESP8266mDNS.h>

#define FASTLED_ESP8266_RAW_PIN_ORDER
#define FASTLED_ALLOW_INTERRUPTS 0        // le Wi-Fi ne doit pas couper le signal
#define FASTLED_INTERRUPT_RETRY_COUNT 1
#include <FastLED.h>

#include "config.h"

// ------------------------------------------------------------
//  Etat global
// ------------------------------------------------------------
CRGB leds[NUM_LEDS];
WiFiUDP udp;

// Le PC decoupe ses envois pour rester sous le MTU : un paquet ne depasse
// jamais 480 LEDs, donc ce tampon suffit quel que soit NUM_LEDS.
static const uint16_t MAX_PACKET = (NUM_LEDS < 480 ? NUM_LEDS : 480) * 3 + 16;
uint8_t packet[MAX_PACKET];

uint32_t lastPacketMs = 0;    // date de la derniere trame recue
bool     ledsIdle     = true; // ruban eteint faute de donnees
uint8_t  fadeStep     = 0;    // avancee de l'extinction douce
uint32_t lastFadeMs   = 0;
uint32_t framesRx     = 0;
uint32_t lastStatsMs  = 0;

// ------------------------------------------------------------
//  Petits utilitaires
// ------------------------------------------------------------
static void showBlack() {
  fill_solid(leds, NUM_LEDS, CRGB::Black);
  FastLED.show();
}

// Balayage arc-en-ciel au demarrage : verifie d'un coup d'oeil que toutes les
// LEDs repondent et dans quel sens le ruban est cable.
static void bootAnimation() {
#if BOOT_ANIMATION
  for (uint16_t i = 0; i < NUM_LEDS; i++) {
    fill_solid(leds, NUM_LEDS, CRGB::Black);
    leds[i] = CHSV((uint8_t)(i * 255 / NUM_LEDS), 255, 200);
    FastLED.show();
    delay(8);
  }
  showBlack();
#endif
}

// Etat du Wi-Fi, signale en faisant clignoter la premiere LED.
static void wifiBlink(const CRGB& color) {
  leds[0] = color;
  FastLED.show();
  delay(120);
  leds[0] = CRGB::Black;
  FastLED.show();
  delay(120);
}

// Une trame vient d'arriver : on l'affiche et on annule l'extinction en cours.
static void frameReceived() {
  FastLED.show();
  lastPacketMs = millis();
  ledsIdle = false;
  fadeStep = 0;
  framesRx++;
}

// ------------------------------------------------------------
//  Wi-Fi
// ------------------------------------------------------------
static void connectWifi() {
  WiFi.persistent(false);
  WiFi.mode(WIFI_STA);
  WiFi.setSleepMode(WIFI_NONE_SLEEP);     // latence minimale
  WiFi.setAutoReconnect(true);
  WiFi.hostname(MDNS_NAME);

#if USE_STATIC_IP
  IPAddress ip(STATIC_IP), gateway(STATIC_GATEWAY), subnet(STATIC_SUBNET);
  WiFi.config(ip, gateway, subnet, gateway);
#endif

  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  // Chaque clignotement dure 240 ms : environ 15 s d'attente au total.
  for (uint8_t tries = 0; WiFi.status() != WL_CONNECTED && tries < 60; tries++) {
    wifiBlink(CRGB(0, 0, 40));
  }

  if (WiFi.status() == WL_CONNECTED) {
    Serial.print(F("\n[WiFi] OK  IP="));
    Serial.println(WiFi.localIP());
    if (MDNS.begin(MDNS_NAME)) {
      MDNS.addService("ambilight", "udp", UDP_PORT);
      Serial.println(F("[mDNS] " MDNS_NAME ".local"));
    }
    udp.begin(UDP_PORT);
    for (uint8_t i = 0; i < 2; i++) wifiBlink(CRGB(0, 40, 0));   // vert x2
  } else {
    Serial.println(F("\n[WiFi] ECHEC - il reste le mode serie"));
    for (uint8_t i = 0; i < 3; i++) wifiBlink(CRGB(40, 0, 0));   // rouge x3
  }
  showBlack();
}

// ------------------------------------------------------------
//  Reception reseau
// ------------------------------------------------------------
static void handleUdp() {
  int size = udp.parsePacket();
  if (size <= 0) return;
  if (size > (int)MAX_PACKET) size = MAX_PACKET;

  int len = udp.read(packet, size);
  if (len < 4) return;

  uint16_t start = 0;         // index de la premiere LED du paquet
  uint8_t  header = 0;        // taille de l'entete a sauter

  if (packet[0] == 'A' && packet[1] == 'M' && packet[2] == 'B') {
    header = 6;
    start = ((uint16_t)packet[4] << 8) | packet[5];
  } else if (packet[0] == 0x02) {          // WLED DRGB
    header = 2;
  } else if (packet[0] == 0x04) {          // WLED DNRGB
    header = 4;
    start = ((uint16_t)packet[2] << 8) | packet[3];
  } else {
    return;                                // paquet d'un autre logiciel
  }

  if (len <= header) return;
  uint16_t count = (len - header) / 3;

  for (uint16_t i = 0; i < count; i++) {
    uint16_t led = start + i;
    if (led >= NUM_LEDS) break;
    uint16_t p = header + i * 3;
    leds[led].setRGB(packet[p], packet[p + 1], packet[p + 2]);
  }
  frameReceived();
}

// ------------------------------------------------------------
//  Reception USB (Adalight)
//  Trame : 'A' 'd' 'a' <hi> <lo> <checksum> puis (hi<<8|lo)+1 triplets RGB,
//  avec checksum = hi ^ lo ^ 0x55.
// ------------------------------------------------------------
#if ENABLE_SERIAL
static void handleSerial() {
  static uint8_t  state = 0;              // 0 a 5 = entete, 6 = donnees
  static uint16_t expected = 0, received = 0;
  static uint8_t  hi = 0, lo = 0;
  static uint8_t  rgb[3];
  static uint8_t  rgbPos = 0;

  while (Serial.available()) {
    uint8_t b = Serial.read();

    switch (state) {
      case 0: state = (b == 'A') ? 1 : 0; break;
      case 1: state = (b == 'd') ? 2 : (b == 'A' ? 1 : 0); break;
      case 2: state = (b == 'a') ? 3 : 0; break;
      case 3: hi = b; state = 4; break;
      case 4: lo = b; state = 5; break;

      case 5:
        if (b == (uint8_t)(hi ^ lo ^ 0x55)) {
          expected = (((uint16_t)hi << 8) | lo) + 1;
          if (expected > NUM_LEDS) expected = NUM_LEDS;
          received = 0;
          rgbPos = 0;
          state = 6;
        } else {
          state = 0;                      // entete abimee : on resynchronise
        }
        break;

      case 6:
        rgb[rgbPos++] = b;
        if (rgbPos == 3) {
          rgbPos = 0;
          if (received < NUM_LEDS) leds[received].setRGB(rgb[0], rgb[1], rgb[2]);
          if (++received >= expected) {
            frameReceived();
            state = 0;
          }
        }
        break;
    }
  }
}
#endif

// ------------------------------------------------------------
//  Extinction douce quand plus rien n'arrive
//  Un pas toutes les 12 ms, sans bloquer : si le PC se remet a emettre au
//  milieu du fondu, la trame suivante reprend la main immediatement.
// ------------------------------------------------------------
static void handleIdle() {
  if (ledsIdle) return;
  uint32_t now = millis();
  if (now - lastPacketMs < IDLE_TIMEOUT_MS) return;
  if (now - lastFadeMs < 12) return;
  lastFadeMs = now;

  fadeToBlackBy(leds, NUM_LEDS, 12);
  FastLED.show();

  if (++fadeStep >= 48) {
    showBlack();
    ledsIdle = true;
    fadeStep = 0;
  }
}

// ------------------------------------------------------------
//  Setup / loop
// ------------------------------------------------------------
void setup() {
#if ENABLE_SERIAL
  Serial.begin(SERIAL_BAUD);
#else
  Serial.begin(115200);
#endif
  Serial.setTimeout(10);
  delay(200);
  Serial.println(F("\n=== Ambilight Wemos D1 mini ==="));

  FastLED.addLeds<LED_TYPE, LED_PIN, COLOR_ORDER>(leds, NUM_LEDS)
         .setCorrection(TypicalLEDStrip);
  FastLED.setMaxPowerInVoltsAndMilliamps(5, MAX_MILLIAMPS);
  FastLED.setBrightness(MAX_BRIGHTNESS);
  FastLED.setDither(0);                   // le dithering ferait scintiller
  showBlack();

  bootAnimation();
  connectWifi();

  lastPacketMs = millis();
  lastStatsMs = millis();
}

void loop() {
  if (WiFi.status() == WL_CONNECTED) {
    MDNS.update();
    handleUdp();
  }
#if ENABLE_SERIAL
  handleSerial();
#endif
  handleIdle();

  // Sans le mode Adalight, la liaison serie est libre : on s'en sert pour
  // suivre le debit reel et la qualite du Wi-Fi.
#if !ENABLE_SERIAL
  if (millis() - lastStatsMs >= 5000) {
    Serial.printf("[stats] %lu images/s, RSSI %d dBm\n", framesRx / 5, WiFi.RSSI());
    framesRx = 0;
    lastStatsMs = millis();
  }
#endif
}
