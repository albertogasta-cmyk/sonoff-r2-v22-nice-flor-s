#pragma once
#include <cstdint>
#include <cstring>
#include <map>
#include <string>
namespace esphome {
inline std::map<uint32_t, std::string> flash;
struct ESPPreferenceObject {
  uint32_t chiave = 0;
  template<typename T> bool save(const T *v) { flash[chiave] = std::string((const char *) v, sizeof(T)); return true; }
  template<typename T> bool load(T *v) { if (flash[chiave].size() != sizeof(T)) return false; memcpy(v, flash[chiave].data(), sizeof(T)); return true; }
};
struct Prefs {
  template<typename T> ESPPreferenceObject make_preference(uint32_t chiave, bool) { return {chiave}; }
  bool sync() { return true; }
};
inline Prefs prefs_;
inline Prefs *global_preferences = &prefs_;
}
