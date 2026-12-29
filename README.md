# Qpeo

Lightweight local runtime for Android/Termux. **Current daily-use baseline: Qpeo Chat v0.9.6.**

## Daily use

Once installed as `qpeo-chat` in Termux, run it from an ordinary existing source folder:

```sh
cd ~/my-project
qpeo-chat
```

Or use `qpeo-chat --workspace /path/to/my-project`. There is no managed-workspace requirement, git initialization, project picker, model installation, or repeated download. The exact selected folder is the scope. Select a specific project, not HOME, a storage root, hidden credentials, or system/runtime directories.

Review the source list and type SHARE. Use the temporary HTTPS connector URL and private bearer key in a supported AI chat connector (Claude Web tested previously on a disposable fixture). Stop the tunnel and review the local diff before typing APPLY. The provider/relay receives requested source snippets; execution and original project files remain on the phone.

- Compact MCP tool, focused context and search, batched reads, conditional hashes, exact Delta Edit.
- Up to eight existing small source files, 2 MiB total; use repeated `--share FILE` for larger folders. `--read-only` disables edit staging.
- No remote shell, new file creation, deletion, arbitrary code execution, or whole-phone access.
- No local model, provider API key, background daemon, or runtime auto-update. Temporary tunnel URLs/keys change between sessions.
- Local syntax checks where available, backup and rollback; model token savings are not measured by Qpeo.

To remove the known legacy disposable echo-drift folder, run `qpeo-chat --cleanup-trial`. It is local only, refuses unexpected files or links, and asks for DELETE. Other folders and runtime state remain untouched. The GitHub repository contains no user project or game fixture; tests generate temporary fixtures.

[Connection, limits and verification](DIRECT_CHAT.md) · [Previous development history](https://github.com/Imlevion/Qpeo/tree/5cbd8e90816f100a4582596c399274c139ba4785)

## Developer checks

Python 3 standard library; optional Node.js for JS syntax checks. `python3 devtools/check.py` runs deterministic temporary-fixture tests without model calls. Legacy stdio/HTTP and optional Codex Workbench/updater remain available but are not required for everyday direct-chat usage.

Actual Claude Web disposable fixture editing was verified on Android with v0.9.3. Real ordinary-folder editing with v0.9.6 has passed offline loopback MCP with a simulated relay, but is not yet verified on Android.
