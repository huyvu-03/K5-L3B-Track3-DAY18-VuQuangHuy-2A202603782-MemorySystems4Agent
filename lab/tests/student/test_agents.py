from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from agent_advanced import AdvancedAgent
from agent_baseline import BaselineAgent
from config import LabConfig, load_config
from memory_store import CompactMemoryManager, UserProfileStore, estimate_tokens


def make_config(tmp_path: Path) -> LabConfig:
    return replace(
        load_config(tmp_path),
        state_dir=tmp_path / "profiles-state",
        compact_threshold_tokens=100,
        compact_keep_messages=2,
    )


def test_user_markdown_read_write_edit(tmp_path: Path) -> None:
    store = UserProfileStore(tmp_path)
    assert store.read_text("linh") == ""
    assert store.file_size("linh") == 0
    path = store.write_text("linh", "# Hồ sơ\nHuế, Huế\n")
    store.write_text("Linh", "# Hồ sơ riêng\nVinh\n")
    assert path.name == "User.md"
    assert path.is_relative_to(tmp_path)
    assert store.edit_text("linh", "Huế", "Vinh")
    assert not store.edit_text("linh", "Hà Nội", "Vinh")
    reopened = UserProfileStore(tmp_path)
    expected = "# Hồ sơ\nVinh, Huế\n"
    assert reopened.read_text("linh") == expected
    assert reopened.file_size("linh") == len(expected.encode("utf-8"))
    assert reopened.read_text("Linh") == "# Hồ sơ riêng\nVinh\n"


def test_compact_trigger(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    memory = CompactMemoryManager(config.compact_threshold_tokens, config.compact_keep_messages)
    first = "Tôi tên là Hải Yến."
    memory.append("long", "user", first)
    assert memory.compaction_count("long") == 0
    memory.append("other", "user", "Ghi chú độc lập.")
    turns = [f"Ghi chú dự án số {index}. " * 30 for index in range(8)]
    for turn in turns:
        memory.append("long", "user", turn)
    context = memory.context("long")
    assert context["compactions"] >= 2
    assert "Hải Yến" in context["summary"]
    assert estimate_tokens(context["summary"]) < sum(map(estimate_tokens, [first, *turns[:-2]]))
    assert context["messages"] == [{"role": "user", "content": turn} for turn in turns[-2:]]
    assert memory.context("other") == {
        "messages": [{"role": "user", "content": "Ghi chú độc lập."}],
        "summary": "",
        "compactions": 0,
    }


def test_cross_session_recall(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    baseline = BaselineAgent(config, force_offline=True)
    advanced = AdvancedAgent(config, force_offline=True)
    question = "Tên tôi và nơi tôi đang sống là gì?"
    for agent in (baseline, advanced):
        agent.reply("yen", "training", "Tôi tên là Hải Yến. Tôi đang sống ở Vinh.")
        agent.reply("yen", "training", "Tôi đang sống ở Hải Phòng chứ không còn ở Vinh.")
    same_thread = baseline.reply("yen", "training", question)["response"]
    assert "Hải Yến" in same_thread and "Hải Phòng" in same_thread
    fresh_baseline = baseline.reply("yen", "fresh", question)["response"]
    assert "Hải Yến" not in fresh_baseline and "Hải Phòng" not in fresh_baseline
    restarted = AdvancedAgent(config, force_offline=True)
    recalled = restarted.reply("yen", "fresh", question)["response"]
    assert "Hải Yến" in recalled and "Hải Phòng" in recalled
    assert "Vinh" not in recalled
    other_user = restarted.reply("other", "fresh", question)["response"]
    assert "Hải Yến" not in other_user and "Hải Phòng" not in other_user


def test_compact_reduces_prompt_load_on_long_thread(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    baseline = BaselineAgent(config, force_offline=True)
    advanced = AdvancedAgent(config, force_offline=True)
    for index in range(18):
        message = f"Chi tiết bản ghi số {index} về tiến độ tích hợp. " * 20
        for agent in (baseline, advanced):
            agent.reply("reader", "long", message)
    assert baseline.compaction_count("long") == 0
    assert advanced.compaction_count("long") > 0
    assert 0 < advanced.prompt_token_usage("long") < baseline.prompt_token_usage("long")
    assert advanced.token_usage("long") == baseline.token_usage("long") > 0


def test_confidence_threshold_controls_persistent_recall(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    outcomes = {}
    for threshold in (0.3, 0.7):
        scenario = replace(config, state_dir=tmp_path / str(threshold), confidence_threshold=threshold)
        writer = AdvancedAgent(scenario, force_offline=True)
        writer.reply("yen", "training", "Có lẽ tôi đang sống ở Vinh.")
        tentative_profile = writer.profile_store.read_text("yen")
        restarted = AdvancedAgent(scenario, force_offline=True)
        tentative_recall = restarted.reply("yen", "fresh", "Tôi đang sống ở đâu?")["response"]
        assert ("Vinh" in tentative_profile) == ("Vinh" in tentative_recall) == (threshold == 0.3)

        writer.reply("yen", "training", "Tôi không còn ở Vinh, giờ tôi chuyển sang sống ở Hải Phòng.")
        corrected = AdvancedAgent(scenario, force_offline=True)
        answer = corrected.reply("yen", "corrected", "Tôi đang sống ở đâu?")["response"]
        assert "Hải Phòng" in answer and "Vinh" not in answer
        outcomes[threshold] = (bool(tentative_profile), "Hải Phòng" in answer)

    assert outcomes == {0.3: (True, True), 0.7: (False, True)}
    print(f"B1 outcomes (tentative profile saved, correction recalled): {outcomes}")
