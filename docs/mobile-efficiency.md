# RC9 mobile MCP benchmark and recovery guide

Qpeo exposes one MCP tool named `qpeo`. Run this benchmark with Python from the RC9 checkout. Point QPEO_TREE at a clean checkout of RC8 commit 6234605b397c49ec7033820f5b6d3481de8bfb11 for the comparison.

```sh
QPEO_TREE=/path/to/rc8 python3 devtools/test_mobile_budget.py
python3 devtools/test_mobile_budget.py
```

Both runs serialize JSON with compact separators and count UTF-8 bytes of the MCP result. The workload uses the same writable project, preview and runtime catalog, a one-line Python file and a failed poll with 900 identical progress lines followed by an error. RC8 returned the first page, missing the final error. RC9 includes the failure in its first response. The initial log response is a summary. Reading the entire log still costs the bytes requested.

| Result | RC8 bytes | RC9 bytes | Reduction |
|---|---:|---:|---:|
| tools/list | 3,706 | 2,978 | 19.6% |
| runtime_poll, repeated progress then error | 2,135 | 280 | 86.9% |
| read a.py | 397 | 292 | 26.4% |

A separate short-job fixture used a deterministic worker returning exit 0 and OK plus a newline. RC8 submitted a new b.py containing `print(3)`, ran the staged script, then polled once. RC9 sent the following single tool arguments.

```json
{"ops":[{"tool":"write","args":{"path":"b.py","text":"print(3)"}},{"tool":"runtime_run","args":{"script_path":"b.py","checks":["b.py"],"wait_ms":2000}}]}
```

Counting MCP params and results together gives 1,121 bytes for RC8 (95+90+95 in and 376+174+291 out) and 634 bytes for RC9 (181 in and 453 out), down 43.4%. These counts exclude HTTP headers, JSON-RPC envelopes, chat history, model reasoning and provider tokenization. They do not predict a free-tier quota.

## Local task execution

- Up to three ordinary source operations can precede a final local runtime_run. Keep new writes separate from reads and edits. A failed source step stops launch. Successful staging remains visible if the script fails. Source changes still need owner review to reach originals.
- Optional checks names required selected files. The runner checks existence before launch and reports the actual exit code and requested output validation. Use wait_ms from 0 through 3000 to collect a quick result. A timeout returns the pending job ID. Poll that job instead of resubmitting.
- Each completed local job captures stdout and stderr into a private gzip log. The default response keeps short logs or a condensed tail with a diagnostic when available. Request exact pages with runtime_poll and job, offset (starting at zero) and output_chars (1–12000). Follow next_offset until null. Cursors count decoded characters. Long escaped strings can yield shorter pages. The roughly 20 KiB target concerns log text replies. Image blocks and separately requested artifacts have their own limits.
- Logs follow the eight-entry runtime job history, including preview jobs. Save important output as a project artifact. Draft restart only restores journaled jobs. An old companion or failed log capture may yield tail_only. Cancelled processes, interrupted execution, live viewport consoles and external cloud runners do not provide the full completed-local-job guarantee.
- For three consecutive identical requests or identical errors within a 30-second inter-call window, the response suggests waiting 750 ms and checking state. This is advisory. Calls still execute and can have side effects. No command allowlist is added.

## Optional playbooks

Save a reusable multi-step script in a writable workspace. Playbooks live in private draft state. A script_path reference reads the latest selected staged file at execution. Use an inline script instead to preserve the exact commands. Only save trusted commands. Linux retains its existing companion permissions.

```json
{"ops":[{"tool":"playbook","args":{"playbook":"verify","engine":"native","checks":["main.py"],"script":"set -e\npython3 -m py_compile main.py\npython3 -m unittest discover"}}]}
```

Execute with one call. A stored playbook never grants execution rights or changes the selected engine to cloud.

```json
{"ops":[{"tool":"runtime_run","args":{"playbook":"verify","wait_ms":2000}}]}
```

Use playbook with empty args to list names. The playbook operation with just the playbook name removes that definition. Choose a fresh name to keep earlier versions. Up to 32 can be saved in a workspace. Discarding its draft also discards these definitions.

## Undo and deletion

- Staged edit batches preserve only affected originals in a private manifest with before and after hashes. Use undo with the returned backup ID in the same writable workspace. Undo checks the selected scope, stored hashes and current revisions. Re-read before the next edit. Up to 14 recent batches fit in the rolling journal, subject to the existing 32 MiB budget. The owner's apply and rollback process is separate.
- Project deletion stays in the local UI. Internal projects move to private trash. A linked phone folder is copied into private storage before requesting deletion. If the snapshot cannot be made, deletion is refused. Stop editing the folder from other apps while copying. A storage provider cannot guarantee a single atomic copy and delete.
- Open Settings → Manage projects to restore a deleted project into Qpeo Projects or erase its recovery copy. Linked projects restore to an internal Recovered folder. A recovery copy can occupy the full size of a deleted project until erased. Unlink keeps the phone files as they are.
- These safeguards cover Qpeo-managed edits and project deletion. They cannot roll back arbitrary shell operations, package installation, network effects or changes elsewhere in the Linux filesystem.
