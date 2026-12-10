#!/usr/bin/env bash
set -euo pipefail

echo "Risky C/C++ APIs:"
grep -RInE '\b(strcpy|strcat|sprintf|vsprintf|gets|scanf|sscanf)\b' -- *.cpp *.h || true

echo
echo "curl options:"
grep -RInE 'curl_easy_setopt|CURLOPT_SSL|CURLOPT_PROTOCOL|CURLOPT_FOLLOWLOCATION' -- *.cpp *.h || true

echo
echo "Python possible secret logging:"
grep -RInE '(api_key|api_token|password|secret|Authorization).*print|print.*(api_key|api_token|password|secret|Authorization)' cf-uploader || true
