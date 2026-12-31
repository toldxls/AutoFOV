#!/bin/bash
# Tests the all-in-one board's arithmetic (carrier_core.h) on this computer:
# the speed ramp, where a stack's shots go, the stack's sequence, the settings.
# No rail needed. Run it after any change to carrier_core.h.
set -e
cd "$(dirname "$0")/.."
OUT="$(mktemp -d)/carrier_core_test"
c++ -std=c++17 -O1 -Wall -Wextra -fsanitize=undefined,address -o "$OUT" tools/test_carrier_core.cpp
"$OUT"
