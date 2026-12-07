# Local MCP tools (experimental)

MCP is a way for the **local agent** to use external tools; it is not the model or the Kaggle tunnel. MCP is **off by default**. This version supports local **stdio tool servers only**. It does not implement remote HTTP/SSE MCP, OAuth, resource/prompt subscriptions, arbitrary server discovery or a general coding/shell tool.

## Important: a local MCP server is a program

Starting a server executes its configured command with your user account's operating-system permissions. **It is not sandboxed.** It can read local files, access the network, perform actions or expose information independently of the MCP approval UI. It starts for tool discovery *before* a call is individually approved. The only safe choice is a server whose code, publisher, exact command and permissions you trust; preferably use an OS sandbox or a separate low-privilege account. Do not use production credentials or real patient data. MCP tool descriptions and output can contain prompt injection; human approval and tool-result labels cannot remove this risk.

Before launch, the launcher prints the full configured command, arguments and allowed tool names; it starts MCP only if you type `ENABLE`. The configuration snapshot approved at startup is used for that app session. Each model-requested call requires a separate explicit decision in the terminal or browser, with the server/tool and full arguments displayed. An allowed tool can still have other side effects; approval is not a sandbox. Servers start afresh for each discovery and call, so stateful MCP servers may not work. If a call times out or its connection fails, **its side effects may still have happened**; inspect the destination before trying again.

## Try the included harmless example

1. Install base and optional dependencies in a Python virtual environment:
   ```bash
   python -m pip install -r requirements.txt
   python -m pip install -r requirements-mcp.txt
   ```
2. Create an example config (does not start any server and refuses to overwrite):
   ```bash
   python configure_mcp_example.py
   ```
3. Review `mcp-example.json` and the script `examples/mcp_echo_server.py`. Start the remote model and tunnel as in `GETTING_STARTED_REMOTE.md`.
4. Start the terminal with `python local_workspace.py --terminal --mcp-config mcp-example.json` (or omit `--terminal` for the browser). Type `ENABLE` only if you trust the displayed server command. Enter the tunnel details as usual.
5. Ask the model to use the example MCP tool to echo a short fictional phrase. If the model requests a call, inspect its exact arguments and approve or reject that individual call. Models do not always choose a tool correctly. The new MCP path has been tested with a fake model, **not yet with real MedGemma over Kaggle**.

## Configure another trusted server

Create your own JSON file, replacing the example names and paths. The executable must be an absolute path; this is an argument array, not a shell command. Tool/server names must be letters, digits or underscores, beginning with a letter. At most 3 servers and 8 total explicit tools are accepted; tool aliases must fit 64 characters. Avoid putting credentials in command arguments or the config file.

```json
{
  "servers": {
    "example": {
      "command": "/absolute/path/to/python",
      "args": ["/absolute/path/to/trusted_server.py"],
      "allow_tools": ["echo_fictional"]
    }
  }
}
```

The allowlist applies to model-directed MCP calls, **not** to what the server process itself can do. Tool input schemas are checked and schema references are rejected; a fingerprint of the full advertised tool definition is checked between discovery and invocation. This does not protect against a malicious or compromised server, changes within a call, or prompt injection. Up to 6,000 characters of text output are returned as untrusted data; non-text MCP outputs are omitted. There is a 35-second timeout per server interaction and no automatic retry of a call. The server is launched separately per interaction, so its initialization itself may do work. SDK compatibility varies.

## Testing performed

A real local MCP stdio server was exercised through the official Python MCP SDK. Local terminal and browser integration tests used the real server plus a deterministic **fake model**, covering reject and approve with exact arguments. There has been no real-model MCP test, independent security review, PHI validation or production authorization.
