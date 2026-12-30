#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
npm install --prefix "$tmp" --ignore-scripts --no-audit --no-fund pyodide@0.27.7
src="$tmp/node_modules/pyodide"
dest=app/src/main/assets/localruntime/pyodide
mkdir -p "$dest"
for file in pyodide.js pyodide.asm.js pyodide.asm.wasm python_stdlib.zip pyodide-lock.json; do
    test -s "$src/$file"
    cp "$src/$file" "$dest/$file"
done
node --input-type=module - "$src" <<'JS'
import { pathToFileURL } from 'node:url';
const path=process.argv[2];
const {loadPyodide}=await import(pathToFileURL(path+'/pyodide.mjs').href);
const py=await loadPyodide({indexURL:path+'/'});
const globals=py.toPy({__name__:"__main__"});
if(await py.runPythonAsync("sum(i*i for i in range(5))",{globals})!==30)throw Error("Python engine smoke test failed");
await py.runPythonAsync(`
import struct, zlib
def chunk(tag, data):
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)
png = b"\\x89PNG\\r\\n\\x1a\\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 16, 16, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress((b"\\x00" + b"\\xee\\x88\\x44" * 16) * 16)) + chunk(b"IEND", b"")
open("/tmp/frame.png", "wb").write(png)
`,{globals});
const png=py.FS.readFile("/tmp/frame.png");
if(png[0]!==137||png[1]!==80||png.length<60)throw Error("Python render smoke test failed");
globals.destroy();
console.log("Pinned local Python engine and actual PNG generation passed");
JS
