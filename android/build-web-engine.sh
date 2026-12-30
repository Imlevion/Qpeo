#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
npm install --prefix "$tmp" --ignore-scripts --no-audit --no-fund three@0.178.0
src="$tmp/node_modules/three"
dest=app/src/main/assets/viewport-libs/three
mkdir -p "$dest/build" "$dest/examples"
cp "$src/LICENSE" "$dest/"
cp "$src/build/three.module.js" "$src/build/three.core.js" "$dest/build/"
cp -R "$src/examples/jsm" "$dest/examples/"
node --input-type=module - "$src" <<'JS'
import { pathToFileURL } from 'node:url';
const THREE=await import(pathToFileURL(process.argv[2]+'/build/three.module.js').href);
const {GLTFLoader}=await import(pathToFileURL(process.argv[2]+'/examples/jsm/loaders/GLTFLoader.js').href);
if(THREE.REVISION!=='178')throw Error('Unexpected Three revision');
const scene=new THREE.Scene(),bone=new THREE.Bone();
scene.add(bone,new THREE.Mesh(new THREE.BoxGeometry(),new THREE.MeshStandardMaterial()));
if(scene.children.length!==2||scene.children[1].geometry.attributes.position.count!==24||typeof GLTFLoader!=='function')throw Error('Three scene or loader failed');
console.log('Pinned Three.js scene, bone, mesh and glTF loader: PASS');
JS
