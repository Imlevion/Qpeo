# Qpeo

An experimental, lightweight local runtime for AI-assisted development on Android/Termux.

**Development snapshot:** Qpeo Universal 0.9.0 / Workbench 0.4.0. This is not an automatically deployed release. The earlier installed versions were tested on Android; this snapshot has offline Linux fixture tests, not a live Android or model integration test.

## Purpose

- Keep execution and project data local; no additional cloud relay.
- Connect permitted AI clients via MCP stdio or authenticated loopback Streamable HTTP.
- Bound context, batch independent reads and edits, and avoid retransmitting unchanged files.
- Provide an optional local browser Workbench for an existing Codex login.
- Keep provider-independent AI chat integration a research goal; web/native AI clients do not automatically gain local access.
- Reduce manual developer operations via a shared Git repository and reproducible checks.

## Local development

Python 3, standard library only. Optional Node.js for JavaScript syntax checks. Linux/Termux only; no root required, no background model.

```sh
python3 devtools/check.py
```

The checks use temporary fixtures, loopback HTTP, and a mock App Server where applicable. No AI inference or provider credentials are needed.

For experimental local runs from this checkout:

```sh
python3 qpeo-universal.py --version
python3 qpeo-web.py --version
python3 qpeo-web.py --engine ./qpeo-universal.py
```

The Workbench uses an existing Codex CLI login. Provider quotas still apply. The server prints a private loopback URL; do not share its token. See each script's `--help` for configuration.

## Safety and limitations

Shell execution is disabled by default. Opt-in shell execution runs as the local Termux user, **not** a security sandbox. Do not expose the local server over the internet. HTTP is read-only by default. Workspace path checks are not a substitute for OS process isolation. Tool results are untrusted. Multi-file edits validate before writes and use per-file atomic replacement; they do not provide a cross-file transaction.

The repository stores source code only, not private workspace files, production credentials, or logs. GitHub distributes code; it is not a runtime relay. Updates to an existing phone require an explicit local deployment step; no remote command access has been granted.

## Direct chat compatibility

See [Direct chat connection status](DIRECT_CHAT.md). The optional single-tool HTTP profile reduces catalogue overhead for clients that can actually reach local MCP, without changing the existing Workbench or publishing the phone endpoint. An optional experimental action-link mode (`--desk --desk-links`) removes manual request pasting for chat interfaces that allow loopback links; result return remains user-mediated and app compatibility remains unverified. A disposable `--phone-trial` verifies an actual approved edit and 3 local unit tests without altering the installed runtime or private workspace. An optional `--webmcp-trial` tests a browser-native WebMCP adapter using an isolated fixture; Leo on Android reported a successful real trial, corroborated by the matching local Termux receipt. The optional workspace mode has completed real Android project reads through Leo; the 0.9.2 focused-read and verified-edit improvements are tested offline, pending on-device verification.

## Roadmap

1. Reproducible offline checks and approval-based updates.
2. Measured token/context improvements and lower tool-call overhead.
3. Provider-agnostic integration only where a supported client interface exists; avoid forcing users into complex account or extension setups.

## On-demand phone updater

Run the reviewed updater with Python 3; no Git client or extra packages are required. It checks the current public repository commit, downloads only the two runtime scripts, verifies their Git blob hashes and Python syntax, then requests consent before running tests. `--live` additionally runs one authenticated Codex turn on a temporary calculator bugfix fixture, restricts approvals to the expected read and exact edit, verifies the actual file, and runs three unit tests. This consumes model quota. No private project files are included. Only after successful checks and a separate installation confirmation are the two runtime files backed up and replaced. `--rollback` restores the most recent backup with approval. It does not kill or restart a running service, or install automatically in the background.

```sh
python3 qpeo-updater.py --live
```

The updater is a development utility; real device compatibility and model routing need verification on the actual phone.

- Experimental direct AI web trial: `--remote-trial` starts an ephemeral authenticated MCP fixture via a locally installed patched cloudflared. No private project or shell access, no hosting Qpeo remotely; only the authorized temporary fixture. See [Direct chat connection status](DIRECT_CHAT.md). Claude Web fixture edit verified on Android (2026-12-29); real-project remote mode is not enabled.


### Claude Web: scoped real project (v0.9.4)

After the verified disposable remote trial, Qpeo supports an opt-in selected-file snapshot from a real Qpeo project. Example in Termux (requires installed cloudflared):

```sh
python qpeo-universal.py --remote-project --workspace ~/.qpeo-local/workspace/echo-drift --share js/render.js --stage-edits
```

Read-only by default; omit `--stage-edits` to disable edits. Type SHARE locally to allow the temporary HTTPS connector; use the new connector URL and private bearer key only in the connector configuration. Stop with Ctrl+C before reviewing the local diff. Type APPLY only for expected changes. See DIRECT_CHAT.md for limits, rollback, and verification status. The actual-project Claude session has not yet been verified on Android; the offline protocol, staging and apply tests pass.


### Qpeo Chat v0.9.5 — daily launcher

Install the pinned, SHA-256-verified `qpeo-universal.py` once as `$PREFIX/bin/qpeo-chat` in Termux (use the actual Python interpreter in its shebang). Do not overwrite an existing unrelated command. Thereafter run `qpeo-chat` from the project directory, or `qpeo-chat --workspace ~/.qpeo-local/workspace/echo-drift`. The launcher selects eligible source files within the small scope and displays them before SHARE, with staged edits on by default. Use `--read-only` to disable edits or repeat `--share FILE` to explicitly choose files. No self-updater, provider API key, local model, or permanent daemon. See DIRECT_CHAT.md. A temporary Cloudflare Quick Tunnel still requires its new connector URL and bearer key each new tunnel session; this is not a permanent connector endpoint. Offline launcher test passes; Android real-project use awaits verification.
