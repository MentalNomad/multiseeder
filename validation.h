#pragma once

#include <string>

constexpr size_t MAX_HOSTNAME_LEN = 253;
constexpr size_t MAX_LABEL_LEN = 63;
constexpr size_t MAX_PATH_LEN = 4096;
constexpr size_t MAX_CONFIG_STRING_LEN = 1024;

bool IsPrintableNoControl(const std::string& s);
bool IsReasonableHostname(const std::string& s);
bool IsReasonablePath(const std::string& s);
bool IsHttpsUrlNoWhitespace(const std::string& s);
