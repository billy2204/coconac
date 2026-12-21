#pragma once
#include <cstdio>
#include "auto_session.h"

// Strings fit a single notification even at ATT MTU 23.
namespace coco_display {
struct Message {
  char text[21] = {};
  bool finalResult = false;
};

inline Message ready(unsigned id) {
  Message m;
  snprintf(m.text,sizeof m.text,"#%u READY",id);
  return m;
}

inline Message format(const coco_auto::Session& fruit, const coco_auto::Decision& d) {
  Message m;
  using coco_auto::State;
  if (d.state==State::Result && d.label>=0 && d.label<3) {
    const char* labels[]={"DUA NON","DUA VUA","DUA GIA"};
    snprintf(m.text,sizeof m.text,"#%u %s",fruit.id,labels[d.label]);
    m.finalResult=true;
  } else if (d.state==State::Retry || d.state==State::Result) {
    snprintf(m.text,sizeof m.text,"#%u GO LAI",fruit.id);
  } else {
    snprintf(m.text,sizeof m.text,"#%u %u/%u",fruit.id,fruit.count,fruit.target());
  }
  return m;
}
}
