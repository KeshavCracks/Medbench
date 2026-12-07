# Real health-data release: readiness and decision gates

**Status: NOT READY.** Medbench is being built toward real-world medical and research data use, but this document is a plan, not a compliance statement, legal opinion, risk assessment or certification. Until the necessary safeguards and permissions are in place, the current Kaggle/Quick Tunnel prototype must only process public or synthetic, non-sensitive data. No authority, deployment, paid service or vendor account has been created as part of this work. Reassess provider terms, service scope, costs and law at deployment time with qualified counsel and security specialists.

## Non-negotiable architecture decision

Any proposed production deployment involving health data requires an appropriate architecture, budget and legal review. A free Kaggle notebook and Quick Tunnel cannot presently be assumed appropriate or permitted for that goal. Kaggle's terms state that covered entities or business associates cannot use the service involving PHI without prior written consent. HHS guidance says that, where HIPAA applies, a cloud provider that creates, receives, maintains or transmits ePHI for a covered entity or business associate is generally a business associate, and appropriate agreements and safeguards are required. Encryption alone or an informal statement of compliance is not enough.

**Decision required before implementation:** identify the intended users and legal roles (individual vs clinician/covered entity/business associate), use cases, countries/regions, budget and a model-host/network/storage stack that explicitly permits that use. Map every provider and subcontractor touching prompts, uploads, responses, images, temporary files, logs, backups, network traffic and credentials. Obtain provider commitments and required agreements for the specific services and region; confirm model/weight licensing. A self-hosted GPU under the user's control is a candidate for investigation, not proof of compliance or a free solution. A managed service may entail cost. Do not assume a proxy is a mere conduit or that its HTTPS encryption means it can never see traffic.

## Release gates and acceptance evidence

| Gate | Required work before PHI release | Current state |
|---|---|---|
| Provider permission and contracts | Written service eligibility/terms and agreements as applicable, region and subprocessor review, data flow diagram and identified security owners. | **Missing.** Kaggle tunnel use is unresolved and PHI permission not established. |
| Legal and privacy assessment | Qualified India/US review of roles, lawful basis, notices, retention, transfer, requests, breach reporting, health-sector rules and phased DPDP commencement. | **Missing.** No determination or compliance claim. |
| Threat model and isolation | Reviewed tenant/user boundaries, OS/container isolation for model, documents and tools; least privilege and egress controls; malicious attachments and injection tests; third-party penetration test and remediation. | **Missing.** Prototype file confinement and MCP approvals are not an OS sandbox. |
| Identity and access | Unique user identities, MFA as appropriate, short-lived sessions, per-user/tenant authorization and revocation; session fixation and access-control tests. | **Missing.** Prototype is a single-user password session. |
| Data protection and keys | Appropriate encryption in transit and at rest including uploads, workspace files and backups; separate key management, rotation, access and recovery; secure temp-file handling. | **Missing.** Local files/backups currently unencrypted. |
| Logging and monitoring | Tamper-resistant, access-controlled audit/security logs with defined events and retention, excluding sensitive payloads and credentials by default; alerts and operational ownership. | **Missing.** Prototype activity is not a compliant audit trail. |
| Retention, backup, deletion | Written inventory, configurable retention, tested restoration, secure deletion for each controlled store, deletion/termination procedures across providers. | **Missing.** Manual unencrypted backup only; deletion guarantees absent. |
| Incident response | Staffed response procedure, forensic preservation and notification obligations determined with counsel; tabletop exercise and tested contacts. | **Missing.** |
| Model and clinical safety | Defined intended use and excluded uses; independent clinical evaluation, representative and subgroup testing, harmful-output and hallucination tests, human review, risk controls and labeling. Confirm whether device regulation applies. | **Missing.** A few fictional smoke tests are not medical validation. |
| MCP/tool governance | Approved and pinned servers, isolated execution identities, scope-limited service credentials, server-side policy, egress controls, user review of actions, adversarial tests and auditable outcomes. | **Missing.** New stdio prototype runs trusted local code with user privileges and every call asks for approval. |
| Operations and assurance | Availability/capacity testing, cost ceilings, monitoring, backup drills, patching, change control, supply-chain verification and independent security assessment. | **Missing.** Free GPU quotas and tunnel availability are not guaranteed. |

## Suggested implementation order

1. Document actors and workflows; choose target jurisdiction, intended use and who owns the data. Define the exact real-data use case rather than treating all medical uses as equivalent.
2. Make a provider shortlist and collect **written** terms for GPU, network termination, identity, storage, monitoring and backups; estimate total cost and free-tier constraints. Obtain agreements required for the actual roles and services. Do not send real records during evaluation.
3. Produce an explicit data-flow and threat model. Decide whether the local machine stores health data, how it is protected, and whether any MCP server can access it. Prefer a private authenticated connection rather than temporary public Quick Tunnels.
4. Implement a separate production architecture with testable controls above; keep the current prototype visibly fictional-only rather than adding a misleading PHI toggle.
5. Test with synthetic data first, review legal/contractual evidence, conduct independent security and clinical evaluation, remediate findings, and obtain an authorized sign-off before considering real data. Determine whether a limited pilot or deployment is appropriate with professional oversight.

## Sources for review

- Kaggle terms, including PHI language: https://www.kaggle.com/terms
- HHS HIPAA and cloud computing guidance: https://www.hhs.gov/hipaa/for-professionals/special-topics/health-information-technology/cloud-computing/index.html
- Government of India overview of DPDP Rules and phased compliance: https://static.pib.gov.in/WriteReadData/specificdocs/documents/2025/nov/doc20251117695301.pdf
- MCP security considerations: https://cheatsheetseries.owasp.org/cheatsheets/MCP_Security_Cheat_Sheet.html

These references do not replace current primary law, service-specific agreements or advice for the actual deployment. Indian implementation is phased; obtain current legal review rather than treating all requirements as effective on the same date.
