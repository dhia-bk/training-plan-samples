"""End-to-end graph run with a fake LLM: bad plan -> repair -> pass -> published."""
from src.plan_pipeline import graph, publish, run_log
from src.plan_pipeline.llm import StructuredResult
from src.plan_pipeline.models import Plan
from tests.unit.test_checks import PROFILE, good_plan


def test_repair_loop_then_publish(tmp_path, monkeypatch):
    monkeypatch.setattr(publish, "PLANS_DIR", tmp_path / "plans")
    monkeypatch.setattr(publish, "STATUS_DIR", tmp_path / "status")
    monkeypatch.setattr(run_log, "RUN_LOG", tmp_path / "log.jsonl")
    monkeypatch.setattr(graph, "model_name", lambda: "fake")

    bad = good_plan()
    bad.weeks[7].days[6].distance_km = 5  # wrong race distance
    replies = [StructuredResult(error_kind="truncated", error="cut off"),
               StructuredResult(value=bad), StructuredResult(value=good_plan())]
    monkeypatch.setattr(graph, "call_structured", lambda *a, **k: replies.pop(0))

    final = graph.build_graph().invoke({"profile": PROFILE})

    assert final["outcome"] == "passed"
    assert final["plan_attempts"] == 2 and final["repair_rounds"] == 1
    assert (tmp_path / "plans" / "t.html").exists()
    assert "repair.applied" in (tmp_path / "log.jsonl").read_text()


def test_rejected_after_three_repairs(tmp_path, monkeypatch):
    monkeypatch.setattr(publish, "PLANS_DIR", tmp_path / "plans")
    monkeypatch.setattr(publish, "STATUS_DIR", tmp_path / "status")
    monkeypatch.setattr(run_log, "RUN_LOG", tmp_path / "log.jsonl")
    monkeypatch.setattr(graph, "model_name", lambda: "fake")
    bad = good_plan()
    bad.weeks[7].days[6].distance_km = 5
    monkeypatch.setattr(graph, "call_structured", lambda *a, **k: StructuredResult(value=Plan.model_validate(bad.model_dump())))

    final = graph.build_graph().invoke({"profile": PROFILE})

    assert final["outcome"] == "rejected" and final["repair_rounds"] == 3
    assert not (tmp_path / "plans" / "t.html").exists()
