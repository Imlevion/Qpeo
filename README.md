# Qpeo

**Qpeo v0.11.1 — local project panel for Android/Termux.**

After a one-time verified installation as `qpeo-chat`, simply run:

```sh
qpeo-chat
```

Qpeo opens its private local browser panel with Termux's URL opener when available. Launching again reopens the existing panel. No Git repo, managed workspace, local model, paid model API key, extension, or Codex Workbench is needed.

The panel supports creating a named ordinary folder or choosing an existing folder, reviewing source scope, starting an authenticated temporary Claude-compatible MCP connector, copying URL/key, stopping the connection, inspecting diffs, saving/rolling back source changes and opening an isolated static local preview for a selected `index.html`. Switch projects from the panel without further terminal commands while it is running.

The phone hosts the runtime and original files; approved source snippets go to the AI provider through the HTTPS relay. Connector configuration in Claude still requires user action for each new tunnel, because URL/key rotate to isolate projects. A new AI conversation alone does not switch project. The panel is not a native APK or VM. Keep Termux running; Android may stop background processes.

[Connection, limits and verification](DIRECT_CHAT.md)

## Developer checks

Python standard library. Existing cloudflared package is required for remote connectors; optional Node.js for syntax and UI state checks. Run `python3 devtools/check.py`. Tests generate and remove temporary folders, use authenticated loopback MCP and a simulated relay, and do not make model calls.

Verified offline: actual create/edit/review/apply and rollback on local test scopes, project switch/key isolation, single-instance panel, authenticated panel control, preview isolation, JS state wiring, and larger paginated projects. Earlier v0.9.3 disposable Claude Web integration was verified on Android. v0.11.0 actual Claude Web new-project and visual Android UI verification have not yet been performed.

Legacy terminal workflow remains `qpeo-chat --chat`. Explicit `--cleanup-trial` removes only the known echo-drift fixture after local confirmation; it refuses unexpected data. The GitHub repo contains runtime and tests, not user projects.

### Folder picker in v0.11.1

New projects need only a name; Projects is the default location. Use Ubah to browse local folders with readable names, including the Termux home and accessible shared Android storage. Existing projects can be selected with Pilih folder or from the Projects list. The picker is local-only, lists directories rather than reading their contents, and never grants remote access; actual source scope still requires a separate confirmation. Manual paths remain optional in advanced settings. Shared storage appears only when Termux already has access. The folder picker backend, new-project flow and UI state wiring passed offline checks; actual Android visual verification remains pending.
