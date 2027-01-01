#!/usr/bin/env bash
set -euo pipefail
dir=$(mktemp -d)
src=android/app/src/main/java/id/qpeo/local
sdk="$ANDROID_HOME/platforms/android-35/android.jar"
mkdir "$dir/classes" "$dir/dex"
javac -source 11 -target 11 -classpath "$sdk" -d "$dir/classes" "$src"/{RuntimeArtifactIO,LiveViewport,PreviewMedia,RenderOverlay,DevicePressure}.java devtools/viewport/{WebProbe,OverlayProbe}.java
"$ANDROID_HOME/build-tools/35.0.0/d8" --lib "$sdk" --min-api 30 --output "$dir/dex" $(find "$dir/classes" -name '*.class')
test "$(adb shell getprop ro.kernel.qemu | tr -d '\r')" = 1
adb shell dumpsys webviewupdate | head -12

# Prebuilt script host only. Never install anything on a physical device.
curl --retry 3 -fsSL https://github.com/SuperMonster003/AutoJs6/releases/download/v6.6.4/autojs6-v6.6.4-x86_64-22f3f2bc.apk -o "$dir/host.apk"
echo "5d20ed62d9af54c59fc337e112dcf71562ee832b63daece9e1ee8fb28bb2d169  $dir/host.apk" | sha256sum -c -
"$ANDROID_HOME/build-tools/35.0.0/apksigner" verify "$dir/host.apk"
sha256sum "$dir/host.apk"
pkg=org.autojs.autojs6
adb install "$dir/host.apk"
adb shell appops set "$pkg" SYSTEM_ALERT_WINDOW allow
trap 'adb reverse --remove tcp:37996 || true; adb uninstall "$pkg" >/dev/null || true' EXIT
# The app writes its own cache. No storage permissions or shared files.
payload=$(base64 -w0 "$dir/dex/classes.dex")
adb logcat -c
adb reverse tcp:37996 tcp:37996
/usr/bin/python3 -u devtools/viewport/android_mcp.py "$dir/ready" &
client=$!
for n in {1..50}; do test -f "$dir/ready" && break; sleep .1; done
test -f "$dir/ready"
cat > "$dir/probe.js" <<'JS'
try {
  android.util.Log.i("QpeoCheck","Starting probe");
  var dex=new java.io.File(context.getCacheDir(),"qpeo.dex");
  var out=new java.io.FileOutputStream(dex);
  out.write(android.util.Base64.decode("PAYLOAD",0));
  out.close();
  dex.setReadOnly();
  runtime.loadDex(String(dex.getAbsolutePath()));
  Packages.id.qpeo.verify.WebProbe.run(context);
} catch(e) {android.util.Log.e("QpeoCheck","WEB_FAIL "+String(e));}
JS
script=$(sed "s@PAYLOAD@$payload@" "$dir/probe.js" | tr '\n' ' ')
printf "%s\n" "am start -n $pkg/org.autojs.autojs.external.open.RunIntentActivity --es script '$script'" | timeout 25 adb shell -T sh
for i in {1..45}; do
  adb logcat -d -s QpeoCheck:I > "$dir/status"
  if grep -q ANDROID_WEBVIEW_PASS "$dir/status"; then cat "$dir/status"; wait "$client"; exit 0; fi
  if grep -q WEB_FAIL "$dir/status"; then break; fi
  sleep 1
done
adb logcat -d | grep -iE 'QpeoCheck|AndroidRuntime|autojs|chromium|WebProbe|Exception' | tail -80 || true
exit 1
