#pragma once
#include "recovery_policy.h"
#include "ota_release.h"
#include <esp_ota_ops.h>
#include <esp_system.h>
#include <Preferences.h>
static void oled_show_status(const char*,const char*);

namespace recovery {
static uint32_t since=0;
static bool tracked=false;
static uint8_t failures=0;
static Confirmation confirmation;
static bool buttonWasDown=false;
static bool available() {
  const auto *running=esp_ota_get_running_partition();
  const auto *previous=esp_ota_get_next_update_partition(nullptr);
  esp_ota_img_states_t a,b;
  return running && previous && running!=previous &&
    esp_ota_get_state_partition(running,&a)==ESP_OK && a==ESP_OTA_IMG_VALID &&
    esp_ota_get_state_partition(previous,&b)==ESP_OK && b==ESP_OTA_IMG_VALID &&
    esp_ota_check_rollback_is_possible();
}
// SDK validates the fallback before marking the current application invalid.
// Native PENDING_VERIFY rollback still protects the first boot.
static void revert() {
  if(available()) {
    const auto *previous=esp_ota_get_next_update_partition(nullptr);
    const auto err=esp_ota_set_boot_partition(previous);
    Serial.printf("ROLLBACK error=%d\n",int(err));
    if(err==ESP_OK) ESP.restart();
  }
}
static void begin() {
  since=millis();
  const auto why=esp_reset_reason();
  const bool crashed=why==ESP_RST_PANIC || why==ESP_RST_INT_WDT ||
                     why==ESP_RST_TASK_WDT || why==ESP_RST_WDT;
  Preferences prefs;
  if(!prefs.begin("coco-guard",false)) return;
  const auto last=prefs.getULong64("boot",0);
  failures=consecutive(last,COCO_RELEASE,crashed);
  const auto next=marker(COCO_RELEASE,failures);
  tracked=(last==next || prefs.putULong64("boot",next)==sizeof(next));
  prefs.end();
  if(failures>=kFailureLimit) revert();
}
static bool request(bool idle) {
  if(!idle || !available()) return false;
  confirmation.arm(millis());
  oled_show_status("ROLLBACK","Tap BOOT to confirm");
  return true;
}
static void tick(bool idle) {
  const bool down=digitalRead(0)==LOW;
  if(confirmation.armed) {
    if(confirmation.poll(millis(),down,idle) && available()) revert();
    buttonWasDown=down;
    return;
  }
  buttonWasDown=down;
  if(!tracked || millis()-since<kWindowMs) return;
  tracked=false;
  Preferences prefs;
  if(prefs.begin("coco-guard",false)) {
    if(!prefs.remove("boot")) Serial.println("ERR clear boot marker");
    prefs.end();
  }
}
}
