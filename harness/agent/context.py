"""Conversation context token estimation and turn-safe context compaction."""

import json
from typing import Any, Dict, List, Optional, Sequence, Tuple

from harness.llm.client import LLMClient
from harness.utils.errors import HarnessError
from harness.utils.logging import HarnessLogger

COMPACTION_SYSTEM_PROMPT = (
    "You are summarizing the earlier portion of a coding-assistant session so the "
    "assistant can continue working within its context window.\n"
    "Produce a concise, structured summary preserving:\n"
    "1. The user's overarching goals, constraints, and preferences.\n"
    "2. Exact file paths read, created, or modified.\n"
    "3. Important command outcomes, test results, and errors encountered.\n"
    "4. Key architectural decisions and unfinished next steps.\n"
    "Do not invent details not present in the transcript."
)

SUMMARY_PREFIX = "[Compacted summary of earlier conversation]"


def estimate_messages_tokens(messages: Sequence[Dict[str, Any]]) -> int:
    """Approximate token count of `messages` (~4 UTF-8 JSON characters per token)."""
    if not messages:
        return 0
    serialized = json.dumps(messages, ensure_ascii=False)
    return max(1, len(serialized) // 4)


def group_into_turns(messages: Sequence[Dict[str, Any]]) -> List[List[Dict[str, Any]]]:
    """Partition non-system messages into atomic user-turn groups.

    Each group starts at a `role == "user"` message and includes all subsequent
    `assistant` and `tool` messages up to the next `user` message. Cutting only
    between groups guarantees an `assistant` message with `tool_calls` is NEVER
    separated from its answering `role == "tool"` messages.
    """
    groups: List[List[Dict[str, Any]]] = []
    current: List[Dict[str, Any]] = []

    for msg in messages:
        role = msg.get("role")
        if role == "user" and current:
            groups.append(current)
            current = [msg]
        else:
            current.append(msg)

    if current:
        groups.append(current)
    return groups


def group_into_atomic_steps(messages: Sequence[Dict[str, Any]]) -> List[List[Dict[str, Any]]]:
    """Finer-grained grouping keeping each `[assistant(tool_calls), tool...]` together."""
    units: List[List[Dict[str, Any]]] = []
    i = 0
    n = len(messages)
    while i < n:
        msg = messages[i]
        if msg.get("role") == "assistant" and msg.get("tool_calls"):
            bundle = [msg]
            i += 1
            while i < n and messages[i].get("role") == "tool":
                bundle.append(messages[i])
                i += 1
            units.append(bundle)
        else:
            units.append([msg])
            i += 1
    return units


def build_fallback_summary(messages_to_summarize: Sequence[Dict[str, Any]]) -> str:
    """Deterministic local fallback summary used if the summarization LLM call fails."""
    highlights: List[str] = []
    for msg in messages_to_summarize:
        role = msg.get("role", "unknown")
        content = str(msg.get("content") or "").strip().replace("\n", " ")
        if role == "user" and content:
            highlights.append(f"- User asked: {content[:180]}")
        elif role == "assistant":
            tcs = msg.get("tool_calls") or []
            if tcs:
                names = ", ".join(
                    str((tc.get("function") or {}).get("name", "?")) for tc in tcs
                )
                highlights.append(f"- Assistant invoked tools: {names}")
            elif content:
                highlights.append(f"- Assistant replied: {content[:180]}")
        elif role == "tool" and content:
            first_line = content[:140]
            highlights.append(f"- Tool outcome: {first_line}")

    if not highlights:
        return "Earlier messages were compacted."
    trimmed = highlights[-12:]
    return "\n".join(trimmed)[:1500]


def _format_transcript_for_summary(
    messages_to_summarize: Sequence[Dict[str, Any]],
    max_chars: int = 24_000,
) -> str:
    lines: List[str] = []
    for msg in messages_to_summarize:
        role = str(msg.get("role") or "unknown").upper()
        content = str(msg.get("content") or "")
        tcs = msg.get("tool_calls") or []
        if tcs:
            calls_desc = ", ".join(
                f"{(tc.get('function') or {}).get('name')}({(tc.get('function') or {}).get('arguments', '')[:120]})"
                for tc in tcs
            )
            lines.append(f"{role} [tool_calls]: {calls_desc}")
        if content:
            snippet = content if len(content) <= 1200 else content[:1200] + " ...[truncated]"
            lines.append(f"{role}: {snippet}")

    full_text = "\n".join(lines)
    if len(full_text) > max_chars:
        full_text = full_text[-max_chars:]
    return full_text


class ContextManager:
    """Monitors conversation token usage and compacts older turns when needed."""

    def __init__(
        self,
        context_limit: int,
        client: LLMClient,
        logger: Optional[HarnessLogger] = None,
    ) -> None:
        self.context_limit = max(200, int(context_limit))
        self.client = client
        self.logger = logger
        self.compaction_count = 0

    def estimate_tokens(self, messages: Sequence[Dict[str, Any]]) -> int:
        return estimate_messages_tokens(messages)

    def _summarize_slice(self, slice_messages: Sequence[Dict[str, Any]]) -> str:
        transcript = _format_transcript_for_summary(slice_messages)
        summary_request = [
            {"role": "system", "content": COMPACTION_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    "Summarize the following earlier conversation messages concisely:\n\n"
                    f"{transcript}"
                ),
            },
        ]
        try:
            resp = self.client.chat(messages=summary_request, tools=None)
            summary = (resp.content or "").strip()
            if summary:
                return summary[:2000]
        except HarnessError as exc:
            if self.logger:
                self.logger.warn(
                    f"LLM compaction summary failed ({exc}); using deterministic fallback summary."
                )
        except Exception as exc:
            if self.logger:
                self.logger.warn(
                    f"Unexpected compaction error ({exc}); using deterministic fallback summary."
                )
        return build_fallback_summary(slice_messages)

    def maybe_compact(
        self,
        messages: List[Dict[str, Any]],
        force: bool = False,
    ) -> Tuple[bool, int, int]:
        """Compact `messages` in place if over `context_limit` (or when `force=True`).

        Returns `(did_compact, tokens_before, tokens_after)`.
        Always preserves:
        - Leading `system` message(s).
        - The newest user turn (and any recent complete turns that fit comfortably).
        - Pairing between `assistant` `tool_calls` and their `tool` responses.
        """
        before = self.estimate_tokens(messages)
        if not force and before <= self.context_limit:
            return False, before, before

        system_msgs: List[Dict[str, Any]] = []
        idx = 0
        while idx < len(messages) and messages[idx].get("role") == "system":
            system_msgs.append(messages[idx])
            idx += 1

        remainder = messages[idx:]
        turn_groups = group_into_turns(remainder)

        # Need at least 2 turn groups when triggered before a new turn (older + newest),
        # or 1 completed turn group when forced via `/compact`.
        if len(turn_groups) < 2:
            if force and len(turn_groups) == 1 and len(turn_groups[0]) >= 2:
                to_summarize = turn_groups[0]
                kept_groups: List[List[Dict[str, Any]]] = []
            else:
                return False, before, before
        else:
            # Always keep the newest turn group intact; optionally keep additional
            # recent groups while staying within ~55% of `context_limit`.
            newest_group = turn_groups[-1]
            prior_groups = turn_groups[:-1]
            target_recent_budget = max(100, int(self.context_limit * 0.55))

            kept_prior: List[List[Dict[str, Any]]] = []
            base_msgs = list(system_msgs) + list(newest_group)
            running_tokens = estimate_messages_tokens(base_msgs)

            # Always summarize at least the oldest group (`prior_groups[0]`).
            for candidate_group in reversed(prior_groups[1:]):
                candidate_tokens = estimate_messages_tokens(candidate_group)
                if running_tokens + candidate_tokens <= target_recent_budget:
                    kept_prior.insert(0, candidate_group)
                    running_tokens += candidate_tokens
                else:
                    break

            num_summarized = len(prior_groups) - len(kept_prior)
            to_summarize = [
                m for grp in prior_groups[:num_summarized] for m in grp
            ]
            kept_groups = kept_prior + [newest_group]

        summary_text = self._summarize_slice(to_summarize)
        summary_pair: List[Dict[str, Any]] = [
            {
                "role": "user",
                "content": f"{SUMMARY_PREFIX}\n{summary_text}",
            },
            {
                "role": "assistant",
                "content": "Understood. Continuing with the preserved context.",
            },
        ]

        rebuilt: List[Dict[str, Any]] = list(system_msgs) + summary_pair
        for grp in kept_groups:
            rebuilt.extend(grp)

        messages[:] = rebuilt
        self.compaction_count += 1
        after = self.estimate_tokens(messages)
        if self.logger:
            self.logger.info(
                f"[context compacted: {before} -> {after} estimated tokens]"
            )
        return True, before, after

    def mid_loop_compaction_hook(self, messages: List[Dict[str, Any]]) -> None:
        """Compact intra-turn tool history if a single long task grows past 1.2x limit."""
        current_tokens = self.estimate_tokens(messages)
        if current_tokens <= int(self.context_limit * 1.2):
            return

        # First try standard turn-level compaction if prior turns exist.
        did_compact, _, after = self.maybe_compact(messages, force=False)
        if did_compact and after <= self.context_limit:
            return

        # If a single active turn itself contains many tool rounds, compact older
        # completed `[assistant(tool_calls), tool...]` steps inside that active turn.
        sys_end = 0
        while sys_end < len(messages) and messages[sys_end].get("role") == "system":
            sys_end += 1

        last_user_idx = None
        for i in range(len(messages) - 1, sys_end - 1, -1):
            if messages[i].get("role") == "user":
                last_user_idx = i
                break
        if last_user_idx is None:
            return

        after_user = messages[last_user_idx + 1 :]
        step_units = group_into_atomic_steps(after_user)
        if len(step_units) < 3:
            return

        old_units = [m for u in step_units[:-2] for m in u]
        recent_units = [m for u in step_units[-2:] for m in u]
        summary_text = self._summarize_slice(old_units)
        active_user_msg = messages[last_user_idx]

        rebuilt = (
            messages[:last_user_idx]
            + [
                {
                    "role": "user",
                    "content": f"{SUMMARY_PREFIX}\n{summary_text}",
                },
                {
                    "role": "assistant",
                    "content": "Understood. Continuing the active task.",
                },
                active_user_msg,
            ]
            + recent_units
        )
        messages[:] = rebuilt
        self.compaction_count += 1
