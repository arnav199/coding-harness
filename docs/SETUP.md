# Setup & Provider Configuration (`docs/SETUP.md`)

This guide walks through installing Python, setting up a virtual environment, configuring free or local LLM providers, running your first prompt, and troubleshooting common issues.

---

## 1. Install Python (3.8+)

Check your Python version in a terminal:

```bash
python --version
```

- **macOS / Linux:** If `python` is not found, try `python3 --version`.
- **Windows:** Download Python 3.11+ from <https://www.python.org/downloads/> and check **"Add python.exe to PATH"** during installation. If `python` opens the Microsoft Store stub (`WindowsApps\python.exe`), either disable App Execution Aliases in Windows Settings or use `py --version` (and update `"python"` to `"py"` in `harness.json` if needed).

---

## 2. Clone & Set Up a Virtual Environment

AI Coding Harness uses **only the Python Standard Library** at runtime—no `pip install` packages are required! Creating a virtual environment is still good practice so `python` points cleanly to your chosen interpreter:

```bash
git clone https://github.com/arnav199/coding-harness.git
cd coding-harness

python -m venv .venv

# Activate on Linux / macOS:
source .venv/bin/activate

# Activate on Windows PowerShell:
.\.venv\Scripts\Activate.ps1

# Activate on Windows Command Prompt:
.venv\Scripts\activate.bat
```

Ensure `harness.json` exists in the repository root (already included on this branch, or copy from `harness.example.json`):

```json
{
  "command": ["python", "harness/main.py"]
}
```

---

## 3. Configure an LLM Provider (`.env`)

Copy `.env.example` to `.env`:

```bash
cp .env.example .env      # Windows CMD: copy .env.example .env
```

All supported providers speak the OpenAI-compatible Chat Completions format (`POST <LLM_BASE_URL>/chat/completions`). Switching providers requires changing only three environment variables—zero code changes:

### Option A: Groq (Recommended Free Cloud Tier)
1. Create an API key at <https://console.groq.com/keys>.
2. Set in `.env`:
   ```ini
   LLM_BASE_URL=https://api.groq.com/openai/v1
   LLM_API_KEY=gsk_your_key_here
   LLM_MODEL=openai/gpt-oss-120b
   ```
   *(Check <https://console.groq.com/docs/models> for current models supporting tool calling.)*

### Option B: Google Gemini (Free Tier via AI Studio)
1. Create an API key at <https://aistudio.google.com/apikey>.
2. Set in `.env`:
   ```ini
   LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
   LLM_API_KEY=your_gemini_key_here
   LLM_MODEL=gemini-2.5-flash
   ```

### Option C: OpenRouter (Multi-Provider Free Router)
1. Create an API key at <https://openrouter.ai/keys>.
2. Set in `.env`:
   ```ini
   LLM_BASE_URL=https://openrouter.ai/api/v1
   LLM_API_KEY=sk-or-your_key_here
   LLM_MODEL=openrouter/free
   ```

### Option D: Ollama (Local & Offline — No API Key Needed)
1. Install Ollama from <https://ollama.com> and pull a tool-capable coding model:
   ```bash
   ollama pull qwen2.5-coder:7b
   ```
2. Set in `.env`:
   ```ini
   LLM_BASE_URL=http://localhost:11434/v1
   LLM_API_KEY=ollama
   LLM_MODEL=qwen2.5-coder:7b
   ```
   *(Note: Small quantized local models are less consistent at multi-step tool calling than cloud frontier models.)*

### Environment Variable Precedence Rule
Variables already set in your OS shell (`export LLM_MODEL=...` or `$env:LLM_MODEL="..."`) **always override** `.env`. When `.env` is read, the harness checks `<current_working_directory>/.env` first and `<repo_root>/.env` second without overwriting existing environment variables.

---

## 4. Verify Local Execution

### Test Without an API Key (Offline Mock Server)
Start the deterministic mock server in Terminal 1:

```bash
python tests/mock_server.py
```

Copy the printed `LLM_BASE_URL` into Terminal 2 and run:

```bash
# Linux / macOS
LLM_BASE_URL=http://127.0.0.1:<PORT>/v1 LLM_MODEL=mock-model LLM_API_KEY=test python harness/main.py -p "Hello!"

# Windows PowerShell
$env:LLM_BASE_URL="http://127.0.0.1:<PORT>/v1"; $env:LLM_MODEL="mock-model"; $env:LLM_API_KEY="test"
python harness/main.py -p "Hello!"
```

Run the automated test suites:

```bash
python tests/run.py all
python tests/run.py 5
python -m unittest discover -s tests -p "test_*.py" -v
```

### Test With Your Configured Real Provider
Once `.env` contains your real API key:

```bash
python harness/main.py -p "Explain what an HTTP POST request is in one sentence."
python harness/main.py
```

---

## 5. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `Missing required configuration: LLM_BASE_URL, LLM_MODEL` | `.env` not created or commented out | Copy `.env.example` to `.env` and uncomment one provider block |
| `HTTP 401 Unauthorized` | Wrong/expired `LLM_API_KEY` or stray spaces | Verify key in `.env`; check shell doesn't have a stale `$env:LLM_API_KEY` set |
| `HTTP 404 Not Found` | Missing `/v1` in `LLM_BASE_URL` or retired `LLM_MODEL` name | Compare `LLM_BASE_URL` with templates above and check provider's active model list |
| `HTTP 429 Too Many Requests` | Free-tier per-minute rate limit reached | The harness retries twice automatically; wait 30–60s or switch to your backup provider |
| `Could not reach LLM server` | Offline, wrong port, or `ollama serve` not running | Check internet connection or start `ollama serve` |
| Windows `python.exe` fails to run | Windows Store alias intercepts `python` | Activate `.venv` or use `py` / add your Python folder above `WindowsApps` in `PATH` |

Also see [docs/troubleshooting.md](troubleshooting.md) for workshop-specific debugging tips.
