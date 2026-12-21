#pragma once
#include <NimBLEDevice.h>
#include <NimBLE2904.h>

namespace coco_gatt {
// SIG descriptors describe the value even on clients without a CoCoNac UUID map.
inline bool describe(NimBLECharacteristic* field,const char* title,bool utf8=false) {
  if(!field) return false;
  auto* label=field->createDescriptor(NimBLEUUID(uint16_t(0x2901)),NIMBLE_PROPERTY::READ,48);
  if(!label) return false;
  label->setValue(title);
  if(utf8) {
    auto* format=field->create2904();
    if(!format) return false;
    format->setFormat(NimBLE2904::FORMAT_UTF8);
  }
  return true;
}
}
