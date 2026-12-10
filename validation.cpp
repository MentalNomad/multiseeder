#include "validation.h"

#include <cctype>

bool IsPrintableNoControl(const std::string& s) {
  if (s.size() > MAX_CONFIG_STRING_LEN)
    return false;

  for (unsigned char ch : s) {
    if (std::iscntrl(ch))
      return false;
  }

  return true;
}

bool IsReasonableHostname(const std::string& s) {
  if (s.empty() || s.size() > MAX_HOSTNAME_LEN || !IsPrintableNoControl(s))
    return false;

  size_t label_len = 0;
  for (char ch : s) {
    if (ch == '.') {
      if (label_len == 0 || label_len > MAX_LABEL_LEN)
        return false;
      label_len = 0;
      continue;
    }
    if (!std::isalnum(static_cast<unsigned char>(ch)) && ch != '-')
      return false;
    label_len++;
  }

  return label_len > 0 && label_len <= MAX_LABEL_LEN;
}

bool IsReasonablePath(const std::string& s) {
  return !s.empty() && s.size() <= MAX_PATH_LEN && IsPrintableNoControl(s);
}

bool IsHttpsUrlNoWhitespace(const std::string& s) {
  if (s.empty())
    return true;
  if (s.size() > MAX_CONFIG_STRING_LEN || s.compare(0, 8, "https://") != 0)
    return false;

  for (unsigned char ch : s) {
    if (std::iscntrl(ch) || std::isspace(ch))
      return false;
  }

  return true;
}
