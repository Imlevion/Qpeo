# Qpeo direct chat v0.10.0

## Daily workflow

One user-chosen existing directory per launched session. An empty directory is valid in write-enabled mode; no Git or separate Qpeo workspace. Run `qpeo-chat` there or choose `--workspace PATH`. HOME, system folders, hidden/private paths, broad storage roots and Qpeo runtime state are excluded. Existing folders are never silently replaced.

Review the file selection and type SHARE. Configure a supported AI chat connector with the temporary HTTPS URL and private bearer key (Authorization: Bearer). Do not put the key in chat. Each new tunnel uses a distinct URL/key. A new AI conversation does not indicate a new folder to the MCP server. End the old session, create/select a different folder and start Qpeo again. An active old connector still refers to its old folder. The model/provider may retain its own chat history independently of Qpeo.

Ask the AI to work on the project. Existing files use targeted reads, context/search, exact Delta Edit and SHA-256 preconditions. New source files use `write {path,text}`, up to four new files in a separate batch. This is exclusive creation, not overwrite. The remote model works on a temporary snapshot. No shell, arbitrary execution, delete, links or access outside scope. Only supported small UTF-8 source/text types are accessible. The coarse secret guard does not guarantee confidentiality; the AI provider and HTTPS relay receive approved source snippets. Qpeo is not a VM.

Ctrl+C closes tunnel access. Review the local diff and type APPLY. New files are created only if still absent; existing files are applied only if their baseline SHA still matches. Local syntax validation is used where available, with backup and post-write verification; multi-file apply is not globally atomic. Rollback from the same folder with `qpeo-chat --remote-rollback BACKUP_ID` and RESTORE; only unchanged newly-created files are removed, and existing files restored only when revisions match. Arbitrary project unit tests are not automatically run.

## Resource controls

No project-count quota, fixed 8-file/2 MiB trial quota, or 20-call cutoff. Default 64 MiB snapshot; `--scope-mib N` accepts 1–512 MiB and `--share FILE` selects a subset. Snapshot files live on disk; apply reads individual files to avoid retaining entire source in RAM. Discovery is bounded (10,000 entries, depth 20, 15 seconds), per-file UTF-8 limit 1 MiB, disk reserve 256 MiB. Requests at most 256 KiB, read outputs budgeted 1.2–6 KB with tree next_offset, read next_line and next_column; focused context and batch requests reduce retransmission. These are resource and transport protections, not a project quality or model output quota. No fixed number of calls; 60-minute idle expiration or Ctrl+C revokes access. Provider token/usage quotas cannot be changed by local Qpeo.

Quick Tunnel requires cloudflared (runtime checks >=2026.10.2). URL and key change upon restart; no persistent endpoint is provisioned. Qpeo does not automatically download source updates, install dependencies or provision a model.

## Evidence

v0.9.3 real Android Claude Web disposable fixture: actual verified edit, 3/3 tests, 2 calls, syntax pass. v0.10.0 tests include scoped loopback HTTP, simulated tunnel, actual local create/edit/apply and rollback, 24 files above 2 MiB, over 20 calls, long single-line continuation, tree pages, no Git and no cross-project access. No model calls in offline tests; actual v0.10.0 real project on Android remains unverified. Model tokens are unavailable; byte metrics are not token savings. [Previous development history](https://github.com/Imlevion/Qpeo/tree/e439db726f7537d39cd9d3560b204ecb206cd0d0).
