"""Configuration management and .env loader with OS-environment precedence."""

from dataclasses import dataclass
import os
from typing import Dict, MutableMapping, Optional

from harness.utils.errors import ConfigError

# Repository root (<repo>/harness/config/settings.py -> <repo>)
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DEFAULT_HTTP_TIMEOUT = 120.0
DEFAULT_COMMAND_TIMEOUT = 30.0
DEFAULT_CONTEXT_LIMIT = 100_000
DEFAULT_MAX_STEPS = 20
DEFAULT_MAX_RETRIES = 2


def _parse_env_value(raw: str) -> str:
    """Parse a single .env value, handling quotes and trailing inline comments."""
    val = raw.strip()
    if not val:
        return ""
    if val[0] in ('"', "'"):
        quote = val[0]
        end_idx = val.find(quote, 1)
        if end_idx != -1:
            return val[1:end_idx]
    comment_idx = val.find(" #")
    if comment_idx != -1:
        val = val[:comment_idx].rstrip()
    return val


def load_dotenv(
    path: str,
    environ: Optional[MutableMapping[str, str]] = None,
) -> Dict[str, str]:
    """Load KEY=VALUE pairs from a .env file without overwriting existing variables.

    Existing OS environment variables always take precedence over .env files.
    This guarantees that test runners, CI pipelines, and shell overrides cannot
    be clobbered by local developer .env settings.
    """
    target = environ if environ is not None else os.environ
    loaded: Dict[str, str] = {}
    if not path or not os.path.isfile(path):
        return loaded

    try:
        with open(path, encoding="utf-8-sig") as handle:
            for raw_line in handle:
                line = raw_line.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("export "):
                    line = line[len("export ") :].lstrip()
                if "=" not in line:
                    continue
                key_part, value_part = line.split("=", 1)
                key = key_part.strip()
                if not key:
                    continue
                value = _parse_env_value(value_part)
                if key not in target:
                    target[key] = value
                    loaded[key] = value
    except OSError:
        # Unreadable .env files should never crash startup with a traceback.
        return loaded

    return loaded


def _parse_positive_float(raw: Optional[str], default: float) -> float:
    if raw is None or not raw.strip():
        return default
    try:
        parsed = float(raw.strip())
        return parsed if parsed > 0 else default
    except ValueError:
        return default


def _parse_positive_int(raw: Optional[str], default: int) -> int:
    if raw is None or not raw.strip():
        return default
    try:
        parsed = int(raw.strip())
        return parsed if parsed > 0 else default
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    """Immutable runtime settings resolved from environment variables."""

    base_url: str
    api_key: str
    model: str
    workspace_root: str
    auto_approve: bool = False
    http_timeout: float = DEFAULT_HTTP_TIMEOUT
    command_timeout: float = DEFAULT_COMMAND_TIMEOUT
    context_limit: int = DEFAULT_CONTEXT_LIMIT
    max_steps: int = DEFAULT_MAX_STEPS
    max_retries: int = DEFAULT_MAX_RETRIES

    @classmethod
    def from_env(
        cls,
        workspace_root: Optional[str] = None,
        auto_approve: bool = False,
        environ: Optional[MutableMapping[str, str]] = None,
        load_env_files: bool = True,
    ) -> "Settings":
        """Resolve and validate Settings from OS environment and fallback .env files."""
        env = environ if environ is not None else os.environ
        resolved_workspace = os.path.abspath(workspace_root or os.getcwd())

        if load_env_files:
            load_dotenv(os.path.join(resolved_workspace, ".env"), environ=env)
            load_dotenv(os.path.join(REPO_ROOT, ".env"), environ=env)

        base_url = env.get("LLM_BASE_URL", "").strip()
        api_key = env.get("LLM_API_KEY", "").strip()
        model = env.get("LLM_MODEL", "").strip()

        missing = []
        if not base_url:
            missing.append("LLM_BASE_URL")
        if not model:
            missing.append("LLM_MODEL")
        if missing:
            joined = ", ".join(missing)
            raise ConfigError(
                f"Missing required configuration: {joined}. "
                "Copy .env.example to .env or export LLM_BASE_URL, LLM_API_KEY, and LLM_MODEL."
            )

        if not (base_url.startswith("http://") or base_url.startswith("https://")):
            raise ConfigError(
                f"Invalid LLM_BASE_URL '{base_url}': must start with http:// or https://."
            )

        return cls(
            base_url=base_url.rstrip("/"),
            api_key=api_key,
            model=model,
            workspace_root=resolved_workspace,
            auto_approve=auto_approve,
            http_timeout=_parse_positive_float(
                env.get("LLM_HTTP_TIMEOUT"), DEFAULT_HTTP_TIMEOUT
            ),
            command_timeout=_parse_positive_float(
                env.get("LLM_COMMAND_TIMEOUT"), DEFAULT_COMMAND_TIMEOUT
            ),
            context_limit=_parse_positive_int(
                env.get("LLM_CONTEXT_LIMIT"), DEFAULT_CONTEXT_LIMIT
            ),
            max_steps=_parse_positive_int(
                env.get("LLM_MAX_STEPS"), DEFAULT_MAX_STEPS
            ),
            max_retries=DEFAULT_MAX_RETRIES,
        )
