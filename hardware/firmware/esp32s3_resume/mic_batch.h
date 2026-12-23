#pragma once
#include <mbedtls/gcm.h>
#include "monitor_keys.h" // generated in private staging directory
#include <NimBLEDevice.h>

namespace mic_batch {
constexpr unsigned count=448000, payloadBytes=1344000;
struct __attribute__((packed)) Header {
  uint64_t device;
  uint32_t release, sequence, rate, frames;
  uint64_t first;
  uint32_t errors, overflows, connectMs;
};
static_assert(sizeof(Header)==44);
constexpr unsigned bytes=sizeof(Header)+payloadBytes;
static uint8_t *plain=nullptr,*wire=nullptr;
static uint64_t first=0;
static uint32_t errors=0,overflows=0,sequence=0,readyAt=0;
static bool enabled=false,pending=false,otaMode=false,enterOta=false,enterRollback=false;
static const char* state="LOCAL";
static uint32_t seconds=0;

static void arm() {
  auto s=microphone.stats();
  first=s.samples+8000; // skip 500 ms of settling after powering down BLE
  errors=s.read_errors;
  overflows=s.dma_overflows;
  seconds=0;
  readyAt=millis();
  state="REC";
}

static void begin() {
  plain=(uint8_t*)heap_caps_malloc(bytes,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT);
  wire=(uint8_t*)heap_caps_malloc(bytes+28,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT);
  enabled=false;
  pending=false;
  state=(plain && wire)?"IDLE":"NO RAM";
}

static bool snapshot() {
  int32_t block[256];
  auto out=plain+sizeof(Header);
  for(unsigned i=0;i<count;i+=256){
    unsigned n=std::min(256u,count-i);
    if(!microphone.copyRange(first+i,n,block))return false;
    for(unsigned j=0;j<n;++j){
      uint32_t v=uint32_t(block[j])>>8;
      *out++=v;*out++=v>>8;*out++=v>>16;
    }
  }
  auto s=microphone.stats();
  if(s.read_errors!=errors || s.dma_overflows!=overflows)return false;
  Header h{ESP.getEfuseMac(),COCO_RELEASE,++sequence,16000,count,first,0,0,0};
  memcpy(plain,&h,sizeof h);
  return true;
}

// No IP transport. Only the authenticated connection receives audio.
constexpr char serviceId[]="acf01800-c074-4dcc-99f9-47ad98ad1852";
constexpr char controlId[]="acf01801-c074-4dcc-99f9-47ad98ad1852";
constexpr char dataId[]="acf01802-c074-4dcc-99f9-47ad98ad1852";
constexpr unsigned wireBytes=bytes+28;
struct Write {uint16_t peer; uint8_t len,data[29];};
static QueueHandle_t commands=nullptr;
class Receiver final: public NimBLECharacteristicCallbacks {
  void onWrite(NimBLECharacteristic* c,NimBLEConnInfo& peer) override {
    auto v=c->getValue();
    if(v.size()!=29 && v.size()!=4)return;
    Write w{peer.getConnHandle(),uint8_t(v.size()),{}};
    memcpy(w.data,v.data(),v.size());
    xQueueSend(commands,&w,0);
  }
};
static Receiver receiver;

static bool exchange(NimBLEServer* server,NimBLECharacteristic* tx,
                     mbedtls_gcm_context& gcm,uint8_t* aad){
  uint32_t started=millis(),last=started,pos=0;
  uint16_t peer=BLE_HS_CONN_HANDLE_NONE;
  unsigned budget=0;
  uint8_t packet[512];
  bool proof=false;
  uint32_t bootDown=0;
  while(true){
    if(digitalRead(0)==LOW){
      if(!bootDown)bootDown=millis();
      else if(millis()-bootDown>=1500 && recovery::available()){
        oled_show_status("ROLLBACK","Restoring prior");
        delay(300);
        recovery::revert();
      }
    }else bootDown=0;
    // Only time out mid-transfer, never while waiting for the Mac in IDLE/TX.
    if(proof && millis()-last>15000)return false;
    Write w;
    if(xQueueReceive(commands,&w,0)==pdTRUE && (!proof || peer==w.peer)){
      if(w.len==29){
        uint8_t ctrl=0;
        if(mbedtls_gcm_auth_decrypt(&gcm,1,w.data,12,aad,proof?44:20,
                                    w.data+13,16,w.data+12,&ctrl))continue;
        if(proof){
          if(pos==wireBytes && (ctrl=='S' || ctrl=='N' || ctrl=='O' || ctrl=='X')){
            enabled=ctrl=='N';
            enterOta=ctrl=='O';
            enterRollback=ctrl=='X';
            delay(120);
            return true;
          }
          continue;
        }
        if(ctrl=='G'){
          enabled=true;
          pending=false;
          delay(80);
          return true;
        }
        if(ctrl=='O'){
          enterOta=true;
          enabled=false;
          pending=false;
          delay(80);
          return true;
        }
        if(ctrl=='X'){
          enterRollback=true;
          enabled=false;
          pending=false;
          delay(80);
          return true;
        }
        if(ctrl!='R' || !pending)continue;
        peer=w.peer;
        unsigned mtu=server->getPeerMTU(peer);
        if(mtu<33)return false;
        budget=std::min(508u,mtu-7);
        server->setDataLen(peer,251);
        server->updateConnParams(peer,12,24,0,400);
        uint32_t elapsed=millis()-started;
        memcpy(plain+offsetof(Header,connectMs),&elapsed,sizeof elapsed);
        memcpy(aad+20,w.data,12);
        esp_fill_random(wire,12);
        if(mbedtls_gcm_crypt_and_tag(&gcm,MBEDTLS_GCM_ENCRYPT,bytes,wire,12,
            aad,32,plain,wire+12,16,wire+12+bytes))return false;
        memcpy(aad+32,wire,12);
        proof=true;
        last=millis();
      }else if(proof){
        uint32_t offset;
        memcpy(&offset,w.data,4);
        if(offset<wireBytes && offset<=pos){pos=offset;last=millis();}
      }
    }
    if(proof && !server->getConnectedCount())return false;
    if(proof && pos<wireBytes){
      unsigned n=std::min<unsigned>(budget,wireBytes-pos);
      memcpy(packet,&pos,4);
      memcpy(packet+4,wire+pos,n);
      if(tx->notify(packet,n+4,peer)){pos+=n;last=millis();}
      delay(1);
    }else delay(5);
  }
  return false;
}

static bool advertise(mbedtls_gcm_context& gcm) {
  NimBLEDevice::setMTU(517);
  auto* server=NimBLEDevice::createServer();
  if(!server)return false;
  server->advertiseOnDisconnect(false);
  auto* service=server->createService(serviceId);
  auto* dis=server->createService("180A");
  auto* bas=server->createService("180F");
  if(!service || !dis || !bas)return false;
  auto* rx=service->createCharacteristic(controlId,NIMBLE_PROPERTY::READ|NIMBLE_PROPERTY::WRITE,29);
  auto* tx=service->createCharacteristic(dataId,NIMBLE_PROPERTY::NOTIFY,512);
  auto* model=dis->createCharacteristic("2A24",NIMBLE_PROPERTY::READ,24);
  auto* version=dis->createCharacteristic("2A26",NIMBLE_PROPERTY::READ,24);
  auto* level=bas->createCharacteristic("2A19",NIMBLE_PROPERTY::READ,1);
  if(!rx || !tx || !model || !version || !level)return false;
  model->setValue(COCO_PRODUCT);
  version->setValue(COCO_VERSION);
  level->setValue(&g_batt_pct,1);
  uint8_t aad[44]={'C','C','1','0'};
  esp_fill_random(aad+4,16);
  rx->setValue(aad,20);
  rx->setCallbacks(&receiver);
  if(!server->start())return false;
  auto* adv=NimBLEDevice::getAdvertising();
  if(!adv)return false;
  adv->enableScanResponse(true);
  if(!adv->addServiceUUID(serviceId) || !adv->setName(COCO_PRODUCT) || !adv->start())return false;
  bool ok=exchange(server,tx,gcm,aad);
  adv->stop();
  for(auto conn:server->getPeerDevices())server->disconnect(conn);
  for(unsigned i=0;i<100 && server->getConnectedCount();i++)delay(10);
  return ok;
}

static bool upload() {
  if(!commands)commands=xQueueCreate(8,sizeof(Write));
  if(!commands)return false;
  xQueueReset(commands);
  if(!NimBLEDevice::init(COCO_PRODUCT))return false;
  mbedtls_gcm_context gcm;
  mbedtls_gcm_init(&gcm);
  bool ok=!mbedtls_gcm_setkey(&gcm,MBEDTLS_CIPHER_ID_AES,monitorKey,256)
          && advertise(gcm);
  mbedtls_gcm_free(&gcm);
  if(!NimBLEDevice::deinit(true)){ESP.restart();return false;}
  return ok;
}

static void tick(bool pressed,void (*display)()) {
  if(!plain || !wire)return;
  if(pressed && !enabled){
    enabled=true;
    pending=false;
    arm();
    display();
    return;
  }
  if(enabled && !pending){
    auto s=microphone.stats();
    if(!s.active || millis()-readyAt>40000 || s.read_errors!=errors || s.dma_overflows!=overflows) {
      enabled=false;state="DMA ERR";display();return;
    }
    if(s.samples<first)return;
    seconds=(s.samples-first)/16000;
    if(s.samples-first<count)return;
    if(!snapshot()){enabled=false;state="COPY ERR";display();return;}
    pending=true;
  }
  // Always advertise BLE when IDLE (waiting for 'G'/'O'/'X') or TX (clip ready for 'R').
  state=pending?"BLE TX":"IDLE";
  seconds=pending?28:0;
  display();
  bool ok=upload();
  if(ok){
    pending=false;
    if(enterRollback){
      enterRollback=false;
      enabled=false;
      microphone.stop();
      if(recovery::available()){
        oled_show_status("ROLLBACK","Restoring prior");
        delay(300);
        recovery::revert();
      }
      state="NO ROLLBK";
    }else if(enterOta){
      enterOta=false;
      enabled=false;
      microphone.stop();
      if(coco_info::start()){
        coco_update::enable();
        otaMode=true;
        oled_show_status("BLE OTA","Ready for update");
        return;
      }
      state="OTA ERR";
    }else if(enabled)arm();
    else state="IDLE";
  }else if(pending){
    state="BLE TX";
  }else{
    state="IDLE";
  }
  display();
}
}
