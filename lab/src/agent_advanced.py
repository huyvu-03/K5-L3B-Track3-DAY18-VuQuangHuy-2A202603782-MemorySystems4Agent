from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from agent_baseline import offline_response
from config import LabConfig, load_config
from memory_store import (
    PROFILE_FIELDS,
    CompactMemoryManager,
    UserProfileStore,
    estimate_tokens,
    extract_profile_updates,
    score_profile_updates,
)


def _thread_key(user_id: str, thread_id: str) -> str:
    return json.dumps([user_id, thread_id], ensure_ascii=False)


def _read_facts(text: str) -> dict[str, str]:
    facts = {}
    for line in text.splitlines():
        key, separator, value = line.partition(": ")
        if separator and key in PROFILE_FIELDS and value:
            facts[key] = value
    return facts


@dataclass
class AgentContext:
    user_id: str
    memory_path: str


class AdvancedAgent:
    """Offline agent with recent history, a compact summary, and a persistent profile.

    Required memory layers:
    1. within-session memory
    2. persistent `User.md`
    3. compact memory for long threads
    """

    def __init__(self, config: LabConfig | None = None, force_offline: bool = False) -> None:
        self.config = config or load_config()
        self.force_offline = force_offline
        self.profile_store = UserProfileStore(self.config.state_dir / "profiles")
        # Keep the in-flight user message verbatim for the current prompt.
        self.compact_memory = CompactMemoryManager(
            threshold_tokens=self.config.compact_threshold_tokens,
            keep_messages=max(1, self.config.compact_keep_messages),
        )
        self.thread_tokens: dict[str, int] = {}
        self.thread_prompt_tokens: dict[str, int] = {}
        self.thread_keys: dict[str, set[str]] = {}

        # (Tuỳ chọn, bonus) bật live mode khi config cho phép, ví dụ:
        # if not force_offline and self.config.live_mode:
        #     self.langchain_agent = self._maybe_build_langchain_agent()
        self.langchain_agent = None

    def reply(self, user_id: str, thread_id: str, message: str) -> dict[str, Any]:
        return self._reply_offline(user_id, thread_id, message)

    def token_usage(self, thread_id: str) -> int:
        return self.thread_tokens.get(thread_id, 0)

    def prompt_token_usage(self, thread_id: str) -> int:
        return self.thread_prompt_tokens.get(thread_id, 0)

    def memory_file_size(self, user_id: str) -> int:
        return self.profile_store.file_size(user_id)

    def compaction_count(self, thread_id: str) -> int:
        return sum(self.compact_memory.compaction_count(key) for key in self.thread_keys.get(thread_id, ()))

    def _reply_offline(self, user_id: str, thread_id: str, message: str) -> dict[str, Any]:
        """Persist profile updates and reply using the compacted thread context."""

        updates = {
            key: value
            for key, (value, confidence) in score_profile_updates(message).items()
            if confidence >= self.config.confidence_threshold
        }
        if updates:
            profile = self.profile_store.read_text(user_id)
            existing = _read_facts(profile)
            if any(existing.get(key) != value for key, value in updates.items()):
                lines = [line for line in profile.splitlines() if line.partition(": ")[0] not in updates]
                lines.extend(f"{key}: {value}" for key, value in updates.items())
                self.profile_store.write_text(user_id, "\n".join(lines) + "\n")

        key = _thread_key(user_id, thread_id)
        self.thread_keys.setdefault(thread_id, set()).add(key)
        self.compact_memory.append(key, "user", message)
        prompt_tokens = self._estimate_prompt_context_tokens(user_id, thread_id)
        response = self._offline_response(user_id, thread_id, message)
        self.compact_memory.append(key, "assistant", response)
        self.thread_tokens[thread_id] = self.token_usage(thread_id) + estimate_tokens(message) + estimate_tokens(response)
        self.thread_prompt_tokens[thread_id] = self.prompt_token_usage(thread_id) + prompt_tokens
        return {"response": response}

    def _estimate_prompt_context_tokens(self, user_id: str, thread_id: str) -> int:
        context = self.compact_memory.context(_thread_key(user_id, thread_id))
        return (
            estimate_tokens(self.profile_store.read_text(user_id))
            + estimate_tokens(context["summary"])
            + sum(estimate_tokens(entry["content"]) for entry in context["messages"])
        )

    def _offline_response(self, user_id: str, thread_id: str, message: str) -> str:
        context = self.compact_memory.context(_thread_key(user_id, thread_id))
        facts = _read_facts(context["summary"])
        for entry in context["messages"]:
            if entry["role"] == "user":
                facts.update(extract_profile_updates(entry["content"]))
        facts.update(_read_facts(self.profile_store.read_text(user_id)))
        return offline_response(message, facts)

    def _maybe_build_langchain_agent(self):
        """TUỲ CHỌN (bonus live mode) — bỏ qua được nếu chỉ làm offline.

        Wire a live agent with tools and compact middleware.

        High-level design:
        - `build_chat_model(self.config.model)` for the selected provider
        - `InMemorySaver` for short-term thread state
        - tool to read `User.md`
        - tool to write/edit `User.md`
        - dynamic prompt that injects profile memory
        - summarization middleware for long threads
        """

        raise NotImplementedError
