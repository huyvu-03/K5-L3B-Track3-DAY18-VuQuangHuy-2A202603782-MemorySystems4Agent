from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass, replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from agent_advanced import AdvancedAgent
from agent_baseline import BaselineAgent
from config import load_config


@dataclass
class BenchmarkRow:
    agent_name: str
    agent_tokens_only: int
    prompt_tokens_processed: int
    recall_score: float
    response_quality: float
    memory_growth_bytes: int
    compactions: int


def load_conversations(path: Path) -> list[dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8"))


def _matched_facts(answer: str, expected: list[str]) -> int:
    normalized = unicodedata.normalize("NFC", answer).casefold()
    return sum(unicodedata.normalize("NFC", fact).casefold() in normalized for fact in expected)


def recall_points(answer: str, expected: list[str]) -> float:
    matched = _matched_facts(answer, expected)
    if matched == 0:
        return 0.0
    return 1.0 if matched == len(expected) else 0.5


def heuristic_quality(answer: str, expected: list[str]) -> float:
    """Award up to four points for coverage and one for a concise answer."""
    matched = _matched_facts(answer, expected)
    if not matched:
        return 0.0
    return 4 * matched / len(expected) + int(len(answer.split()) <= 50)


def run_agent_benchmark(agent_name: str, agent, conversations: list[dict[str, Any]], config) -> BenchmarkRow:
    users = dict.fromkeys(conversation["user_id"] for conversation in conversations)
    memory_before = sum(agent.memory_file_size(user_id) for user_id in users)
    threads = []
    recall_total = quality_total = 0.0
    recall_count = 0

    for index, conversation in enumerate(conversations):
        user_id = conversation["user_id"]
        training_thread = f"training-{index}"
        threads.append(training_thread)
        for message in conversation["turns"]:
            agent.reply(user_id, training_thread, message)

        for question_index, item in enumerate(conversation["recall_questions"]):
            recall_thread = f"recall-{index}-{question_index}"
            threads.append(recall_thread)
            answer = agent.reply(user_id, recall_thread, item["question"])["response"]
            expected = item["expected_contains"]
            recall_total += recall_points(answer, expected)
            quality_total += heuristic_quality(answer, expected)
            recall_count += 1

    memory_after = sum(agent.memory_file_size(user_id) for user_id in users)
    return BenchmarkRow(
        agent_name=agent_name,
        agent_tokens_only=sum(agent.token_usage(thread) for thread in threads),
        prompt_tokens_processed=sum(agent.prompt_token_usage(thread) for thread in threads),
        recall_score=recall_total / recall_count if recall_count else 0.0,
        response_quality=quality_total / recall_count if recall_count else 0.0,
        memory_growth_bytes=memory_after - memory_before,
        compactions=sum(agent.compaction_count(thread) for thread in threads),
    )


def format_rows(rows: list[BenchmarkRow]) -> str:
    lines = [
        "| Agent | Agent tokens only | Prompt tokens processed | Cross-session recall "
        "| Response quality | Memory growth (bytes) | Compactions |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in rows:
        lines.append(
            f"| {row.agent_name} | {row.agent_tokens_only} | {row.prompt_tokens_processed} "
            f"| {row.recall_score:.4f} | {row.response_quality:.4f} "
            f"| {row.memory_growth_bytes} | {row.compactions} |"
        )
    return "\n".join(lines)


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    with TemporaryDirectory(prefix="memory-benchmark-") as directory:
        config = load_config(root)
        suites = (
            ("Standard", "conversations.json"),
            ("Long-Context Stress", "advanced_long_context.json"),
        )
        agents = (("Baseline", BaselineAgent), ("Advanced", AdvancedAgent))
        for index, (title, filename) in enumerate(suites):
            conversations = load_conversations(config.data_dir / filename)
            rows = []
            for name, agent_class in agents:
                agent_config = replace(config, state_dir=Path(directory) / str(index) / name)
                agent = agent_class(agent_config, force_offline=True)
                rows.append(run_agent_benchmark(name, agent, conversations, agent_config))
            if index:
                print()
            print(f"## {title}\n")
            print(format_rows(rows))


if __name__ == "__main__":
    main()
