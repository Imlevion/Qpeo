# RC12 follow-up for workspace and visual sessions

Included in RC13. Update both apps and restart Runtime. The released RC12 apps do not contain these changes.

## Files and identity

The Android adapter uses the SHA-256 of the full staged file, even after a partial or conditional read, undo or reconnect. Always pass the complete current hash to edit. A stale hash, a non-unique replacement or a read-only workspace still stops the edit.

Qpeo keeps a private mapping for each internal folder or granted Android document tree. Resuming an existing draft seeds its prior ID when there is no mapping yet. An older RC12 session without a saved draft may receive a new ID once. Matching display names never combine folders. Check the ID on the preparation screen when a duplicate appears. Temporary runtime transport IDs are separate.

## Trusted workspace

On the preparation screen, Auto-apply is off by default. Turn it on and confirm only for projects where the selected AI may change the selected source directly. It persists for that project across connections and provider changes. To turn it off, open the folder again and switch it off before starting. Restored drafts still require review. Generated outputs stay separate.

Each successful batch uses the normal backup and revision checks. A successful source response reports stage_only false and project_backup. The edit backup still works with undo. After stopping, Finish exposes rollback of the latest verified batch. A phone-folder conflict pauses automatic saving. Inspect changes and resolve any pending folder recovery before continuing.

## Preview and routing

Tap the visual session notification to open Preview. Android notification access must be enabled. HTML starts in a touch-enabled project WebView. This instance starts from source and can differ from a running AI viewport. Live viewport still shows the running frames. A headless render notification selects the rendered frames. A single oversized or stretched canvas is fitted without changing the pixel buffer. Rotate for a wider play area. Web previews can enter PiP. Android limits direct input inside PiP.

The environment hint reports the current native viewport GL renderer if measured. VirGL alone does not prove physical GPU acceleration or Cycles GPU support. No shell allowlist is used.

For a quick geometry inspection, call blender_preview with a staged .py or .blend path and angles set to true. The optional frame selects the timeline position. Workbench creates one strip of front, right and three-quarter views. Inspect it before committing to a full render. Materials and final lighting need their own preview. Workbench needs a working Blender graphics context. The normal camera preview remains unchanged.

## Experimental local audio

For regular Linux apps, install Debian packages once inside the native guest with `apt-get update && apt-get install -y --no-install-recommends pulseaudio pulseaudio-utils libasound2-plugins`. The pinned RC12 Linux image does not include these packages. Open a new native viewport and turn on Linux audio in Preview. The viewport starts its own private PulseAudio sink and routes default ALSA playback through it when the plugin is present. Check env_snapshot for the active route. Programs that explicitly select physical sound cards may need their output changed to default.

Use `paplay effect.wav` for short clips. For FFmpeg playback use `-f pulse -buffer_duration 80 -prebuf 0 default` so short sounds do not remain in the initial playback buffer.

Without PulseAudio, or for explicit streaming, send signed 16-bit little-endian mono PCM at 24 kHz to the private FIFO. For a file, run this alongside the visual program in the same viewport shell.

```bash
ffmpeg -nostdin -v error -re -stream_loop -1 -i effect.wav -ac 1 -ar 24000 -f s16le -y "$QPEO_AUDIO_FIFO" &
```

Use a selected audio asset. End the viewport to stop its child processes. The viewer pulls only the newest 200 ms through authenticated loopback and releases playback when stopped. No audio goes to the provider. FIFO data takes priority over regular playback. No microphone access is needed. Physical latency and OEM behavior remain to be measured.

## Saving video and reconnecting

Wait until the native job finishes transferring its outputs before stopping for review. In a writable project, successful native jobs also look for new MP4 and WebM files in the disposable working, render and output directories. Input assets, links, hidden folders and dependency trees are excluded. Explicitly declare important outputs under $QPEO_OUTPUT_DIR, especially for large trees (scan limit 10,000 entries, depth 10). Limits remain 8 outputs per job, 128 MiB each, 256 MiB combined per job and 512 MiB per session.

**Save changes** confirms the pending list and saves generated files under **artifacts/** in the selected project, even with no source changes. Review or discard intermediate files first. Auto-apply covers source only. Existing destination files are never overwritten. On a conflict, keep the draft, resolve the conflict and retry. Already saved files survive a source rollback. ZIP export now uses native asset limits. Files from already deleted temporary jobs cannot be recovered by this update.

While the project grant remains valid, the account tunnel retries the original host after 1, 3, 8, 15 and then 30 seconds per attempt. Slow requests have more time to complete. An expired grant requires owner Reconnect. Inspect existing job IDs before resubmitting work. This cannot keep Android from terminating an app or force a provider to reopen a dropped request.
