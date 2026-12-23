#pragma once
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include "coco_vn_font.h"

constexpr int g_num_classes=3;
// 0.91" 128x32 I2C OLED (SSD1306) on conflict-free ESP32-S3 pins SDA=GPIO8, SCL=GPIO9
#define COCO_OLED_SDA 8
#define COCO_OLED_SCL 9
#define COCO_OLED_W 128
#define COCO_OLED_H 32

// 3V Buzzer on conflict-free GPIO 10 (set COCO_BUZZER_PASSIVE to 0 if using an Active 3V buzzer)
#define COCO_BUZZER_PIN 10
#define COCO_BUZZER_PASSIVE 1

// 2S 18650 Battery Voltage Monitor on ADC1_CH2 (GPIO 3, Wi-Fi/BLE conflict-free)
// Voltage divider: BAT(+) --[R1=220kΩ]--+--[R2=100kΩ]-- GND, tap to GPIO 3 (8.4V -> 2.625V)
#define COCO_BATT_PIN 3
#include "battery_reading.h"

static uint16_t g_batt_mv = 0;
static uint8_t g_batt_pct = 0;
static bool g_batt_present = false;
static uint32_t g_last_batt_ms = 0;

static void init_battery_adc() {
  analogReadResolution(12);
  analogSetPinAttenuation(COCO_BATT_PIN, ADC_11db);
}

static coco_battery::Batch g_batch{};
static void read_battery_status() {
  uint16_t samples[coco_battery::kCount];
  (void)analogReadMilliVolts(COCO_BATT_PIN);
  for(auto& sample:samples) {
    delayMicroseconds(120);
    sample=analogReadMilliVolts(COCO_BATT_PIN);
  }
  g_batch=coco_battery::measure(samples);
  const auto r=coco_battery::estimate(g_batch,{g_batt_mv,g_batt_pct,g_batt_present},ESP.getEfuseMac());
  g_batt_present=r.present;
  g_batt_mv=r.mv;
  g_batt_pct=r.percent;
}

static bool buzzer_pwm_ok=false;
static void buzzer_tone(uint16_t freq_hz, uint16_t duration_ms) {
#if COCO_BUZZER_PASSIVE
  // Direct LEDC feedback avoids a silent failure in the asynchronous tone task.
  buzzer_pwm_ok=ledcWriteTone(COCO_BUZZER_PIN,freq_hz)>0;
  delay(duration_ms);
  buzzer_pwm_ok=ledcWrite(COCO_BUZZER_PIN,0) && buzzer_pwm_ok;
  delay(15);
#else
  (void)freq_hz;
  digitalWrite(COCO_BUZZER_PIN, HIGH);
  delay(duration_ms);
  digitalWrite(COCO_BUZZER_PIN, LOW);
  delay(15);
#endif
}

static void init_buzzer() {
#if COCO_BUZZER_PASSIVE
  buzzer_pwm_ok=ledcAttach(COCO_BUZZER_PIN,2400,10);
  if(!buzzer_pwm_ok) Serial.println("ERR buzzer_ledc");
#else
  pinMode(COCO_BUZZER_PIN, OUTPUT);
  digitalWrite(COCO_BUZZER_PIN, LOW);
#endif
}

static void buzzer_note(uint16_t freq_hz, uint16_t duration_ms, uint16_t gap_ms, uint32_t duty=220) {
#if COCO_BUZZER_PASSIVE
  if (freq_hz > 0) {
    buzzer_pwm_ok = ledcChangeFrequency(COCO_BUZZER_PIN, freq_hz, 10) && ledcWrite(COCO_BUZZER_PIN, duty);
  } else {
    ledcWrite(COCO_BUZZER_PIN, 0);
  }
  delay(duration_ms);
  ledcWrite(COCO_BUZZER_PIN, 0);
  if (gap_ms) delay(gap_ms);
#else
  (void)freq_hz; (void)duty;
  if (freq_hz > 0) digitalWrite(COCO_BUZZER_PIN, HIGH);
  delay(duration_ms);
  digitalWrite(COCO_BUZZER_PIN, LOW);
  if (gap_ms) delay(gap_ms);
#endif
}

static void buzzer_beep_boot() {
  // Cheerful ~2.0s soft startup melody (C5-E5-G5-C6-A5-G5-E5-G5-C6)
  static constexpr uint16_t notes[][3] = {
    {523, 130, 35},   // C5
    {659, 130, 35},   // E5
    {784, 130, 35},   // G5
    {1047, 190, 50},  // C6
    {880, 120, 30},   // A5
    {784, 130, 40},   // G5
    {659, 120, 30},   // E5
    {784, 140, 35},   // G5
    {1047, 260, 40},  // C6
    {1319, 320, 30},  // E6
  };
  for (const auto& n : notes) {
    buzzer_note(n[0], n[1], n[2], 220);
  }
}

static void buzzer_beep_result(uint8_t cls, int conf_pct) {
  if (conf_pct < 60) {
    buzzer_tone(800, 60);
    delay(40);
    buzzer_tone(800, 60);
    return;
  }
  if (g_num_classes == 2) {
    if (cls == 1) {
      buzzer_tone(1200, 180);
    } else {
      buzzer_tone(2400, 80);
    }
    return;
  }
  switch (cls) {
    case 0:  // Dừa non: 2 tiếng bíp cao rõ ràng
      buzzer_tone(2400, 180);
      delay(90);
      buzzer_tone(2400, 180);
      break;
    case 1:  // Dừa vừa: 2 tiếng bíp rõ
      buzzer_tone(2000, 160);
      delay(80);
      buzzer_tone(2600, 180);
      break;
    case 2:  // Dừa già: 2 tiếng bíp trầm lớn rõ ràng
      buzzer_tone(1400, 220);
      delay(90);
      buzzer_tone(1400, 220);
      break;
    default:
      buzzer_tone(1000, 120);
      break;
  }
}
static Adafruit_SSD1306 g_oled(COCO_OLED_W, COCO_OLED_H, &Wire, -1);
static bool g_oled_ready = false;
static uint8_t g_oled_addr = 0x3C;

// Display language mode: 0 = Bilingual (VI/EN), 1 = Vietnamese, 2 = English
enum CocoLangMode : uint8_t {
  COCO_LANG_BI = 0,
  COCO_LANG_VI = 1,
  COCO_LANG_EN = 2,
};
static uint8_t g_lang_mode = COCO_LANG_BI;

// Remember last inference result so language switches redraw immediately on OLED
static bool g_has_last_result = false;
static char g_last_src[8] = "BNC";
static uint8_t g_last_pred = 0;
static float g_last_probs[3] = {};
static float g_last_total_ms = 0.0f;


static const char* coco_hero_text(uint8_t cls) {
  if (g_num_classes == 2) {
    if (g_lang_mode == COCO_LANG_EN) return (cls == 1) ? "OLD" : "YOUNG";
    return (cls == 1) ? "DỪA GIÀ" : "CHƯA GIÀ";
  }
  if (g_lang_mode == COCO_LANG_EN) {
    switch (cls) {
      case 0: return "YOUNG";
      case 1: return "MATURE";
      case 2: return "OLD";
      default: return "RETRY";
    }
  }
  switch (cls) {
    case 0: return "DỪA NON";
    case 1: return "DỪA VỪA";
    case 2: return "DỪA GIÀ";
    default: return "GÕ LẠI";
  }
}

static const char* coco_sub_text(uint8_t cls) {
  if (g_num_classes == 2) {
    if (g_lang_mode == COCO_LANG_VI) return (cls == 1) ? "Cơm cứng" : "Non / Vừa";
    return (cls == 1) ? "Overmature" : "Immature";
  }
  if (g_lang_mode == COCO_LANG_VI) {
    switch (cls) {
      case 0: return "Nhiều nước";
      case 1: return "Cơm dày";
      case 2: return "Cơm cứng";
      default: return "Gõ lại";
    }
  }
  switch (cls) {
    case 0: return "Premature";
    case 1: return "Mature";
    case 2: return "Overmature";
    default: return "Tap again";
  }
}

static void init_oled() {
  Preferences p;
  if (p.begin("coco-ui", true)) {
    uint8_t saved = p.getUChar("lang", COCO_LANG_BI);
    if (saved <= COCO_LANG_EN) g_lang_mode = saved;
    p.end();
  }
  Wire.begin(COCO_OLED_SDA, COCO_OLED_SCL, 400000);
  delay(80);
  uint8_t addrs[2] = {0x3C, 0x3D};
  for (uint8_t a : addrs) {
    Wire.beginTransmission(a);
    if (Wire.endTransmission() == 0) {
      g_oled_addr = a;
      if (g_oled.begin(SSD1306_SWITCHCAPVCC, a, true, false)) {
        g_oled_ready = true;
        break;
      }
    }
  }
  if (!g_oled_ready) return;
  g_oled.clearDisplay();
  coco_vn::draw_text(g_oled, 22, 3, "CoCoNắc", 2, SSD1306_WHITE);
  coco_vn::draw_text(g_oled, 14, 23, "Khởi động / Boot", 1, SSD1306_WHITE);
  g_oled.display();
}

static void oled_draw_battery_icon(int x, int y) {
  if (!g_batt_present) return;
  // Minimalist 14x7 battery icon + 2x3 positive cap
  g_oled.drawRect(x, y, 13, 7, SSD1306_WHITE);
  g_oled.fillRect(x + 13, y + 2, 2, 3, SSD1306_WHITE);
  int fill_w = (static_cast<int>(g_batt_pct) * 9 + 50) / 100;
  if (fill_w > 0) {
    g_oled.fillRect(x + 2, y + 2, constrain(fill_w, 1, 9), 3, SSD1306_WHITE);
  }
}

static void oled_show_boot_status() {
  if (!g_oled_ready) return;
  g_oled.clearDisplay();
  coco_vn::draw_text(g_oled, 16, 3, "CoCoNắc", 2, SSD1306_WHITE);
  oled_draw_battery_icon(112, 2);
  if (g_batt_present && g_batt_pct <= 15) {
    coco_vn::draw_text(g_oled, 18, 23, g_lang_mode == COCO_LANG_EN ? "Low battery!" : "Pin yếu / Low", 1, SSD1306_WHITE);
  } else if (g_lang_mode == COCO_LANG_VI) {
    coco_vn::draw_text(g_oled, 16, 23, "Sẵn sàng đo dừa", 1, SSD1306_WHITE);
  } else if (g_lang_mode == COCO_LANG_EN) {
    coco_vn::draw_text(g_oled, 28, 23, "Ready to tap", 1, SSD1306_WHITE);
  } else {
    coco_vn::draw_text(g_oled, 16, 23, "Sẵn sàng / Ready", 1, SSD1306_WHITE);
  }
  g_oled.display();
}

static void oled_show_result(
    const char* src_tag,
    uint8_t pred_class,
    const float* probs,
    float dsp_ms,
    float inf_ms) {
  g_has_last_result = true;
  if (src_tag != g_last_src) strncpy(g_last_src, src_tag, sizeof(g_last_src) - 1);
  g_last_src[sizeof(g_last_src) - 1] = '\0';
  g_last_pred = pred_class;
  for (int i = 0; i < 3; ++i) g_last_probs[i] = probs[i];
  g_last_total_ms = dsp_ms + inf_ms;

  if (!g_oled_ready) return;
  int conf_pct = static_cast<int>(lrintf(probs[pred_class] * 100.0f));

  g_oled.clearDisplay();
  g_oled.setTextWrap(false);

  if (conf_pct < 60) {
    coco_vn::draw_text(g_oled, 0, 3, g_lang_mode == COCO_LANG_EN ? "TAP AGAIN" : "GÕ LẠI", 2, SSD1306_WHITE);
    coco_vn::draw_text(g_oled, 0, 23, g_lang_mode == COCO_LANG_VI ? "Chưa rõ tiếng gõ" : "Tap again", 1, SSD1306_WHITE);
  } else {
    // Main result: big & clear with Vietnamese diacritics (top margin 3px for accents)
    coco_vn::draw_text(g_oled, 0, 3, coco_hero_text(pred_class), 2, SSD1306_WHITE);

    // Confidence % on top right
    g_oled.setTextSize(1);
    g_oled.setTextColor(SSD1306_WHITE);
    g_oled.setCursor(98, 7);
    g_oled.printf("%3d%%", conf_pct);

    // Subtle divider
    g_oled.drawFastHLine(0, 20, 128, SSD1306_WHITE);

    // Bottom line: bilingual subtitle
    coco_vn::draw_text(g_oled, 0, 23, coco_sub_text(pred_class), 1, SSD1306_WHITE);
  }
  g_oled.display();
}

// Clear a previous fruit decision without changing the existing screen layout.
static void clearLiveDisplay() {
  const float uncertain[3]={0,0,0};
  oled_show_result("LIVE",0,uncertain,0,0);
}

static void oled_show_ota(const char* ap_ssid) {
  if (!g_oled_ready) return;
  g_oled.clearDisplay();
  g_oled.setTextWrap(false);
  g_oled.setTextColor(SSD1306_WHITE);
  g_oled.setTextSize(1);
  g_oled.setCursor(0, 2);
  g_oled.printf("OTA %s", ap_ssid ? ap_ssid : "AP");
  g_oled.setCursor(0, 14);
  g_oled.print("http://192.168.4.1/");
  g_oled.setCursor(0, 24);
  g_oled.print("Hold BOOT 3s: exit");
  g_oled.display();
}

static void oled_show_status(const char* hero, const char* sub) {
  if (!g_oled_ready) return;
  g_oled.clearDisplay();
  g_oled.setTextWrap(false);
  coco_vn::draw_text(g_oled, 0, 3, hero, 2, SSD1306_WHITE);
  oled_draw_battery_icon(112, 2);
  g_oled.drawFastHLine(0, 20, 128, SSD1306_WHITE);
  coco_vn::draw_text(g_oled, 0, 23, sub, 1, SSD1306_WHITE);
  g_oled.display();
}

static void oled_show_ota_progress(int percent, bool flashing = false, bool paused = false) {
  if (!g_oled_ready) return;
  g_oled.clearDisplay();
  g_oled.setTextWrap(false);
  const char* title = (g_lang_mode == COCO_LANG_EN) ? "Update firmware" : "Cập nhật firmware";
  coco_vn::draw_text(g_oled, 0, 2, title, 1, SSD1306_WHITE);
  const int p = percent < 0 ? 0 : (percent > 100 ? 100 : percent);
  g_oled.drawRect(0, 16, 98, 13, SSD1306_WHITE);
  const int fillW = (94 * p) / 100;
  if (fillW > 0) g_oled.fillRect(2, 18, fillW, 9, SSD1306_WHITE);
  char label[8];
  if (flashing) strcpy(label, "OK");
  else if (paused) strcpy(label, "||");
  else snprintf(label, sizeof label, "%d%%", p);
  g_oled.setTextColor(SSD1306_WHITE);
  g_oled.setTextSize(1);
  g_oled.setCursor(102, 19);
  g_oled.print(label);
  g_oled.display();
}


#if COCO_AUTO_TAP
enum class AutoScreen { Idle, Progress, Result, Retry };
static AutoScreen screen=AutoScreen::Idle;
static unsigned screenCount=0,screenTarget=5,screenId=0;
static int screenClass=-1;

static void oled_auto_redraw() {
  const bool en=g_lang_mode==COCO_LANG_EN;
  char sub[24];
  switch(screen) {
    case AutoScreen::Progress:
      snprintf(sub,sizeof sub,"ID:%u  %u / %u",screenId,screenCount,screenTarget);
      oled_show_status(en?"MEASURING":"ĐANG ĐO",sub);
      break;
    case AutoScreen::Result:
      snprintf(sub,sizeof sub,"ID:%u > %u",screenId,screenId+1);
      oled_show_status(coco_hero_text(screenClass),sub);
      break;
    case AutoScreen::Retry:
      snprintf(sub,sizeof sub,"ID: %u",screenId);
      oled_show_status(en?"TAP AGAIN":"GÕ LẠI",sub);
      break;
    case AutoScreen::Idle:
      if(!screenId) oled_show_boot_status();
      else {
        snprintf(sub,sizeof sub,"ID:%u  0 / 5",screenId);
        oled_show_status(en?"READY":"SẴN SÀNG",sub);
      }
      break;
  }
}
static void oled_auto_idle(unsigned id) {
  screenId=id;
  screen=AutoScreen::Idle;
  g_has_last_result=false;
  oled_auto_redraw();
}
static void oled_show_tap_progress(unsigned id,unsigned taps,unsigned target) {
  screenId=id;
  screen=AutoScreen::Progress;
  screenCount=taps;
  screenTarget=target;
  g_has_last_result=false;
  oled_auto_redraw();
}
static void oled_auto_result(unsigned id,int label) {
  screen=label<0?AutoScreen::Retry:AutoScreen::Result;
  screenClass=label;
  screenId=id;
  g_has_last_result=false;
  oled_auto_redraw();
}
#else
static void oled_auto_redraw() { oled_show_status("BLE OTA", "Ready for update"); }
#endif

static void oled_language_changed(uint8_t mode) {
  g_lang_mode=mode;
  Preferences p;
  if (p.begin("coco-ui", false)) {
    p.putUChar("lang", mode);
    p.end();
  }
  if(g_has_last_result) oled_show_result(g_last_src,g_last_pred,g_last_probs,0,g_last_total_ms);
#if COCO_AUTO_TAP
  else oled_auto_redraw();
#else
  else oled_show_boot_status();
#endif
}
