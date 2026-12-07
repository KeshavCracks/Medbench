<div align="center">
  <img src="docs/brand-lockup.png" width="650" alt="Medbench — open research workspace" />
  <h1>Research moves better at a bench.</h1>
  <p><strong>A local workspace for exploring documents, research questions and tools with a remote MedGemma model.</strong></p>
  <p>Bring your context. Review the actions. Keep the human in the loop.</p>
  <p>
    <img alt="License: MIT" src="https://img.shields.io/badge/Code-MIT-white?style=flat-square" />
    <img alt="Research prototype" src="https://img.shields.io/badge/Status-research%20prototype-777777?style=flat-square" />
    <img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11%2B-333333?style=flat-square" />
  </p>
  <p><a href="#-take-a-look">See the trailer</a> · <a href="#-try-it-locally">Try the demo</a> · <a href="#-connect-a-remote-model">Connect a model</a> · <a href="#-safety--privacy">Safety</a></p>
</div>

> [!CAUTION]
> **Built toward real-world research. Not yet ready for sensitive health data.** Medbench is a research prototype, not a medical device. For now, use public or synthetic, non-sensitive data—never identifiable patient records or confidential data. Do not use it for diagnosis, treatment, clinical decisions or emergencies. AI models can make mistakes: verify outputs, citations and transcripts. Local files, chats and backups are **unencrypted**.

## ◈ Why Medbench?

Working with a medical AI model shouldn't require your computer to have an expensive GPU. Medbench separates the interface from inference: a browser or terminal runs on your machine, while a compatible model can run on a remote GPU. Bring research context, explore a question, and review proposed tool actions before they execute. The goal is to support real-world research and medical data workflows as appropriate security, privacy and validation safeguards are developed; those safeguards are not yet in place.

This is an experimental, single-user harness—not a fully autonomous researcher, a production health-data platform, or a claim of clinical accuracy. **A remote GPU and a connection permitted by your provider are still required.** GPU availability and cost depend on the host.

## ▶ Take a look

https://github.com/user-attachments/assets/72a89ab6-f90c-415b-8ad8-471b0a7c95e6

*50-second trailer with music. If the player does not load, [open or download the original trailer](docs/medbench-trailer.mp4). Interface interactions are illustrated; the product screenshot uses a simulated model and fictional data.*

<details>
<summary><strong>See the real web workspace in simulated mode</strong></summary>
<br />
<img src="docs/web-preview.png" alt="Medbench web workspace running with a simulated model" />
</details>

## ✦ What you can do

| | Capability | What to expect |
|---|---|---|
| **01** | **Work in your flow** | A browser workspace, an interactive terminal, or a plain-terminal fallback. |
| **02** | **Bring context** | Attach PDF, text, image or audio input, subject to profile limits. For the current prototype, use only public or synthetic, non-sensitive content. PDF extraction is text-only; there is no OCR. Audio uses separate experimental local transcription on GGUF profiles. |
| **03** | **Explore literature** | Optionally approve an exact public PubMed query. Retrieved sources and citations require human checking. |
| **04** | **Keep artifacts** | Read and propose small workspace text files; inspect the complete proposed write before approval. Saved chats and manual backups are unencrypted. |
| **05** | **Connect trusted tools** | Optional local MCP stdio servers with explicit allowlists and approval. MCP processes are **not sandboxed** and may act on startup. |
| **06** | **Stay in control** | Approve once or reject. The terminal also offers opt-in, revocable session approval; the browser remains per-action. |

Session approval is **off by default**. The workspace-write scope covers **all workspace text writes, including overwrites**. MCP session approval covers the selected tool with **any future arguments**. Revoke it while idle with `:revoke-approvals`; closing the terminal clears it. See [TUI_GUIDE.md](TUI_GUIDE.md) and [MCP_SETUP.md](MCP_SETUP.md).

## ◇ Good research uses

Medbench is being built toward useful real-world research workflows, including working with medical documents and literature. Today, you can explore these workflows safely with public or synthetic, non-sensitive material:

- Explore and summarize an openly licensed paper or a synthetic study, then check the original.
- Turn a research question into an explicitly approved PubMed search, and review the source material yourself.
- Prototype a document-review workflow or a trusted local tool integration using synthetic test data.
- Learn how a local approval-driven interface can coordinate a remote model, without assuming the model will choose tools reliably.

These are exploration workflows—not validated clinical use cases. Models can make mistakes; always check generated citations, claims and extracted text.

## ⌘ Try it locally

**You need:** Python 3.11+, a Unix-like environment and an interactive terminal for the terminal demo. Native Windows support has not been established. The demo does **not** require Kaggle, a GPU, a model download or credentials.

```bash
git clone https://github.com/KeshavCracks/Medbench.git
cd Medbench
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt -r requirements-tui.txt

# Interactive terminal with a deterministic fake model and disposable demo data
python demo_tui.py
```

For a browser-only preview instead:

```bash
MW_DEMO=1 uvicorn app:app --host 127.0.0.1 --port 8080
# Visit http://127.0.0.1:8080
```

Demo output is simulated, not MedGemma. Demo mode disables login; keep it on loopback and do not expose it or use private data. See [TUI_GUIDE.md](TUI_GUIDE.md) for commands and limitations.

## ⇄ Connect a remote model

```text
Your computer                                Remote GPU host
┌─────────────────────────────┐              ┌─────────────────────────┐
│ Terminal / browser          │              │ MedGemma + model server │
│ Local harness + approvals   │── relay ────▶│ processes sent context  │
│ Workspace files + MCP tools │  connection  └─────────────────────────┘
└─────────────────────────────┘
          │                              Optional exact query
          └──────────────────────────────────▶ PubMed / NCBI
```

Start a compatible gateway separately, then run `python local_workspace.py --terminal` (or `--terminal --plain`, or omit `--terminal` for the browser). The launcher does not start or stop the GPU session. Follow the complete [remote setup guide](GETTING_STARTED_REMOTE.md).

**Kaggle and tunnels:** Kaggle staff say external tunneling is generally blocked and port forwarding is unsupported. Prior experiments do not establish permission. Review the current provider terms and do not bypass restrictions. The optional Quick Tunnel is public-facing and experimental; it is not production identity, access control or privacy infrastructure. Free GPU quotas, availability and model compatibility are not guaranteed. See [SECURITY.md](SECURITY.md).

The repository also includes experimental self-contained notebooks: [`MedWorkbench_Remote_Model.ipynb`](MedWorkbench_Remote_Model.ipynb), [`MedWorkbench_Kaggle.ipynb`](MedWorkbench_Kaggle.ipynb) and [`MedWorkbench_Colab.ipynb`](MedWorkbench_Colab.ipynb). Historical filenames and `MW_` settings remain for compatibility. Read the provider terms, model terms and notebook warnings before use.

## ⛨ Safety & privacy

- **Not yet safe for PHI or clinical use.** Supporting real-world data is a goal, not a current security or compliance claim. Do not upload identifiable patient records or other confidential data. No HIPAA or other regulatory compliance is claimed; no clinical validation has been completed.
- **Your data travels.** Prompts and selected context are sent to the model host and any network intermediary. Optional PubMed queries go to NCBI.
- **Your local data is not encrypted.** Chats, attachments, artifacts and backups can persist; protect and delete them yourself. Use one client at a time.
- **Approvals are not a sandbox.** Trusted MCP servers run with your operating-system permissions and can act during startup, even before individual tool approval. Timeouts do not prove no action occurred.
- **Check the source.** Document extraction may be incomplete; OCR is absent. Sources, model statements and transcripts can be incorrect or fabricated.
- **Review provider and model terms.** Model weights are not included and may have their own licenses and access requirements. A successful experiment does not establish provider permission.

Read [SECURITY.md](SECURITY.md) and [PHI_RELEASE_READINESS.md](PHI_RELEASE_READINESS.md) for the gaps and decision gates before any future deployment involving sensitive real-world data.

## ◉ What has actually been tested?

The CLI, approvals and MCP flows have been exercised locally with a deterministic fake model. A small earlier synthetic real-MedGemma/Kaggle test suite met **8 of 12** evaluator criteria: document and controlled MCP cases passed; four exact-file cases did not meet the criteria, and their precise cause is unknown. The newer branding and session-approval implementation have not been tested with real MedGemma. These are functional checks, **not** clinical or security validation. Details: [RELEASE_VALIDATION.md](RELEASE_VALIDATION.md).

## ↗ Contributing

Issues, careful reviews and pull requests are welcome. Use only fictional or public, non-sensitive fixtures; never commit keys, passwords, private tunnel origins, notebook outputs, backups or patient information. See [CONTRIBUTING.md](CONTRIBUTING.md). For security reports, use the private reporting route in [SECURITY.md](SECURITY.md), not a public issue.

## License

Project code is licensed under the [MIT License](LICENSE). Models, external dependencies and third-party assets retain their own terms; this license does not grant rights to model weights or hosted services. Medbench is an independent project and is not an official Google product.
