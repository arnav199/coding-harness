---
name: project-stats
description: Count files and lines of code across the workspace by file extension using a deterministic bundled Python script.
---
# Project Statistics

Do not count files or lines manually—LLMs estimate line counts inaccurately. Always run the deterministic script bundled in this skill folder.

1. Execute the bundled script from the workspace root using `run_command`:
   `python skills/project-stats/scripts/stats.py`
2. Present a concise summary of total files, total lines of code, breakdown by file extension, and the largest files in the project.
