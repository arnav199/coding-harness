---
name: explain-code
description: Explain a source file, function, or module clearly step by step with architectural context and edge-case warnings.
---
# Explain Code

Explain `$ARGUMENTS` clearly to an engineer or computer science student who wants to understand both **what** the code does and **why** it is designed that way.

Follow these steps:

1. **Read before explaining:** If `$ARGUMENTS` refers to a file or module in the workspace, read it first with `read_file` (and check `references/explanation-checklist.md` in this skill folder if helpful). Never guess what unread code contains.
2. **One-sentence purpose:** Start with a single sentence stating the problem this file or function solves.
3. **Inputs, outputs, and data flow:** Identify key parameters, return values, and side effects (filesystem, network, subprocesses).
4. **Step-by-step walkthrough:** Walk through the main control flow in numbered steps using plain, precise language.
5. **Edge cases & interview takeaways:** Conclude with subtle edge cases, security considerations, or design trade-offs worth mentioning in a code review or interview.
