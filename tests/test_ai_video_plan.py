"""Contract tests for the provider-agnostic AI-video shot planner."""

from __future__ import annotations

import pytest

from makimonolib.ai_video_plan import plan_ai_video
from makimonolib.catalog import dispatch_tool


def test_shot_durations_sum_to_total_with_remainder_on_last_shot():
    plan = plan_ai_video("a cat waves", scenes="open\nturn\nwave", duration_s=48)
    assert [shot["duration_s"] for shot in plan["shots"]] == [16, 16, 16]
    plan = plan_ai_video("a cat waves", scenes="open\nwave", duration_s=47)
    assert [shot["duration_s"] for shot in plan["shots"]] == [23, 24]
    assert plan["shots"][-1]["end_s"] == 47
    assert plan["provider"] is None


def test_default_beats_and_payload_template():
    plan = plan_ai_video("a cat waves", duration_s=30, style="watercolor")
    assert len(plan["shots"]) == 3
    payload = plan["shots"][0]["provider_payload"]
    assert payload["aspect_ratio"] == "9:16"
    assert "watercolor" in payload["prompt"]


def test_dispatch_registers_plan_ai_video():
    plan = dispatch_tool("plan_ai_video", {"prompt": "a cat waves", "duration_s": 12})
    assert plan["kind"] == "ai_video_plan"
    assert plan["total_duration_s"] == 12


@pytest.mark.parametrize(
    "kwargs",
    [
        {"prompt": "  "},
        {"prompt": "x", "aspect_ratio": "3:2"},
        {"prompt": "x", "duration_s": 2},
        {"prompt": "x", "duration_s": 181},
        {"prompt": "x", "scenes": "\n".join(str(i) for i in range(25)), "duration_s": 180},
    ],
)
def test_invalid_input_is_rejected(kwargs):
    with pytest.raises(ValueError):
        plan_ai_video(**kwargs)
