# Stacked Pull Request Sequence (`docs/PULL_REQUESTS.md`)

To maintain clean, independently reviewable history without committing directly to `main`, the implementation is organized as an 11-PR stacked branch chain starting from `main`.

> **Git Status Note:** Because GitHub CLI / remote token authorization is not configured in this local environment, all 11 stacked branches and their Conventional Commits are prepared locally with complete PR review documents in [`docs/prs/`](prs/). `main` remains untouched at its upstream commit (`eb9f0bd`) awaiting explicit review and merge approval.

| PR | Branch Name | Base Branch | Summary Document | Status |
|---|---|---|---|---|
| **PR 00** | `docs/repo-audit-plan` | `main` | [PR-00-audit-and-plan.md](prs/PR-00-audit-and-plan.md) | Local Branch Ready |
| **PR 01** | `feature/phase-0-llm-client` | `docs/repo-audit-plan` | [PR-01-phase-0-llm-client.md](prs/PR-01-phase-0-llm-client.md) | Local Branch Ready |
| **PR 02** | `feature/phase-1-tools` | `feature/phase-0-llm-client` | [PR-02-phase-1-tools.md](prs/PR-02-phase-1-tools.md) | Local Branch Ready |
| **PR 03** | `feature/phase-2-agent-loop` | `feature/phase-1-tools` | [PR-03-phase-2-agent-loop.md](prs/PR-03-phase-2-agent-loop.md) | Local Branch Ready |
| **PR 04** | `feature/phase-3-execution-safety` | `feature/phase-2-agent-loop` | [PR-04-phase-3-execution-safety.md](prs/PR-04-phase-3-execution-safety.md) | Local Branch Ready |
| **PR 05** | `feature/phase-4-skills` | `feature/phase-3-execution-safety` | [PR-05-phase-4-skills.md](prs/PR-05-phase-4-skills.md) | Local Branch Ready |
| **PR 06** | `feature/phase-5a-subagents` | `feature/phase-4-skills` | [PR-06-phase-5a-subagents.md](prs/PR-06-phase-5a-subagents.md) | Local Branch Ready |
| **PR 07** | `feature/phase-5b-agents-md` | `feature/phase-5a-subagents` | [PR-07-phase-5b-agents-md.md](prs/PR-07-phase-5b-agents-md.md) | Local Branch Ready |
| **PR 08** | `feature/phase-5c-context-compaction` | `feature/phase-5b-agents-md` | [PR-08-phase-5c-context-compaction.md](prs/PR-08-phase-5c-context-compaction.md) | Local Branch Ready |
| **PR 09** | `security/hardening` | `feature/phase-5c-context-compaction` | [PR-09-security-and-integration.md](prs/PR-09-security-and-integration.md) | Local Branch Ready |
| **PR 10** | `docs/final-documentation` | `security/hardening` | [PR-10-final-documentation.md](prs/PR-10-final-documentation.md) | Local Branch Ready (HEAD) |

## Inspecting Individual Stacked PR Diffs Locally

```bash
git diff main..docs/repo-audit-plan
git diff docs/repo-audit-plan..feature/phase-0-llm-client
git diff feature/phase-0-llm-client..feature/phase-1-tools
git diff feature/phase-1-tools..feature/phase-2-agent-loop
git diff feature/phase-2-agent-loop..feature/phase-3-execution-safety
git diff feature/phase-3-execution-safety..feature/phase-4-skills
git diff feature/phase-4-skills..feature/phase-5a-subagents
git diff feature/phase-5a-subagents..feature/phase-5b-agents-md
git diff feature/phase-5b-agents-md..feature/phase-5c-context-compaction
git diff feature/phase-5c-context-compaction..security/hardening
git diff security/hardening..docs/final-documentation
```
