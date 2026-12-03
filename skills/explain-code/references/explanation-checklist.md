# Code Explanation Checklist

When explaining unfamiliar code:
- Identify module boundaries: what does this file import, and what calls into it?
- Distinguish pure transformations (data in -> data out) from I/O boundaries (HTTP, disk, stdin/stdout, subprocesses).
- Highlight invariants (for example: "paths are canonicalized before opening" or "tool_calls arguments stay serialized as JSON strings").
- Point out failure modes: how are timeouts, malformed inputs, or missing files handled?
