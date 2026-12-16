#pragma once
#include <ESP_I2S.h>
#include <cmath>
#include "esp_heap_caps.h"
#include "audio_pcm.h"
namespace coco_audio {
class I2SInput {
 public:
  static constexpr unsigned kRate=16000,kCapacity=30*kRate,kWarmup=8000;
  struct Stats {bool active;uint64_t samples;unsigned retained;uint32_t blocks,read_errors,dma_events,dma_bytes,dma_overflows,warmup_left,zero_samples,clipped;float rms,dc,peak;unsigned task_stack_free;};
  bool start(bool right=false,bool swapped=false,bool inverted=false,unsigned rate=kRate){
   if(active_)return true;
   if(!ringData_)ringData_=(int32_t*)heap_caps_malloc(kCapacity*sizeof(int32_t),MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT);
   if(!ringData_)return false;
   ring_.reset(ringData_,kCapacity);blocks_=errors_=zero_=clipped_=0;dmaEvents_=dmaBytes_=dmaOverflows_=0;warmup_=kWarmup;rms_=dc_=peak_=0;
   i2s_.setPins(swapped?40:42,swapped?42:40,-1,41,-1);i2s_.setTimeout(50);i2s_.setInverted(inverted,false,false);
   if(!i2s_.begin(I2S_MODE_STD,rate,I2S_DATA_BIT_WIDTH_32BIT,I2S_SLOT_MODE_MONO,right?I2S_STD_SLOT_RIGHT:I2S_STD_SLOT_LEFT,I2S_ROLE_MASTER))return false;
   auto handle=i2s_.rxChan();i2s_event_callbacks_t cb{};cb.on_recv=onDma;cb.on_recv_q_ovf=onOverflow;
   if(i2s_channel_disable(handle)!=ESP_OK||i2s_channel_register_event_callback(handle,&cb,this)!=ESP_OK||i2s_channel_enable(handle)!=ESP_OK){i2s_.end();return false;}
   rate_=rate;active_=true;
   TaskHandle_t created=nullptr;if(xTaskCreatePinnedToCore(task,"coco-i2s-rx",4096,this,4,&created,0)!=pdPASS){active_=false;i2s_.end();return false;}task_=created;return true;
  }
  bool stop(){
   active_=false;uint32_t begin=millis();while(task_&&millis()-begin<300)delay(1);
   if(task_)return false;return i2s_.end();
  }
  bool active()const{return active_;}
  unsigned sampleRate()const{return rate_;}
  Stats stats(){
   portENTER_CRITICAL(&mux_);Stats s{active_,ring_.total(),ring_.retained(),blocks_,errors_,dmaEvents_,dmaBytes_,dmaOverflows_,warmup_,zero_,clipped_,rms_,dc_,peak_,task_?unsigned(uxTaskGetStackHighWaterMark(task_)):0};portEXIT_CRITICAL(&mux_);return s;
  }
  bool latest(unsigned count,int32_t* out,uint64_t& start){
   if(!out||!count||count>kCapacity)return false;
   portENTER_CRITICAL(&mux_);uint64_t end=ring_.total();bool enough=count<=ring_.retained();start=enough?end-count:0;portEXIT_CRITICAL(&mux_);if(!enough)return false;
   return copyRange(start,count,out);
  }
  bool copyRange(uint64_t start,unsigned count,int32_t* out){
   if(!out||!count||count>kCapacity)return false;
   // Hold the cross-core lock only for<=1KiB copies, never a whole recording.
   for(unsigned done=0;done<count;){unsigned n=std::min(256u,count-done);portENTER_CRITICAL(&mux_);bool ok=ring_.copy(start+done,n,out+done);portEXIT_CRITICAL(&mux_);if(!ok)return false;done+=n;}return true;
  }
 private:
  static bool IRAM_ATTR onDma(i2s_chan_handle_t,i2s_event_data_t* event,void* ctx){auto* s=(I2SInput*)ctx;++s->dmaEvents_;s->dmaBytes_+=event->size;return false;}
  static bool IRAM_ATTR onOverflow(i2s_chan_handle_t,i2s_event_data_t*,void* ctx){++((I2SInput*)ctx)->dmaOverflows_;return false;}
  static void task(void* ctx){((I2SInput*)ctx)->run();}
  void run(){
   int32_t input[256];
   while(active_){size_t bytes=i2s_.readBytes((char*)input,sizeof(input));if(!bytes||bytes%4){portENTER_CRITICAL(&mux_);++errors_;portEXIT_CRITICAL(&mux_);vTaskDelay(1);continue;}
    unsigned count=bytes/4;portENTER_CRITICAL(&mux_);unsigned skip=std::min<unsigned>(count,warmup_);warmup_-=skip;portEXIT_CRITICAL(&mux_);if(skip==count)continue;
    unsigned n=count-skip,zeros=0,clips=0;float sum=0,sq=0,peak=0;
    for(unsigned i=skip;i<count;++i){int32_t value=pcm24(input[i]);float x=float(value)/8388608.f;sum+=x;sq+=x*x;peak=std::max(peak,std::abs(x));zeros+=value==0;clips+=value>=8388592||value<=-8388592;}
    portENTER_CRITICAL(&mux_);ring_.append(input+skip,n);++blocks_;zero_+=zeros;clipped_+=clips;dc_=sum/n;rms_=std::sqrt(sq/n);peak_=peak;portEXIT_CRITICAL(&mux_);
   }
   task_=nullptr;vTaskDelete(nullptr);
  }
  unsigned rate_=kRate;
  I2SClass i2s_;PcmRing ring_;int32_t* ringData_=nullptr;TaskHandle_t volatile task_=nullptr;portMUX_TYPE mux_=portMUX_INITIALIZER_UNLOCKED;
  volatile bool active_=false;volatile uint32_t dmaEvents_=0,dmaBytes_=0,dmaOverflows_=0;
  uint32_t blocks_=0,errors_=0,warmup_=kWarmup,zero_=0,clipped_=0;float rms_=0,dc_=0,peak_=0;
};
}
