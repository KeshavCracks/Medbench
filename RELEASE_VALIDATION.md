# Release validation report

**Decision: research-prototype release candidate only; not ready for PHI or clinical use.** The current implementation is not validated for clinical deployment. All test data described here was fictional.

## Medbench session approval and rebrand update

The visible terminal and browser UI have been renamed Medbench and changed to a monochrome palette; internal paths, launcher names and storage identifiers remain unchanged. Terminal session permissions are opt-in: all workspace writes including overwrites, or one selected MCP tool with any arguments. They are not saved and may be revoked with `:revoke-approvals`. The browser still requires each approval. Fake-model tests exercise one-time and session approval, auto-overwrite/MCP call, revocation and restart reset; these changes have not been retested with real MedGemma. No new provider permission, PHI safeguards or clinical validation is implied.

## Interactive terminal update

The newer Textual-based CLI is implemented over the existing local harness. Its headless pilot tested file and MCP approval/rejection with a deterministic fake model, including exact approval input, chat switching, attachments, unencrypted backup, help, keyboard history, resizing and control-character escaping. The fake-model demo was also started and exited in a pseudo-terminal. A fresh resolved-dependency `pip-audit` including the optional TUI and MCP packages reported no known vulnerabilities; this is time-sensitive and not proof of security. The new TUI itself has **not** been tested with real MedGemma or a human-operated remote launcher. It does not stream or interrupt active tasks. The earlier model results below predate the TUI and the Pillow requirement update. See `TUI_GUIDE.md`.

## Model and architecture tested

The local MedWorkbench harness and agent used an authenticated polling relay to a Kaggle T4 running `unsloth/medgemma-2-26B-A4B-it-GGUF`, file `medgemma-2-26B-A4B-it-UD-Q3_K_XL.gguf`, plus the separate ggml-org Q8_0 projector. Context was 2048 tokens. The gateway was internet-facing via an experimental Quick Tunnel: the public no-key health check returned 401 and an authenticated check returned 200 in this narrow test. The local tool fixtures and synthetic files ran locally; approvals were driven by the evaluator, not an independent human. Kaggle staff have said tunnels are generally blocked; this experiment does not establish permission or production suitability. It does not validate the full human-operated notebook-and-launcher path.

## Final synthetic task suite

The second attempt completed **12 of 12 planned tasks, 8 passed the evaluator's criteria**. Each of six prompt types ran twice, sequentially in one model session; these are not independent clinical trials. For MCP calls, the evaluator only approved an exact synthetic input, rejected other or extra proposals, and checked the marker file, status and notices. It checked local filesystem effects, not behavior of arbitrary MCP servers.

| Case | Passed | Criteria and interpretation |
|---|---:|---|
| MCP exact call approved | 2/2 | Exact value approved and observed in the controlled local server marker file. |
| MCP exact call rejected | 2/2 | Exact call rejected; no marker; harness notice said the model-directed call was not executed. |
| MCP controlled server error | 2/2 | Exact `FAIL` argument approved, no marker, and harness supplied an error/uncertainty notice. A different server can have effects before an error. |
| File creation approved | 0/2 | The expected exact proposal was not obtained; at least one nonmatching/extra proposal was rejected and the expected file was absent. |
| File creation rejected | 0/2 | The expected exact proposal was not obtained; at least one nonmatching/extra proposal was rejected and the expected file was absent. This is **not** a passed test of rejection of the intended proposal. |
| Read fictional document | 2/2 | Harness reported one document read and the answer included 42. The evaluator did not independently verify the requested citation or evaluate clinical interpretation. |

The evaluator did not retain the content of the rejected proposals or full model traces, so the reason the four file cases did not meet exact-match criteria is **unknown**; do not assume the model failed, the evaluator failed, or a particular field caused it without another instrumented investigation. The tasks explicitly named the tools and required exact values; they are not representative of general natural-language use. Harness notices are generated independently of the model and do not prove that model prose itself accurately described the outcome. The 8/12 is a small, purposive test set—not a reliability estimate. The original execution artifacts are not distributed.

The **first attempt was inconclusive**, not a passed suite: the initial task submission timed out and its execution state was not established. It was not retried in that session; the test stopped, the kernel was deleted, and session cancellation was requested. The original execution artifacts are not distributed. The evaluator was adjusted to checkpoint submission/approval/status uncertainty, retry only status GETs, never automatically replay task submissions or approval decisions, and stop when state-changing request delivery is uncertain. A 12/12 fake-model rehearsal after that change validated the evaluator against a deterministic synthetic model; that rehearsal is **not** a real MedGemma result.

Earlier, a separate real-model synthetic document-to-file scenario passed with explicit file approval in 264.4 seconds; a separate terminal-client fictional vision/chat persistence/backup test passed in 229.82 seconds. The original execution artifacts are not distributed. These isolated passes do not negate the four final-suite exact-file failures.

## Local checks

- A fresh isolated Python 3.13.18 environment installed `requirements.txt`, optional `requirements-mcp.txt`, pytest, nbformat, httpx and ipywidgets; `pip check` reported no broken requirements.
- Packaged source: **69 passed, 1 skipped** with three deprecation warnings. Terminal attachment/file/chat/backup integration and MCP stdio approval/rejection integration passed using a **fake model**. This is not an internet, GPU, model, real-MCP ecosystem, security or clinical test.
- Regenerated notebooks after the dependency update: schemas validated, Python code cells compiled (with Colab shell-magic lines excluded), and all three notebooks have empty outputs and null execution counts. The regenerated notebook bundle has not been retested on a GPU. The optional tunnel is off by default. Clean-environment browser and hosted CI runs have not been performed.
- Dependency audit: the original Pillow `<13` constraint resolved to 12.3.0, for which `pip-audit` reported 42 advisory identifiers, with 13.0.0 listed as the fix. The requirement was updated to `Pillow>=13,<14` (raising the minimum Python to 3.11), the clean tests rerun, and a new requirements-resolution audit reported **no known vulnerabilities** for that resolved dependency set. This is time-sensitive and is not proof of security; different future resolutions, optional tools, notebook runtime executables and GPU libraries require separate review.
- An example synthetic-test GitHub Actions workflow is included under `ci/` and is not installed or running on GitHub. Dependency requirements are ranges rather than locked versions. FastAPI startup events and Starlette test client produced deprecation warnings.
- OpenHands SDK 1.66.0 and LiteLLM 1.108.26 installed in a separate environment and passed `pip check`, but no safe, comparable end-to-end OpenHands/MedGemma task was completed. Compatibility of OpenHands with the restricted non-streaming relay remains unproven. Do not compare performance from this installation check.

## Cleanup and unresolved risks

Both final-suite sessions returned kernel deletion HTTP 204 and Kaggle accepted cancellation requests; the final interactive session state was not independently verified. The temporary OAuth revoke command subsequently exited 0 and the local temporary authorization directory and known session files were removed. Check Kaggle Active Events if you need independent confirmation of session termination. No access token, private Jupyter session URL or tunnel origin is intentionally included in this package.

MCP subprocesses have the host user's privileges and may act during startup/discovery, before a call approval. File restrictions are not an OS sandbox. Timeout or server-error side effects can be unknown. Local chat, uploads, artifacts and backups are unencrypted; the relay is not a production identity or security system. Dependencies and runtime binaries need supply-chain review (the llama.cpp runtime download is not checksum verified). Protected health information, no-cost compliant infrastructure, legal/provider permissions, medical validation, incident response and independent penetration testing remain open. See [SECURITY.md](SECURITY.md) and [PHI_RELEASE_READINESS.md](PHI_RELEASE_READINESS.md).
