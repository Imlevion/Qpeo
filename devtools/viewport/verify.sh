#!/usr/bin/env bash
set -euo pipefail
dir=$(mktemp -d)
src=android/app/src/main/java/id/qpeo/local
sdk="$ANDROID_HOME/platforms/android-35/android.jar"
mkdir "$dir/classes" "$dir/dex"
javac -source 11 -target 11 -classpath "$sdk" -d "$dir/classes" "$src"/{RuntimeArtifactIO,LiveViewport}.java devtools/viewport/WebProbe.java
"$ANDROID_HOME/build-tools/35.0.0/d8" --lib "$sdk" --min-api 30 --output "$dir/dex" $(find "$dir/classes" -name '*.class')
test "$(adb shell getprop ro.kernel.qemu | tr -d '\r')" = 1
adb shell dumpsys webviewupdate | head -12

# Prebuilt script host only. Never install anything on a physical device.
repo=SuperMonster003/AutoJs6
curl --retry 3 -fsSL "https://api.github.com/repos/$repo/releases/tags/v6.6.4" -o "$dir/release"
jq -r '.assets[].name' "$dir/release"
asset=$(jq -r '[.assets[]|select(.name|test("x86_64.*apk$";"i"))][0] // [.assets[]|select(.name|test("universal.*apk$";"i"))][0] | .browser_download_url' "$dir/release")
[[ "$asset" == "https://github.com/$repo/releases/download/v6.6.4/"*.apk ]]
curl --retry 3 -fsSL "$asset" -o "$dir/host.apk"
digest=$(jq -r --arg url "$asset" '.assets[] |select(.browser_download_url==$url)|.digest // empty' "$dir/release")
if [[ -n "$digest" ]]; then echo "${digest#sha256:}  $dir/host.apk" | sha256sum -c -; fi
"$ANDROID_HOME/build-tools/35.0.0/apksigner" verify "$dir/host.apk"
sha256sum "$dir/host.apk"
pkg=org.autojs.autojs6
adb install "$dir/host.apk"
trap 'adb uninstall "$pkg" >/dev/null || true' EXIT
folder="/sdcard/Android/data/$pkg/files"
adb shell mkdir -p "$folder"
adb push "$dir/dex/classes.dex" "$folder/probe.dex"
adb logcat -c
adb shell "am start -W -n $pkg/org.autojs.autojs.external.open.RunIntentActivity --es script 'try {android.util.Log.i(\"QpeoCheck\",\"Starting probe\");runtime.loadDex(context.getExternalFilesDir(null).getAbsolutePath()+\"/probe.dex\");Packages.id.qpeo.verify.WebProbe.run(context);} catch(e){android.util.Log.e(\"QpeoCheck\",String(e));}'"
for i in {1..45}; do
  adb logcat -d -s QpeoCheck:I > "$dir/status"
  if grep -q ANDROID_WEBVIEW_PASS "$dir/status"; then cat "$dir/status"; exit 0; fi
  if grep -q WEB_FAIL "$dir/status"; then break; fi
  sleep 1
done
adb logcat -d | grep -iE 'QpeoCheck|AndroidRuntime|autojs|chromium|WebProbe|Exception' | tail -80 || true
exit 1
