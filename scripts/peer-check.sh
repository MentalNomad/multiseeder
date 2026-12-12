#!/usr/bin/env bash
set -euo pipefail

make -j"$(nproc)"
work=$(mktemp -d /tmp/multiseeder-probes.XXXXXX)
trap 'rm -rf "$work"' EXIT
probe="$work/peer-probe"
"${CXX:-g++}" -std=c++11 -I. -pthread tests/peer_probe.cpp bitcoin.o netbase.o protocol.o util.o -lcrypto -o "$probe"
python3 tests/peer_wire_check.py "$probe"
objcopy --redefine-sym main=multiseed_program_main main.o "$work/main.o"
"${CXX:-g++}" -std=c++11 -I. -pthread tests/startup_probe.cpp "$work/main.o" dns.o bitcoin.o netbase.o protocol.o db.o util.o validation.o -lcrypto -lcurl -lconfig++ -lncurses -o "$work/startup-probe"
python3 tests/startup_check.py "$work/startup-probe"
