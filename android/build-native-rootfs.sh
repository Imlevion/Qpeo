#!/usr/bin/env bash
# Build an ARM64 Debian rootfs, no Android APK. Run only on a disposable ARM64 Linux CI runner.
set -euo pipefail
[[ "$(uname -m)" == aarch64 ]] || { echo "Native ARM64 host required"; exit 1; }
[[ "$(id -u)" == 0 ]] || { echo "Run with sudo inside disposable build VM"; exit 1; }
out="${1:?Output directory required}"; mkdir -p "$out"; out="$(realpath "$out")"
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
debootstrap --arch=arm64 --variant=minbase bookworm "$work/rootfs" https://deb.debian.org/debian
root="$work/rootfs"
printf '#!/bin/sh\nexit 101\n' > "$root/usr/sbin/policy-rc.d"; chmod 755 "$root/usr/sbin/policy-rc.d"
chroot "$root" /usr/bin/env DEBIAN_FRONTEND=noninteractive apt-get update
chroot "$root" /usr/bin/env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    python3 python3-venv python3-numpy procps python3-pil bash ca-certificates xvfb xauth xdotool ffmpeg libgl1-mesa-dri libgl1 mesa-utils python3-tk
chroot "$root" apt-get clean
# Preserve guest directories and links, never device nodes or host mount contents.
rm -f "$root/usr/sbin/policy-rc.d"
if findmnt -rn -o TARGET | grep -F -q "$root/"; then echo "Unexpected mount below rootfs; refusing cleanup"; exit 1; fi
find "$root/dev" -xdev -mindepth 1 -delete
mkdir -p "$root/dev/pts" "$root/dev/shm"
rm -rf "$root/var/lib/apt/lists/"*
mkdir -p "$root/opt/qpeo" "$root/tmp" "$root/proc"
chmod 1777 "$root/tmp"
chroot "$root" /usr/bin/python3 -c 'import PIL; print("ARM64 rootfs Python and Pillow OK")'
chroot "$root" /usr/bin/ffmpeg -version | head -n 1
tar --sort=name --numeric-owner --format=posix -C "$root" -czf "$out/qpeo-debian-arm64.tar.gz" .
(cd "$out" && sha256sum qpeo-debian-arm64.tar.gz > SHA256SUMS)
