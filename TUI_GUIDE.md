# Medbench interactive terminal workspace

The new full-screen terminal uses the **same local app, chat storage, tools and approval rules** as the plain terminal; it is not a separate hosted service and has no local GPU requirement. It is inspired by modern agent CLIs, not a complete Claude Code or OpenCode replacement. Public/fictional data only; not for clinical use or PHI. Chats, uploads and backups are unencrypted, and optional MCP servers run unsandboxed.

Run `python demo_tui.py` for a local fake-model terminal preview.

*Preview captured from the actual interface with a deterministic fake model, not MedGemma.*

## Try the interface without Kaggle

In a Python 3.11+ virtual environment, from the repository directory:

```bash
python -m pip install -r requirements.txt -r requirements-tui.txt
python demo_tui.py
```

This runs the local harness and a **deterministic fake model**, not MedGemma. It needs no account, GPU, tunnel, or internet after installation. It occupies loopback ports 8081 and 9396 and refuses to start if either is already in use. The demo workspace is temporary and deleted at exit; any backups you explicitly create remain wherever you saved them. Do not enter personal or medical information. To see a fake file-approval prompt, enter `Create a workspace file with fictional data`. Exit with `Ctrl+Q` when idle. This preview cannot establish real-model behavior or provider permission.

## Connect the real harness

Follow the separately documented remote setup in [GETTING_STARTED_REMOTE.md](GETTING_STARTED_REMOTE.md). Install the TUI requirements, start an authorized compatible remote gateway, then:

```bash
python local_workspace.py --terminal
# or resume the last saved chat:
python local_workspace.py --terminal --resume
```

For optional trusted MCP servers, install `requirements-mcp.txt` and add `--mcp-config path/to/config.json`; read [MCP_SETUP.md](MCP_SETUP.md) first. MCP servers can execute as your OS user during startup and discovery, before individual calls are approved. **Do not treat an approval dialog as an OS sandbox.** The experimental Kaggle Quick Tunnel is disabled by default and its permitted use is unresolved; do not bypass provider restrictions. Kaggle's terms restrict commercial/third-party use and include specific conditions for PHI. A technical connection is not permission.

## Controls

- Enter sends the message or command; input is one line. The model is non-streaming, so progress events appear while waiting and the answer appears when complete.
- `F1` opens help. `Tab` moves focus, including to the scrollable transcript. `Ctrl+L` focuses the message field. Up/Down in the field recalls the most recent inputs. `Ctrl+Q` or `:quit` exits when idle.
- `:attach PATH`, `:files`, `:read NAME`, `:chats`, `:use NUMBER`, `:new`, `:pubmed QUERY`, `:pubmed-off`, `:backup PATH`, and `:help` work as in the plain client. `/` aliases are also available, e.g. `/help` and `/attach PATH`. Use `:clear-files` to deselect uploads. Paths are treated literally, not as shell commands.
- File or MCP actions show the **full proposal** in a scrollable dialog. Type `APPROVE` for the one action, `SESSION` to permit its scope for this client session, or press Escape to reject. For a file write, `SESSION` means **all workspace text writes, including overwrites and other filenames**. For MCP, it means that exact server/tool may be called with **any arguments**. Untrusted inputs or a mistaken model can trigger unintended changes. The permission is off by default, held only in this terminal process, and cleared when it exits; it is not saved to chat. Use `/approvals` to check and `/revoke-approvals` to turn all scopes off while idle. The approval event is logged, but the UI cannot prevent an already-submitted or in-flight action. MCP discovery/startup is unsandboxed and happens before approval. A call can have effects even if it errors or times out. Server output and attachment contents are untrusted. The browser interface continues to request each individual approval; it does not inherit terminal permissions.
- Below 85 terminal columns the sidebar hides; help remains available. Try a wider terminal if an approval dialog is cramped.

## Important limitations

The full-screen TUI currently cannot interrupt an active task: Ctrl+C/Ctrl+Q will ask you to wait rather than claiming cancellation. A model step can take minutes. If the terminal or connection is forcibly closed, the task may still be running; check its state and effects before retrying. Exiting the local launcher does **not** stop a remote GPU session. Shut down the remote session separately.

For screen readers, simpler terminals, or a stop request via Ctrl+C, the original interface remains available:

```bash
python local_workspace.py --terminal --plain
```

The plain client requests a stop after the current model step; it cannot guarantee interruption of a model step or an already-started external action. Neither interface currently has token streaming, multi-line editing, arbitrary shell execution, unrestricted filesystem access, nested workspace directories, a full coding-agent toolset, or production security.

## Verification

`tests/test_tui_workspace.py` uses Textual's headless pilot with the real local app, a real synthetic MCP fixture, and a deterministic fake model. It checks file and MCP approval/rejection, invalid approval text, visible full arguments, chat switching, attachment, backup, shortcuts, narrow layouts, and control-character escaping. `python tests/terminal_session_approvals.py` exercises session enabling, automatic workspace overwrites and MCP calls, revocation and restart reset, using a fake model. A pseudo-terminal smoke test also started and exited the demo. These do not validate MedGemma or the actual human-operated remote launcher. See `RELEASE_VALIDATION.md` for earlier real-model results and release gates.
