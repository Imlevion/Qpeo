#!/usr/bin/env bash
# Test Bionic-compiled PRoot against a real ARM64 rootfs on Linux ARM64; not an Android device test.
set -euo pipefail
archive="$(realpath "${1:?rootfs archive}")"; binaries="$(realpath "${2:?native binary directory}")"
repo="$(cd "$(dirname "$0")/.." && pwd)"
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
mkdir -p "$work/rootfs" "$work/tmp"
tar --no-same-owner -xzf "$archive" -C "$work/rootfs"
cp "$repo/runtime/companion.py" "$work/rootfs/opt/qpeo/companion.py"
chmod 700 "$binaries/libqpeoproot.so" "$binaries/libqpeoproot-loader.so"
cat > "$work/run.sh" <<SCRIPT
#!/usr/bin/env bash
set -e
export PROOT_LOADER="$binaries/libqpeoproot-loader.so"
export PROOT_TMP_DIR="$work/tmp"
export HOME=/root PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin LANG=C.UTF-8 TMPDIR=/tmp
exec "$binaries/libqpeoproot.so" --kill-on-exit --link2symlink --sysvipc -0 -r "$work/rootfs" -w /root -b /dev/null -b /dev/zero -b /dev/random -b /dev/urandom -b /proc "\$@"
SCRIPT
chmod 700 "$work/run.sh"
"$work/run.sh" /usr/bin/python3 -c 'import PIL,platform; print("Bionic PRoot guest:",platform.machine(),PIL.__version__)'
# Real package-manager network and executable installation inside the guest.
"$work/run.sh" /usr/bin/apt-get update
"$work/run.sh" /usr/bin/apt-get install -y --no-install-recommends tree
"$work/run.sh" /usr/bin/tree --version
export QPEO_COMPANION_COMMAND
QPEO_COMPANION_COMMAND="$(/usr/bin/python3 -c 'import json,sys; print(json.dumps([sys.argv[1],"/usr/bin/python3","-u","/opt/qpeo/companion.py","--root","/root/.qpeo-companion","--stop-on-stdin"]))' "$work/run.sh")"
cd "$repo"
QPEO_REQUIRE_DISPLAY=1 /usr/bin/python3 devtools/test_native_companion.py
