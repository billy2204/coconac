"""Native battery estimate and BLE status encoding independent of the radio."""
import shutil
import subprocess
from pathlib import Path

import pytest


def test_battery(tmp_path):
    compiler = shutil.which("g++") or shutil.which("clang++")
    if not compiler:
        pytest.skip("Needs a C++ compiler")
    root = Path(__file__).resolve().parents[1]
    source = tmp_path / "battery.cpp"
    source.write_text(r"""
#include <cassert>
#include <initializer_list>
#include "battery_reading.h"
using namespace coco_battery;

int main() {
  uint8_t status[3]={255,255,255};
  constexpr auto board=kCalibratedBoard;
  for (uint16_t pin : {0u, 400u, 1500u, 3100u, 3300u}) {
    uint16_t raw[kCount];
    std::fill_n(raw,kCount,pin);
    auto r=estimate(measure(raw),{},board);
    assert(!r.present && !r.percent && !r.mv);
    encodeStatus(r,status);
    assert(!status[0] && !status[1] && !status[2]);
  }
  uint16_t raw[kCount];
  std::fill_n(raw,8,0);
  std::fill_n(raw+8,16,2689);
  std::fill_n(raw+24,8,3300);
  Batch trimmed=measure(raw);
  assert(trimmed.pinMv==2689 && trimmed.packMv==8605 && trimmed.spreadMv==0);
  assert(corrected(8606,board)==8210);
  assert(corrected(8606,board+1)==8606);
  assert(corrected(0,board)==0);
  unsigned previous=0;
  for(uint16_t mv=5000;mv<=9500;mv++){
    Batch b{uint16_t(mv*5/16),10,mv};
    Reading r=estimate(b,{},board);
    assert(r.present && r.percent>=previous && r.percent<=100);
    assert(r.mv==corrected(mv,board));
    if (r.mv<=6400) assert(r.percent==0);
    if (r.mv>=8210) assert(r.percent==100);
    previous=r.percent;
    encodeStatus(r,status);
    assert(!status[0] && status[1]==1 && !status[2]);
    Reading other=estimate(b,{},board+1);
    assert(other.mv==mv);
    if(mv==7400) assert(other.percent==50);
    if(mv==8210) assert(other.percent==91);
  }
  auto full=estimate({2689,2,8606},{},board);
  assert(full.mv==8210 && full.percent==100);
  assert(!estimate({2689,81,8606},full,board).present);
  assert(estimate({2800,3,8960},full,board).mv>kHigh);
  assert(estimate({2690,4,8608},full,board).mv==8211);
  unsigned sum=0;
  for (auto mv:{8615,8614,8589,8598,8602,8606,8608,8607,8609,8610})
    sum+=corrected(mv,board);
  assert((sum+5)/10==8210);
}
""")
    exe = tmp_path / "battery"
    subprocess.run([compiler, "-std=c++17", "-I", root/"firmware/esp32s3_resume",
                    source, "-o", exe], check=True)
    subprocess.run([exe], check=True)
