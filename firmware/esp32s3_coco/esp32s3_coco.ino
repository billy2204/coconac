// CoCo ESP32-S3 On-Device Coconut Maturity TinyML Firmware
// - TFLite Micro (int8) + ESP-NN 128-bit PIE SIMD kernels (CONFIG_NN_OPTIMIZED=y)
// - Model flatbuffer staged in 16-byte aligned Internal Dual-Port SRAM for zero-wait-state SIMD loads
// - Per-layer cycle & microsecond profiler (tflite::MicroProfilerInterface)
// - esp-dsp hardware SIMD 80 Hz Butterworth HPF + 2-for-1 Real-Packed 512-pt FFT + Sparse CSR Mel (40x20)
// - NimBLE GATT Server compatible with coconac-web (bleService.ts RQ v3.1)
// - USB-Serial/JTAG Hardware-In-The-Loop (HIL) Bit-Exact Verifier & Cycle-Accurate Benchmark

#include <Arduino.h>
#include <ESP_I2S.h>
#include <Wire.h>
#include <Update.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <NimBLEDevice.h>
#include "esp_cpu.h"
#include "esp_heap_caps.h"
#include "esp_timer.h"

#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/micro/micro_mutable_op_resolver.h"
#include "tensorflow/lite/micro/micro_profiler_interface.h"
#include "tensorflow/lite/schema/schema_generated.h"

#include "model_data.h"
#include "dsp_tables.h"
#include "coco_dsp.h"
#include "coco_vn_font.h"
#include "test_vectors.h"

// NimBLE UUIDs matching coconac-web/src/services/bleService.ts
static const char* kCocoServiceUuid      = "4fafc201-1fb5-459e-8fcc-c5c9c331914b";
static const char* kCharInferenceUuid    = "beb5483e-36e1-4688-b7f5-ea07361b26a8";
static const char* kCharTelemetryUuid    = "beb5483e-36e1-4688-b7f5-ea07361b26a9";
static const char* kCharControlUuid      = "beb5483e-36e1-4688-b7f5-ea07361b26aa";
static const char* kCharOtaControlUuid   = "beb5483e-36e1-4688-b7f5-ea07361b26ab";
static const char* kCharOtaDataUuid      = "beb5483e-36e1-4688-b7f5-ea07361b26ac";

// 48 KB 16-byte aligned Tensor Arena in fast internal single-cycle SRAM (for ESP-NN 128-bit PIE SIMD)
constexpr size_t kTensorArenaSize = 48 * 1024;
alignas(16) static uint8_t g_tensor_arena[kTensorArenaSize];

// Model flatbuffer staged in 16-byte aligned internal SRAM (eliminates SPI Flash DROM cache stalls!)
static uint8_t* g_model_sram = nullptr;
static bool g_model_in_sram = false;

// Lightweight per-layer TFLite Micro cycle profiler
class CocoLayerProfiler : public tflite::MicroProfilerInterface {
 public:
  static constexpr int kMaxEvents = 32;
  const char* tags[kMaxEvents];
  uint32_t cycles[kMaxEvents];
  int count = 0;
  bool enabled = false;
  uint32_t start_cyc_ = 0;

  void Reset() { count = 0; }

  uint32_t BeginEvent(const char* tag) override {
    if (!enabled || count >= kMaxEvents) return 0;
    int idx = count++;
    tags[idx] = tag;
    start_cyc_ = esp_cpu_get_cycle_count();
    return static_cast<uint32_t>(idx);
  }

  void EndEvent(uint32_t handle) override {
    if (!enabled || handle >= static_cast<uint32_t>(count)) return;
    cycles[handle] = esp_cpu_get_cycle_count() - start_cyc_;
  }
} g_profiler;

static const tflite::Model* g_model = nullptr;
static tflite::MicroMutableOpResolver<18> g_resolver;
static tflite::MicroInterpreter* g_interpreter = nullptr;
static TfLiteTensor* g_input = nullptr;
static TfLiteTensor* g_output = nullptr;
static bool g_tflm_ready = false;

static float g_in_scale = 1.0f;
static int32_t g_in_zp = 0;
static float g_out_scale = 1.0f;
static int32_t g_out_zp = 0;
static int g_num_classes = 3;

// NimBLE globals
static NimBLEServer* g_ble_server = nullptr;
static NimBLECharacteristic* g_inf_char = nullptr;
static NimBLECharacteristic* g_tel_char = nullptr;
static NimBLECharacteristic* g_ota_ctrl_char = nullptr;
static uint16_t g_seq_id = 1;
static bool g_ble_connected = false;
static bool g_ota_active = false;
static size_t g_ota_total = 0;
static size_t g_ota_written = 0;
static volatile bool g_ota_oled_dirty = false;
static bool g_ota_reboot_pending = false;

// 0.91" 128x32 I2C OLED (SSD1306) on conflict-free ESP32-S3 pins SDA=GPIO8, SCL=GPIO9
#define COCO_OLED_SDA 8
#define COCO_OLED_SCL 9
#define COCO_OLED_W 128
#define COCO_OLED_H 32

// 3V Buzzer on conflict-free GPIO 10 (set COCO_BUZZER_PASSIVE to 0 if using an Active 3V buzzer)
#define COCO_BUZZER_PIN 10
#define COCO_BUZZER_PASSIVE 1

// INMP441 (L/R tied to GND). Mic SD feeds the ESP32-S3 DIN pin.
#define COCO_I2S_WS 40
#define COCO_I2S_DIN 41
#define COCO_I2S_BCLK 42
static I2SClass g_mic;

// 2S 18650 Battery Voltage Monitor on ADC1_CH2 (GPIO 3, Wi-Fi/BLE conflict-free)
// Voltage divider: BAT(+) --[R1=220kΩ]--+--[R2=100kΩ]-- GND, tap to GPIO 3 (8.4V -> 2.625V)
#define COCO_BATT_PIN 3
#define COCO_BATT_R1_KOHM 220.0f
#define COCO_BATT_R2_KOHM 100.0f
#define COCO_BATT_DIV_RATIO ((COCO_BATT_R1_KOHM + COCO_BATT_R2_KOHM) / COCO_BATT_R2_KOHM)
#define COCO_BATT_MIN_MV 6400   // 3.20V x 2 (0% safe cutoff for 2S 18650)
#define COCO_BATT_MAX_MV 8400   // 4.20V x 2 (100% full charge)

static uint16_t g_batt_mv = 0;
static uint8_t g_batt_pct = 0;
static bool g_batt_present = false;
static uint32_t g_last_batt_ms = 0;

static void init_battery_adc() {
  analogReadResolution(12);
  analogSetPinAttenuation(COCO_BATT_PIN, ADC_11db);
}

static void read_battery_status() {
  uint32_t sum_mv = 0;
  constexpr int kSamples = 16;
  for (int i = 0; i < kSamples; ++i) {
    sum_mv += analogReadMilliVolts(COCO_BATT_PIN);
  }
  float pin_mv = static_cast<float>(sum_mv) / static_cast<float>(kSamples);
  float pack_mv = pin_mv * COCO_BATT_DIV_RATIO;

  // If divider is not connected (running USB-only with pin pulled low / floating < 3.0V)
  if (pack_mv < 3000.0f) {
    g_batt_present = false;
    g_batt_mv = 0;
    g_batt_pct = 0;
    return;
  }

  // Light EMA smoothing when already reading battery
  if (g_batt_present && g_batt_mv > 0) {
    pack_mv = 0.7f * static_cast<float>(g_batt_mv) + 0.3f * pack_mv;
  }
  g_batt_present = true;
  g_batt_mv = static_cast<uint16_t>(lrintf(pack_mv));
  int pct = static_cast<int>(lrintf(
      (pack_mv - static_cast<float>(COCO_BATT_MIN_MV)) * 100.0f /
      static_cast<float>(COCO_BATT_MAX_MV - COCO_BATT_MIN_MV)));
  g_batt_pct = static_cast<uint8_t>(constrain(pct, 0, 100));
}

static void buzzer_tone(uint16_t freq_hz, uint16_t duration_ms) {
#if COCO_BUZZER_PASSIVE
  tone(COCO_BUZZER_PIN, freq_hz, duration_ms);
  delay(duration_ms + 15);
  noTone(COCO_BUZZER_PIN);
#else
  (void)freq_hz;
  digitalWrite(COCO_BUZZER_PIN, HIGH);
  delay(duration_ms);
  digitalWrite(COCO_BUZZER_PIN, LOW);
  delay(15);
#endif
}

static void init_buzzer() {
  pinMode(COCO_BUZZER_PIN, OUTPUT);
  digitalWrite(COCO_BUZZER_PIN, LOW);
}

static void buzzer_beep_boot() {
  buzzer_tone(2400, 60);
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
    case 0:  // Dừa non: 1 tiếng bíp cao
      buzzer_tone(2600, 90);
      break;
    case 1:  // Dừa vừa: 2 tiếng bíp vui
      buzzer_tone(2000, 70);
      delay(35);
      buzzer_tone(2800, 110);
      break;
    case 2:  // Dừa già: 1 tiếng bíp trầm dài
      buzzer_tone(1200, 200);
      break;
    default:
      buzzer_tone(1000, 80);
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
static float g_last_probs[4] = {0.0f, 0.0f, 0.0f, 0.0f};
static float g_last_total_ms = 0.0f;
static volatile bool g_bench_requested = false;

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
  strncpy(g_last_src, src_tag, sizeof(g_last_src) - 1);
  g_last_src[sizeof(g_last_src) - 1] = '\0';
  g_last_pred = pred_class;
  for (int i = 0; i < 4; ++i) g_last_probs[i] = probs[i];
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

    // Bottom line: bilingual subtitle + BLE indicator
    coco_vn::draw_text(g_oled, 0, 23, coco_sub_text(pred_class), 1, SSD1306_WHITE);
    if (g_ble_connected) {
      g_oled.setTextSize(1);
      g_oled.setTextColor(SSD1306_WHITE);
      g_oled.setCursor(104, 23);
      g_oled.print("BLE*");
    }
  }
  g_oled.display();
}

// Serial command buffer allocated in PSRAM (saves 14 KB internal SRAM!)
static constexpr size_t kCmdBufSize = 14000;
static char* g_cmd_buf = nullptr;
static size_t g_cmd_pos = 0;

alignas(16) static float g_wave_buf[COCO_WINDOW_SAMPLES];
alignas(16) static int8_t g_qmel_buf[COCO_N_MELS * COCO_TARGET_FRAMES];

class CocoBleServerCallbacks : public NimBLEServerCallbacks {
  void onConnect(NimBLEServer* pServer, NimBLEConnInfo& connInfo) override {
    g_ble_connected = true;
    // Request minimum BLE 5.0 connection interval (7.5ms - 15ms) for maximum OTA throughput
    pServer->updateConnParams(connInfo.getConnHandle(), 6, 12, 0, 400);
  }
  void onDisconnect(NimBLEServer* pServer, NimBLEConnInfo& connInfo, int reason) override {
    g_ble_connected = false;
    NimBLEDevice::startAdvertising();
  }
} g_ble_callbacks;

static void update_ble_telemetry() {
  if (!g_tel_char) return;
  uint8_t pkt[8] = {0};
  uint16_t batt_mv = g_batt_present ? g_batt_mv : 0;
  uint8_t batt_pct = g_batt_present ? g_batt_pct : 0;
  uint16_t arena_div16 = g_tflm_ready ? static_cast<uint16_t>((g_interpreter->arena_used_bytes() + 15) / 16) : 0;
  pkt[0] = static_cast<uint8_t>(batt_mv & 0xFF);
  pkt[1] = static_cast<uint8_t>((batt_mv >> 8) & 0xFF);
  pkt[2] = batt_pct;
  pkt[3] = static_cast<uint8_t>(arena_div16 & 0xFF);
  pkt[4] = static_cast<uint8_t>((arena_div16 >> 8) & 0xFF);
  pkt[5] = 0;
  pkt[6] = static_cast<uint8_t>(g_num_classes);
  pkt[7] = 1;
  g_tel_char->setValue(pkt, sizeof(pkt));
}

static void notify_ble_inference(
    uint8_t pred_class,
    const float* probs,
    uint8_t quality_flag,
    uint16_t dsp_ms,
    uint16_t infer_ms,
    uint16_t total_ms) {
  if (!g_inf_char) return;
  uint8_t pkt[19] = {0};
  uint16_t seq = g_seq_id++;
  uint16_t p0 = static_cast<uint16_t>(constrain(lrintf(probs[0] * 10000.0f), 0, 10000));
  uint16_t p1 = static_cast<uint16_t>(constrain(lrintf(probs[1] * 10000.0f), 0, 10000));
  uint16_t p2 = (g_num_classes >= 3) ? static_cast<uint16_t>(constrain(lrintf(probs[2] * 10000.0f), 0, 10000)) : 0;

  pkt[0] = 1;
  pkt[1] = static_cast<uint8_t>(seq & 0xFF);
  pkt[2] = static_cast<uint8_t>((seq >> 8) & 0xFF);
  pkt[3] = static_cast<uint8_t>(g_num_classes);
  pkt[4] = pred_class;
  pkt[5] = static_cast<uint8_t>(p0 & 0xFF);
  pkt[6] = static_cast<uint8_t>((p0 >> 8) & 0xFF);
  pkt[7] = static_cast<uint8_t>(p1 & 0xFF);
  pkt[8] = static_cast<uint8_t>((p1 >> 8) & 0xFF);
  pkt[9] = static_cast<uint8_t>(p2 & 0xFF);
  pkt[10] = static_cast<uint8_t>((p2 >> 8) & 0xFF);
  pkt[11] = 0;
  pkt[12] = quality_flag;
  pkt[13] = static_cast<uint8_t>(dsp_ms & 0xFF);
  pkt[14] = static_cast<uint8_t>((dsp_ms >> 8) & 0xFF);
  pkt[15] = static_cast<uint8_t>(infer_ms & 0xFF);
  pkt[16] = static_cast<uint8_t>((infer_ms >> 8) & 0xFF);
  pkt[17] = static_cast<uint8_t>(total_ms & 0xFF);
  pkt[18] = static_cast<uint8_t>((total_ms >> 8) & 0xFF);

  g_inf_char->setValue(pkt, sizeof(pkt));
  if (g_ble_connected) {
    g_inf_char->notify();
  }
}

static void oled_show_ota_progress(const char* status_msg) {
  if (!g_oled_ready) return;
  g_oled.clearDisplay();
  coco_vn::draw_text(g_oled, 0, 3, "Cập nhật / Update", 1, SSD1306_WHITE);
  int pct = (g_ota_total > 0) ? static_cast<int>((g_ota_written * 100ULL) / g_ota_total) : 0;
  g_oled.setTextSize(1);
  g_oled.setTextColor(SSD1306_WHITE);
  g_oled.setCursor(100, 3);
  g_oled.printf("%3d%%", pct);
  g_oled.drawRect(0, 16, 128, 8, SSD1306_WHITE);
  int fw = (constrain(pct, 0, 100) * 124) / 100;
  if (fw > 0) g_oled.fillRect(2, 18, fw, 4, SSD1306_WHITE);
  (void)status_msg;
  g_oled.display();
}

static void apply_control_command(const char* cmd) {
  if (strncmp(cmd, "LANG:BI", 7) == 0) {
    g_lang_mode = COCO_LANG_BI;
  } else if (strncmp(cmd, "LANG:VI", 7) == 0) {
    g_lang_mode = COCO_LANG_VI;
  } else if (strncmp(cmd, "LANG:EN", 7) == 0) {
    g_lang_mode = COCO_LANG_EN;
  } else if (strncmp(cmd, "BENCH", 5) == 0) {
    g_bench_requested = true;
    return;
  }
  if (g_has_last_result) {
    oled_show_result(g_last_src, g_last_pred, g_last_probs, 0.0f, g_last_total_ms);
  }
}

class CocoControlCallbacks : public NimBLECharacteristicCallbacks {
  void onWrite(NimBLECharacteristic* pCharacteristic, NimBLEConnInfo& connInfo) override {
    std::string val = pCharacteristic->getValue();
    if (!val.empty()) {
      apply_control_command(val.c_str());
    }
  }
} g_ctrl_cb;

static void update_ota_ctrl_status(uint8_t status_code) {
  if (!g_ota_ctrl_char) return;
  uint8_t st[5];
  st[0] = status_code;
  uint32_t w = static_cast<uint32_t>(g_ota_written);
  st[1] = static_cast<uint8_t>(w & 0xFF);
  st[2] = static_cast<uint8_t>((w >> 8) & 0xFF);
  st[3] = static_cast<uint8_t>((w >> 16) & 0xFF);
  st[4] = static_cast<uint8_t>((w >> 24) & 0xFF);
  g_ota_ctrl_char->setValue(st, sizeof(st));
}

class CocoOtaCtrlCallbacks : public NimBLECharacteristicCallbacks {
  void onWrite(NimBLECharacteristic* pCharacteristic, NimBLEConnInfo& connInfo) override {
    std::string val = pCharacteristic->getValue();
    if (val.empty()) return;
    uint8_t op = static_cast<uint8_t>(val[0]);
    if (op == 0x01) {
      g_ota_total = UPDATE_SIZE_UNKNOWN;
      if (val.size() >= 5) {
        g_ota_total = static_cast<uint32_t>(static_cast<uint8_t>(val[1])) |
                      (static_cast<uint32_t>(static_cast<uint8_t>(val[2])) << 8) |
                      (static_cast<uint32_t>(static_cast<uint8_t>(val[3])) << 16) |
                      (static_cast<uint32_t>(static_cast<uint8_t>(val[4])) << 24);
      }
      g_ota_written = 0;
      g_ota_active = Update.begin(g_ota_total);
      update_ota_ctrl_status(g_ota_active ? 0x01 : 0xFF);
      g_ota_oled_dirty = true;
    } else if (op == 0x02 && g_ota_active) {
      bool ok = Update.end(true);
      g_ota_active = false;
      update_ota_ctrl_status(ok ? 0x02 : 0xFE);
      g_ota_oled_dirty = true;
      if (ok) {
        g_ota_reboot_pending = true;
      }
    } else if (op == 0x03 && g_ota_active) {
      Update.abort();
      g_ota_active = false;
      update_ota_ctrl_status(0x03);
      g_ota_oled_dirty = true;
    }
  }
} g_ota_ctrl_cb;

class CocoOtaDataCallbacks : public NimBLECharacteristicCallbacks {
  void onWrite(NimBLECharacteristic* pCharacteristic, NimBLEConnInfo& connInfo) override {
    if (!g_ota_active) return;
    std::string val = pCharacteristic->getValue();
    if (val.empty()) return;
    size_t w = Update.write(reinterpret_cast<uint8_t*>(&val[0]), val.size());
    g_ota_written += w;
    // Defer OLED redraw to loop() every 32 KB so BLE RX callback never stalls on I2C
    if ((g_ota_written & 0x7FFF) < val.size()) {
      g_ota_oled_dirty = true;
    }
  }
} g_ota_data_cb;

static void init_ble() {
  NimBLEDevice::init("CoCoNac");
  NimBLEDevice::setMTU(517);
  g_ble_server = NimBLEDevice::createServer();
  g_ble_server->setCallbacks(&g_ble_callbacks);

  NimBLEService* svc = g_ble_server->createService(kCocoServiceUuid);
  g_inf_char = svc->createCharacteristic(
      kCharInferenceUuid,
      NIMBLE_PROPERTY::READ | NIMBLE_PROPERTY::NOTIFY);
  g_tel_char = svc->createCharacteristic(
      kCharTelemetryUuid,
      NIMBLE_PROPERTY::READ);
  NimBLECharacteristic* ctrl_char = svc->createCharacteristic(
      kCharControlUuid,
      NIMBLE_PROPERTY::WRITE | NIMBLE_PROPERTY::WRITE_NR);
  ctrl_char->setCallbacks(&g_ctrl_cb);
  g_ota_ctrl_char = svc->createCharacteristic(
      kCharOtaControlUuid,
      NIMBLE_PROPERTY::READ | NIMBLE_PROPERTY::WRITE | NIMBLE_PROPERTY::WRITE_NR);
  g_ota_ctrl_char->setCallbacks(&g_ota_ctrl_cb);
  NimBLECharacteristic* ota_data = svc->createCharacteristic(
      kCharOtaDataUuid,
      NIMBLE_PROPERTY::WRITE | NIMBLE_PROPERTY::WRITE_NR);
  ota_data->setCallbacks(&g_ota_data_cb);

  update_ble_telemetry();
  svc->start();

  NimBLEAdvertising* adv = NimBLEDevice::getAdvertising();
  adv->addServiceUUID(kCocoServiceUuid);
  adv->enableScanResponse(true);
  adv->setName("CoCoNac");
  NimBLEDevice::startAdvertising();
}

static bool init_tflm() {
  // Stage model weights into 16-byte aligned internal dual-port SRAM if space permits (~12-32 KB)
  g_model_sram = static_cast<uint8_t*>(
      heap_caps_aligned_alloc(16, g_coco_model_data_len, MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT));
  if (g_model_sram != nullptr) {
    memcpy(g_model_sram, g_coco_model_data, g_coco_model_data_len);
    g_model = tflite::GetModel(g_model_sram);
    g_model_in_sram = true;
  } else {
    g_model = tflite::GetModel(g_coco_model_data);
    g_model_in_sram = false;
  }

  if (g_model->version() != TFLITE_SCHEMA_VERSION) {
    return false;
  }

  g_resolver.AddConv2D();
  g_resolver.AddDepthwiseConv2D();
  g_resolver.AddMaxPool2D();
  g_resolver.AddAveragePool2D();
  g_resolver.AddMean();
  g_resolver.AddReshape();
  g_resolver.AddFullyConnected();
  g_resolver.AddAdd();
  g_resolver.AddMul();
  g_resolver.AddConcatenation();
  g_resolver.AddSoftmax();
  g_resolver.AddPad();
  g_resolver.AddQuantize();
  g_resolver.AddDequantize();
  g_resolver.AddShape();
  g_resolver.AddStridedSlice();
  g_resolver.AddPack();

  static tflite::MicroInterpreter static_interpreter(
      g_model, g_resolver, g_tensor_arena, kTensorArenaSize, nullptr, &g_profiler);
  g_interpreter = &static_interpreter;

  if (g_interpreter->AllocateTensors() != kTfLiteOk) {
    return false;
  }

  g_input = g_interpreter->input(0);
  g_output = g_interpreter->output(0);
  g_in_scale = g_input->params.scale;
  g_in_zp = g_input->params.zero_point;
  g_out_scale = g_output->params.scale;
  g_out_zp = g_output->params.zero_point;
  g_num_classes = g_output->dims->data[g_output->dims->size - 1];
  return true;
}

static inline int hex_nibble(char c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return c - 'a' + 10;
  if (c >= 'A' && c <= 'F') return c - 'A' + 10;
  return -1;
}

static void decode_probs(const int8_t* q_out, float* probs, uint8_t* best_cls) {
  int best = 0;
  for (int c = 0; c < g_num_classes; ++c) {
    probs[c] = (static_cast<float>(q_out[c]) - static_cast<float>(g_out_zp)) * g_out_scale;
    if (q_out[c] > q_out[best]) best = c;
  }
  *best_cls = static_cast<uint8_t>(best);
}

static void print_info_json() {
  Serial.printf(
      "{\"cmd\":\"INFO\",\"ok\":%s,\"chip\":\"%s\",\"rev\":%d,\"cpu_mhz\":%u,"
      "\"flash_bytes\":%u,\"psram_bytes\":%u,\"free_sram\":%u,\"free_psram\":%u,"
      "\"esp_nn_simd\":true,\"esp_dsp_simd\":true,\"oled_ready\":%s,\"oled_addr\":%u,"
      "\"weights_in_sram\":%s,\"mel_norm_peak_db\":%d,"
      "\"model_bytes\":%u,\"arena_capacity\":%u,\"arena_used_bytes\":%u,"
      "\"in_bytes\":%u,\"in_scale\":%.9g,\"in_zp\":%d,"
      "\"num_classes\":%d,\"out_scale\":%.9g,\"out_zp\":%d}\n",
      g_tflm_ready ? "true" : "false",
      ESP.getChipModel(),
      ESP.getChipRevision(),
      ESP.getCpuFreqMHz(),
      ESP.getFlashChipSize(),
      ESP.getPsramSize(),
      heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT),
      heap_caps_get_free_size(MALLOC_CAP_SPIRAM),
      g_oled_ready ? "true" : "false",
      g_oled_addr,
      g_model_in_sram ? "true" : "false",
      COCO_MEL_NORM_PEAK_DB,
      g_coco_model_data_len,
      static_cast<unsigned>(kTensorArenaSize),
      g_tflm_ready ? static_cast<unsigned>(g_interpreter->arena_used_bytes()) : 0U,
      g_tflm_ready ? static_cast<unsigned>(g_input->bytes) : 0U,
      g_in_scale,
      static_cast<int>(g_in_zp),
      g_num_classes,
      g_out_scale,
      static_cast<int>(g_out_zp));
}

static inline TfLiteStatus coco_invoke() {
  return g_interpreter->Invoke();
}

static void run_profile_json() {
  if (!g_tflm_ready) {
    Serial.println("{\"cmd\":\"PROFILE\",\"ok\":false}");
    return;
  }
  memcpy(g_input->data.int8, kCocoTestExpectedInputInt8, 800);
  coco_invoke();  // warmup
  g_profiler.Reset();
  g_profiler.enabled = true;
  coco_invoke();
  g_profiler.enabled = false;

  const float mhz = static_cast<float>(ESP.getCpuFreqMHz());
  uint32_t total_cyc = 0;
  Serial.print("{\"cmd\":\"PROFILE\",\"ok\":true,\"layers\":[");
  for (int i = 0; i < g_profiler.count; ++i) {
    uint32_t cyc = g_profiler.cycles[i];
    total_cyc += cyc;
    Serial.printf(
        "%s{\"idx\":%d,\"op\":\"%s\",\"cycles\":%u,\"us\":%.2f}",
        (i > 0 ? "," : ""),
        i,
        g_profiler.tags[i] ? g_profiler.tags[i] : "OP",
        cyc,
        static_cast<float>(cyc) / mhz);
  }
  Serial.printf("],\"total_layer_cycles\":%u,\"total_layer_us\":%.2f}\n",
                total_cyc, static_cast<float>(total_cyc) / mhz);
}

static void run_on_device_benchmark(int n_iters = 200) {
  if (!g_tflm_ready) {
    Serial.println("{\"cmd\":\"BENCH\",\"ok\":false,\"err\":\"TFLM_NOT_READY\"}");
    return;
  }

  memcpy(g_input->data.int8, kCocoTestExpectedInputInt8, 800);
  for (int w = 0; w < 20; ++w) {
    coco_invoke();
  }

  int8_t ref_q_out[4] = {0};
  float ref_probs[4] = {0.0f};
  uint8_t ref_pred = 0;
  for (int c = 0; c < g_num_classes; ++c) {
    ref_q_out[c] = g_output->data.int8[c];
  }
  decode_probs(ref_q_out, ref_probs, &ref_pred);

  int max_out_q_diff = 0;
  for (int c = 0; c < g_num_classes && c < COCO_TEST_OUT_LEN; ++c) {
    int d = abs(static_cast<int>(ref_q_out[c]) - static_cast<int>(kCocoTestExpectedOutputInt8[c]));
    if (d > max_out_q_diff) max_out_q_diff = d;
  }

  uint8_t qflag = 0;
  const int n_dsp_iters = 100;
  int64_t t0 = esp_timer_get_time();
  uint32_t c0 = esp_cpu_get_cycle_count();
  for (int i = 0; i < n_dsp_iters; ++i) {
    coco_preprocess_raw(kCocoTestRawAudio, COCO_TEST_RAW_LEN, g_wave_buf, &qflag);
  }
  uint32_t c_pre = (esp_cpu_get_cycle_count() - c0) / n_dsp_iters;
  float pre_us = static_cast<float>(esp_timer_get_time() - t0) / n_dsp_iters;

  t0 = esp_timer_get_time();
  c0 = esp_cpu_get_cycle_count();
  for (int i = 0; i < n_dsp_iters; ++i) {
    coco_extract_log_mel_quantized(kCocoTestPreprocWave, g_in_scale, g_in_zp, g_qmel_buf, nullptr);
  }
  uint32_t c_mel = (esp_cpu_get_cycle_count() - c0) / n_dsp_iters;
  float mel_us = static_cast<float>(esp_timer_get_time() - t0) / n_dsp_iters;

  int max_mel_q_diff = 0;
  float sum_mel_q_diff = 0.0f;
  for (int i = 0; i < 800; ++i) {
    int d = abs(static_cast<int>(g_qmel_buf[i]) - static_cast<int>(kCocoTestExpectedInputInt8[i]));
    if (d > max_mel_q_diff) max_mel_q_diff = d;
    sum_mel_q_diff += d;
  }
  float mean_mel_q_diff = sum_mel_q_diff / 800.0f;

  memcpy(g_input->data.int8, g_qmel_buf, 800);
  t0 = esp_timer_get_time();
  c0 = esp_cpu_get_cycle_count();
  for (int i = 0; i < n_iters; ++i) {
    coco_invoke();
  }
  uint32_t c_inf = (esp_cpu_get_cycle_count() - c0) / n_iters;
  float inf_us = static_cast<float>(esp_timer_get_time() - t0) / n_iters;

  int8_t e2e_q_out[4] = {0};
  float e2e_probs[4] = {0.0f};
  uint8_t e2e_pred = 0;
  for (int c = 0; c < g_num_classes; ++c) {
    e2e_q_out[c] = g_output->data.int8[c];
  }
  decode_probs(e2e_q_out, e2e_probs, &e2e_pred);

  float total_us = pre_us + mel_us + inf_us;
  uint16_t dsp_ms_u16 = static_cast<uint16_t>(lrintf((pre_us + mel_us) / 1000.0f));
  uint16_t inf_ms_u16 = static_cast<uint16_t>(lrintf(inf_us / 1000.0f));
  uint16_t tot_ms_u16 = static_cast<uint16_t>(lrintf(total_us / 1000.0f));
  notify_ble_inference(e2e_pred, e2e_probs, qflag, dsp_ms_u16, inf_ms_u16, tot_ms_u16);
  oled_show_result("BNC", e2e_pred, e2e_probs, (pre_us + mel_us) / 1000.0f, inf_us / 1000.0f);
  buzzer_beep_result(e2e_pred, static_cast<int>(lrintf(e2e_probs[e2e_pred] * 100.0f)));

  Serial.printf(
      "{\"cmd\":\"BENCH\",\"ok\":true,\"sample_id\":\"%s\",\"true_label\":%d,"
      "\"iters\":%d,\"model_bytes\":%u,\"arena_used_bytes\":%u,\"weights_in_sram\":%s,"
      "\"preprocess_us\":%.2f,\"preprocess_cycles\":%u,"
      "\"mel_us\":%.2f,\"mel_cycles\":%u,"
      "\"infer_us\":%.2f,\"infer_cycles\":%u,"
      "\"total_us\":%.2f,\"total_ms\":%.4f,"
      "\"mel_q_mae\":%.4f,\"mel_q_max_diff\":%d,"
      "\"ref_out_q_max_diff\":%d,\"ref_q_out\":[%d,%d,%d],\"ref_pred\":%u,"
      "\"e2e_q_out\":[%d,%d,%d],\"e2e_probs\":[%.5f,%.5f,%.5f],\"e2e_pred\":%u}\n",
      COCO_TEST_SAMPLE_ID,
      COCO_TEST_TRUE_LABEL,
      n_iters,
      g_coco_model_data_len,
      static_cast<unsigned>(g_interpreter->arena_used_bytes()),
      g_model_in_sram ? "true" : "false",
      pre_us,
      c_pre,
      mel_us,
      c_mel,
      inf_us,
      c_inf,
      total_us,
      total_us / 1000.0f,
      mean_mel_q_diff,
      max_mel_q_diff,
      max_out_q_diff,
      ref_q_out[0], ref_q_out[1], (g_num_classes >= 3 ? ref_q_out[2] : 0),
      ref_pred,
      e2e_q_out[0], e2e_q_out[1], (g_num_classes >= 3 ? e2e_q_out[2] : 0),
      e2e_probs[0], e2e_probs[1], (g_num_classes >= 3 ? e2e_probs[2] : 0.0f),
      e2e_pred);
}

static void handle_infer_int8(const char* hex_str) {
  while (*hex_str == ' ') hex_str++;
  for (int i = 0; i < 800; ++i) {
    int hi = hex_nibble(hex_str[2 * i]);
    int lo = hex_nibble(hex_str[2 * i + 1]);
    if (hi < 0 || lo < 0) {
      Serial.printf("{\"cmd\":\"INFER_INT8\",\"ok\":false,\"err\":\"BAD_HEX\",\"idx\":%d}\n", i);
      return;
    }
    g_input->data.int8[i] = static_cast<int8_t>((hi << 4) | lo);
  }

  int64_t t0 = esp_timer_get_time();
  uint32_t c0 = esp_cpu_get_cycle_count();
  TfLiteStatus st = coco_invoke();
  uint32_t cyc = esp_cpu_get_cycle_count() - c0;
  float us = static_cast<float>(esp_timer_get_time() - t0);

  if (st != kTfLiteOk) {
    Serial.println("{\"cmd\":\"INFER_INT8\",\"ok\":false,\"err\":\"INVOKE_FAIL\"}");
    return;
  }

  int8_t q_out[4] = {0};
  float probs[4] = {0.0f};
  uint8_t pred = 0;
  for (int c = 0; c < g_num_classes; ++c) {
    q_out[c] = g_output->data.int8[c];
  }
  decode_probs(q_out, probs, &pred);
  oled_show_result("Q8", pred, probs, 0.0f, us / 1000.0f);

  Serial.printf(
      "{\"cmd\":\"INFER_INT8\",\"ok\":true,\"q_out\":[%d,%d,%d],"
      "\"probs\":[%.6f,%.6f,%.6f],\"pred\":%u,\"infer_us\":%.2f,\"cycles\":%u}\n",
      q_out[0], q_out[1], (g_num_classes >= 3 ? q_out[2] : 0),
      probs[0], probs[1], (g_num_classes >= 3 ? probs[2] : 0.0f),
      pred, us, cyc);
}

static void handle_infer_wave(const char* hex_str) {
  while (*hex_str == ' ') hex_str++;
  for (int i = 0; i < 3200; ++i) {
    int n0 = hex_nibble(hex_str[4 * i]);
    int n1 = hex_nibble(hex_str[4 * i + 1]);
    int n2 = hex_nibble(hex_str[4 * i + 2]);
    int n3 = hex_nibble(hex_str[4 * i + 3]);
    if (n0 < 0 || n1 < 0 || n2 < 0 || n3 < 0) {
      Serial.printf("{\"cmd\":\"INFER_WAVE\",\"ok\":false,\"err\":\"BAD_HEX\",\"idx\":%d}\n", i);
      return;
    }
    uint16_t lo = static_cast<uint16_t>((n0 << 4) | n1);
    uint16_t hi = static_cast<uint16_t>((n2 << 4) | n3);
    int16_t pcm = static_cast<int16_t>(lo | (hi << 8));
    g_wave_buf[i] = static_cast<float>(pcm) * (1.0f / 32767.0f);
  }

  int64_t t0 = esp_timer_get_time();
  coco_extract_log_mel_quantized(g_wave_buf, g_in_scale, g_in_zp, g_input->data.int8, nullptr);
  float mel_us = static_cast<float>(esp_timer_get_time() - t0);

  int64_t t1 = esp_timer_get_time();
  TfLiteStatus st = coco_invoke();
  float inf_us = static_cast<float>(esp_timer_get_time() - t1);

  if (st != kTfLiteOk) {
    Serial.println("{\"cmd\":\"INFER_WAVE\",\"ok\":false,\"err\":\"INVOKE_FAIL\"}");
    return;
  }

  int8_t q_out[4] = {0};
  float probs[4] = {0.0f};
  uint8_t pred = 0;
  for (int c = 0; c < g_num_classes; ++c) {
    q_out[c] = g_output->data.int8[c];
  }
  decode_probs(q_out, probs, &pred);
  oled_show_result("WAV", pred, probs, mel_us / 1000.0f, inf_us / 1000.0f);

  Serial.printf(
      "{\"cmd\":\"INFER_WAVE\",\"ok\":true,\"q_out\":[%d,%d,%d],"
      "\"probs\":[%.6f,%.6f,%.6f],\"pred\":%u,\"mel_us\":%.2f,\"infer_us\":%.2f}\n",
      q_out[0], q_out[1], (g_num_classes >= 3 ? q_out[2] : 0),
      probs[0], probs[1], (g_num_classes >= 3 ? probs[2] : 0.0f),
      pred, mel_us, inf_us);
}

static void process_command(char* line) {
  while (*line == ' ' || *line == '\r' || *line == '\n') line++;
  if (*line == '\0') return;

  if (strncmp(line, "PING", 4) == 0) {
    Serial.println("{\"cmd\":\"PING\",\"ok\":true,\"fw\":\"coco-esp32s3-simd-v2\"}");
  } else if (strncmp(line, "INFO", 4) == 0) {
    print_info_json();
  } else if (strncmp(line, "PROFILE", 7) == 0) {
    run_profile_json();
  } else if (strncmp(line, "BENCH", 5) == 0) {
    int iters = 200;
    if (strlen(line) > 6) {
      int parsed = atoi(line + 6);
      if (parsed >= 10 && parsed <= 2000) iters = parsed;
    }
    run_on_device_benchmark(iters);
  } else if (strncmp(line, "LANG:", 5) == 0) {
    apply_control_command(line);
    Serial.printf("{\"cmd\":\"LANG\",\"ok\":true,\"mode\":%u}\n", static_cast<unsigned>(g_lang_mode));
  } else if (strncmp(line, "INFER_INT8 ", 11) == 0) {
    handle_infer_int8(line + 11);
  } else if (strncmp(line, "INFER_WAVE ", 11) == 0) {
    handle_infer_wave(line + 11);
  } else {
    Serial.println("{\"ok\":false,\"err\":\"UNKNOWN_CMD\"}");
  }
}

void setup() {
  Serial.setRxBufferSize(16384);
  Serial.begin(115200);
  delay(300);

  g_cmd_buf = static_cast<char*>(heap_caps_malloc(kCmdBufSize, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT));
  if (!g_cmd_buf) {
    g_cmd_buf = static_cast<char*>(malloc(kCmdBufSize));
  }

  g_mic.setPins(COCO_I2S_BCLK, COCO_I2S_WS, -1, COCO_I2S_DIN, -1);
  init_battery_adc();
  read_battery_status();
  init_buzzer();
  init_oled();
  coco_dsp_init();
  g_tflm_ready = init_tflm();
  init_ble();
  oled_show_boot_status();
  buzzer_beep_boot();

  print_info_json();
  run_on_device_benchmark(200);
}

void loop() {
  if (g_ota_oled_dirty) {
    g_ota_oled_dirty = false;
    oled_show_ota_progress("");
  }
  if (g_ota_reboot_pending) {
    delay(400);
    ESP.restart();
  }
  if (g_bench_requested) {
    g_bench_requested = false;
    run_on_device_benchmark(50);
  }
  if (!g_ota_active && (millis() - g_last_batt_ms >= 5000)) {
    g_last_batt_ms = millis();
    read_battery_status();
    update_ble_telemetry();
  }
  while (Serial.available() > 0 && g_cmd_buf != nullptr) {
    char c = static_cast<char>(Serial.read());
    if (c == '\n') {
      g_cmd_buf[g_cmd_pos] = '\0';
      process_command(g_cmd_buf);
      g_cmd_pos = 0;
    } else if (c != '\r') {
      if (g_cmd_pos + 1 < kCmdBufSize) {
        g_cmd_buf[g_cmd_pos++] = c;
      }
    }
  }
  delay(1);
}
