"""Provider-agnostic AI-video shot planning: the logic half, before any provider call.

MAKIMONO owns connection contracts, not an inference engine, so this module
never generates video and never calls a provider. It turns a prompt plus
optional scene lines into a normalized shot plan whose durations sum to the
requested total, with a per-shot provider payload template. Registering and
calling a concrete provider (which one a given reference video used, its
endpoint, pricing and terms) is a separate step that needs that provider
identified first; ``provider`` therefore stays ``None`` here.
"""

from __future__ import annotations

from typing import Any

ASPECT_RATIOS = ("9:16", "16:9", "1:1", "4:5")
MIN_DURATION_S = 3
MAX_DURATION_S = 180
MAX_SCENES = 24

# Generic short-form beats used only when the caller gives no scene lines.
_DEFAULT_BEATS = ("hook: open on the subject", "develop: show the change", "close: land the point")


def _scenes(prompt: str, scenes: str) -> list[str]:
    lines = [line.strip() for line in scenes.replace(";", "\n").splitlines()]
    lines = [line for line in lines if line]
    if not lines:
        return [f"{beat} — {prompt}" for beat in _DEFAULT_BEATS]
    if len(lines) > MAX_SCENES:
        raise ValueError(f"at most {MAX_SCENES} scenes")
    return lines


def plan_ai_video(
    prompt: str,
    scenes: str = "",
    duration_s: int = 30,
    aspect_ratio: str = "9:16",
    style: str = "",
) -> dict[str, Any]:
    """Return a normalized shot plan; no provider is called and no video is made."""
    prompt = prompt.strip()
    if not prompt:
        raise ValueError("prompt must not be empty")
    if aspect_ratio not in ASPECT_RATIOS:
        raise ValueError(f"aspect_ratio must be one of {ASPECT_RATIOS}")
    if not MIN_DURATION_S <= duration_s <= MAX_DURATION_S:
        raise ValueError(f"duration_s must be {MIN_DURATION_S}..{MAX_DURATION_S}")
    scene_lines = _scenes(prompt, scenes)
    base, remainder = divmod(duration_s, len(scene_lines))
    if base < 1:
        raise ValueError("duration_s is too short for that many scenes")
    shots: list[dict[str, Any]] = []
    start = 0
    for index, scene in enumerate(scene_lines):
        shot_duration = base + (remainder if index == len(scene_lines) - 1 else 0)
        shot_prompt = scene if scene.endswith(prompt) or prompt in scene else f"{scene} — {prompt}"
        if style.strip():
            shot_prompt = f"{shot_prompt}; style: {style.strip()}"
        shots.append(
            {
                "index": index + 1,
                "start_s": start,
                "end_s": start + shot_duration,
                "duration_s": shot_duration,
                "prompt": shot_prompt,
                "provider_payload": {
                    "prompt": shot_prompt,
                    "duration_s": shot_duration,
                    "aspect_ratio": aspect_ratio,
                },
            }
        )
        start += shot_duration
    return {
        "kind": "ai_video_plan",
        "provider": None,
        "provider_status": "unregistered: identify the provider before calling it",
        "prompt": prompt,
        "aspect_ratio": aspect_ratio,
        "total_duration_s": duration_s,
        "shots": shots,
        "disclosure": "confirm the platform's AI-generated-content disclosure before publishing",
    }
