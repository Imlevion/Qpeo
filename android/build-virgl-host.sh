#!/usr/bin/env bash
# Build an Android Bionic vtest server from pinned upstream source. No APK.
set -euo pipefail
root="$(cd "$(dirname "$0")" && pwd)"
: "${ANDROID_NDK_HOME:?Set Android NDK path}"
tc="$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin"
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
out="$root/runtime-host/src/main/jniLibs/arm64-v8a"; mkdir -p "$out"
cd "$work"
# GitLab can regenerate archives of the same tag with different bytes.
# The pinned Andronix release asset advertises this exact SHA-256 in GitHub's API.
virgl_sha=56170f8caa1bb642a2624b649e3bcca095ec2834814e5c308efc8a85a709e4ce
if ! { curl -fsSL --retry 3 'https://github.com/AndronixApp/andronix/releases/download/standalone-2.1.4/virglrenderer-1.3.0.tar.gz' -o virgl.tar.gz &&
       printf '%s  %s\n' "$virgl_sha" virgl.tar.gz | sha256sum -c -; }; then
    rm -f virgl.tar.gz
    curl -fsSL --retry 3 'https://gitlab.freedesktop.org/virgl/virglrenderer/-/archive/virglrenderer-1.3.0/virglrenderer-virglrenderer-1.3.0.tar.gz' -o virgl.tar.gz
    printf '%s  %s\n' "$virgl_sha" virgl.tar.gz | sha256sum -c -
fi
curl -fsSL --retry 3 'https://github.com/anholt/libepoxy/archive/refs/tags/1.5.10.tar.gz' -o epoxy.tar.gz
# MIT Android portability patch from Andronix, itself adapted from Termux.
# https://github.com/AndronixApp/andronix/blob/84f12074d8415a1c0b106432965223a6869c796a/standalone/virgl/LICENSES
curl -fsSL --retry 3 'https://raw.githubusercontent.com/AndronixApp/andronix/84f12074d8415a1c0b106432965223a6869c796a/standalone/virgl/android.patch' -o android.patch
printf '%s  %s\n' \
  "$virgl_sha" virgl.tar.gz \
  a7ced37f4102b745ac86d6a70a9da399cc139ff168ba6b8002b4d8d43c900c15 epoxy.tar.gz \
  860e82f0efdae414311aae85e21ce6ac27905a9dae79a863d54583f7573c4ad9 android.patch | sha256sum -c -
tar -xzf epoxy.tar.gz; tar -xzf virgl.tar.gz
prefix="$work/prefix"; mkdir -p "$prefix"
cat > cross.ini <<CROSS
[binaries]
c = '$tc/aarch64-linux-android26-clang'
cpp = '$tc/aarch64-linux-android26-clang++'
ar = '$tc/llvm-ar'
strip = '$tc/llvm-strip'
pkg-config = '/usr/bin/pkg-config'
[properties]
pkg_config_libdir = '$prefix/lib/pkgconfig'
[built-in options]
c_args = ['-O2']
c_link_args = ['-Wl,-z,max-page-size=16384','-Wl,-z,common-page-size=16384']
[host_machine]
system = 'android'
cpu_family = 'aarch64'
cpu = 'armv8-a'
endian = 'little'
CROSS
flags=(--cross-file "$work/cross.ini" --prefix="$prefix" --libdir=lib --buildtype=release -Ddefault_library=static -Db_ndebug=true)
meson setup epoxy-build libepoxy-1.5.10 "${flags[@]}" -Degl=yes -Dglx=no -Dx11=false -Dtests=false -Ddocs=false
ninja -C epoxy-build install
virgl=virglrenderer-virglrenderer-1.3.0
patch -s -d "$virgl" -p1 < android.patch
meson setup virgl-build "$virgl" "${flags[@]}" -Dplatforms=egl -Dvenus=false -Ddrm-renderers=[] -Dvideo=false -Dtests=false \
 -Dc_link_args="['-landroid','-llog','-Wl,-z,max-page-size=16384','-Wl,-z,common-page-size=16384']"
ninja -C virgl-build vtest/virgl_test_server
cp virgl-build/vtest/virgl_test_server "$out/libqpeovirgl.so"
"$tc/llvm-strip" --strip-unneeded "$out/libqpeovirgl.so"
"$tc/llvm-readelf" -h "$out/libqpeovirgl.so" | grep 'Machine:.*AArch64'
"$tc/llvm-readelf" -lW "$out/libqpeovirgl.so" | grep 'LOAD'
"$tc/llvm-readelf" -d "$out/libqpeovirgl.so"
sha256sum "$out/libqpeovirgl.so"
licenses="$root/runtime-host/src/main/assets/licenses"; mkdir -p "$licenses"
cp libepoxy-1.5.10/COPYING "$licenses/libepoxy-1.5.10.txt"
cp "$virgl/COPYING" "$licenses/virglrenderer-1.3.0.txt"
curl -fsSL --retry 3 'https://raw.githubusercontent.com/AndronixApp/andronix/84f12074d8415a1c0b106432965223a6869c796a/standalone/virgl/LICENSES' -o "$licenses/virgl-android-patch.txt"

sources="$root/native-source-bundle/virgl"; mkdir -p "$sources"
cp virgl.tar.gz "$sources/virglrenderer-1.3.0.tar.gz"
cp epoxy.tar.gz "$sources/libepoxy-1.5.10.tar.gz"
cp android.patch "$sources/virglrenderer-android.patch"
cp "$root/build-virgl-host.sh" "$licenses/"*.txt "$sources/"
(cd "$sources" && sha256sum *.tar.gz *.patch > SHA256SUMS)
