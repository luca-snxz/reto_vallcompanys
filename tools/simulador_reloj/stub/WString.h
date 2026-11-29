// String de Arduino sobre std::string: solo lo que usan watch_ui.cpp y Arduino GFX,
// con el mismo comportamiento (índices fuera de rango, trim, replace...).
#pragma once

#include <ctype.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <string>

class String {
 public:
  String() {}
  String(const char *s) : s_(s ? s : "") {}
  String(const std::string &s) : s_(s) {}
  String(char c) : s_(1, c) {}
  String(int n) : s_(std::to_string(n)) {}
  String(unsigned int n) : s_(std::to_string(n)) {}
  String(long n) : s_(std::to_string(n)) {}
  String(unsigned long n) : s_(std::to_string(n)) {}
  String(long long n) : s_(std::to_string(n)) {}
  String(double n, unsigned int decimals = 2) {
    char buffer[48];
    snprintf(buffer, sizeof(buffer), "%.*f", (int)decimals, n);
    s_ = buffer;
  }

  unsigned int length() const { return (unsigned int)s_.size(); }
  bool isEmpty() const { return s_.empty(); }
  const char *c_str() const { return s_.c_str(); }
  bool reserve(unsigned int n) { s_.reserve(n); return true; }

  char operator[](unsigned int i) const { return i < s_.size() ? s_[i] : '\0'; }
  char &operator[](unsigned int i) { static char dummy; return i < s_.size() ? s_[i] : (dummy = '\0'); }
  char charAt(unsigned int i) const { return (*this)[i]; }

  String substring(unsigned int from) const { return substring(from, length()); }
  String substring(unsigned int from, unsigned int to) const {
    if (from > to) { unsigned int t = from; from = to; to = t; }
    if (from >= s_.size()) return String();
    if (to > s_.size()) to = (unsigned int)s_.size();
    return String(s_.substr(from, to - from));
  }

  int indexOf(char c, unsigned int from = 0) const {
    size_t p = s_.find(c, from);
    return p == std::string::npos ? -1 : (int)p;
  }
  int indexOf(const String &t, unsigned int from = 0) const {
    size_t p = s_.find(t.s_, from);
    return p == std::string::npos ? -1 : (int)p;
  }
  int indexOf(const char *t, unsigned int from = 0) const { return indexOf(String(t), from); }

  bool startsWith(const String &p) const { return s_.compare(0, p.s_.size(), p.s_) == 0 && s_.size() >= p.s_.size(); }
  bool endsWith(const String &p) const {
    return s_.size() >= p.s_.size() && s_.compare(s_.size() - p.s_.size(), p.s_.size(), p.s_) == 0;
  }

  void trim() {
    size_t a = 0;
    while (a < s_.size() && isspace((unsigned char)s_[a])) a++;
    size_t b = s_.size();
    while (b > a && isspace((unsigned char)s_[b - 1])) b--;
    s_ = s_.substr(a, b - a);
  }
  void replace(const String &find, const String &with) {
    if (find.s_.empty()) return;
    std::string out;
    size_t i = 0;
    while (true) {
      size_t p = s_.find(find.s_, i);
      if (p == std::string::npos) break;
      out += s_.substr(i, p - i);
      out += with.s_;
      i = p + find.s_.size();
    }
    out += s_.substr(i);
    s_ = out;
  }
  void replace(char find, char with) {
    for (char &c : s_) if (c == find) c = with;
  }
  void remove(unsigned int index) { if (index < s_.size()) s_.erase(index); }
  void remove(unsigned int index, unsigned int count) { if (index < s_.size()) s_.erase(index, count); }
  void toLowerCase() { for (char &c : s_) c = (char)tolower((unsigned char)c); }
  void toUpperCase() { for (char &c : s_) c = (char)toupper((unsigned char)c); }
  int toInt() const { return atoi(s_.c_str()); }

  String &operator+=(const String &o) { s_ += o.s_; return *this; }
  String &operator+=(const char *o) { s_ += (o ? o : ""); return *this; }
  String &operator+=(char c) { s_ += c; return *this; }
  String &operator+=(int n) { s_ += std::to_string(n); return *this; }
  bool concat(const String &o) { s_ += o.s_; return true; }

  bool operator==(const String &o) const { return s_ == o.s_; }
  bool operator==(const char *o) const { return s_ == (o ? o : ""); }
  bool operator!=(const String &o) const { return s_ != o.s_; }
  bool operator!=(const char *o) const { return !(*this == o); }
  bool equals(const String &o) const { return s_ == o.s_; }

  friend String operator+(const String &a, const String &b) { return String(a.s_ + b.s_); }
  friend String operator+(const String &a, const char *b) { return String(a.s_ + (b ? b : "")); }
  friend String operator+(const char *a, const String &b) { return String(std::string(a ? a : "") + b.s_); }
  friend String operator+(const String &a, char b) { return String(a.s_ + b); }
  friend String operator+(char a, const String &b) { return String(std::string(1, a) + b.s_); }
  friend String operator+(const String &a, int b) { return String(a.s_ + std::to_string(b)); }

 private:
  std::string s_;
};
