#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")" && pwd)"
: "${ANDROID_NDK_HOME:?Set Android NDK path}"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
out="$root/app/src/main/jniLibs/arm64-v8a/libqpeorelay.so"
mkdir -p "$(dirname "$out")"
cd "$tmp"
cp "$root/relay/main.go" .
go mod init qpeo.local/relay
go get golang.ngrok.com/ngrok/v2@v2.6.0
go mod verify
tc="$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin"
GOOS=android GOARCH=arm64 CGO_ENABLED=1 CC="$tc/aarch64-linux-android26-clang" \
  go build -trimpath -buildmode=pie -ldflags="-s -w -extldflags=-Wl,-z,max-page-size=16384" -o "$out" .
"$tc/llvm-readelf" -h "$out" | grep -E 'Machine:.*AArch64'
"$tc/llvm-readelf" -l "$out" | grep -E '/system/bin/linker64'
"$tc/llvm-readelf" -d "$out"
