# Security Architecture & Limitations (`docs/SECURITY.md`)

An AI coding assistant bridges an untrusted probabilistic language model with a user's local filesystem and shell. Treating security as a first-class architectural boundary—rather than relying on system-prompt politeness—is essential.

---

## 1. Core Security Principle

> **Prompt instructions are guidance, never enforcement.**
> Every security invariant in this repository (`WorkspacePaths`, `PermissionManager`, `execute_shell_command`, `ToolRegistry.without`, `redact_secrets`) is enforced deterministically in Python **before** any filesystem or process side effect occurs, even if the LLM has been completely subverted by prompt injection.

---

## 2. Threat Model & Defenses

### A. Workspace Filesystem Confinement (`harness/security/paths.py`)
- **Canonical Containment:** All paths passed to `read_file`, `write_file`, `discover_skills`, and `AgentsInstructionLoader` are resolved through `os.path.realpath()` and verified against `os.path.realpath(workspace_root)` via `os.path.commonpath()`.
- **Path Traversal Blocked:** `../`, `..\\`, nested `subdir/../../../`, cross-drive paths (`D:\...` vs `C:\...`), UNC paths (`\\server\share`), and null bytes (`\x00`) raise `SecurityError`.
- **Symbolic Link & Junction Escapes Blocked:** Because `os.path.realpath()` resolves all intermediate and leaf symbolic links/junctions prior to `commonpath()` comparison—and `write_file` re-verifies canonical paths after `os.makedirs()`—symlinks pointing outside the workspace are rejected for reads, writes, skills, and `AGENTS.md`.
- **Windows-Specific Attack Surfaces Blocked:**
  - **NTFS Alternate Data Streams (`file.txt:$DATA`, `notes.txt:stream`):** Colons after drive letters are rejected.
  - **Reserved DOS Device Stems (`CON`, `PRN`, `AUX`, `NUL`, `COM1`–`COM9`, `LPT1`–`LPT9`):** Rejected to prevent device-handle hangs.

### B. Secret & Repository Metadata Protection (`harness/security/paths.py`, `logging.py`, `execution.py`)
- **Sensitive Files Blocked by Default:** `.env`, `.env.*` (such as `.env.local` and `.env.production`), `.netrc`, `.npmrc`, `.pypirc`, SSH private keys (`id_rsa`, `id_ed25519`, `id_ecdsa`, `id_dsa`), and certificate/key extensions (`.pem`, `.key`, `.pfx`, `.p12`) are blocked across all subdirectories. Safe documentation templates (`.env.example`, `.env.sample`, `.env.template`, `.env.dist`) remain readable.
- **`.git/` Internals Blocked for Both Reads and Writes:**
  - Blocking `.git/` **reads** prevents prompt injection from reading `.git/config` to steal embedded HTTPS GitHub Personal Access Tokens (`https://ghp_...@github.com/...`).
  - Blocking `.git/` **writes** prevents an attacker from writing `.git/hooks/pre-commit` or `.git/hooks/post-checkout` to achieve delayed arbitrary code execution.
- **Child Process Environment Scrubbing:** `build_sanitized_env()` strips `LLM_API_KEY` from `os.environ` before spawning `run_command` subprocesses so untrusted project test scripts cannot read the harness's API credential.
- **Log & Error Redaction:** `redact_secrets()` scrubs `Bearer <token>` patterns and registered API keys before writing any diagnostic or HTTP error message to `stderr`.
- **URL Scheme Restriction (SSRF / Local Read Defense):** `Settings.from_env()` restricts `LLM_BASE_URL` strictly to `http://` and `https://`, blocking `urllib.request.urlopen("file:///etc/passwd")`.

### C. Human-in-the-Loop Permission Model (`harness/security/permissions.py`)
| Tool | Mutates State? | Requires User Approval? |
|---|---|---|
| `read_file` | No | No (confined to workspace & non-secret files) |
| `use_skill` | No | No (loads workspace `SKILL.md` text only) |
| `run_subagent` | Indirectly via child tools | Inherited per child tool (`write_file` / `run_command` still ask!) |
| `write_file` | Yes (creates/overwrites files) | **Yes** (`[y/N]`, default **No**) |
| `run_command` | Yes (executes shell commands) | **Yes** (`[y/N]`, default **No**) |

- **Policy Before Prompt:** `write_file` runs `WorkspacePaths.resolve_path(..., for_write=True)` *before* prompting the user so policy violations (`../escape`, `.env`, `.git/hooks`) fail immediately without relying on user alertness.
- **Default-Deny & EOF Safety:** Only `y` or `yes` (case-insensitive) approves an operation; `n`, empty Enter, unexpected input, or closed `stdin` (`EOF`) denies the operation and returns a `"Denied: ..."` tool result so the model can adjust safely.

### D. Controlled Process Execution & Timeouts (`harness/security/execution.py`)
- **Working Directory & Stdin Isolation:** Commands run with `cwd=workspace_root` and `stdin=subprocess.DEVNULL` (preventing child commands from stealing buffered lines from the REPL or hanging on interactive prompts).
- **Hard Wall-Clock Timeout (`LLM_COMMAND_TIMEOUT`, default `30s`):**
  - **Windows:** Attaches child processes to a kernel **Windows NT Job Object** (`CreateJobObjectW` / `AssignProcessToJobObject`) and invokes `TerminateJobObject` + `taskkill /F /T` fallback on timeout so grandchild processes spawned under `cmd.exe` are terminated immediately without holding pipe or directory handles open.
  - **POSIX (Linux / macOS):** Starts commands in a dedicated session (`start_new_session=True`) and kills the entire process group via `os.killpg(pgid, signal.SIGKILL)`.
- **Output Size Cap:** Truncates combined command output to `10,000` characters (`truncate_output`) so output bombs cannot exhaust memory or context tokens.

### E. Prompt Injection & Subagent Boundaries
- **Untrusted Framing:** `build_system_prompt()` and `AgentsInstructionLoader` explicitly label file contents, command outputs, and `AGENTS.md` files as untrusted project data subordinate to system safety rules.
- **Subagent Non-Escalation & Non-Recursion:** `run_subagent` strips `run_subagent` via `ToolRegistry.without("run_subagent")` (preventing recursive fork-bombs) and reuses the parent's `WorkspacePaths` and `PermissionManager` (preventing privilege escalation).

---

## 3. Honest Security Limitations (Read Carefully)

1. **`run_command` Is NOT an Operating-System Sandbox:**
   When a user approves a `run_command` prompt (or launches the harness with `--yes`), the command executes under `cmd.exe` / `/bin/sh` with the **current OS user's full privileges**. Unlike `read_file` and `write_file`, an approved shell command can read or modify files outside `workspace_root`, make outbound network connections, or kill user processes.
2. **Risks of `--yes` (Automated Approval Mode):**
   Passing `--yes` disables human confirmation for `write_file` and `run_command`. Never run `--yes` against untrusted repositories, pull requests, or unfamiliar `SKILL.md` scripts on your primary host machine.
3. **TOCTOU Filesystem Races:**
   Although `write_file` canonicalizes paths both before and after `os.makedirs()`, local concurrent processes mutating symlinks within the same directory at sub-millisecond timing cannot be eliminated in pure portable user-space Python without OS-specific `O_NOFOLLOW` / directory-fd (`openat`) primitives.

---

## 4. Recommended Deployment Practices

- **Interactive Local Development:** Keep default permission prompts enabled (omit `--yes`) and carefully read every `Allow write_file` and `Allow run_command` prompt before typing `y`.
- **Automated / Autonomous Runs (`--yes`):** Run inside an ephemeral Docker container, devcontainer, GitHub Codespace, or disposable VM with a dedicated low-privilege user account, restricted network egress, and only the target workspace bind-mounted.
- **Credential Hygiene:** Use free-tier or spend-capped API keys dedicated to development, keep `.env` out of version control, and rotate keys immediately if exposed.
