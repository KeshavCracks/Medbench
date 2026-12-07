# Contributing

This is a research prototype for fictional or public, non-sensitive data only. Do not submit patient data, real records, credentials, tokens, private tunnel URLs or saved notebook session outputs. Do not use outputs for diagnosis or treatment. Contributions are made under the project MIT license; do not submit code or media you do not have rights to share.

## Local tests

The workspace currently targets Unix-like environments; native Windows support has not been established. Use a Python virtual environment:

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt -r requirements-mcp.txt -r requirements-tui.txt pytest nbformat httpx ipywidgets
python -m pip check
python -m pytest -q
python tests/terminal_integration.py
python tests/mcp_terminal_integration.py
```

The TUI pilot requires the optional TUI and MCP dependencies and exercises a fake model. These are local tests using synthetic fixtures and a fake model; they don't start Kaggle or test medical performance. Browser tests require Playwright and a Chromium browser: `python tests/browser_bridge.py` and `python tests/browser_mcp.py`. Run them separately where a test browser is available. An optional workflow example is in `ci/github-actions-test.yml.example`; a maintainer must install it under `.github/workflows/` before it runs.

## Changes and notebook bundles

Changes to `app.py`, `agent.py`, `model_bridge.py`, or static files are not automatically reflected in the self-contained notebooks. From the repo root run `python tools/embed_notebook_app.py`, then `python tools/make_kaggle_notebook.py` and `python tools/make_remote_model_notebook.py`. Review generated cells and clear all outputs before a contribution. Run tests and include a short statement of what was and wasn't tested. Never claim a successful fake-model test validates the real model, the tunnel, clinical safety, or PHI compliance.

## Security reports

Do not disclose vulnerabilities, credentials or health information publicly. Follow `SECURITY.md`. Use GitHub private vulnerability reporting as described there.
