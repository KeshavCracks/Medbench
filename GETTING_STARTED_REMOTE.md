# Medbench: local harness + remote model (experimental)

**Use public or fictional data only.** This prototype is not suitable for personal health data, diagnosis, treatment, or emergencies. It has not undergone clinical, legal, security or privacy validation. Model responses can be wrong. Local chats, uploads and backups are unencrypted.

This setup gives you a local browser or terminal interface connected to MedGemma on a remote GPU. Your computer does not need a GPU. The local harness runs the model-selected tools and stores its files; the model sees the context and excerpts needed for its responses.

**What exists now:** document and image attachments; optional approved PubMed search; small workspace text file list/read/write (writes require approval); terminal or browser chat; saved chats and manual backup. **Experimental:** optional local stdio MCP tools, disabled by default; see `MCP_SETUP.md`. **Not yet implemented:** remote MCP, arbitrary shell execution, unrestricted local file access, general web browsing, nested folders, automatic Kaggle start/stop, encrypted storage and a PHI-ready deployment. This is a bounded prototype, not a complete Claude Code replacement.

## Before you start

- A private Kaggle notebook, T4 GPU and Internet access; availability and free quota vary. Kaggle staff say tunnelling is generally blocked and port forwarding unsupported. Its permission for this personal tunnel setup is unresolved. Review Kaggle's terms before using; do not try to bypass a block.
- Python 3.11+ on your computer; install dependencies once in a trusted environment: `python -m pip install -r requirements.txt`. The launcher has been developed on Linux. Its file-store code uses Unix filesystem APIs; native Windows support is not established.
- A strong, randomly generated URL-safe gateway secret, for example create one in a **private local terminal** with `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Keep the output private and do not put it into chat or a shared file. This is separate from your Kaggle login and from your local workspace password.
- For 26B audio uploads, local CPU transcription additionally needs `ffmpeg` and `faster-whisper`; it may download model weights on first use. Audio support has not been tested through this new bridge.

Run `python doctor.py` for local dependency and port checks. It does not start Kaggle. After starting a gateway, `python doctor.py --remote` can privately check its health and key without submitting a task.

## 1. Start the remote model

1. Import `MedWorkbench_Remote_Model.ipynb` into a **private** Kaggle notebook. Enable Internet and select GPU T4 x2 if available. Run the setup cells. The default Q3 26B profile uses the first GPU only; wait for the model ready message.
2. The tunnel cell defaults off. If you have reviewed the terms and choose to run this **personal, fictional-data experiment**, change both `ENABLE_EXPERIMENTAL_TUNNEL` and `I_HAVE_REVIEWED_KAGGLE_TERMS` to `True`, then run that cell. If blocked, stop; don't bypass restrictions.
3. Enter the random gateway secret in its hidden prompt. The cell prints a temporary HTTPS tunnel origin. **Keep that URL and your Kaggle Jupyter connection private**; notebook outputs can be saved and shared, so clear sensitive output before sharing. Never reveal the secret in a notebook cell or output.

Cloudflare Quick Tunnels are public-facing, temporary, and not designed for production. The gateway requires a bearer token; a successful auth check is not a security guarantee. Your prompts, extracted text, model context and any images sent to the model pass through Cloudflare and Kaggle. Only selected, approved non-identifying PubMed queries go to NCBI.

## 2. Start your local harness

In the extracted repo on your computer:

- Interactive terminal interface: first install `python -m pip install -r requirements-tui.txt`, then run `python local_workspace.py --terminal`
- Plain-text terminal fallback: `python local_workspace.py --terminal --plain`
- Browser interface: `python local_workspace.py`
- Resume the last saved terminal chat: `python local_workspace.py --terminal --resume`

Enter the temporary HTTPS tunnel origin, the same gateway secret at the hidden prompt, and a new local workspace password of at least 16 characters. The launcher starts a loopback-only relay and local app and waits for the model connection. It does not start Kaggle. For the browser interface, sign in with the local password; in the interactive terminal, enter a task in the composer and use `:help` or `/help` for commands. See [TUI_GUIDE.md](TUI_GUIDE.md) for shortcuts and a local-only fake-model preview.

In either terminal, `:attach PATH` selects a local public/fictional file; `:pubmed QUERY` explicitly approves sending that exact non-identifying query to PubMed; `:pubmed-off` disables it. An agent-requested workspace write displays its full contents: type `APPROVE` for just that action, or explicitly type `SESSION` to auto-approve all workspace writes, including overwrites, until this terminal exits or permissions are revoked. For MCP, session approval covers the specific tool with any arguments; see `TUI_GUIDE.md` for risks. `:files` lists saved artifacts, `:read NAME` shows a file, and `:chats`, `:use NUMBER` and `:new` manage saved conversations. `:backup PATH` creates a new unencrypted ZIP and refuses to overwrite an existing file. `:quit` exits the terminal. In the interactive TUI, `/` is also accepted for these commands. During an active task the TUI cannot interrupt the request and will wait before quitting; the plain-text client supports Ctrl+C to request a stop after the current model step. Uploaded files and chats persist in `~/.medworkbench/data` on this computer, unencrypted; use only one browser/terminal client at a time to avoid overwriting chat state.

## 3. Stop

Exit the terminal or press Ctrl+C in the browser launcher to stop the local app and relay. This does **not** stop Kaggle. Run the notebook stop cell (`STOP_SESSION = True`) and stop the Kaggle session in its active-events UI. Do not rely on closing the browser to stop GPU usage. Delete sensitive notebook output and backups as appropriate; this prototype is for non-sensitive content only.

## Optional MCP

For trusted local stdio MCP servers, install `requirements-mcp.txt` and follow `MCP_SETUP.md`. MCP is off unless explicitly enabled; every tool invocation requires separate approval. Local MCP servers run unsandboxed with your user permissions and may perform actions when started for discovery. In a small synthetic real-MedGemma evaluation, two each of MCP approval, rejection, and controlled error cases passed; this does not establish general reliability. See RELEASE_VALIDATION.md. The new TUI, session auto-approval and monochrome rebrand have not yet been tested with the real model. Browser approvals still occur per call.

## What was tested

A local browser and terminal were tested with a simulated model. A fictional document → real MedGemma on Kaggle T4 → real Cloudflare tunnel → local agent tool call → exact synthetic approval → local artifact passed in one API-driven test. A second real-model test used the terminal client programmatically: synthetic image description, fictional two-turn recall, chat resume and backup checks passed. An earlier real-tunnel fake-model test verified unauthenticated 401 and authenticated 200. The interactive launcher and human-operated terminal have not been independently exercised end-to end over the tunnel. These are single functional tests, not claims about reliability, medical quality, PHI safety, terms permission, general tool compliance or production deployment. See `RELEASE_VALIDATION.md` for details and ongoing follow-up checks.

## Connection recovery

Temporary failures while polling a known model job are retried; model submissions and approvals are never automatically replayed because the original action may have happened. If a task or MCP call fails after submission, review its status and any effects before trying again. A restarted Kaggle session/tunnel gets a new origin: restart the local launcher and use the new origin/key; no automatic re-pairing is implemented. `python doctor.py --remote` can check a running gateway without sending a prompt.
