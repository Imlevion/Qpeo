# Direct chat connection status

The **local runtime** is not an AI provider. Client support and network reachability are separate requirements.

- The Qpeo connector in ChatGPT is reachable, but a bridge ping alone does not prove a phone connection. The old Modal runner is a cloud sandbox.
- Claude custom connectors (including Free with one custom connector) connect from Anthropic infrastructure, not the phone: [network requirements](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp).
- ChatGPT custom MCP supports a public HTTPS endpoint or Secure MCP Tunnel subject to account/workspace capabilities: [connection requirements](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt).
- A local-capable third-party MCP client can connect to loopback if it supports the transport and bearer authentication; model/provider access is a separate requirement. The test in this repository is a real local HTTP client, not a claim of compatibility with a particular mobile AI app.

No public endpoint, external relay, provider API key, browser extension, additional account, or new client was provisioned. Do not forward the loopback port. GitHub is source distribution only.

## Compact direct MCP profile (0.8.0)

For supported clients that can reach the same device, the local engine can advertise one tool, `qpeo`, instead of the standard catalogue. Development command (not an automatic installer):

```sh
python3 qpeo-universal.py --http --http-compact
```

The default remains read-only. Owner opt-in `--http-write` enables scoped file operations; trusted shell is intentionally unavailable in the compact profile. The HTTP endpoint and bearer protection remain unchanged. A single call can group up to six operations. The payload byte budget defaults to 2400 (1200–6000). Oversize results are explicitly omitted and no remaining operations are executed; narrow a read or inspect state before retrying an edit. No claim is made that the byte budget equals model token usage.

Example single tool arguments:

```json
{"ops":[{"tool":"context","args":{"query":"calculator add","mode":"focus","budget_bytes":1200}},{"tool":"read","args":{"path":"calculator.py","lines":20}}],"budget_bytes":2400}
```

Offline loopback fixture test with the read-only profile: standard advertised tool list 5046 UTF-8 JSON bytes (9 tools), compact list 907 bytes (1 tool), 82.0% smaller catalogue. This measures serialized schema payload only, **not model tokens or quota**. Both profiles remain available; existing stdio and Workbench configuration are unaffected.

## Next decision

To connect native cloud-hosted chat services directly to the phone, an authorized provider tunnel or a suitably authenticated remote gateway would be necessary where the provider requires cloud-side access. That is a change from the current no-relay requirement, not an automatic step. Do not use a public tunnel or deploy a bridge without the user's approval. Keep the existing cloud connector separate from the phone runtime until its supported local transport and ownership/permissions have been verified.
