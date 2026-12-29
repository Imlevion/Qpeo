#!/usr/bin/env bash
set -euo pipefail
# Official Termux recipe version and archive checksum, build from Cloudflare source.
version=2026.12.2
sha=e3d378cd68010c3f911b9ca33b3b3ea434de21ad5b0863ed5ceecaa311247a4a
root="$(cd "$(dirname "$0")" && pwd)"
: "${ANDROID_NDK_HOME:?Set Android NDK path}"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
curl --fail --location --retry 3 --proto '=https' "https://github.com/cloudflare/cloudflared/archive/refs/tags/$version.tar.gz" -o "$tmp/cloudflared.tar.gz"
printf '%s  %s\n' "$sha" "$tmp/cloudflared.tar.gz" | sha256sum -c -
tar -xzf "$tmp/cloudflared.tar.gz" -C "$tmp"
out="$root/app/src/main/jniLibs/arm64-v8a/libcloudflared.so"
mkdir -p "$(dirname "$out")"
cd "$tmp/cloudflared-$version"
tc="$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin"
GOOS=android GOARCH=arm64 CGO_ENABLED=1 CC="$tc/aarch64-linux-android26-clang" \
  go build -trimpath -buildmode=pie -ldflags="-s -w -X main.Version=$version -extldflags=-Wl,-z,max-page-size=16384" -o "$out" ./cmd/cloudflared
"$tc/llvm-readelf" -h "$out" | grep -E 'Machine:.*AArch64'
"$tc/llvm-readelf" -l "$out" | grep -E '/system/bin/linker64'
"$tc/llvm-readelf" -d "$out"
