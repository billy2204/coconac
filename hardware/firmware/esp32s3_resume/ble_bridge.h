#pragma once
#include "smp_codec.h"
#include "ble_ota.h"
#include <esp_mac.h>

namespace coco_update {
constexpr char nusId[]="6e400001-b5a3-f393-e0a9-e50e24dcca9e";
static NimBLECharacteristic *uartTx=nullptr,*smpChar=nullptr;
static QueueHandle_t inbox=nullptr;
static bool testedBuzzer=false;
static uint32_t localUntil=0;
static uint8_t activeDigest[32];
static char identity[112];

struct Packet {
  uint32_t epoch;
  uint16_t conn,len;
  bool smp;
  uint8_t data[512];
};
class Incoming final: public NimBLECharacteristicCallbacks {
  void onWrite(NimBLECharacteristic* ch,NimBLEConnInfo& c) override {
    const auto v=ch->getValue();
    static Packet packet; // Serialized by the NimBLE host task
    if(!v.size() || v.size()>sizeof packet.data) return;
    Guard guard;
    if(peer!=c.getConnHandle()) return;
    packet.epoch=generation;
    packet.conn=peer;
    packet.smp=ch==smpChar;
    packet.len=v.size();
    memcpy(packet.data,v.data(),v.size());
    // A sender waits for the offset ACK before continuing.
    xQueueSend(inbox,&packet,0);
  }
};
static Incoming incoming;

static void sendTo(NimBLECharacteristic* ch,uint16_t conn,const uint8_t* p,size_t n) {
  const size_t mtu=std::max<uint16_t>(23,NimBLEDevice::getServer()->getPeerMTU(conn));
  while(n) {
    const size_t count=std::min(n,mtu-3);
    for(unsigned attempt=0;!ch->notify(p,count,conn);++attempt) {
      if(attempt>=3) return;
      delay(3);
    }
    p+=count; n-=count;
  }
}

static void localWindow(bool idle) {
  static uint32_t pressed=0;
  static bool armed=false;
  const uint32_t now=millis();
  if(localUntil && int32_t(now-localUntil)>=0) {
    localUntil=0;
    if(idle) oled_auto_redraw();
  }
  if(digitalRead(0)!=LOW) { pressed=0; armed=false; return; }
  if(!idle) { pressed=0; return; }
  if(recovery::confirmation.armed) { pressed=0; armed=false; return; }
  if(armed) return;
  if(!pressed) pressed=now;
  if(now-pressed>=3000) {
    armed=true;
    localUntil=now+60000;
    oled_show_status("BLE OTA","BIN 60s");
  }
}

// SMP offsets always count unmodified .ino.bin bytes. The legacy receiver
// counts its 128-byte envelope too. Both paths share a single staging area.
static uint8_t upload(const Packet& pkt,const coco_smp::Upload& u,bool idle,uint32_t& ack) {
  const bool start=u.off==0;
  {
    Guard guard;
    if(!readyForUpdate || generation!=pkt.epoch || disconnected ||
       (tx.state!=Idle && (!tx.smp || tx.state!=Receive))) return 10;
    if(tx.state==Receive) {
      ack=tx.received-128;
      if(tx.owner!=0xffff && tx.owner!=pkt.conn) return 10;
      if(start) {
        if(u.auth && !tx.local && !memcmp(tx.header,u.auth,48) && tx.total==u.total+128)
          return 0; // ACK lost or the same signed upload reconnected.
        if(!tx.local || u.auth || tx.owner!=pkt.conn || u.total!=tx.total-128) return 10;
        tx.received=128;
        ack=0;
      }
      if(u.off!=ack || !u.size) return 0;
      if(u.size>tx.total-tx.received || (u.total && u.total!=tx.total-128)) return 3;
      tx.owner=pkt.conn;
      if(!tx.put(pkt.conn,tx.received,u.data,u.size,millis())) return 3;
      ack+=u.size;
      return 0;
    }
    if(!start) return 6;
  }
  if(!idle) return 10;
  if(u.total<65536 || u.total>slot->size || u.size>u.total || u.data[0]!=0xe9) return 3;
  if(u.auth) {
    if(!ota::trusted(u.auth) || ota::le32(u.auth+8)<=COCO_RELEASE ||
       ota::le32(u.auth+12)!=u.total) return 3;
  } else if(!localUntil || int32_t(localUntil-millis())<=0) return 8;
  auto* app=(uint8_t*)heap_caps_malloc(u.total,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT);
  if(!app) return 2;
  Guard guard;
  if(tx.state!=Idle || pkt.epoch!=generation) { heap_caps_free(app); return 10; }
  tx.reset(0);
  tx.smp=true;
  tx.local=!u.auth;
  if(u.auth) memcpy(tx.header,u.auth,128);
  localUntil=0;
  tx.owner=pkt.conn;
  tx.received=128;
  tx.accept(app,u.total,millis());
  if(!tx.put(pkt.conn,128,u.data,u.size,millis())) { clearLocked(3); return 3; }
  ack=u.size;
  return 0;
}

static uint8_t lastRequest[8];
static uint32_t lastEpoch,lastOffset;
static void finishSmp(uint8_t error) {
  uint16_t conn;
  { Guard guard; if(lastEpoch!=generation) return; conn=peer; }
  coco_smp::Reply reply(lastRequest);
  reply.result(error?1:0,lastOffset);
  sendTo(smpChar,conn,reply.data,reply.finish());
}
static void dispatchSmp(const Packet& pkt,const uint8_t* frame,size_t n,bool idle) {
  if(frame[0]!=0 && frame[0]!=2) return;
  coco_smp::Reply reply(frame);
  bool image=frame[1]==0 && frame[4]==0 && frame[5]==1;
  if(image && frame[7]==0 && frame[0]==0) {
    reply.state(slotIndex,COCO_VERSION,activeDigest,!ota::pending());
  } else if(image && frame[7]==1 && frame[0]==2) {
    coco_smp::Upload request;
    uint32_t off=0;
    uint8_t rc=request.decode(frame+8,n-8)?upload(pkt,request,idle,off):3;
    bool complete;
    { Guard guard; complete=tx.smp && tx.state==Complete; }
    if(!rc && complete) {
      memcpy(lastRequest,frame,8);
      lastEpoch=pkt.epoch; lastOffset=off;
      return; // Final ACK follows successful image validation and flash.
    }
    reply.result(rc,off);
  } else reply.result(8);
  sendTo(smpChar,pkt.conn,reply.data,reply.finish());
}

static void command(uint16_t conn,const std::string& cmd,bool idle) {
  static uint32_t nextBeep=0;
  char status[240];
  const char* answer="ERR COMMAND";
  if(cmd=="STATUS" || cmd=="STATUS:1" || cmd=="STATUS:") {
    uint8_t phase;
    { Guard guard; phase=tx.state; }
    snprintf(status,sizeof status,"%s;MIC=%u;AI=%u;MV=%u;BAT=%d;BUZZER=%d;PWM=%u;OTA=%u;BIN=%u;ADC_HIGH=%u",
             identity,unsigned(microphone.active()),unsigned(g_self_test_ok),
             unsigned(g_batt_mv),g_batt_present?int(g_batt_pct):-1,COCO_BUZZER_PIN,
             unsigned(buzzer_pwm_ok),unsigned(phase),unsigned(localUntil!=0),
             unsigned(g_batt_present && g_batt_mv>coco_battery::kHigh));
    answer=status;
  } else if(cmd=="ROLLBACK") {
    answer=recovery::request(idle)?"PRESS BOOT 20s":"ERR NO VALID PREVIOUS";
  } else if(cmd=="BEEP" || cmd=="BEEP:1") {
    if(idle && (!nextBeep || int32_t(millis()-nextBeep)>=0)) {
      nextBeep=millis()+3000;
      buzzer_tone(2400,250);
      testedBuzzer=true;
      answer=buzzer_pwm_ok?"PWM OK GPIO10 2400Hz":"ERR PWM";
    } else answer="BUSY";
  } else if(cmd=="LANG:EN" || cmd=="LANG:VI" || cmd=="LANG:BI") {
    if(idle) {
      coco_info::pendingLanguage=cmd=="LANG:VI"?COCO_LANG_VI:cmd=="LANG:EN"?COCO_LANG_EN:COCO_LANG_BI;
      answer="OK";
    } else answer="BUSY";
  }
  sendTo(uartTx,conn,(const uint8_t*)answer,strlen(answer));
}

// Accept a text command per write or a MicroBlue ID/value across writes.
static void uart(const Packet& pkt,bool idle) {
  static std::string line;
  static bool framed=false;
  static uint32_t epoch=0;
  if(epoch!=pkt.epoch) { line.clear(); framed=false; epoch=pkt.epoch; }
  for(unsigned i=0;i<pkt.len;++i) {
    uint8_t b=pkt.data[i];
    if(b==1) { framed=true; line.clear(); }
    else if(b==2 && framed) line+=':';
    else if(b==3 && framed) { command(pkt.conn,line,idle); line.clear(); framed=false; }
    else if(b>=32 && b<=126) line+=char(b);
    else if(b!=10 && b!=13) { line.clear(); framed=false; return; }
    if(line.size()>48) { line.clear(); framed=false; return; }
  }
  if(!framed && !line.empty()) { command(pkt.conn,line,idle); line.clear(); }
}

static void pollBridge(bool idle) {
  if(!inbox || !readyForUpdate) return;
  static coco_smp::Stream stream;
  static uint32_t epoch=0,lastRx=0,watchdog=0;
  static int speed=-1;
  uint32_t since;
  uint16_t conn;
  Phase phase;
  {
    Guard guard;
    if(epoch!=generation) { epoch=generation; speed=-1; stream.used=0; }
    conn=peer; since=connectedAt; phase=tx.state;
  }
  auto* server=NimBLEDevice::getServer();
  if(millis()-watchdog>=2000) {
    watchdog=millis();
    auto* adv=NimBLEDevice::getAdvertising();
    if(!server->getConnectedCount() && !adv->isAdvertising()) adv->start();
  }
  const int fast=phase==Receive;
  if(conn!=0xffff && speed!=fast && millis()-since>=1000) {
    speed=fast;
    server->updateConnParams(conn,fast?12:24,fast?24:40,0,600);
  }
  if(phase!=Idle) localUntil=0;
  localWindow(idle && phase==Idle);
  static Packet pkt;
  if(!xQueueReceive(inbox,&pkt,0) || pkt.epoch!=epoch || pkt.conn!=conn) return;
  if(pkt.smp) {
    if(millis()-lastRx>3000) stream.used=0;
    lastRx=millis();
    stream.feed(pkt.data,pkt.len,[&](const uint8_t* p,size_t n){ dispatchSmp(pkt,p,n,idle); });
  } else uart(pkt,idle && phase==Idle);
}

static bool installBridge(NimBLEServer* server) {
  pinMode(0,INPUT_PULLUP);
  uint8_t a[6],b[6];
  if(esp_read_mac(a,ESP_MAC_EFUSE_FACTORY)!=ESP_OK || esp_read_mac(b,ESP_MAC_BT)!=ESP_OK ||
     esp_partition_get_sha256(esp_ota_get_running_partition(),activeDigest)!=ESP_OK) return false;
  auto format=[](char* s,uint8_t* m){
    snprintf(s,18,"%02X:%02X:%02X:%02X:%02X:%02X",m[0],m[1],m[2],m[3],m[4],m[5]);
  };
  char serial[18],bt[18];
  format(serial,a); format(bt,b);
  snprintf(identity,sizeof identity,"%s;FW=%s;MAC=%s;BTMAC=%s;BUILD=%u",
           COCO_PRODUCT,COCO_VERSION,serial,bt,unsigned(COCO_RELEASE));
  auto* nus=server->createService(nusId);
  auto* smp=server->createService("8d53dc1d-1db7-4cd3-868b-8a527460aa84");
  if(!nus || !smp) return false;
  constexpr auto write=NIMBLE_PROPERTY::WRITE|NIMBLE_PROPERTY::WRITE_NR;
  auto* rx=nus->createCharacteristic("6e400002-b5a3-f393-e0a9-e50e24dcca9e",write,64);
  uartTx=nus->createCharacteristic("6e400003-b5a3-f393-e0a9-e50e24dcca9e",NIMBLE_PROPERTY::NOTIFY,240);
  auto* id=nus->createCharacteristic("6e400004-b5a3-f393-e0a9-e50e24dcca9e",NIMBLE_PROPERTY::READ,112);
  smpChar=smp->createCharacteristic("da2e7828-fbce-4e01-ae9e-261174997c48",write|NIMBLE_PROPERTY::NOTIFY,512);
  inbox=xQueueCreate(8,sizeof(Packet));
  if(!inbox || !coco_gatt::describe(rx,"UART commands",true) ||
     !coco_gatt::describe(uartTx,"UART responses",true) ||
     !coco_gatt::describe(id,"CoCoNac device identity",true) ||
     !coco_gatt::describe(smpChar,"SMP firmware management (binary)")) return false;
  // The short read-only ID mirrors TactiWave. STATUS also includes the OTA build.
  char shortId[96];
  snprintf(shortId,sizeof shortId,"%s;FW=%s;MAC=%s;BTMAC=%s",COCO_PRODUCT,COCO_VERSION,serial,bt);
  id->setValue(shortId);
  rx->setCallbacks(&incoming);
  smpChar->setCallbacks(&incoming);
  return true;
}
}
