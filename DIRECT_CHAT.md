# Direct chat — Qpeo v0.9.6

## Use an ordinary folder

Launch installed `qpeo-chat` in the exact folder to share, or pass `--workspace PATH`. No git, project setup or managed workspace is needed. The folder must exist and contain supported source files. Hidden/private paths, HOME or broad parents, system/runtime roots and broad storage roots are blocked. Termux must have access to the selected path. A legacy project under ~/.qpeo-local/workspace still works.

1. Review the displayed file list and type SHARE. Use `--read-only` if no changes should be staged.
2. Configure a compatible AI's connector using the new HTTPS URL and private bearer key (Authorization: Bearer). Never paste the key into chat or screenshots.
3. Ask the AI to work on the selected files. Use compact context focus, literal search and batch reads rather than reading whole files.
4. Ctrl+C closes the temporary tunnel. Review the local diff before typing APPLY. Anything else discards staged changes.

Quick Tunnel requires cloudflared (2026.10.2 or later per the current runtime guard). It relays selected traffic; it does not host the project or run a local model. The URL/key change each tunnel session. Session bounds are 15 minutes/20 tool calls. Provider availability/quotas still apply; not all AI chat providers support custom MCP connectors.

## Scope and verification

Automatically selects eligible UTF-8 source files to depth 5 with a bounded scan; at most 8 files and 2 MiB in total. Use repeated `--share FILE` to choose a subset. No links, private/hidden paths, generated dependencies, arbitrary file creation or delete, shell or test execution by the remote model. Coarse credential detection is not a guarantee: only approve source you are willing to share with the relay and AI provider.

Remote tools operate on temporary snapshots. Exact delta edit requires a prior read or verified revision. Returned receipts verify staging, not the original. Local apply validates original revisions, checks syntax where available, backs up then writes and verifies each file. Multi-file apply is not globally atomic; failures report attempted/verified files. If diff is truncated, inspect the staged source before APPLY. Rollback from the same folder: `qpeo-chat --remote-rollback BACKUP_ID` and confirm RESTORE. Native syntax checks can be skipped if unavailable. No project unit tests are run automatically.

## Cleanup and storage

The launcher stays installed in Termux; runtime state lives separately under ~/.qpeo-local, and project files stay where the user put them. No git metadata or Qpeo project folder is created by the launcher. Temporary stages and disposable tests are removed after use. `qpeo-chat --cleanup-trial` only removes ~/.qpeo-local/workspace/echo-drift after the user types DELETE; it refuses unexpected additional files and links. It does not delete backups or other projects. There is no automatic update or remote filesystem cleanup.

## Evidence

- v0.9.3: actual Android Claude Web fixture test passed (actual edit, 3/3 unit tests, 2 tool calls, verified receipt, syntax pass; model tokens unavailable).
- v0.9.4–0.9.6: offline tests cover authorization, selected scope, staging, conflicts, verified apply, rollback, ordinary-folder exact scope, no git, and opt-in trial deletion. Loopback HTTP and simulated tunnel; no model calls. Real-project Claude Web Android verification remains outstanding.
- Earlier experiments and test results are archived in [the previous Git commit](https://github.com/Imlevion/Qpeo/blob/5cbd8e90816f100a4582596c399274c139ba4785/DIRECT_CHAT.md). No claims of measured model-token savings.
