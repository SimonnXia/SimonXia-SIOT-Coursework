#pragma once
// SIoT preparation protocol. Transport and motor adapters are NOT implemented
// here.
#include <cstdint>
#include <cstdio>
#include <string>
#include <vector>
namespace siot {
static const size_t MAX_LINE = 300;
static const size_t MAX_PAYLOAD = 192;
struct Frame {
  uint32_t session = 0, seq = 0;
  std::string kind, payload;
};
inline uint32_t crc32(const std::string &s) {
  uint32_t c = 0xffffffffu;
  for (unsigned char b : s) {
    c ^= b;
    for (int i = 0; i < 8; ++i)
      c = (c >> 1) ^ ((c & 1) ? 0xedb88320u : 0);
  }
  return c ^ 0xffffffffu;
}
inline bool decimal(const std::string &s, uint32_t &v) {
  if (s.empty() || s.size() > 10)
    return false;
  uint64_t n = 0;
  for (char c : s) {
    if (c < '0' || c > '9')
      return false;
    n = n * 10 + (c - '0');
    if (n > 0xffffffffu)
      return false;
  }
  v = static_cast<uint32_t>(n);
  return true;
}
inline bool valid(const Frame &f) {
  if (!f.session || !f.seq || f.kind.empty() || f.kind.size() > 12 ||
      f.payload.size() > MAX_PAYLOAD)
    return false;
  for (char c : f.kind)
    if (c < 'A' || c > 'Z')
      return false;
  for (unsigned char c : f.payload)
    if (c < 32 || c > 126 || c == '|')
      return false;
  return true;
}
inline std::string encode(const Frame &f) {
  if (!valid(f))
    return {};
  std::string body = "W1|" + std::to_string(f.session) + "|" +
                     std::to_string(f.seq) + "|" + f.kind + "|" + f.payload;
  char crc[9];
  std::snprintf(crc, sizeof(crc), "%08X",
                static_cast<unsigned int>(crc32(body)));
  return body + "|" + crc + "\n";
}
inline bool decode(std::string line, Frame &f) {
  if (!line.empty() && line.back() == '\n')
    line.pop_back();
  if (line.size() > MAX_LINE)
    return false;
  std::vector<std::string> parts;
  size_t start = 0;
  for (size_t i = 0; i <= line.size(); ++i)
    if (i == line.size() || line[i] == '|') {
      parts.push_back(line.substr(start, i - start));
      start = i + 1;
    }
  if (parts.size() != 6 || parts[0] != "W1" || parts[5].size() != 8)
    return false;
  uint32_t checksum = 0;
  for (char c : parts[5]) {
    checksum <<= 4;
    if (c >= '0' && c <= '9')
      checksum += c - '0';
    else if (c >= 'A' && c <= 'F')
      checksum += c - 'A' + 10;
    else
      return false;
  }
  if (checksum != crc32(line.substr(0, line.rfind('|'))))
    return false;
  Frame candidate;
  if (!decimal(parts[1], candidate.session) ||
      !decimal(parts[2], candidate.seq))
    return false;
  candidate.kind = parts[3];
  candidate.payload = parts[4];
  if (!valid(candidate))
    return false;
  f = candidate;
  return true;
}
// One peer, one explicitly bound boot session; strictly ordered command
// channel. Bind only after a deliberate handshake. Never auto-rebind on
// arbitrary data.
class OrderedCommands {
  uint32_t session_ = 0, last_ = 0;

public:
  void bind(uint32_t session) {
    session_ = session;
    last_ = 0;
  }
  bool accept(const Frame &f) {
    if (!valid(f) || !session_ || f.session != session_ || f.seq <= last_)
      return false;
    last_ = f.seq;
    return true;
  }
};
class Decoder {
  std::string line_;
  bool dropping_ = false;

public:
  bool feed(char c, Frame &out) {
    if (c == '\n') {
      bool ok = !dropping_ && decode(line_, out);
      line_.clear();
      dropping_ = false;
      return ok;
    }
    if (!dropping_) {
      if (line_.size() >= MAX_LINE) {
        line_.clear();
        dropping_ = true;
      } else
        line_ += c;
    }
    return false;
  }
};
} // namespace siot
