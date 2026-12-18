#pragma once
// Request one 40 ms block. USB ownership stays on CPU1. No radio or
// continuously queued output. A slow receiver resumes at the live edge.
namespace monitor {
constexpr unsigned count=640;
static int32_t block[count];
static void pull(const String& arg) {
  if(!microphone.active()) { Serial.println("ERR mic_stopped");return; }
  if(!arg.length() || arg.length()>18) { Serial.println("ERR cursor");return; }
  uint64_t pos=0;
  for(unsigned i=0;i<arg.length();++i) {
    char c=arg[i];
    if(c<'0'||c>'9'){ Serial.println("ERR cursor");return; }
    pos=pos*10+unsigned(c-'0');
  }
  auto s=microphone.stats();
  if(pos==0 || pos>s.samples || s.samples-pos>count*6)
    pos=s.samples>=count?s.samples-count:0;
  uint32_t start=millis();
  while(s.samples<pos+count && millis()-start<150) {
    delay(2);
    s=microphone.stats();
  }
  if(s.samples<pos+count || !microphone.copyRange(pos,count,block)) {
    Serial.println("ERR monitor_gap");return;
  }
  for(unsigned i=0;i<count;i++) block[i]=coco_audio::pcm24(block[i]);
  auto data=reinterpret_cast<const uint8_t*>(block);
  Serial.printf("BLOCK %llu %08x %u %u\n",(unsigned long long)pos,crc32(data,sizeof block),
                s.read_errors,s.dma_overflows);
  Serial.write(data,sizeof block);
}
}
