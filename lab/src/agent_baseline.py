from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from config import LabConfig, load_config
from memory_store import PROFILE_FIELDS, estimate_tokens, extract_profile_updates
from vi_text import normalize_text


_RECALL_TERMS = {
    "name": ("tên",),
    "location": ("nơi ở", "ở đâu", "sống ở", "còn ở", "đang sống"),
    "profession": ("nghề", "làm gì", "công việc"),
    "response_style": ("style", "kiểu trả lời", "cách trả lời"),
    "interests": ("mối quan tâm", "quan tâm gì", "sở thích"),
    "favorite_drink": ("đồ uống", "uống gì"),
    "favorite_food": ("món ăn", "món gì"),
    "pet": ("nuôi con", "thú cưng"),
}


def offline_response(message: str, facts: dict[str, str]) -> str:
    query = normalize_text(message).casefold()
    is_recall = "?" in query or any(
        cue in query for cue in ("nhắc lại", "tóm tắt", "nhớ gì", "là gì", "ở đâu")
    )
    if not is_recall:
        return "Mình đã ghi nhận tin nhắn trong cuộc trò chuyện này."
    requested = [
        key for key, terms in _RECALL_TERMS.items()
        if any(term in query for term in terms)
    ]
    recalled = [
        f"{PROFILE_FIELDS[key]}: {facts[key]}"
        for key in (requested or PROFILE_FIELDS)
        if key in facts
    ]
    return "\n".join(recalled) or "Mình chưa có thông tin đó trong phần bộ nhớ hiện có."


@dataclass
class SessionState:
    messages: list[dict[str, str]] = field(default_factory=list)
    token_usage: int = 0
    prompt_tokens_processed: int = 0


class BaselineAgent:
    """Offline agent that remembers conversation history within a thread."""

    def __init__(self, config: LabConfig | None = None, force_offline: bool = False) -> None:
        self.config = config or load_config()
        self.force_offline = force_offline
        self.sessions: dict[str, SessionState] = {}

        # (Tuỳ chọn, bonus) bật live mode khi config cho phép, ví dụ:
        # if not force_offline and self.config.live_mode:
        #     self.langchain_agent = self._maybe_build_langchain_agent()
        self.langchain_agent = None

    def reply(self, user_id: str, thread_id: str, message: str) -> dict[str, Any]:
        return self._reply_offline(thread_id, message)

    def token_usage(self, thread_id: str) -> int:
        session = self.sessions.get(thread_id)
        return session.token_usage if session else 0

    def prompt_token_usage(self, thread_id: str) -> int:
        session = self.sessions.get(thread_id)
        return session.prompt_tokens_processed if session else 0

    def compaction_count(self, thread_id: str) -> int:
        # Baseline has no compact memory.
        return 0

    def memory_file_size(self, user_id: str) -> int:
        # Baseline has no persistent memory file, so memory growth is always 0.
        return 0

    def _reply_offline(self, thread_id: str, message: str) -> dict[str, Any]:
        session = self.sessions.setdefault(thread_id, SessionState())
        session.messages.append({"role": "user", "content": message})
        prompt_tokens = sum(estimate_tokens(entry["content"]) for entry in session.messages)

        facts = {}
        for entry in session.messages[:-1]:
            if entry["role"] == "user":
                facts.update(extract_profile_updates(entry["content"]))
        response = offline_response(message, facts)

        session.messages.append({"role": "assistant", "content": response})
        session.token_usage += estimate_tokens(message) + estimate_tokens(response)
        session.prompt_tokens_processed += prompt_tokens
        return {"response": response}

    def _maybe_build_langchain_agent(self):
        """TUỲ CHỌN (bonus live mode) — bỏ qua được nếu chỉ làm offline.

        Optionally wire `create_agent` + `InMemorySaver` here.

        Use `build_chat_model(self.config.model)` so the baseline can run with any supported provider.
        """

        raise NotImplementedError
