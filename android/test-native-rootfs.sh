#!/usr/bin/env bash
# Test Bionic-compiled PRoot against a real ARM64 rootfs on Linux ARM64; not an Android device test.
set -euo pipefail
archive="$(realpath "${1:?rootfs archive}")"; binaries="$(realpath "${2:?native binary directory}")"
repo="$(cd "$(dirname "$0")/.." && pwd)"
work="$(mktemp -d)"; server=""
cleanup(){ if [[ -n "$server" ]]; then kill "$server" 2>/dev/null || true; wait "$server" 2>/dev/null || true; fi; rm -rf "$work"; }
trap cleanup EXIT
mkdir -p "$work/tmp" "$work/gfx" "$work/classes"
# Use precisely the same importer and dependency version as the Android app.
mvn -q -f "$repo/android/native-host/import-probe-pom.xml" org.apache.maven.plugins:maven-dependency-plugin:3.8.1:build-classpath "-Dmdep.outputFile=$work/classpath"
cp="$(cat "$work/classpath")"
javac -cp "$cp" -d "$work/classes" "$repo/android/runtime-host/src/main/java/id/qpeo/runtime/RootfsInstaller.java" "$repo/android/native-host/RootfsImportProbe.java"
java -cp "$work/classes:$cp" id.qpeo.runtime.RootfsImportProbe "$archive" "$work" "$(sha256sum "$archive" | cut -d' ' -f1)"
cp "$repo/runtime/companion.py" "$work/rootfs/opt/qpeo/companion.py"
cp -r "$repo/runtime/tools/." "$work/rootfs/opt/qpeo/"
if [[ -n "${RUNNER_TEMP:-}" ]]; then
    tar xzf "$RUNNER_TEMP/qpeo-oidn/oidn-arm64.tar.gz" -C "$work/rootfs/opt/qpeo/"
fi
chmod 700 "$binaries/libqpeoproot.so" "$binaries/libqpeoproot-loader.so"
cat > "$work/run.sh" <<SCRIPT
#!/usr/bin/env bash
set -e
export PROOT_LOADER="$binaries/libqpeoproot-loader.so"
export PROOT_TMP_DIR="$work/tmp"
export HOME=/root PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin LANG=C.UTF-8 TMPDIR=/tmp
exec "$binaries/libqpeoproot.so" --kill-on-exit --link2symlink --sysvipc -0 -r "$work/rootfs" -w /root -b /dev/null -b /dev/zero -b /dev/random -b /dev/urandom -b /proc -b "$work/gfx:/tmp" "\$@"
SCRIPT
chmod 700 "$work/run.sh"
"$work/run.sh" /usr/bin/python3 -c 'import PIL,platform; print("Bionic PRoot guest:",platform.machine(),PIL.__version__)'
# Real package-manager network and executable installation inside the guest.
"$work/run.sh" /usr/bin/apt-get update
"$work/run.sh" /usr/bin/env DEBIAN_FRONTEND=noninteractive /usr/bin/apt-get -o Dpkg::Use-Pty=0 install -y --no-install-recommends tree python3-numpy procps blender ffmpeg godot3-server pulseaudio pulseaudio-utils libasound2-plugins
cp "$repo/devtools/test_pulse.py" "$work/rootfs/opt/qpeo/"
"$work/run.sh" /usr/bin/env QPEO_AUDIO_TEST=1 /usr/bin/python3 /opt/qpeo/test_pulse.py
"$work/run.sh" /usr/bin/tree --version
"$work/run.sh" /usr/bin/python3 -c 'import numpy as n; assert int(n.array([1,2,3]).sum())==6; print("Native NumPy shared-library execution: PASS")'
"$work/run.sh" /usr/bin/blender --version
if [[ -x "$work/rootfs/opt/qpeo/oidn/bin/oidnDenoise" ]]; then
    (cd "$work/rootfs/opt/qpeo/oidn" && sha256sum -c --quiet files.sha256)
    export QPEO_EXPECT_OIDN=1
    "$work/run.sh" /opt/qpeo/oidn/bin/oidnDenoise --list_devices
    cp "$repo/devtools/oidn/scene.py" "$work/rootfs/opt/qpeo/check.py"
    "$work/run.sh" /usr/bin/blender -b -t 2 --factory-startup --python-exit-code 1 -P /opt/qpeo/check.py
fi
cp "$repo/devtools/test_vfx.py" "$repo/devtools/test_sfx.py" "$work/rootfs/opt/qpeo/"
"$work/run.sh" /usr/bin/env QPEO_TOOLS=/opt/qpeo /usr/bin/blender -b -t 2 --factory-startup --python-exit-code 1 -P /opt/qpeo/test_vfx.py
"$work/run.sh" /usr/bin/env QPEO_TOOLS=/opt/qpeo /usr/bin/python3 /opt/qpeo/test_sfx.py
# Godot 3.2.3's --version prints the version then follows its legacy error exit path.
# The actual headless script plus exported artifact below is the execution gate.
test -x "$work/rootfs/usr/bin/godot3-server"
export QPEO_COMPANION_COMMAND
QPEO_COMPANION_COMMAND="$(/usr/bin/python3 -c 'import json,sys; print(json.dumps([sys.argv[1],"/usr/bin/python3","-u","/opt/qpeo/companion.py","--root","/root/.qpeo-companion","--stop-on-stdin"]))' "$work/run.sh")"
cd "$repo"
QPEO_REQUIRE_DISPLAY=1 /usr/bin/python3 devtools/test_native_companion.py
# Real guest Mesa -> host vtest -> EGL protocol path. CI host uses llvmpipe;
# this demonstrates transport and real GL drawing, not phone GPU performance.
if [[ "${QPEO_TEST_VIRGL:-0}" == 1 ]]; then
    LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe virgl_test_server --no-fork --use-egl-surfaceless --use-gles --socket-path "$work/gfx/.virgl_test" > "$work/virgl.log" 2>&1 &
    server=$!
    for _ in $(seq 1 80); do [[ -S "$work/gfx/.virgl_test" ]] && break; sleep .1; done
    if [[ ! -S "$work/gfx/.virgl_test" ]]; then cat "$work/virgl.log"; exit 1; fi
    QPEO_VIRGL_SOCKET=/tmp/.virgl_test QPEO_EXPECT_VIRGL=1 QPEO_REQUIRE_DISPLAY=1 /usr/bin/python3 devtools/test_native_companion.py || { cat "$work/virgl.log"; exit 1; }
fi
