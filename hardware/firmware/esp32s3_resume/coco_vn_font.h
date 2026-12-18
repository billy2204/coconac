// Lightweight UTF-8 Vietnamese Diacritic Renderer for Adafruit_SSD1306 (128x32)
// Draws standard ASCII glyphs via Adafruit_GFX plus crisp pixel diacritics above/below.

#ifndef COCO_VN_FONT_H_
#define COCO_VN_FONT_H_

#include <Adafruit_GFX.h>
#include <cstdint>

namespace coco_vn {

// Decode one UTF-8 codepoint and advance pointer
inline uint32_t next_utf8(const char*& p) {
  uint8_t c = static_cast<uint8_t>(*p);
  if (c == 0) return 0;
  if (c < 0x80) {
    p += 1;
    return c;
  }
  if ((c & 0xE0) == 0xC0 && p[1]) {
    uint32_t cp = ((c & 0x1F) << 6) | (static_cast<uint8_t>(p[1]) & 0x3F);
    p += 2;
    return cp;
  }
  if ((c & 0xF0) == 0xE0 && p[1] && p[2]) {
    uint32_t cp = ((c & 0x0F) << 12) |
                  ((static_cast<uint8_t>(p[1]) & 0x3F) << 6) |
                  (static_cast<uint8_t>(p[2]) & 0x3F);
    p += 3;
    return cp;
  }
  p += 1;
  return '?';
}

enum Tone : uint8_t {
  TONE_NONE = 0,
  TONE_ACUTE,   // sắc ´
  TONE_GRAVE,   // huyền `
  TONE_HOOK,    // hỏi ̉
  TONE_TILDE,   // ngã ~
  TONE_DOT,     // nặng .
};

enum Mod : uint8_t {
  MOD_NONE = 0,
  MOD_CIRC,     // â, ê, ô
  MOD_BREVE,    // ă
  MOD_HORN,     // ơ, ư
  MOD_STROKE,   // đ, Đ
};

struct VnGlyph {
  char base;
  Mod mod;
  Tone tone;
};

inline VnGlyph map_vn(uint32_t cp) {
  if (cp < 0x80) return {static_cast<char>(cp), MOD_NONE, TONE_NONE};
  switch (cp) {
    // Uppercase
    case 0x00C0: return {'A', MOD_NONE, TONE_GRAVE};   // À
    case 0x00C1: return {'A', MOD_NONE, TONE_ACUTE};   // Á
    case 0x00C3: return {'A', MOD_NONE, TONE_TILDE};   // Ã
    case 0x1EA0: return {'A', MOD_NONE, TONE_DOT};     // Ạ
    case 0x0102: return {'A', MOD_BREVE, TONE_NONE};   // Ă
    case 0x1EAE: return {'A', MOD_BREVE, TONE_ACUTE};  // Ắ
    case 0x1EB4: return {'A', MOD_BREVE, TONE_TILDE};  // Ẵ
    case 0x00C2: return {'A', MOD_CIRC, TONE_NONE};    // Â
    case 0x1EAC: return {'A', MOD_CIRC, TONE_DOT};     // Ậ
    case 0x0110: return {'D', MOD_STROKE, TONE_NONE};  // Đ
    case 0x00D5: return {'O', MOD_NONE, TONE_TILDE};   // Õ
    case 0x01A0: return {'O', MOD_HORN, TONE_NONE};    // Ơ
    case 0x01AF: return {'U', MOD_HORN, TONE_NONE};    // Ư
    case 0x1EEA: return {'U', MOD_HORN, TONE_GRAVE};   // Ừ
    case 0x1EE8: return {'U', MOD_HORN, TONE_ACUTE};   // Ứ
    case 0x00D4: return {'O', MOD_CIRC, TONE_NONE};    // Ô
    case 0x1EA3: return {'a', MOD_NONE, TONE_HOOK};    // ả
    case 0x1EDF: return {'o', MOD_HORN, TONE_HOOK};    // ở
    case 0x1ED9: return {'o', MOD_CIRC, TONE_DOT};     // ộ
    case 0x1EF1: return {'u', MOD_HORN, TONE_DOT};     // ự
    // Lowercase
    case 0x00E0: return {'a', MOD_NONE, TONE_GRAVE};   // à
    case 0x00E1: return {'a', MOD_NONE, TONE_ACUTE};   // á
    case 0x00E3: return {'a', MOD_NONE, TONE_TILDE};   // ã
    case 0x1EA1: return {'a', MOD_NONE, TONE_DOT};     // ạ
    case 0x0103: return {'a', MOD_BREVE, TONE_NONE};   // ă
    case 0x1EAF: return {'a', MOD_BREVE, TONE_ACUTE};  // ắ
    case 0x1EB1: return {'a', MOD_BREVE, TONE_GRAVE};  // ằ
    case 0x1EB5: return {'a', MOD_BREVE, TONE_TILDE};  // ẵ
    case 0x00E2: return {'a', MOD_CIRC, TONE_NONE};    // â
    case 0x1EAD: return {'a', MOD_CIRC, TONE_DOT};     // ậ
    case 0x0111: return {'d', MOD_STROKE, TONE_NONE};  // đ
    case 0x00EA: return {'e', MOD_CIRC, TONE_NONE};    // ê
    case 0x1EC1: return {'e', MOD_CIRC, TONE_GRAVE};   // ề
    case 0x1EBF: return {'e', MOD_CIRC, TONE_ACUTE};   // ế
    case 0x00F2: return {'o', MOD_NONE, TONE_GRAVE};   // ò
    case 0x00F3: return {'o', MOD_NONE, TONE_ACUTE};   // ó
    case 0x00F5: return {'o', MOD_NONE, TONE_TILDE};   // õ
    case 0x00F4: return {'o', MOD_CIRC, TONE_NONE};    // ô
    case 0x01A1: return {'o', MOD_HORN, TONE_NONE};    // ơ
    case 0x1EDB: return {'o', MOD_HORN, TONE_ACUTE};   // ớ
    case 0x1EDD: return {'o', MOD_HORN, TONE_GRAVE};   // ờ
    case 0x01B0: return {'u', MOD_HORN, TONE_NONE};    // ư
    case 0x1EE9: return {'u', MOD_HORN, TONE_ACUTE};   // ứ
    case 0x1EEB: return {'u', MOD_HORN, TONE_GRAVE};   // ừ
    case 0x1EF3: return {'y', MOD_NONE, TONE_GRAVE};   // ỳ
    default: return {'?', MOD_NONE, TONE_NONE};
  }
}

inline void draw_tone_s1(Adafruit_GFX& gfx, int16_t cx, int16_t ay, Tone tone, uint16_t color) {
  switch (tone) {
    case TONE_ACUTE:
      gfx.drawPixel(cx + 1, ay, color);
      gfx.drawPixel(cx, ay + 1, color);
      break;
    case TONE_GRAVE:
      gfx.drawPixel(cx - 1, ay, color);
      gfx.drawPixel(cx, ay + 1, color);
      break;
    case TONE_TILDE:
      gfx.drawPixel(cx - 1, ay + 1, color);
      gfx.drawPixel(cx, ay, color);
      gfx.drawPixel(cx + 1, ay + 1, color);
      gfx.drawPixel(cx + 2, ay, color);
      break;
    case TONE_HOOK:
      gfx.drawPixel(cx, ay, color);
      gfx.drawPixel(cx + 1, ay, color);
      gfx.drawPixel(cx, ay + 1, color);
      break;
    default:
      break;
  }
}

inline void draw_tone_s2(Adafruit_GFX& gfx, int16_t cx, int16_t ay, Tone tone, uint16_t color) {
  switch (tone) {
    case TONE_ACUTE:
      gfx.drawLine(cx + 2, ay, cx - 1, ay + 2, color);
      gfx.drawLine(cx + 3, ay, cx, ay + 2, color);
      break;
    case TONE_GRAVE:
      gfx.drawLine(cx - 2, ay, cx + 1, ay + 2, color);
      gfx.drawLine(cx - 1, ay, cx + 2, ay + 2, color);
      break;
    case TONE_TILDE:
      gfx.drawPixel(cx - 3, ay + 1, color);
      gfx.drawPixel(cx - 2, ay, color);
      gfx.drawPixel(cx - 1, ay, color);
      gfx.drawPixel(cx, ay + 1, color);
      gfx.drawPixel(cx + 1, ay + 1, color);
      gfx.drawPixel(cx + 2, ay, color);
      break;
    default:
      break;
  }
}

// Draw UTF-8 Vietnamese text at (x, y) with scale = 1 (6x8) or 2 (12x16).
// Caller should leave ~3px top margin when accents are present!
inline void draw_text(Adafruit_GFX& gfx, int16_t x, int16_t y, const char* utf8, uint8_t scale, uint16_t color = 1) {
  gfx.setTextSize(scale);
  gfx.setTextColor(color);
  const int16_t step = 6 * scale;
  const char* p = utf8;

  while (*p) {
    uint32_t cp = next_utf8(p);
    VnGlyph g = map_vn(cp);
    gfx.setCursor(x, y);
    gfx.write(static_cast<uint8_t>(g.base));

    bool is_lower = (g.base >= 'a' && g.base <= 'z');
    int16_t cx = x + (scale == 2 ? 5 : 2);
    int16_t top_y = (scale == 2) ? (is_lower ? y + 1 : y - 3) : (is_lower ? y - 1 : y - 2);

    // Draw base modifier (circumflex, breve, horn, d-stroke)
    if (g.mod == MOD_CIRC) {
      if (scale == 2) {
        gfx.drawLine(cx - 3, top_y + 2, cx, top_y, color);
        gfx.drawLine(cx, top_y, cx + 3, top_y + 2, color);
        top_y -= 3;
      } else {
        gfx.drawPixel(cx - 1, top_y + 1, color);
        gfx.drawPixel(cx, top_y, color);
        gfx.drawPixel(cx + 1, top_y + 1, color);
        top_y -= 2;
      }
    } else if (g.mod == MOD_BREVE) {
      if (scale == 2) {
        gfx.drawPixel(cx - 3, top_y, color);
        gfx.drawPixel(cx - 2, top_y + 1, color);
        gfx.drawPixel(cx - 1, top_y + 1, color);
        gfx.drawPixel(cx, top_y + 1, color);
        gfx.drawPixel(cx + 1, top_y, color);
        top_y -= 3;
      } else {
        gfx.drawPixel(cx - 1, top_y, color);
        gfx.drawPixel(cx, top_y + 1, color);
        gfx.drawPixel(cx + 1, top_y, color);
        top_y -= 2;
      }
    } else if (g.mod == MOD_HORN) {
      if (scale == 2) {
        gfx.fillRect(x + 10, is_lower ? (y + 3) : y, 2, 3, color);
      } else {
        gfx.drawPixel(x + 5, is_lower ? (y + 1) : y, color);
        gfx.drawPixel(x + 5, is_lower ? (y + 2) : (y + 1), color);
      }
    } else if (g.mod == MOD_STROKE) {
      if (scale == 2) {
        gfx.fillRect(x - 1, y + 6, 5, 2, color);
      } else {
        gfx.drawFastHLine(x, y + 3, 3, color);
      }
    }

    // Draw tone mark
    if (g.tone == TONE_DOT) {
      if (scale == 2) {
        gfx.fillRect(cx - 1, y + 15, 2, 2, color);
      } else {
        gfx.drawPixel(cx, y + 8, color);
      }
    } else if (g.tone != TONE_NONE) {
      if (top_y < 0) top_y = 0;
      if (scale == 2) {
        draw_tone_s2(gfx, cx + (g.mod == MOD_BREVE ? 3 : 0), top_y, g.tone, color);
      } else {
        draw_tone_s1(gfx, cx + (g.mod == MOD_BREVE || g.mod == MOD_CIRC ? 2 : 0), top_y, g.tone, color);
      }
    }

    x += step;
  }
}

}  // namespace coco_vn

#endif  // COCO_VN_FONT_H_
