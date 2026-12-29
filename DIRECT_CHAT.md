# Qpeo v0.11.1 — daily workflow

## Start once, manage projects in the panel

Install the SHA-256-verified pinned source as the existing Termux launcher `qpeo-chat`. No automatic downloads or source changes at runtime. Run `qpeo-chat`; it opens the private loopback panel using termux-open-url when present, otherwise the terminal prints its private URL. Launching again reuses the running panel. Keep Termux running. This is an app-like local browser panel backed by Termux, not a separately installable native Android APK. Do not share the panel URL fragment or connector access key.

1. Choose Buat proyek (ordinary folder, default ~/Projects, location editable) or Folder yang ada (any permitted directory). No Git initialization. A new folder is empty and user-named, not a test project.
2. Review the eligible source list. Hubungkan Claude explicitly grants the selected snapshot to AI/HTTPS relay. The panel displays connector URL and private bearer key with copy controls; it can open Claude Web. Configure the connector there, using its supported MCP settings. Never paste a key in chat.
3. Ask Claude to implement the actual project. Remote tools operate only on staged source with new-file exclusive creation, exact Delta Edit, focused read, context and paginated tree/read. No remote shell, deletion or arbitrary execution. 
4. Return to Qpeo and Hentikan dan tinjau perubahan. This first revokes remote access. Inspect each diff, then Simpan ke proyek to commit local changes. New paths must be absent; existing paths must still match baseline revisions. Each file write is verified, syntax checked where supported, and backed up; multi-file apply is not globally atomic. Rollback is available for the most recent applied backup from the panel. Older backups can be restored via explicit local CLI.
5. If a selected index.html exists after successful apply, Buka hasil web starts a separate read-only loopback preview limited to approved source paths. It does not serve the whole phone or arbitrary external assets; CSP disallows external scripts/connections by default. Preview stops when switching projects or exiting. It is not a build server.
6. Proyek berikutnya returns to folder selection. Each new connector URL/key is distinct; an old conversation does not get access to a newly selected folder. Claude connector settings still need updating. No further terminal commands are required within the running panel.

The control panel binds only to 127.0.0.1, requires exact Host and Origin plus a random local token for state-changing requests, and is never forwarded through the tunnel. The token is stored in a mode-0600 runtime session file while the panel runs and removed on normal exit. Browser credentials are cleared when the connection closes. A new Quick Tunnel requires cloudflared (runtime checks >=2026.10.2). If Android kills Termux, restart the launcher; an abrupt stop may discard staged changes. Not a VM and no guarantees regarding provider conversation retention.

## Project scope and resource controls

No Git or project count quota, fixed 8-file/2 MiB trial quota, or fixed 20-call cutoff. Default 64 MiB snapshot, adjustable 1–512 MiB in advanced settings, or selected relative files. Bounded discovery (10,000 entries, depth 20, 15 seconds), 1 MiB per eligible UTF-8 source file, 256 MiB free-disk reserve, request limit 256 KiB and small paginated tool responses. Context, batch operations and conditional revision hashes retain token-saving design; actual provider token limits remain. 60-minute idle expiry or stop button revokes remote access. The user sees the file selection and explicitly shares; secret detection is coarse, not a confidentiality guarantee. Hidden/private/system paths, links and generated dependency directories remain excluded.

No arbitrary project build/unit-test execution, remote shell, remote delete or package installation. Real source editing, static local preview and syntax checks where available are supported. Other languages/assets outside the allowed source extensions or large source files are not automatically accessible. Broader execution needs a separate deliberate local sandbox design.

## Verification

Offline suite passes: authenticated local panel, simulated tunnel, actual local creation and edit/apply, preview path boundary, key rotation, one running panel, review/rollback, 24-file >2 MiB project, 32 calls, paginated tree and long-line reads, Node JS syntax and UI state wiring. Earlier Android Claude Web v0.9.3 disposable fixture was verified; no v0.11.0 actual Claude model run or Android visual inspection yet. Model token usage is unavailable; bytes are not tokens. Browser rendering could not be verified in the development environment because Chromium's executable was missing. No provider/model calls in offline tests.

[Previous source and notes](https://github.com/Imlevion/Qpeo/tree/0d1ca91abae6dff85d49b4e2db23ba3612a965cf)

## v0.11.1 local folder picker

The panel no longer requires typing a project path. Buat proyek defaults to Projects: enter the project name and use Ubah only if another local parent is desired. Folder yang ada has Pilih folder and a recent Projects list. The picker presents Projects, Home Termux and accessible shared Android storage as navigation locations; choose a subfolder and confirm. Home/storage roots are not valid existing project scopes, although a new named child may be created there. Hidden/private/generated paths and links are excluded from directory listing, and selection does not share files with AI. Paths outside picker roots can still be entered manually under Pengaturan lanjutan. No extra permission or package is installed. Offline tests cover missing default folder, navigation, protected paths, root non-selection, normal source scope and frontend JS state wiring. Android visual verification is still outstanding.
