#!/usr/bin/env bash
# Builds MetalGuy for MPC (ARM 32-bit, ARM 64-bit) and a native test library.
# Needs only clang + lld. No sysroot, libc or libstdc++ is used.
set -euo pipefail
cd "$(dirname "$0")"
OUT="${1:-build}"; mkdir -p "$OUT"
CXX="${CXX:-clang++}"
COMMON=(-std=c++17 -O3 -fPIC -shared -nostdlib -ffreestanding -fno-exceptions -fno-rtti
        -fno-threadsafe-statics -fvisibility=hidden -fno-math-errno -fno-trapping-math
        -ffp-contract=fast -ffunction-sections -fdata-sections -fuse-ld=lld
        -Wall -Wextra -Wno-unused-parameter
        -Wl,-z,noexecstack -Wl,--gc-sections -Wl,--hash-style=gnu -Isrc)
"$CXX" --target=armv7a-linux-gnueabihf -march=armv7-a -mfpu=vfpv3-d16 -mfloat-abi=hard \
    "${COMMON[@]}" -Wl,-soname,metalguy-arm32.so -o "$OUT/metalguy-arm32.so" src/metalguy.cpp
"$CXX" --target=aarch64-linux-gnu \
    "${COMMON[@]}" -Wl,-soname,metalguy-arm64.so -o "$OUT/metalguy-arm64.so" src/metalguy.cpp
# native build used only by tests/
"$CXX" -std=c++17 -O2 -fPIC -shared -DMD_HOSTED -fno-exceptions -fno-rtti -fvisibility=hidden \
    -fno-math-errno -fno-trapping-math -Isrc -o "$OUT/libmetalguy_native.so" src/metalguy.cpp
echo "built: $OUT/metalguy-arm32.so $OUT/metalguy-arm64.so $OUT/libmetalguy_native.so"
