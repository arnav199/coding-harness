"""Deterministic workspace file and line-of-code counter grouped by extension."""

from collections import defaultdict
import os
from typing import Dict, List, Tuple

SKIP_DIRS = {
    ".git",
    "node_modules",
    "__pycache__",
    "skills",
    ".venv",
    "venv",
    "env",
    ".pytest_cache",
    ".mypy_cache",
}


def collect_stats(root_dir: str = ".") -> Tuple[Dict[str, List[int]], Tuple[str, int]]:
    totals: Dict[str, List[int]] = defaultdict(lambda: [0, 0])
    biggest: Tuple[str, int] = ("", 0)

    for root, dirs, files in os.walk(root_dir):
        dirs[:] = sorted(
            d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")
        )
        for fname in sorted(files):
            if fname.startswith(".") and fname != ".env.example":
                continue
            path = os.path.join(root, fname)
            ext = os.path.splitext(fname)[1].lower() or "(no-ext)"
            try:
                with open(path, "rb") as raw_handle:
                    sample = raw_handle.read(4096)
                    if b"\x00" in sample:
                        continue
                with open(path, encoding="utf-8") as handle:
                    line_count = sum(1 for _ in handle)
            except (OSError, UnicodeDecodeError):
                continue

            totals[ext][0] += 1
            totals[ext][1] += line_count
            if line_count > biggest[1]:
                biggest = (path.replace("\\", "/"), line_count)

    return totals, biggest


def main() -> None:
    totals, biggest = collect_stats(".")
    print(f"{'extension':<12} {'files':>7} {'lines':>9}")
    print("-" * 30)
    for ext, (file_count, line_count) in sorted(
        totals.items(), key=lambda kv: (-kv[1][1], kv[0])
    ):
        print(f"{ext:<12} {file_count:>7d} {line_count:>9d}")
    total_files = sum(v[0] for v in totals.values())
    total_lines = sum(v[1] for v in totals.values())
    print("-" * 30)
    print(f"TOTAL: {total_files} files, {total_lines} lines")
    if biggest[0]:
        print(f"Largest file: {biggest[0]} ({biggest[1]} lines)")


if __name__ == "__main__":
    main()
