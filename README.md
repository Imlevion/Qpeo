# Qpeo

Lightweight local AI-assisted development for Android/Termux. **Qpeo Chat v0.10.0.**

Run from an ordinary folder (including an empty one), or select it explicitly:

```sh
mkdir -p ~/my-project && cd ~/my-project
qpeo-chat
```

There is no Git repository, fixed project count, managed workspace, local model, provider API key, or background daemon requirement. One launched session is scoped to one chosen folder, with a new private connector URL/key. Opening an AI conversation alone does **not** switch the active folder; close the previous session and select the new folder. No VM is created.

Review selected files, type SHARE, configure your AI chat connector, then ask it to create or edit source. Ctrl+C stops the tunnel; review changes and type APPLY to write to the original project. New files are exclusive creations; existing files use exact Delta Edit and revision hashes. Local backups and rollback protect applied changes. No arbitrary remote shell or deletion.

- Compact MCP tool, focused context, conditional hashes, batch calls, paginated tree and long-line reads.
- No eight-file, 2 MiB, or 20-call trial cap. The default temporary snapshot storage budget is 64 MiB; optional `--scope-mib 128` (up to 512), or repeated `--share FILE` for a subset. Resource guards remain: 1 MiB per supported text file, bounded discovery, 256 KiB request, short paged responses, disk reserve and 60-minute idle expiry. Actual provider limits and phone resources still apply.
- AI chat receives requested source snippets via authenticated temporary HTTPS relay; original files and local processing stay on the phone. New Quick Tunnel sessions have new URL/key. No automatic update at runtime.
- `--read-only` disables writes. `qpeo-chat --remote-rollback BACKUP_ID` from the affected folder restores verified revisions, including removal of unchanged newly created files after local confirmation.

For known legacy trial cleanup: `qpeo-chat --cleanup-trial`, which refuses unexpected files and asks for DELETE.

[Connection and verification details](DIRECT_CHAT.md). The repository contains runtime and tests, not user projects.

## Verification

`python3 devtools/check.py` uses temporary fixtures, loopback HTTP and simulated relay, without model calls. v0.10.0 passes the offline suite, including 24 files above 2 MiB, more than 20 tool calls, empty-folder creation, actual local apply/rollback, paginated reads and cross-folder denial. v0.9.3 Claude Web disposable fixture was previously verified on Android; v0.10.0 real-project Claude use has not yet been verified on Android.
