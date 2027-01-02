#!/usr/bin/env bash
set -euo pipefail
test "$(uname -m)" = aarch64
apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends g++ make cmake ninja-build libtbb-dev python3 libstdc++6
mkdir /tmp/ispc /tmp/oidn
tar -xzf inputs/ispc*.tar.gz -C /tmp/ispc --strip-components=1
tar -xzf inputs/oidn*.tar.gz -C /tmp/oidn --strip-components=1
export PATH=/tmp/ispc/bin:$PATH
ispc --version
cmake -S /tmp/oidn -B /tmp/b -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/opt/qpeo/oidn -DOIDN_DEVICE_CPU=ON -DOIDN_FILTER_RT=ON -DOIDN_FILTER_RTLIGHTMAP=ON -DOIDN_APPS=ON
cmake --build /tmp/b -j 3
cmake --install /tmp/b
cd /opt/qpeo/oidn
export LD_LIBRARY_PATH=$PWD/lib
bin/oidnDenoise --list_devices
python3 - <<'END'
from random import Random
import struct
r=Random(1)
with open('/tmp/test.pfm','wb') as f:
    f.write(b'PF\n128 128\n-1.0\n')
    for i in range(128*128):
        f.write(struct.pack('<3f',*([.5+r.uniform(-.15,.15)]*3)))
END
bin/oidnDenoise -d cpu --hdr /tmp/test.pfm -o /tmp/clean.pfm
test -s /tmp/clean.pfm
bin/oidnDenoise -d cpu -f RTLightmap --hdr /tmp/test.pfm -o /tmp/lightmap.pfm
test -s /tmp/lightmap.pfm
python3 - <<'END'
from pathlib import Path
import struct, statistics, math
def noise(path):
    data=Path(path).read_bytes()
    vals=struct.unpack('<49152f',data[-49152*4:])
    assert all(math.isfinite(v) for v in vals)
    assert .35 < statistics.mean(vals) < .65
    return statistics.pstdev(vals)
a,b=noise('/tmp/test.pfm'),noise('/tmp/clean.pfm')
assert b < a, (a,b)
print('OIDN CPU noise sigma',a,'->',b)
print('RTLightmap finite output, sigma',noise('/tmp/lightmap.pfm'))
END
# Android assets do not preserve symlinks. Include every installed file and
# materialize library aliases so development headers and linker names work.
mkdir -p /tmp/pack/oidn/licenses
cp -aL . /tmp/pack/oidn/
test -s /tmp/pack/oidn/include/OpenImageDenoise/oidn.h
test -s /tmp/pack/oidn/lib/libOpenImageDenoise.so
find . -type f -exec sha256sum {} + > /tmp/installed.sha256
(cd /tmp/pack/oidn && sha256sum -c /tmp/installed.sha256)
cp -L /usr/lib/aarch64-linux-gnu/libtbb.so.12 /tmp/pack/oidn/lib/
cp /usr/share/doc/libtbb12/copyright /tmp/pack/oidn/licenses/oneTBB.txt
cp -r share/doc/OpenImageDenoise/. /tmp/pack/oidn/licenses/
# Retain the exact upstream distribution, including backends without
# compatible drivers/toolchains on this host. Never load source as a plugin.
mkdir -p /tmp/pack/oidn/source
# AAPT treats a .gz suffix specially. Store the exact upstream bytes as .tgz.
cp /work/inputs/oidn-2.4.1.src.tar.gz /tmp/pack/oidn/source/oidn-2.4.1.src.tgz
cmp /work/inputs/oidn-2.4.1.src.tar.gz /tmp/pack/oidn/source/oidn-2.4.1.src.tgz
(cd /tmp/pack/oidn && find . -type f -print0 | sort -z | xargs -0 sha256sum > ../files.sha256)
mv /tmp/pack/files.sha256 /tmp/pack/oidn/files.sha256
tar czf /work/oidn-arm64.tar.gz -C /tmp/pack oidn
sha256sum /work/oidn-arm64.tar.gz
