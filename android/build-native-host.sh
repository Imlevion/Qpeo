#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")" && pwd)"
: "${ANDROID_NDK_HOME:?Set Android NDK path}"
tc="$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin"
cc="$tc/aarch64-linux-android26-clang"
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
out="$root/runtime-host/src/main/jniLibs/arm64-v8a"
mkdir -p "$out" "$work/inc" "$work/lib"
curl -fsSL --retry 3 https://github.com/termux/proot/archive/v5.1.107.105.zip -o "$work/proot.zip"
curl -fsSL --retry 3 https://www.samba.org/ftp/talloc/talloc-2.5.0.tar.gz -o "$work/talloc.tar.gz"
printf '%s  %s\n' d41ccba799f2998b19f13b89cf1bcc756cdd1f264f8d74f41fbf6bcf77990971 "$work/proot.zip" 912afa237510ae542a7733998eb18a12bcda35ab6729c8e2ddb43e8d0ebab007 "$work/talloc.tar.gz" | sha256sum -c -
unzip -q "$work/proot.zip" -d "$work"
tar -xzf "$work/talloc.tar.gz" -C "$work"
t="$work/talloc-2.5.0"; p="$work/proot-5.1.107.105/src"
cp "$root/native-host/talloc-config.h" "$work/inc/config.h"
cp "$t/talloc.h" "$work/inc/"
"$cc" -O2 -fPIC -D_GNU_SOURCE -D__STDC_WANT_LIB_EXT1__=1 -I"$work/inc" -I"$t" -I"$t/lib/replace" -c "$t/talloc.c" -o "$work/talloc.o"
"$cc" -O2 -fPIC -c "$root/native-host/talloc-compat.c" -o "$work/compat.o"
"$tc/llvm-ar" rcs "$work/lib/libtalloc.a" "$work/talloc.o" "$work/compat.o"
# Qpeo supports ARM64 Linux guests only; no untested 32-bit ABI.
sed -i '/#define HAS_LOADER_32BIT true/d' "$p/arch.h"
# Modern NDK Clang requires explicit libc declarations. Apply only to C
# translation units, never to preprocessed loader assembly.
find "$p/extension" -name '*.c' -exec sed -i '1i#include <string.h>' {} +
export PROOT_UNBUNDLE_LOADER=/qpeo-loader-not-configured
CPPFLAGS="-I$work/inc -DARG_MAX=131072" LDFLAGS="-L$work/lib -static -Wl,-z,max-page-size=16384" \
    make -j2 -C "$p" CC="$cc" LD="$cc" STRIP="$tc/llvm-strip" OBJCOPY="$tc/llvm-objcopy" OBJDUMP="$tc/llvm-objdump"
cp "$p/proot" "$out/libqpeoproot.so"
cp "$p/loader/loader" "$out/libqpeoproot-loader.so"
for f in "$out/libqpeoproot.so" "$out/libqpeoproot-loader.so"; do
    "$tc/llvm-readelf" -h "$f" | grep -E 'Machine:.*AArch64'
    "$tc/llvm-readelf" -l "$f"
    if "$tc/llvm-readelf" -d "$f" | grep -q '(NEEDED)'; then echo "Unexpected dynamic dependency"; exit 1; fi
done
# Keep exact upstream source archives, Qpeo build recipe and notices for distribution.
sources="$root/native-source-bundle/proot"; mkdir -p "$sources"
cp "$work/proot.zip" "$sources/proot-5.1.107.105.zip"
cp "$work/talloc.tar.gz" "$sources/talloc-2.5.0.tar.gz"
cp "$root/build-native-host.sh" "$root/native-host/talloc-config.h" "$root/native-host/talloc-compat.c" "$sources/"
cp "$work/proot-5.1.107.105/COPYING" "$sources/COPYING.proot"
find "$t" -maxdepth 2 -type f \( -iname 'COPYING*' -o -iname 'LICENSE*' \) -exec cp {} "$sources/" \;
(cd "$sources" && sha256sum proot-5.1.107.105.zip talloc-2.5.0.tar.gz > SHA256SUMS)

sha256sum "$out"/libqpeoproot*.so
