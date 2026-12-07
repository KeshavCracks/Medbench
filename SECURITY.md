# Security and privacy notice

Medbench is being built toward real-world research and medical data workflows, but the current research prototype is not ready for sensitive health data. For now, use only public or synthetic, non-sensitive data. Do not use identifiable patient records, confidential data, private credentials, clinical diagnoses, treatment decisions or emergencies. Models can make mistakes; outputs and citations must be checked. No HIPAA or other legal compliance is claimed.

The standalone `MedWorkbench_Kaggle.ipynb` does not start a tunnel. The separate `MedWorkbench_Remote_Model.ipynb` contains an **opt-in experimental public tunnel** for a local harness. Quick Tunnels create an internet-facing endpoint; the bearer key and local password are not production-grade identity, isolation, auditing or privacy controls. Context sent to the model passes through the tunnel provider and GPU host. Local files, chats and backups are unencrypted. Review provider rules and stop if use is blocked; a working connection does not establish permission.

Optional MCP servers are executable programs with the user's OS permissions. They can act while starting for discovery, before per-call approval. They are not isolated by the approval UI or flat-file workspace restrictions. Only enable servers you trust, use least privilege, and do not rely on the model to detect malicious instructions. A failed or timed-out call may have had effects.

**Reporting:** Please use [GitHub private vulnerability reporting](https://github.com/KeshavCracks/Medbench/security/advisories/new). Do not publish vulnerabilities, personal data, passwords, tokens, private tunnel origins or Jupyter session URLs in a public issue. No response-time or remediation commitment is currently offered.

Before any real-data release, the owner must independently review providers and agreements, threat models, identity and authorization, encryption and key management, data flows, sandboxing, dependencies, incident response, independent security testing, medical evaluation and applicable law. See `PHI_RELEASE_READINESS.md`.
