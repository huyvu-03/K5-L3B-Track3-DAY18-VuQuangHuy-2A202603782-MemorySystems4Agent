from __future__ import annotations

import re
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import TypedDict

from vi_text import find_known_locations, split_sentences

PROFILE_FIELDS = {
    "name": "Tên",
    "location": "Nơi ở hiện tại",
    "profession": "Nghề nghiệp hiện tại",
    "response_style": "Style trả lời mong muốn",
    "interests": "Mối quan tâm kỹ thuật",
    "favorite_drink": "Đồ uống yêu thích",
    "favorite_food": "Món ăn yêu thích",
    "pet": "Thú cưng",
}


def estimate_tokens(text: str) -> int:
    """Estimate one token per four characters, rounded up."""
    return (len(text.strip()) + 3) // 4


@dataclass
class UserProfileStore:
    """Store each user's Markdown profile in a separate directory."""

    root_dir: Path

    def path_for(self, user_id: str) -> Path:
        # A fixed-width component also handles case-insensitive Windows paths.
        key = sha256(user_id.encode("utf-8")).hexdigest()
        path = self.root_dir.resolve() / key / "User.md"
        if path.resolve() != path:
            raise ValueError("Profile path must not redirect through a symlink")
        return path

    def read_text(self, user_id: str) -> str:
        try:
            return self.path_for(user_id).read_bytes().decode("utf-8")
        except FileNotFoundError:
            return ""

    def write_text(self, user_id: str, content: str) -> Path:
        path = self.path_for(user_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=path.parent, delete=False) as pending:
            pending_path = Path(pending.name)
        try:
            pending_path.write_bytes(content.encode("utf-8"))
            pending_path.replace(path)
        finally:
            pending_path.unlink(missing_ok=True)
        return path

    def edit_text(self, user_id: str, search_text: str, replacement: str) -> bool:
        content = self.read_text(user_id)
        if not search_text or search_text == replacement or search_text not in content:
            return False
        self.write_text(user_id, content.replace(search_text, replacement, 1))
        return True

    def file_size(self, user_id: str) -> int:
        try:
            return self.path_for(user_id).stat().st_size
        except FileNotFoundError:
            return 0


_SPEAKER = r"(?:mình|tôi|em|tớ)"
_END = r"(?=[,;.!?]|$)"
_VALUE = r"\s+([^,;.!?]+?)"
_PATTERNS = {
    "name": rf"(?:{_SPEAKER} tên|tên {_SPEAKER})(?: là)?{_VALUE}"
    r"(?=\s+(?:và|hiện|đang)\b|[,;.!?]|$)",
    "location": rf"(?:{_SPEAKER}\s+(?:(?:hiện(?: tại)?|đang|vẫn|sống)\s+)*ở"
    r"|(?:hiện tại|hiện) ở|chuyển sang sống ở|chuyển đến"
    rf"|nơi ở(?: hiện tại)?(?: của mình)?(?: là| (?:đã )?cập nhật từ .+? sang)){_VALUE}"
    r"(?=\s+(?:và|chứ|dù|nhưng|trong giai đoạn)\b|[,;.!?]|$)",
    "profession": rf"(?:{_SPEAKER}\s+(?:(?:hiện|đang|vẫn|mới)\s+)*làm(?: nghề)?"
    r"|nghề(?: nghiệp)?(?: hiện tại)?(?: của mình)? (?:vẫn )?là"
    rf"|(?:giờ|nay) (?:mình )?chuyển sang(?: làm)?(?! sống ở\b)){_VALUE}"
    r"(?=\s+(?:cho|tại|nữa|chứ|và|không đổi)\b|[,;.!?]|$)",
    "response_style": r"(?:muốn (?:bạn )?(?:style |câu )?trả lời|hãy trả lời"
    r"|style trả lời(?: cũng)? vẫn giữ nguyên:)\s+([^;.!?]+)",
    "interests": rf"{_SPEAKER}\s+(?:(?:vẫn|đang|rất)\s+)*"
    r"(?:quan tâm(?: nhiều| nhất)? (?:đến|tới)|thích)\s+([^;.!?]+)",
    "favorite_drink": rf"(?:đồ uống yêu thích(?: của mình)? là|mình vẫn uống){_VALUE}"
    r"(?=\s+(?:như cũ|nhưng)\b|[,;.!?]|$)",
    "favorite_food": rf"(?:món ăn yêu thích(?: của mình)? là|món ruột(?: của mình)? là){_VALUE}{_END}"
    r"|\băn\s+([^,;.!?]+?)\s+và thấy (?:đúng là )?món ruột\b",
    "pet": rf"{_SPEAKER}\s+(?:đang\s+)?nuôi{_VALUE}{_END}",
}
_QUESTION = re.compile(r"\b(?:là gì|ở đâu|tên gì|phải không|hay không|nhắc lại giúp)\b", re.I)
_NOISE = re.compile(r"\b(?:chỉ là|đi họp|công tác|du lịch|câu đùa|tạm thời|ví dụ cũ)\b", re.I)
_CONDITIONAL = re.compile(r"^(?:nếu|giả sử)\b", re.I)
_HEDGED = re.compile(r"\b(?:có lẽ|có thể|hình như|chắc là|không chắc)\b", re.I)


def score_profile_updates(message: str) -> dict[str, tuple[str, float]]:
    """Assign heuristic confidence to each extracted profile update."""
    scored = {}
    for sentence in split_sentences(message):
        confidence = 0.4 if _HEDGED.search(sentence) else 1.0
        for key, value in extract_profile_updates(sentence).items():
            scored[key] = (value, confidence)
    return scored


def extract_profile_updates(message: str) -> dict[str, str]:
    """Extract explicit profile statements, keeping the latest value per field."""
    facts = {}
    for sentence in split_sentences(message):
        if sentence.endswith("?") or _QUESTION.search(sentence) or _CONDITIONAL.match(sentence):
            continue
        # A separate clause can still contain a valid correction after a joke.
        for clause in re.split(r"[;,]|\b(?:chứ|dù|nhưng)\b", sentence, flags=re.I):
            if _NOISE.search(clause):
                continue
            for key, pattern in _PATTERNS.items():
                for match in re.finditer(pattern, clause, re.I):
                    value = next(group for group in match.groups() if group is not None).strip()
                    if not value or re.match(r"(?:việc|thêm|tiếp tục)\b", value, re.I):
                        continue
                    if key == "location":
                        locations = find_known_locations(value)
                        if locations and locations[0][1] == 0:
                            value = locations[0][0]
                    facts[key] = value
    return facts


def summarize_messages(messages: list[dict[str, str]], max_items: int = 6) -> str:
    """Keep stable facts and a bounded set of short excerpts."""
    return _merge_summary("", messages, max_items)


def _merge_summary(previous: str, messages: list[dict[str, str]], max_items: int) -> str:
    if max_items <= 0:
        return ""

    facts = {}
    excerpts = []
    for line in previous.splitlines():
        key, _, value = line.partition(": ")
        if key in PROFILE_FIELDS:
            facts[key] = value
        elif line.startswith("- "):
            excerpts.append(line[2:])

    for message in messages:
        sentences = split_sentences(message["content"])
        updates = extract_profile_updates(message["content"]) if message["role"] == "user" else {}
        facts.update({key: value[:120] for key, value in updates.items()})
        if sentences and not updates:
            excerpts.append(sentences[0][:100].rstrip())

    lines = [f"{key}: {value}" for key, value in facts.items()]
    remaining = max(0, max_items - len(lines))
    recent = list(dict.fromkeys(reversed(excerpts)))[:remaining]
    lines.extend(f"- {excerpt}" for excerpt in reversed(recent))
    return "\n".join(lines)


class _ThreadState(TypedDict):
    messages: list[dict[str, str]]
    summary: str
    compactions: int


@dataclass
class CompactMemoryManager:
    """Compact older messages independently in each conversation thread."""

    threshold_tokens: int
    keep_messages: int
    state: dict[str, _ThreadState] = field(default_factory=dict)

    def append(self, thread_id: str, role: str, content: str) -> None:
        thread = self.state.setdefault(thread_id, {"messages": [], "summary": "", "compactions": 0})
        messages = thread["messages"]
        messages.append({"role": role, "content": content})

        older_count = len(messages) - max(0, self.keep_messages)
        if older_count <= 0:
            return
        estimated = estimate_tokens(thread["summary"])
        estimated += sum(estimate_tokens(message["content"]) for message in messages)
        if estimated > self.threshold_tokens:
            thread["summary"] = _merge_summary(thread["summary"], messages[:older_count], 6)
            del messages[:older_count]
            thread["compactions"] += 1

    def context(self, thread_id: str) -> dict[str, object]:
        thread = self.state.get(thread_id, {"messages": [], "summary": "", "compactions": 0})
        return {**thread, "messages": [message.copy() for message in thread["messages"]]}

    def compaction_count(self, thread_id: str) -> int:
        thread = self.state.get(thread_id)
        return thread["compactions"] if thread else 0
