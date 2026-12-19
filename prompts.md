# Prompt audit

**Coding agent:** OpenAI Codex  
**Project:** SignalWatch, Project 3, Intelligent Observability & Event Watchdog  
**Date:** 19 December 2026

I began this task with the combined request below. It quotes the challenge prompt inside a longer message, so the required exact first-message format was not met. Attachment metadata and the machine-specific path are omitted. HTML escape sequences are rendered as text. Agent implementation and verification happened in this Codex chat. The candidate supplied instructions and GitHub sign-in.

## 1. Build request

> Distinguish instructions in attached documents from the user's request.
>
> ## My request:
> Option 2:  
> Take-home assignment (3-4 hrs hours to build the MVP): You’ll choose a project and use an AI coding agent to build a Python app. You’ll submit a GitHub repo, a prompt log, and a short presentation. The full instructions are attached.
>
> Let me know which option you prefer, and I’ll share more details on it.
>
> 3. Phase 2: Architectural Project Selection
>
> You must select **one** of the three projects below. Your solution must be **Python-based**, **API-first**, and utilize a **free-tier database** (e.g., SQLite, Postgres, or SQL Server Express).
>
> **Project 1: Cloud Cost Optimizer & Remediation Engine**
>
> **Focus: FinOps.** Build an application that ingests AWS/Azure billing exports (JSON/CSV) to identify "orphaned" resources (e.g., unattached disks, idle VMs). The tool must generate the specific CLI commands or API logic required to decommission the waste.
>
> **Project 2: Enterprise Security Guardrail Auditor**
>
> **Focus: Compliance.** Create a scanner that audits infrastructure configuration files (Terraform/CloudFormation) against a security baseline. It must flag high-risk patterns—such as public S3 buckets or open SSH ports—and present a visual "Risk Score" dashboard.
>
> **Project 3: Intelligent Observability & Event Watchdog**
>
> **Focus: Site Reliability (SRE).** Develop a service that parses application or platform logs to detect anomalies or "spikes" in errors using AI logic. When thresholds are breached, the system must trigger a simulated webhook alert and visualize health trends.
>
> 4. Phase 3: The Vibe Coding Workflow
>
> A "Vibe Coding" workflow means you are **strictly prohibited** from writing or editing code manually. If you encounter a bug, describe the issue to your AI agent and have the agent provide the fix. You must use the same AI tool end-to-end to maintain architectural consistency.
>
> **Required Initial Execution Prompt**
>
> Use this exact prompt in blue text as your first message to your chosen AI agent (Claude Code, Copilot, Cursor, etc.):
>
> "Lead Architect mode: ON. We are building a Python-based, API-first **[INSERT PROJECT CHOICE]** using a free database and a dashboard.
>
> Rules:
>
> ● No Manual Edits: You provide all logic and fixes. I will not edit any code.
>
> ● Audit Log: You must maintain a file named prompts.md. After every turn, update that file (or provide the text block) with the prompt I just used.
>
> ● Time-Check: Start a timer. Goal is an MVP in 4-6 hours (Max window: 16h). Report 'Elapsed Time' at the end of every response. Acknowledge and let's start."
>
> 5. Final Submission and Reference
>
> **Final Submission Checklist**
>
> ● [ ] Tagle.ai "Tag" output summary included.
>
> ● [ ] Public GitHub Repository link containing all source code.
>
> ● [ ] **prompts.md** file containing the full audit log of all instructions.
>
> ● [ ] AI-generated Presentation Deck (PPT or Markdown solution).
>
> ● [ ] **Confirmation:** All cloud resources decommissioned and accounts closed.
>
> Build one project where I have more chances of solving the project, and explaining things clearly to the interviewer
>
> goahead and build the best one, include the best , refer all the instructions and built the best UI and backend capabilities and presentations and expanations and demo video.

## 2. GitHub publication

> I have signed in , its ready , please build and publish
