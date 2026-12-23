#pragma once

#if COCO_BATCH_UPLOAD
#include "mic_batch.h"
#endif
namespace local_recorder {
static uint32_t lastDisplay=0,bootHeldSince=0;
static uint64_t lastSamples=0;
static bool stalled=false;

static void display() {
  auto s=microphone.stats();
  stalled=s.active && !s.warmup_left && lastSamples==s.samples;
  lastSamples=s.samples;
  if(!g_oled_ready)return;
  g_oled.clearDisplay();
  coco_vn::draw_text(g_oled,16,3,"CoCoNắc",2,SSD1306_WHITE);
  oled_draw_battery_icon(112,2);
  g_oled.setTextColor(SSD1306_WHITE);
  g_oled.setTextSize(1);
  g_oled.setCursor(10,23);
#if COCO_BATCH_UPLOAD
  if(mic_batch::enabled || mic_batch::pending || strcmp(mic_batch::state,"LOCAL"))
    g_oled.printf("%s %02us %c",mic_batch::state,mic_batch::seconds,(s.samples/16000)%2?'*':' ');
  else
#endif
  if(!s.active || stalled)g_oled.print("MIC STOP");
  else if(s.warmup_left)g_oled.print("MIC START");
  else if(s.read_errors || s.dma_overflows)g_oled.print("MIC DMA ERR");
  else g_oled.printf("MIC REC %02us %c",s.retained/16000,(s.samples/16000)%2?'*':' ');
  g_oled.display();
}

static void start() {
  const bool started=microphone.start();
  // Discard the normal half-second warmup. Require the DMA cursor to
  // advance again before confirming the new partition.
  delay(900);
  auto first=microphone.stats();
  delay(100);
  auto second=microphone.stats();
  const bool healthy=started && second.active && first.samples &&
      second.samples>first.samples && !second.read_errors && !second.dma_overflows;
#if COCO_BATCH_UPLOAD
  if(healthy)mic_batch::begin();
  ota::confirm(healthy && mic_batch::plain && mic_batch::wire);
#else
  ota::confirm(healthy);
#endif
  display();
  lastDisplay=millis();
  Serial.println(healthy?"READY MIC ONLY":"ERR mic_start");
}

static void tick() {
#if COCO_BLE_OTA
  if(digitalRead(0)==LOW){
    if(!bootHeldSince)bootHeldSince=millis();
    else if(millis()-bootHeldSince>=1500 && recovery::available()){
      oled_show_status("ROLLBACK","Restoring prior");
      delay(300);
      recovery::revert();
    }
  }else bootHeldSince=0;
#endif
#if COCO_BATCH_UPLOAD
  mic_batch::tick(ota::shortPress, display);
  ota::shortPress=false;
#endif
  if(millis()-g_last_batt_ms>=5000){
    g_last_batt_ms=millis();
    read_battery_status();
  }
  if(millis()-lastDisplay>=1000){
    lastDisplay=millis();
    display();
  }
  if(!Serial.available()){delay(2);return;}
  String cmd=Serial.readStringUntil('\n');
  cmd.trim();
  unsigned ms=0;
  if(cmd=="MICSTAT")micStats();
  else if(cmd=="MIC STOP")Serial.println(microphone.stop()?"OK MIC_STOP":"ERR mic_stop");
  else if(cmd=="MIC START")Serial.println(microphone.start()?"OK MIC_START":"ERR mic_start");
  else if(sscanf(cmd.c_str(),"MIC READ %u",&ms)==1)micRead(ms);
  else if(cmd=="MONITOR INFO" || cmd=="INFO")
    Serial.printf("COCO_MONITOR release=%u fp32=0 oled=%d rate=16000 bits=24 radio=off\n",
                  COCO_RELEASE,int(g_oled_ready));
  else if(cmd.startsWith("MONITOR "))monitor::pull(cmd.substring(8));
  else if(cmd=="OTA INFO")ota::identity();
  else if(cmd=="OTA START")ota::restart(true);
  else Serial.println("ERR mic_only");
}
}
