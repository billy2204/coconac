#pragma once
#include <driver/pulse_cnt.h>
#include <driver/gpio.h>

namespace coco_probe {
// Observe existing clock outputs through GPIO loopback. Do not drive new pins.
static unsigned clockHz(int pin) {
  pcnt_unit_config_t unitCfg{};
  unitCfg.low_limit=-32767;unitCfg.high_limit=32767;
  pcnt_unit_handle_t unit=nullptr;
  pcnt_channel_handle_t channel=nullptr;
  if(pcnt_new_unit(&unitCfg,&unit)!=ESP_OK)return 0;
  bool enabled=false,started=false,ok=false;
  int count=0;
  int64_t begin=0,elapsed=0;
  do{
    pcnt_chan_config_t cfg{};
    cfg.edge_gpio_num=pin;cfg.level_gpio_num=-1;cfg.flags.io_loop_back=1;
    if(pcnt_new_channel(unit,&cfg,&channel)!=ESP_OK)break;
    if(pcnt_channel_set_edge_action(channel,PCNT_CHANNEL_EDGE_ACTION_INCREASE,PCNT_CHANNEL_EDGE_ACTION_HOLD)!=ESP_OK)break;
    if(pcnt_channel_set_level_action(channel,PCNT_CHANNEL_LEVEL_ACTION_KEEP,PCNT_CHANNEL_LEVEL_ACTION_KEEP)!=ESP_OK)break;
    if(pcnt_unit_enable(unit)!=ESP_OK)break;
    enabled=true;
    if(pcnt_unit_clear_count(unit)!=ESP_OK)break;
    begin=esp_timer_get_time();
    if(pcnt_unit_start(unit)!=ESP_OK)break;
    started=true;
    delay(5);
    if(pcnt_unit_stop(unit)!=ESP_OK)break;
    elapsed=esp_timer_get_time()-begin;started=false;
    ok=pcnt_unit_get_count(unit,&count)==ESP_OK && count>0 && count<30000;
  }while(false);
  if(started)pcnt_unit_stop(unit);
  if(enabled)pcnt_unit_disable(unit);
  if(channel)pcnt_del_channel(channel);
  pcnt_del_unit(unit);
  return ok && elapsed>0?unsigned(int64_t(count)*1000000/elapsed):0;
}
}
