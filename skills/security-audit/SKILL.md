---
name: security-audit
description: Perform a focused security review of workspace code checking path boundaries, command execution, secrets, and input validation.
---
# Security Audit

Review `$ARGUMENTS` (or the current project if no specific path was supplied) for concrete security risks.

1. Read relevant files using `read_file`.
2. Check specifically for:
   - Hardcoded secrets, tokens, or API keys.
   - Path traversal (`../`), unvalidated symlinks, or unrestricted file writes.
   - Unsanitized shell command construction, missing subprocess timeouts, or missing user approval gates.
   - Unhandled exceptions that leak sensitive data or stack traces.
3. Report findings grouped by severity (`High`, `Medium`, `Low`, `Informational`) with exact file paths and actionable remediation guidance.
