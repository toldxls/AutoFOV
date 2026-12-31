#!/bin/bash
# Tests the RM4 packet code (broadlink_core.h) on this Mac, byte for byte against
# packets made by the python-broadlink library (tools/broadlink_vectors.h).
# No RM4 and no network needed. Run it after any change to broadlink_core.h.
set -e
cd "$(dirname "$0")/.."
OUT="$(mktemp -d)/broadlink_core_test"
c++ -std=c++17 -O1 -Wall -Wextra -fsanitize=undefined,address -o "$OUT" tools/test_broadlink_core.cpp
"$OUT"
