# Qpeo

An experimental, lightweight local runtime for AI-assisted development on Android/Termux.

**Development snapshot:** Qpeo Universal 0.7.0 / Workbench 0.4.0. This is not an automatically deployed release. The earlier installed versions were tested on Android; this snapshot has offline Linux fixture tests, not a live Android or model integration test.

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

## Roadmap

1. Reproducible offline checks and approval-based updates.
2. Measured token/context improvements and lower tool-call overhead.
3. Provider-agnostic integration only where a supported client interface exists; avoid forcing users into complex account or extension setups.
