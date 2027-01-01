#!/usr/bin/env bash
set -euo pipefail
dir=$(mktemp -d)
src=android/app/src/main/java/id/qpeo/local
sdk="$ANDROID_HOME/platforms/android-35/android.jar"
mkdir "$dir/classes" "$dir/dex"
# Add diagnostics to a test copy only. Keep production errors redacted.
sed 's/catch(Exception e){closeSession(s);return err("Unable to create/catch(Exception e){e.printStackTrace(System.out);closeSession(s);return err("Unable to create/' "$src/LiveViewport.java" > "$dir/LiveViewport.java"
javac -source 11 -target 11 -classpath "$sdk" -d "$dir/classes" "$src/RuntimeArtifactIO.java" "$dir/LiveViewport.java" devtools/viewport/WebProbe.java
"$ANDROID_HOME/build-tools/35.0.0/d8" --lib "$sdk" --min-api 30 --output "$dir/dex" $(find "$dir/classes" -name '*.class')
test "$(adb shell getprop ro.kernel.qemu | tr -d '\r')" = 1
adb shell dumpsys webviewupdate | head -12
adb push "$dir/dex/classes.dex" /data/local/tmp/qpeo-test.dex
adb shell chmod 444 /data/local/tmp/qpeo-test.dex
trap 'adb shell rm -f /data/local/tmp/qpeo-test.dex' EXIT
if ! timeout 90 adb shell 'CLASSPATH=/data/local/tmp/qpeo-test.dex app_process /system/bin id.qpeo.verify.WebProbe' 2>&1 | tee "$dir/result" || ! grep -q ANDROID_WEBVIEW_PASS "$dir/result"; then
    adb logcat -d -t 500 | grep -Ei 'AndroidRuntime|webview|chromium|WebProbe|LiveViewport|qpeo' | tail -60 || true
    exit 1
fi
