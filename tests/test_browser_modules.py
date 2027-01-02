"""Test the actual optional ESM build in one existing CI lane, not the default runtime."""
import base64, hashlib, io, json, math, os, random, re, runpy, shutil, sys, tempfile, wave, zipfile, zlib
from contextlib import ExitStack, contextmanager
from functools import partial
from pathlib import Path
from time import perf_counter

import pytest
from makimonolib.browser_entry import JSExpr, await_, entry_module, js, new
from makimonolib.esm import call_node
from makimonolib.kome_tts import VOICES as KOME_VOICES, _runs, japanese_speech_wav, save_japanese_speech, voice_module
from makimonolib.model_prepare import prepare_model_file
from makimonolib.vendor_support import load_cli_args

ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / "tools/build/browser-modules"
CLI = load_cli_args()
_builder = runpy.run_path(str(BUILDER / "build.py"))
RECORDINGS = [folder for _, folder, _ in _builder["SAMPLED"].values()]
STAMPS = {folder: row[2] for folder, row in _builder["RECORDED"].items()}
del _builder


def test_motion_sources(tmp_path):
    builder = runpy.run_path(str(BUILDER / "build.py"))
    for name in ("cinetic", "canvas-confetti", "auto-animate", "curtainsjs", "animate-css"):
        row = builder["ADOPTED"][name]
        assert set(row["files"]) == set(row["git_blobs"]) == {name, name + "-license"}
        assert builder["summoning_plan"](name, tmp_path)["route"] == "esm"
        assert row["output"] == name + ".mjs" and row["exports"]
    assert not list(tmp_path.iterdir())
    original = tmp_path / "motion.ts"
    original.write_text("export const unexpected = 42;", encoding="utf-8")
    with pytest.raises(ValueError, match="Cinetic"):
        builder["adopted_entry"](builder["ADOPTED"]["cinetic"], original)
    css = 'a::after { content: "雪"; }'
    original.write_text(css, encoding="utf-8")
    assert builder["_animate_css_entry"](original) == "export default " + json.dumps(css) + ";"


def test_robotics_selected_cpu_logic_plans_are_source_only(tmp_path):
    from makimonolib.vendor_support import json_structure
    module = runpy.run_path(str(BUILDER / "build.py"))
    catalog = json_structure().parse_toon((BUILDER / "robotics-sources.toon").read_bytes())
    rows = catalog["providers"]
    expected = {"kicad", "freecad", "odrive", "platformio", "zephyr", "esp-idf", "micro-ros",
                "ros2-control", "librealsense", "opencv", "ultralytics", "open3d",
                "ros2", "nav2", "moveit2", "px4", "mujoco", "isaaclab", "genesis", "lerobot"}
    animation = {"open-duck", "ozz-animation", "biped-walking", "mink", "menagerie",
                 "stanford-keyframe", "kimodo", "anime-body", "dex5s-pen-spin", "mocapanything-v2"}
    vision = {"sam3", "grounded-sam2", "groundingdino", "depth-anything-v2", "depth-pro",
              "foundation-stereo", "vggt", "mast3r", "foundation-pose", "cotracker", "dinov3",
              "orb-slam3", "rtabmap", "nvblox", "dex5s-teleop"}
    assert {r["key"] for r in rows} == ({"robotics-" + name for name in expected | animation | {"warp", "topological-space"}}
                                         | {"robotics-vision-" + name for name in vision})
    assert len(rows) == len(expected) + len(animation) + len(vision) + 2
    assert sum(r["stage"] == "geometry" for r in rows) == len(vision) + 1
    assert sum(r["stage"] == "animation" for r in rows) == len(animation)
    assert {s: sum(r["stage"] == s for r in rows) for s in ("build", "boot", "see", "move", "learn")} == {
        "build": 4, "boot": 4, "see": 4, "move": 4, "learn": 5}
    out = tmp_path / "not-built"
    plan = module["summoning_plan"]
    for row in rows:
        result = plan(row["key"], out)
        native = result["native_provider"]
        assert result["route"] == "no-esm-recipe" and result["artifact"] is None
        assert native["automatic_acquisition"] is native["execution_verified"] is False
        assert native["files"] == row["files"] and native["selected_files"] == row["selected_files"]
        assert all(len(blob) == 40 for blob in native["files"].values())
        assert set(native["selected_files"]) <= native["files"].keys()
    for key in ("robotics-px4", "robotics-odrive", "robotics-open-duck", "robotics-biped-walking", "robotics-menagerie"):
        assert plan(key, out)["native_provider"]["selected_files"] == []
        assert plan(key, out)["native_provider"]["scope"] == "reference-only"
    assert plan("robotics-ultralytics", out)["native_provider"]["scope"] == "license-review-reference"
    assert plan("robotics-isaaclab", out)["native_provider"]["selected_logic"] == [
        "to_camel_case", "to_snake_case", "string_to_slice"]
    warp = plan("robotics-warp", out)["native_provider"]
    assert warp["repository"] == "NVIDIA/warp" and warp["scope"] == "cpu-logic-candidate"
    assert warp["selected_files"] == ["warp/native/vec.h", "warp/native/quat.h", "warp/examples/core/example_wave.py"]
    for name in vision - {"groundingdino", "depth-anything-v2", "rtabmap", "nvblox", "dex5s-teleop"}:
        assert plan("robotics-vision-" + name, out)["native_provider"]["selected_files"] == []
    for key, repository, selected in (
        ("robotics-dex5s-pen-spin", "unitreerobotics/unitree_dex5s_pen_spin", 3),
        ("robotics-vision-dex5s-teleop", "unitreerobotics/unitree_dex5s_vision_teleop", 3),
    ):
        native = plan(key, out)["native_provider"]
        assert native["repository"] == repository
        assert native["code_license"].startswith("BSD-3-Clause")
        assert native["scope"] == "cpu-logic-candidate"
        assert len(native["selected_files"]) == selected
        assert not any(name.endswith((".npz", ".pt", ".pth", ".mp4")) for name in native["files"])
        assert native["automatic_acquisition"] is native["execution_verified"] is False
    for key, repository, license_prefix, reference_scope, commit in (
        ("robotics-topological-space", "SamWhittington/topological-space", "AGPL-3.0-only",
         "license-review-reference", "91110c96cd70b8b4d888e909c55cd71addb7f466"),
        ("robotics-mocapanything-v2", "phongdaot/MocapAnything", "MIT root",
         "reference-only", "c99fb22c2f6001958c73c197065322b98ca0b93b"),
    ):
        native = plan(key, out)["native_provider"]
        assert native["repository"] == repository and native["commit"] == commit
        assert native["code_license"].startswith(license_prefix)
        assert native["scope"] == reference_scope
        assert native["selected_files"] == native["selected_logic"] == []
        assert not any(name.endswith((".pt", ".pth", ".onnx", ".safetensors", ".mp4", ".bvh"))
                       for name in native["files"])
        assert native["automatic_acquisition"] is native["execution_verified"] is False
    assert "native_provider" not in plan("robotics-vision-unknown", out)
    assert "native_provider" not in plan("robotics-unknown", out)
    assert not out.exists()


def test_handcraft_cpu_source_plan_is_read_only(tmp_path):
    from makimonolib.vendor_support import json_structure
    module = runpy.run_path(str(BUILDER / "build.py"))
    row = json_structure().parse_toon((BUILDER / "handcraft-source.toon").read_bytes())["providers"][0]
    out = tmp_path / "not-built"
    result = module["summoning_plan"]("handcraft", out)
    native = result["native_provider"]
    assert result["route"] == "no-esm-recipe" and result["artifact"] is None
    assert native["automatic_acquisition"] is native["execution_verified"] is False
    assert native["files"] == row["files"] and native["selected_files"] == row["selected_files"]
    assert native["sample_rate"] == 60 and native["animation_count"] == 64
    assert native["rotation_clip_count"] == 256
    assert native["finger_tracks_per_side"] == 15 and native["optional_wrist_tracks_per_side"] == 1
    assert native["code_license"] == "MIT"
    assert not out.exists()


def test_selected_source_plans_keep_only_cpu_metadata(tmp_path):
    from makimonolib.vendor_support import json_structure
    module = runpy.run_path(str(BUILDER / "build.py"))
    plan = module["summoning_plan"]
    out = tmp_path / "not-built"
    for name, count in (("game", 21), ("stewart", 6), ("pose", 4), ("3d-video", 28), ("design", 44), ("vtuber", 19)):
        definition = json_structure().parse_toon((BUILDER / f"{name}-sources.toon").read_bytes())
        rows = definition["providers"]
        assert len(rows) == count and len({row["key"] for row in rows}) == count
        for row in rows:
            assert row["key"].startswith(name + "-") or (name == "pose" and row["key"] in {"metrabs", "metrabs-cameralib"}) or (name == "design" and row["key"].startswith("waiting-"))
            result = plan(row["key"], out)
            native = result["native_provider"]
            assert result["route"] == "no-esm-recipe" and result["artifact"] is None
            assert native["automatic_acquisition"] is native["execution_verified"] is False
            assert native["files"] == row["files"] and native["selected_files"] == row["selected_files"]
            assert set(native["selected_files"]) <= native["files"].keys()
            assert all(len(blob) == 40 for blob in native["files"].values())
    for key in ("pose-actionmesh-v2", "vtuber-xr-animator", "vtuber-aituber-kit", "vtuber-persona-engine", "3d-video-astra", "3d-video-lygia", "design-stitch-skills", "design-react-bits", "design-superdesign", "game-hy-motion", "game-hunyuan-foley", "game-sleepy-character-lab", "game-conceptual-smooth-rigging", "game-dotta-experiments", "stewart-ros2-sim", "stewart-progressive-automations"):
        assert plan(key, out)["native_provider"]["selected_files"] == []
    for key in ("waiting-itshover", "3d-video-hunyuan3d21", "3d-video-gpu-pathtracer",
                "3d-video-custom-shader-material", "3d-video-ffmpeg"):
        assert plan(key, out)["native_provider"]["selected_files"] == []
    assert sum(row["repository"].casefold() == "pqoqubbw/icons" for row in json_structure().parse_toon(
        (BUILDER / "design-sources.toon").read_bytes())["providers"]) == 1
    design = json_structure().parse_toon((BUILDER / "design-sources.toon").read_bytes())["providers"]
    assert sum(row["repository"].casefold() == "leonxlnx/taste-skill" for row in design) == 1
    assert len({row["repository"].casefold() for row in design}) == len(design)
    for key, repository in (
        ("design-radix-primitives", "radix-ui/primitives"), ("design-react-dropzone", "react-dropzone/react-dropzone"),
        ("design-echarts", "apache/echarts"), ("design-cmdk", "dip/cmdk"),
        ("design-next-themes", "pacocoursey/next-themes"),
    ):
        native = plan(key, out)["native_provider"]
        assert native["repository"] == repository and native["selected_files"]
    assert "Independent candidate" in plan("design-next-themes", out)["native_provider"]["note"]
    assert plan("design-echarts", out)["native_provider"]["code_license"] == "Apache-2.0"
    assert all(row["repository"].casefold() not in {"motiondivision/motion", "juliangarnier/anime"} for row in design)
    assert plan("design-ui-ux-pro-max", out)["native_provider"]["repository"] == "nextlevelbuilder/ui-ux-pro-max-skill"
    for key in ("design-emil-motion", "design-no-slop-ui", "design-moodboard-first",
                "design-anthropic-frontend", "design-anti-slop-structure"):
        assert plan(key, out)["native_provider"]["selected_files"] == []
    for key in ("design-affectui", "design-hallmark", "design-impeccable", "design-ui-ux-pro-max"):
        assert plan(key, out)["native_provider"]["selected_files"]
    assert plan("design-anti-slop-structure", out)["native_provider"]["scope"] == "license-review-reference"
    games = json_structure().parse_toon((BUILDER / "game-sources.toon").read_bytes())["providers"]
    assert len({row["repository"].casefold() for row in games}) == len(games)
    assert plan("game-agent-sprite-forge", out)["native_provider"]["selected_files"] == ["shared/forge_pixelgrid.py"]
    assert plan("game-humanoit", out)["native_provider"]["code_license"] == "MIT"
    assert plan("game-bob", out)["native_provider"]["selected_files"] == ["src/math.rt"]
    city = plan("game-flyaroundbkk", out)["native_provider"]
    assert city["code_license"] == "MIT" and city["selected_files"] == ["js/data.js"]
    assert "CC BY-NC 4.0" in city["note"] and "ODbL 1.0" in city["note"]
    assert "not original unquantized coordinates" in city["note"]
    assert plan("game-conceptual-smooth-rigging", out)["native_provider"]["scope"] == "license-review-reference"
    assert all(row["repository"].casefold() != "xirtus/mapsynth" for row in games)  # already registered native provider
    assert "native_provider" not in plan("game-unknown", out)
    assert "native_provider" not in plan("metrabs-unknown", out)
    assert "native_provider" not in plan("waiting-unknown", out)
    assert "native_provider" not in plan("vtuber-unknown", out)
    assert all("blender-mcp" not in row["key"] for row in json_structure().parse_toon((BUILDER / "vtuber-sources.toon").read_bytes())["providers"])
    assert "img/" in plan("pose-gallery", out)["native_provider"]["note"]
    assert "auto-animate" not in {row["key"] for row in json_structure().parse_toon((BUILDER / "design-sources.toon").read_bytes())["providers"]}
    assert "noncommercial" in plan("metrabs", out)["native_provider"]["note"]
    actionmesh = plan("pose-actionmesh-v2", out)["native_provider"]
    assert actionmesh["repository"] == "facebookresearch/actionmeshv2"
    assert actionmesh["commit"] == "faa3d3c092b989f65af71afe911b18751c54abd8"
    assert actionmesh["scope"] == "reference-only"
    assert actionmesh["selected_logic"] == actionmesh["selected_files"] == []
    assert "FAIR-Noncommercial" in actionmesh["code_license"]
    assert "fair-noncommercial" in actionmesh["weights_license"]
    assert actionmesh["paper"] == "https://arxiv.org/abs/2612.29558"
    assert "native_provider" not in plan("pose-actionmesh-unknown", out)
    assert not out.exists()


def test_musa_product_reference_is_not_a_runtime(tmp_path):
    module = runpy.run_path(str(BUILDER / "build.py"))
    out = tmp_path / "not-built"
    plan = module["summoning_plan"]("musa", out)
    source = plan["native_provider"]
    assert plan["route"] == "no-esm-recipe" and plan["artifact"] is None
    assert source["project"] == "https://sigboost.audio/musa/"
    assert source["terms_url"] == "https://account.sigboost.audio/musa/terms"
    assert source["terms_revised"] == "2026-12-27"
    assert source["scope"] == "metadata-reference" and source["selected_files"] == []
    assert source["automatic_acquisition"] is source["execution_verified"] is False
    assert "commit" not in source and "repository" not in source
    assert not out.exists()


def test_curve398_license_review_plan_has_no_selected_source(tmp_path):
    module = runpy.run_path(str(BUILDER / "build.py"))
    out = tmp_path / "not-built"
    plan = module["summoning_plan"]("3d-video-curve398", out)
    native = plan["native_provider"]
    assert plan["route"] == "no-esm-recipe" and plan["artifact"] is None
    assert native["repository"] == "Adamdad/curve398_latent_diffusion"
    assert native["commit"] == "539f6ee8a6396c1b31b3b1fd8eb3f8904e7a7609"
    assert native["scope"] == "license-review-reference"
    assert native["code_license"].startswith("No license")
    assert native["selected_files"] == []
    assert native["automatic_acquisition"] is native["execution_verified"] is False
    assert "results/" not in " ".join(native["files"])
    assert not out.exists()


def test_character_animation_references_pin_gait_and_scenario_only(tmp_path):
    module = runpy.run_path(str(BUILDER / "build.py"))
    plan = module["summoning_plan"]
    out = tmp_path / "not-built"
    gait = plan("3d-video-gait-motion", out)
    scenario = plan("3d-video-scenario-blender", out)
    for result in (gait, scenario):
        assert result["route"] == "no-esm-recipe" and result["artifact"] is None
        native = result["native_provider"]
        assert native["automatic_acquisition"] is native["execution_verified"] is False
        assert native["stage"] == "animation"
        assert all(len(blob) == 40 for blob in native["files"].values())
    g = gait["native_provider"]
    assert g["repository"] == "na-bey/gait-motion"
    assert g["commit"] == "2f1475b6e930bafd5151a8ceb9dda7fef9072965"
    assert g["code_license"] == "MIT" and g["scope"] == "cpu-logic-candidate"
    assert g["selected_files"] == ["gait.py", "generate.py"]
    s = scenario["native_provider"]
    assert s["repository"] == "scenario-labs/blender-plugin"
    assert s["commit"] == "d3feaa9ce5daa463763e75dad1dc20a5d425c997"
    assert s["code_license"] == "GPL-3.0-or-later" and s["scope"] == "license-review-reference"
    assert s["selected_files"] == [] and "API key" in s["note"]
    assert not out.exists()


def test_speech_cpp_source_plan_pins_v0203_reference_without_models(tmp_path):
    from makimonolib.vendor_support import json_structure
    module = runpy.run_path(str(BUILDER / "build.py"))
    plan = module["summoning_plan"]
    out = tmp_path / "not-built"
    rows = json_structure().parse_toon((BUILDER / "speech-sources.toon").read_bytes())["providers"]
    assert [row["key"] for row in rows[:3]] == ["speech-speech-cpp", "speech-chimera", "speech-glassvoice"]
    rows = [row for row in rows if row.get("reference_kind") != "product"]
    assert len(rows) == 18 and len({row["repository"].casefold() for row in rows}) == 18
    result = plan("speech-speech-cpp", out)
    native = result["native_provider"]
    assert result["route"] == "no-esm-recipe" and result["artifact"] is None
    assert native["automatic_acquisition"] is native["execution_verified"] is False
    assert native["repository"] == "nyosegawa/speech.cpp"
    assert native["commit"] == "5397d2bc8bd61063ac279468cf1a88ce381746e6"  # tag v0.20.3
    assert native["code_license"].startswith("MIT") and "Apache-2.0" in native["note"]
    assert native["scope"] == "reference-only" and native["selected_files"] == []
    assert native["files"] == rows[0]["files"] and len(native["selected_logic"]) == 4
    assert all(len(blob) == 40 for blob in native["files"].values())
    for row in rows[3:]:
        selected = plan(row["key"], out)["native_provider"]
        assert selected["automatic_acquisition"] is selected["execution_verified"] is False
        assert selected["files"] == row["files"] and selected["selected_files"] == row["selected_files"]
        assert len(selected["commit"]) == 40 and all(len(blob) == 40 for blob in selected["files"].values())
        assert set(selected["selected_files"]) <= selected["files"].keys()
    for key in ("speech-openwakeword", "speech-llama-macos", "speech-chatterbox", "speech-piper", "speech-fish-speech", "speech-reachy-mini-conversation"):
        assert plan(key, out)["native_provider"]["selected_files"] == []
    assert "known mismatch" in plan("speech-moshi", out)["native_provider"]["verification"]
    assert all(row["repository"].casefold() != "hexgrad/kokoro" for row in rows)  # existing game source
    assert "native_provider" not in plan("speech-unknown", out)
    assert not out.exists()



def test_speech_product_references_stay_out_of_runnable_voice_catalogue(tmp_path):
    from makimono import speech_voice_catalogue
    from makimonolib.vendor_support import json_structure

    module = runpy.run_path(str(BUILDER / "build.py"))
    rows = json_structure().parse_toon((BUILDER / "speech-sources.toon").read_bytes())["providers"]
    products = [row for row in rows if row.get("reference_kind") == "product"]
    capabilities = {
        "speech-voicevox": ("documented", "documented"),
        "speech-aquestalk": ("documented", "unconfirmed"),
        "speech-voiceroid": ("documented", "unconfirmed"),
        "speech-ai-voice": ("documented", "unconfirmed"),
        "speech-coeiroink": ("documented", "conditional-editing"),
        "speech-openutau": ("unconfirmed", "documented"),
        "speech-synthesizer-v": ("unconfirmed", "documented"),
    }
    assert len(rows) == 25 and len(products) == len(capabilities)
    assert {row["key"] for row in products} == capabilities.keys()
    before = speech_voice_catalogue()
    out = tmp_path / "not-built"
    for row in products:
        key = row["key"]
        result = module["summoning_plan"](key, out)
        native = result["native_provider"]
        assert result["route"] == "no-esm-recipe" and result["artifact"] is None
        assert native["automatic_acquisition"] is native["execution_verified"] is False
        assert native["scope"] == "metadata-reference"
        assert native["selected_logic"] == native["selected_files"] == []
        assert native["handoff"] == "user-exported-wav-only"
        assert (native["speech"], native["singing"]) == capabilities[key]
        assert not {"repository", "commit", "files"} & native.keys()
        assert native["reviewed_on"] == "2027-01-01"
        assert all(native[field] == row[field] for field in row if field != "key")
        assert key not in module["ADOPTED"]
        with pytest.raises(SystemExit) as error:
            module["main"]([key, str(out)])
        assert error.value.code == 2
    yukkuri = module["summoning_plan"]("speech-aquestalk", out)["native_provider"]
    assert "https://touhou-project.news/guideline/" in yukkuri["official_sources"]
    assert "Touhou permission" in yukkuri["note"]
    assert speech_voice_catalogue() == before and not out.exists()


def test_speech_product_reference_rejects_source_and_execution_claims(tmp_path, monkeypatch):
    from makimonolib.vendor_support import json_structure

    module = runpy.run_path(str(BUILDER / "build.py"))
    codec = json_structure()
    catalog = codec.parse_toon((BUILDER / "speech-sources.toon").read_bytes())
    row = next(row for row in catalog["providers"] if row["key"] == "speech-voicevox")
    reference = module["_source_provider"]
    monkeypatch.setitem(reference.__globals__, "HERE", tmp_path)
    path = tmp_path / "speech-sources.toon"
    out = tmp_path / "not-built"
    for extra in (
        {"repository": "owner/repo", "commit": "0" * 40},
        {"reference_kind": "invented", "repository": "owner/repo", "commit": "0" * 40, "files": {}},
        {"files": {"voice.wav": "0" * 40}}, {"selected_files": ["voice.wav"]},
        {"automatic_acquisition": True}, {"execution_verified": True},
        {"scope": "cpu-logic-candidate"}, {"selected_logic": ["render a song"]},
        {"project": "file:///private"}, {"terms_url": "http://example.com/terms"},
        {"reviewed_on": "2027-13-99"}, {"speech": True}, {"singing": "installed"},
        {"handoff": "remote-service"}, {"official_sources": "https://example.com"},
    ):
        invalid = {**catalog, "providers": [{**row, **extra}]}
        path.write_text(codec.dump_toon(invalid), encoding="utf-8")
        with pytest.raises(ValueError):
            module["summoning_plan"](row["key"], out)
    assert not out.exists()


def test_physical_voice_source_plans_keep_geometry_and_localized_provenance_separate(tmp_path):
    from makimonolib.vendor_support import json_structure
    plan = runpy.run_path(str(BUILDER / "build.py"))["summoning_plan"]
    out = tmp_path / "not-built"
    rows = {row["key"]: row for row in json_structure().parse_toon((BUILDER / "speech-sources.toon").read_bytes())["providers"]}
    for key, repository, commit in (
        ("speech-chimera", "jamesondh/chimera-vocal-synth", "4d240556b64a1de71221f9c7b78bd87920c95d66"),
        ("speech-glassvoice", "nicholaslocascio/glassvoice", "02ca0f3051e897881cd72a7a9d0bf78f03f1c459"),
    ):
        result = plan(key, out)
        native = result["native_provider"]
        assert result["route"] == "no-esm-recipe" and result["artifact"] is None
        assert native["automatic_acquisition"] is native["execution_verified"] is False
        assert native["repository"] == repository and native["commit"] == commit
        assert native["code_license"].startswith("MIT") and native["scope"] == "cpu-logic-candidate"
        assert native["files"] == rows[key]["files"]
        assert set(native["selected_files"]) <= native["files"].keys()
        assert all(len(blob) == 40 for blob in native["files"].values())
        assert all(path.endswith((".rs", ".ts")) for path in native["selected_files"])
    assert rows["speech-chimera"]["files"]["src/show/tele.ts"] == "64762bb640e8e4f51a815b671f4f43fd07eab704"
    assert rows["speech-glassvoice"]["project"] != rows["speech-glassvoice"]["localized_demo"]
    assert rows["speech-glassvoice"]["localized_demo"] == "https://glassvoice-ja.namabeer.workers.dev/"
    assert rows["speech-glassvoice"]["localized_source_verified"] is False
    assert not out.exists()

def test_summoning_plan_is_read_only_and_budgeted(tmp_path):
    module = runpy.run_path(str(BUILDER / "build.py"))
    plan = module["summoning_plan"]
    out = tmp_path / "not-built"
    kwargs = {"max_bytes": 200, "max_joules": 10, "estimated_joules": 10,
              "estimate_basis": "hypothetical 20 W for 0.5 s, warm CPU"}
    missing = plan("three", out, **kwargs)
    assert missing["decision"] == "review" and missing["artifact"] is None
    assert not out.exists()
    assert plan("instantmesh", out)["decision"] == "no-standalone-esm"
    assert plan("matsynth", out)["route"] == "no-esm-recipe"
    assert plan("matsynth", out)["decision"] == "no-standalone-esm"
    latest = plan("matsynth", out)["native_provider"]["latest_reference"]
    assert latest["former_name"] == "Matsynth" and latest["execution_verified"] is False
    assert latest["cli"] == "src/bin/mapsynth.rs" and latest["code_license"] == "MPL-2.0"
    assert all(len(blob) == 40 for blob in latest["files"].values())
    auto = plan("autohuman", out)
    assert auto["route"] == "no-esm-recipe" and auto["artifact"] is None
    native = auto["native_provider"]
    assert native["repository"] == "yxuhan/AutoHuman"
    assert native["code_license"] == "GPL-3.0" and native["scope"] == "reference-only"
    assert native["files"][native["cli"]] == "45fdd3065dceadb26a82af9168260460e371bfbc"
    assert native["profiles"]["standard"]["minimum_vram_gb"] == 24
    assert native["profiles"]["low_vram"]["minimum_vram_gb"] == 11
    assert native["profiles"]["low_vram"]["qwen"] == "external API"
    assert native["automatic_acquisition"] is native["execution_verified"] is False
    assert not out.exists()
    physfauna = plan("physfauna", out)
    assert physfauna["route"] == "no-esm-recipe"
    assert physfauna["decision"] == "no-standalone-esm"
    assert physfauna["artifact"] is None
    native = physfauna["native_provider"]
    assert native["repository"] == "yoharol/PhysFauna"
    assert native["commit"] == "b2acc425c0f2922438a549541f4c539c6b702936"
    assert native["code_license"] == "MIT"
    assert native["weights_license"] == native["dataset_license"] == "CC-BY-NC-SA-4.0"
    assert native["geometry"] == "physfauna.kinematics.fk_17pts"
    assert "keypoints_to_3d" in native["exports"] and "video_to_3d" in native["exports"]
    assert native["files"][native["cli"]] == "abec7ec9d2bc9e171bf474581690a76929fa0d4b"
    assert native["automatic_acquisition"] is False
    for name, repository, commit, license, entry, blob in (
        ("matsynth", "xirtus/Mapsynth", "43de6b6ff9ce85756360b4a750c2d28e41ec39f0", "MPL-2.0",
         "src/bin/matsynth.rs", "6cdfd778459b144aef1a11f15f1241412c198e91"),
        ("instantmesh", "TencentARC/InstantMesh", "08822c52fdc399b93ea00e4fa9e596344ed52ccc", "Apache-2.0",
         "run.py", "1454253e1cdc382225b98b6282d31de3151750e5"),
        ("make-it-animatable", "jasongzy/Make-It-Animatable", "edbe5b8ddda1cc4b45e54b8ccf383a264591de29",
         "MIT", "app.py", "3db1c1bdbcf849bc9501c9aca45217e56874859d"),
        ("make-it-animatable-v2", "jasongzy/Make-It-Animatable", "10d2f2a05452f44c9e757745e4311090810d0d55",
         "MIT", "app_v2.py", "dc0b61a4f22f6bb5ecf93ccd2a01a99365d1750a"),
    ):
        row = plan(name, out)
        assert row["route"] == "no-esm-recipe" and row["artifact"] is None
        native = row["native_provider"]
        assert (native["repository"], native["commit"], native["code_license"], native["cli"]) == (
            repository, commit, license, entry)
        assert native["files"][entry] == blob and native["automatic_acquisition"] is False
        assert all(len(value) == 40 for value in native["files"].values())
    quadrupeds = ('opencat', 'stanford-doggo', 'mini-pupper', 'spotmicro', 'open-quadruped', 'mjbots-quad', 'cheetah-software', 'champ', 'spot-sdk', 'go2-ros2-sdk', 'unitree-mujoco', 'spot-mini-mini', 'rex-gym', 'walk-these-ways', 'extreme-parkour', 'rl-sar')
    for name in quadrupeds:
        row = plan(name, out)
        assert row["route"] == "no-esm-recipe" and row["artifact"] is None
        native = row["native_provider"]
        assert len(native["commit"]) == 40 and len(native["files"]) >= 2
        assert all(len(blob) == 40 for blob in native["files"].values())
        assert native["automatic_acquisition"] is native["execution_verified"] is False
        assert native["scope"] in {"hardware-reference", "reference-only", "simulation-candidate"}
    assert plan("spot-sdk", out)["native_provider"]["scope"] == "reference-only"
    assert plan("extreme-parkour", out)["native_provider"]["code_license"] == "CC-BY-NC-4.0"
    assert plan("unitree-mujoco", out)["native_provider"]["files"]["unitree_robots/go2/scene.xml"] == "e7ad5402a9e45fbfa04ca245f3a7ab8843995b47"
    assert not out.exists()
    assert "native_provider" not in plan("../unknown", out)
    assert plan("../unknown", out)["route"] == "no-esm-recipe"
    assert plan("onnxruntime-web", out)["route"] == "asset-only"
    assert plan("sculta", out)["route"] == "esm-plus-assets"
    assert plan("archify-viewer", out)["route"] == "esm"
    assert plan("archify-svg", out)["route"] == "esm"
    assert plan("archify", out)["route"] == "esm-job-only"
    assert plan("formframe", out)["route"] == "esm-job-only"
    for name in ("mediabunny", "jimp", "tone-midi", "osmd", "gifenc", "crunch-glass", "rapier"):
        media = plan(name, out, max_bytes=2_000_000, max_joules=10)
        assert media["route"] == "esm" and media["artifact"] is None
        assert set(media["reasons"]) == {"receipt-unavailable", "energy-estimate-unavailable"}
    assert not out.exists()
    out.mkdir()
    receipt = out / "three.build.json"
    record = {"schema": "makimono-three-build/1",
              "bundle": {"bytes": 200, "gzip_bytes": 70, "sha256": "a" * 64},
              "original": {"bytes": 9000, "gzip_bytes": 1000, "sha256": "b" * 64}}
    receipt.write_text(json.dumps(record))
    within = plan("three", out, **kwargs)
    assert within["decision"] == "within-budget"
    assert within["artifact"] == {"receipt": receipt.name, "raw_bytes": 200, "gzip_bytes": 70}
    assert "energy-estimate-unavailable" in plan("three", out, max_bytes=200, max_joules=10)["reasons"]
    over = plan("three", out, **{**kwargs, "max_bytes": 199, "max_joules": 9})
    assert over["decision"] == "review"
    assert set(over["reasons"]) == {"byte-budget-exceeded", "energy-budget-exceeded"}
    assert plan("three", out, **{**kwargs, "max_joules": None})["decision"] == "review"
    for bad in ({"estimated_joules": float("nan"), "estimate_basis": "x"},
                {"estimated_joules": -1, "estimate_basis": "x"}, {"estimated_joules": 1},
                {"max_joules": float("inf")}, {"max_bytes": -1}):
        with pytest.raises(ValueError):
            plan("three", out, **bad)
    for bad in ({"schema": "wrong"}, {"bundle": {**record["bundle"], "bytes": -1}},
                {"bundle": {**record["bundle"], "sha256": "bad"}}):
        receipt.write_text(json.dumps({**record, **bad}))
        with pytest.raises(ValueError):
            plan("three", out)
    assert list(out.iterdir()) == [receipt]


def test_summoning_plan_receipt_variants(tmp_path):
    plan = runpy.run_path(str(BUILDER / "build.py"))["summoning_plan"]
    row = {"bytes": 300, "gzip_bytes": 100, "sha256": "a" * 64}
    for name, stem, schema, key in (
        ("tone", "tone-studio", "pswb-audio-build/1", "subset"),
        ("shiki", "shiki", "makimono-shiki-build/1", "bundle"),
        ("webgpu", "webgpu", "makimono-webgpu-build/1", "module"),
        ("sculta", "sculta", "makimono-sculta-build/1", "module"),
    ):
        (tmp_path / f"{stem}.build.json").write_text(json.dumps({"schema": schema, key: row}))
        result = plan(name, tmp_path, max_bytes=300, max_joules=1, estimated_joules=1, estimate_basis="scenario")
        assert result["artifact"]["raw_bytes"] == 300
        assert result["decision"] == ("review" if name == "sculta" else "within-budget")
    (tmp_path / "duckdb-eh.build.json").write_text(json.dumps({
        "schema": "makimono-duckdb-eh-build/1",
        "files": {"worker": row, "wasm": {"bytes": 200, "sha256": "b" * 64}},
    }))
    result = plan("duckdb-eh", tmp_path)
    assert result["decision"] == "no-standalone-esm"
    assert result["artifact"]["raw_bytes"] == 500 and result["artifact"]["gzip_bytes"] is None


def test_summoning_plan_cli_does_not_build(tmp_path, capsys):
    main = runpy.run_path(str(BUILDER / "build.py"))["main"]
    missing = tmp_path / "missing"
    main(["instantmesh", str(missing), "--plan"])
    assert json.loads(capsys.readouterr().out)["route"] == "no-esm-recipe"
    assert not missing.exists()
    for args in (["three", str(missing), "--max-joules", "5"],
                 ["three", str(missing), "--plan", "--adopt-tool", "missing"],
                 ["three", str(missing), "--plan", "--estimated-joules", "nan", "--estimate-basis", "x"],
                 ["instantmesh", str(missing)]):
        with pytest.raises(SystemExit) as exc:
            main(args)
        assert exc.value.code == 2
    assert not missing.exists()


@pytest.mark.parametrize("name", ["exceljs", "plotly", "mermaid", "3dmol", "fflate", "wavesurfer", "temml", "flechette", "numpy-ts",
                                  "pixelsprite", "aseprite", "formframe", "archify", "archify-svg", "archify-viewer",
                                  "mediabunny", "jimp", "tone-midi", "osmd", "gifenc", "qoi", "qr", "kana-power-number", "kana-power-single", "crunch-glass", "kome-tts", "mame-tts", "hand-landmarker", "pose-landmarker",
                                  "threadfit-patterns", "threadfit-cut", "humanoit-mesh", "press-codecs",
                                  "gnm-sec5", "gnm-sec3",
                                  "transformers", "onnxruntime-web", "duckdb", "duckdb-eh",
                                  "cinetic", "canvas-confetti", "animate-css", "curtainsjs", "auto-animate",
                                  "three", "three-webgpu", "cvat-canvas", "anime", "lottie", "roughjs", "motion", "paperkit-2d", "paper-motion", "p2l", "recast", "rapier", "sculta",
                                  *RECORDINGS, *STAMPS])
def test_adopted_receipt_contract(name, tmp_path):
    module = runpy.run_path(str(BUILDER / "build.py"))
    provider = module["ADOPTED"][name]
    select = module["adopted_sources"]
    rows = [
        {"name": key, **module["file_origin"](provider, key), "path": path, "destination": destination}
        for key, (path, destination) in provider["files"].items()   # a file may name its own origin (a license)
    ]
    assert set(select(name, {"schema": "js-adopt/1", "files": rows})) == set(provider["files"])
    for bad in (rows[:1], rows + rows[:1], [{**rows[0], "destination": "wrong.js"}, rows[1]],
                [{**rows[0], **{key: "changed" for key in provider["origin"]}}, rows[1]]):
        with pytest.raises(ValueError):
            select(name, {"schema": "js-adopt/1", "files": bad})
    if "git_blobs" in provider:
        sources = select(name, {"schema": "js-adopt/1", "files": rows})
        for row in rows:
            path = tmp_path / row["destination"]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"changed")
        with pytest.raises(ValueError, match="original Git blob mismatch"):
            module["verify_original_blobs"](name, tmp_path, sources)


@pytest.mark.parametrize("name,weights", [("hand-landmarker", "hand_landmarker.task"),
                                           ("pose-landmarker", "pose_landmarker_lite.task")])
def test_landmarker_pins_its_weights_and_sends_no_metrics(name, weights, tmp_path):
    module = runpy.run_path(str(BUILDER / "build.py"))
    provider = module["ADOPTED"][name]
    assert set(provider["files"]) == set(provider["git_blobs"]) and provider["origin"]["version"] == "0.10.35"
    (url, size, sha256), = provider["models"].values()
    assert url.startswith("https://storage.googleapis.com/mediapipe-models/") and "/latest/" not in url and len(sha256) == 64
    # a changed weight file never reaches the folder
    root = tmp_path / "adopt"
    rows = []
    for key, (path, destination) in provider["files"].items():
        file = root / destination
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(key.encode())
        rows.append({"name": key, **module["file_origin"](provider, key), "path": path, "destination": destination})
    (root / "js.lock.json").write_text(json.dumps({"schema": "js-adopt/1", "files": rows}), encoding="utf-8")
    (root / f"assets/{name}" / weights).write_bytes(b"other weights")
    from unittest.mock import patch
    build = module["build_adopted"]
    with patch.object(build.__globals__["_cli"], "run_command"), patch.dict(build.__globals__, verify_original_blobs=lambda *_: None):
        with pytest.raises(ValueError, match="model differs from its pin"):
            build(name, tmp_path / "out", root, tmp_path / "adopt.py")
    assert not (tmp_path / "out" / name / weights).exists()


# ✋ The provider's own test pictures (one raised thumb, one raised index finger), pinned by the hashes its repository declares. Test input only.
HANDS = {"thumb_up.jpg": "5d673c081ab13b8a1812269ff57047066f9c33c07db5f4178089e8cb3fdc0291",
         "pointing_up.jpg": "ecf8ca2611d08fa25948a4fc10710af9120e88243a54da6356bacea17ff3e36e"}


def test_hand_landmarker_browser(tmp_path, observe_module, locked_browser_modules):
    """✋ The detector runs in Chromium from the delivered folder alone: every other address is refused and would fail the test. It finds the raised finger of each
    picture, and no hand where there is none."""
    tool = os.environ.get("MAKIMONO_JS_ADOPT")
    if not tool:
        pytest.skip("real npm asset lane not requested")
    builder = runpy.run_path(str(BUILDER / "build.py"))
    output, adopt = tmp_path / "site", tmp_path / "adopt"
    builder["prepare_adopted"]("hand-landmarker", adopt, tool)
    built = builder["build_adopted"]("hand-landmarker", output, adopt, tool)
    bundle = (output / "hand-landmarker/vision_bundle.mjs").read_text(encoding="utf-8")
    assert not re.search(r"https?://|sendBeacon|setInterval", bundle)   # no address of its own, and nothing on a timer
    for name, sha256 in HANDS.items():
        prepare_model_file(f"https://storage.googleapis.com/mediapipe-assets/{name}", output / name, sha256=sha256)
    source = entry_module({"./hand-landmarker/vision_bundle.mjs": ("HandLandmarker",)}, """
const at = name => new URL("./hand-landmarker/" + name, location.href).href;
const picture = async name => createImageBitmap(await (await fetch("./" + name)).blob());
try {
    const begun = performance.now();
    const found = await HandLandmarker.createFromOptions({wasmLoaderPath: at("vision_wasm_internal.js"), wasmBinaryPath: at("vision_wasm_internal.wasm")},
        {baseOptions: {modelAssetPath: at("hand_landmarker.task"), delegate: "CPU"}, runningMode: "VIDEO", numHands: 2});
    const ready = performance.now() - begun, hands = {}, took = [];
    let time = 0;
    for (const name of input.pictures) {
        const image = await picture(name);
        for (let n = 0; n < 5; n++) { const from = performance.now(); hands[name] = found.detectForVideo(image, time += 33); took.push(performance.now() - from); }
        for (let n = 0; n < 5; n++) found.detectForVideo(new ImageData(320, 320), time += 33);
    }
    const nothing = found.detectForVideo(new ImageData(320, 320), time += 33).landmarks.length;
    found.close();
    window.receipt = {nothing, ready_ms: Math.round(ready), detect_ms: Math.round(took.sort((a, b) => a - b)[took.length >> 1]), isolated: crossOriginIsolated,
        hands: Object.fromEntries(Object.entries(hands).map(([name, {landmarks, handedness}]) => [name, {count: landmarks.length, sure: handedness[0]?.[0].score, points: landmarks[0]?.map(({x, y}) => [x, y])}]))};
} catch (error) { window.receipt = {error: String(error?.message ?? error)}; }
""", data={"pictures": list(HANDS)})
    cases = observe_module(output, (*HANDS, *("hand-landmarker/" + name for name in built["files"])), source, "<main>hand</main>", software_gl=True)
    for row in cases:
        assert "error" not in row, row
        assert row["nothing"] == 0
        for name, tip in (("thumb_up.jpg", 4), ("pointing_up.jpg", 8)):
            hand = row["hands"][name]
            assert hand["count"] == 1 and len(hand["points"]) == 21 and hand["sure"] > .7
            assert min(range(21), key=lambda n: hand["points"][n][1]) == tip   # the finger that is up is the highest point
            assert all(0 <= value <= 1 for point in hand["points"] for value in point)
    evidence = ROOT / "test-results/browser-modules/hand-landmarker"
    evidence.mkdir(parents=True, exist_ok=True)
    (evidence / "browser.json").write_text(json.dumps({
        "schema": "makimono-hand-landmarker-browser/1", "external_requests": 0, "files": built["files"],
        "cases": [{key: row[key] for key in ("theme", "width", "ready_ms", "detect_ms")} for row in cases]}, indent=2) + "\n", encoding="utf-8")


# 🧍 The provider's own test picture of a person, pinned by the hash measured from its bucket object. Test input only.
POSE_PICTURE = ("pose.jpg", "c8a830ed683c0276d713dd5aeda28f415f10cd6291972084a40d0d8b934ed62b")


def test_pose_landmarker_browser(tmp_path, observe_module, locked_browser_modules):
    """🧍 The detector runs in Chromium from the delivered folder alone: every other address is refused and would fail the test. It finds the
    33 body points of the picture, and no body where there is none."""
    tool = os.environ.get("MAKIMONO_JS_ADOPT")
    if not tool:
        pytest.skip("real npm asset lane not requested")
    builder = runpy.run_path(str(BUILDER / "build.py"))
    output, adopt = tmp_path / "site", tmp_path / "adopt"
    builder["prepare_adopted"]("pose-landmarker", adopt, tool)
    built = builder["build_adopted"]("pose-landmarker", output, adopt, tool)
    bundle = (output / "pose-landmarker/vision_bundle.mjs").read_text(encoding="utf-8")
    assert not re.search(r"https?://|sendBeacon|setInterval", bundle)   # no address of its own, and nothing on a timer
    name, sha256 = POSE_PICTURE
    prepare_model_file(f"https://storage.googleapis.com/mediapipe-assets/{name}", output / name, sha256=sha256)
    source = entry_module({"./pose-landmarker/vision_bundle.mjs": ("PoseLandmarker",)}, """
const at = name => new URL("./pose-landmarker/" + name, location.href).href;
const picture = async name => createImageBitmap(await (await fetch("./" + name)).blob());
try {
    const begun = performance.now();
    const found = await PoseLandmarker.createFromOptions({wasmLoaderPath: at("vision_wasm_internal.js"), wasmBinaryPath: at("vision_wasm_internal.wasm")},
        {baseOptions: {modelAssetPath: at("pose_landmarker_lite.task"), delegate: "CPU"}, runningMode: "VIDEO", numPoses: 1});
    const ready = performance.now() - begun, took = [];
    let time = 0, body = null;
    const image = await picture(input.picture);
    for (let n = 0; n < 5; n++) { const from = performance.now(); body = found.detectForVideo(image, time += 33); took.push(performance.now() - from); }
    for (let n = 0; n < 5; n++) found.detectForVideo(new ImageData(320, 320), time += 33);
    const nothing = found.detectForVideo(new ImageData(320, 320), time += 33).landmarks.length;
    found.close();
    window.receipt = {nothing, ready_ms: Math.round(ready), detect_ms: Math.round(took.sort((a, b) => a - b)[took.length >> 1]), isolated: crossOriginIsolated,
        count: body.landmarks.length, world: body.worldLandmarks[0]?.length,
        points: body.landmarks[0]?.map(({x, y, visibility}) => [x, y, visibility])};
} catch (error) { window.receipt = {error: String(error?.message ?? error)}; }
""", data={"picture": name})
    cases = observe_module(output, (name, *("pose-landmarker/" + file for file in built["files"])), source, "<main>pose</main>", software_gl=True)
    for row in cases:
        assert "error" not in row, row
        assert row["nothing"] == 0 and row["count"] == 1 and row["world"] == 33 and len(row["points"]) == 33
        assert all(0 <= value <= 1 for point in row["points"] for value in point[:2])
        assert row["points"][0][1] < row["points"][11][1] < row["points"][23][1]   # nose above shoulder above hip
    evidence = ROOT / "test-results/browser-modules/pose-landmarker"
    evidence.mkdir(parents=True, exist_ok=True)
    (evidence / "browser.json").write_text(json.dumps({
        "schema": "makimono-pose-landmarker-browser/1", "external_requests": 0, "files": built["files"],
        "cases": [{key: row[key] for key in ("theme", "width", "ready_ms", "detect_ms")} for row in cases]}, indent=2) + "\n", encoding="utf-8")


def test_kana_single_preserves_only_the_independent_image_sdk(tmp_path):
    module = runpy.run_path(str(BUILDER / "build.py"))
    single = module["ADOPTED"]["kana-power-single"]
    number = module["ADOPTED"]["kana-power-number"]
    assert single["folder"] and single["output"] == "kana-power-single"
    assert set(single["files"]) == set(single["git_blobs"])
    assert len(single["files"]) == 15
    paths = {path for path, _ in single["files"].values()}
    assert {path for path in paths if path.endswith(".kpc")} == {
        "models/packed/single/power_ascii.kpc",
        "models/packed/single/fold5.kpc",
        "models/packed/single/hi_5.kpc",
    }
    assert {"LICENSE.txt", "NOTICE.txt", "web/conv.wasm", "web/single.json",
            "web/worker.js", "sdk/single.js"} <= paths
    assert all(not path.startswith(("data/", "tests/", "benchmarks/")) for path in paths)
    assert single["files"]["kana-power-single"][1] == "assets/kana-power-single/single.js"
    assert single["notices"] == ("kana-power-single-notice",)
    assert number["output"] == "kana-power-number.mjs" and number["exports"] == ("readLatin",)
    assert set(number["files"]).isdisjoint(single["files"])


@pytest.mark.parametrize("name,command,license_id", [
    ("mediabunny", "add-npm", "MPL-2.0"),
    ("jimp", "add-npm", "MIT"),
    ("tone-midi", "add-npm", "MIT"),
    ("osmd", "add-npm", "BSD-3-Clause"),
    ("gifenc", "add", "MIT"),
    ("qoi", "add", "MIT"),
    ("kana-power-number", "add", "Apache-2.0"),
    ("kana-power-single", "add", "Apache-2.0"),
    ("crunch-glass", "add", "MIT"),
    ("kome-tts", "add", "Apache-2.0"),
    ("mame-tts", "add", "Apache-2.0"),
    ("hand-landmarker", "add-npm", "Apache-2.0"),
    ("pose-landmarker", "add-npm", "Apache-2.0"),
    ("threadfit-patterns", "add", "MIT"),
    ("threadfit-cut", "add", "MIT"),
    ("humanoit-mesh", "add", "MIT"),
    ("press-codecs", "add", "MIT"),
    ("gnm-sec5", "add", "Apache-2.0"),
    ("gnm-sec3", "add", "Apache-2.0"),
    ("exceljs", "add-npm", "MIT"),
    ("plotly", "add", "MIT"),
    ("pixelsprite", "add", "Apache-2.0"), ("aseprite", "add", "MIT"),
    ("archify-viewer", "add", "Apache-2.0"), ("archify-svg", "add", "Apache-2.0"), ("archify", "add", "Apache-2.0"), ("formframe", "add", "AGPL-3.0-or-later"),
    ("mermaid", "add-npm", "MIT"),
    ("3dmol", "add-npm", "BSD-3-Clause"),
    ("fflate", "add-npm", "MIT"),
    ("wavesurfer", "add-npm", "BSD-3-Clause"),
    ("cinetic", "add", "MIT"), ("canvas-confetti", "add", "ISC"), ("animate-css", "add", "MIT"),
    ("curtainsjs", "add", "MIT"), ("auto-animate", "add", "MIT"),
    ("three", "add", "MIT"), ("three-webgpu", "add", "MIT"), ("cvat-canvas", "add", "MIT"),
    ("anime", "add", "MIT"), ("lottie", "add", "MIT"),
    ("roughjs", "add-npm", "MIT"), ("motion", "add-npm", "MIT"),
    ("paperkit-2d", "add", "MIT"), ("paper-motion", "add", "MIT"), ("p2l", "add", "MIT"), ("sculta", "add", "GPL-3.0-or-later"),
    ("temml", "add-npm", "MIT"),
    ("flechette", "add-npm", "BSD-3-Clause"),
    ("numpy-ts", "add-npm", "MIT"),
    ("transformers", "add-npm", "Apache-2.0"),
    ("rapier", "add-npm", "Apache-2.0"),
    ("onnxruntime-web", "add-npm", "MIT"),
    ("duckdb", "add-npm", "MIT"),
    ("duckdb-eh", "add-npm", "MIT"),
    *((folder, "add", "CC-BY-3.0") for folder in RECORDINGS),
    *((folder, "add", licence) for folder, licence in STAMPS.items()),
])
def test_prepare_adopted_uses_declared_paths_and_canonical_provider(name, command, license_id, tmp_path):
    from unittest.mock import patch
    module = runpy.run_path(str(BUILDER / "build.py"))
    prepare = module["prepare_adopted"]
    provider = module["ADOPTED"][name]
    root = tmp_path / "moved 日本語"
    tool = tmp_path / "adopt.py"
    weights = []
    with patch.object(prepare.__globals__["_cli"], "run_command") as run, \
         patch.dict(prepare.__globals__, _prepare_model=lambda: lambda url, dest, **pin: weights.append((url, dest, pin))):
        prepare(name, root, tool)
    assert weights == [(url, root.resolve() / "assets" / name / kept, {"sha256": sha256, "size": size})
                       for kept, (url, size, sha256) in provider.get("models", {}).items()]
    assert run.call_count == len(provider["files"])
    for call, (key, (source, destination)) in zip(run.call_args_list, provider["files"].items(), strict=True):
        target = Path(destination)
        origin = module["file_origin"](provider, key)
        # 🦆 The engines' npm tarballs carry no license file: that one file is adopted from the release's commit.
        own = key in provider.get("origins", {})
        assert own == (origin is not provider["origin"]) and (not own or key == name + "-license")
        command = "add" if own else command
        identity = (origin["package"], origin["version"]) if command == "add-npm" else (origin["repository"], origin["ref"])
        rename = ("--as", target.name) if command == "add-npm" else ()
        assert origin["license"] == license_id
        assert call.args[0].argv == (
            sys.executable, "-S", str(tool.resolve()), "--root", str(root.resolve()),
            command, *identity, source, "--name", key, *rename,
            *(("--npm-cache-provider", str(ROOT / "makimonolib/_cacherecycle.py")) if command == "add-npm" else ()),
            "--dest", target.parent.as_posix(), "--license", license_id,
            *(("--allow-license",) if origin.get("license_reviewed") else ()))   # 🎸 CC-BY 3.0: reviewed, so allowed
        assert call.kwargs == {"cwd": root.resolve(), "timeout": 180, "check": True, "max_output_bytes": 4_000_000}



@pytest.mark.parametrize(("status", "diagnostic", "expected"), [
    (2, "error: download failed: HTTP 503\n", "error: download failed: HTTP 503"),
    (2, "error: download failed: HTTP 404\r\n", "error: download failed: HTTP 404"),
    (2, "error: download failed: byte limit exceeded\n", "error: download failed: byte limit exceeded"),
    (2, "error: download failed: total deadline exceeded\n", "error: download failed: total deadline exceeded"),
    (2, "error: download failed: incomplete response\n", "error: download failed: incomplete response"),
    (2, "error: download failed: HTTP 503\nhttps://example.invalid/?secret=x\n", None),
    (2, "error: download failed: HTTP 503 https://example.invalid\n", None),
    (2, "error: download failed: HTTP 503", None),
    (2, "error: download failed, exceeded byte limit or total deadline\n", None),
    (1, "error: download failed: HTTP 503\n", None),
])
def test_prepare_adopted_relays_only_safe_download_diagnostic(status, diagnostic, expected, tmp_path, capsys):
    import subprocess
    module = runpy.run_path(str(BUILDER / "build.py"))
    tool = tmp_path / "adopt.py"
    tool.write_text(f"import sys\nsys.stderr.write({diagnostic!r})\nsys.exit({status})\n", encoding="utf-8")
    with pytest.raises(subprocess.CalledProcessError) as error:
        module["prepare_adopted"]("plotly", tmp_path / "adopt", tool)
    assert error.value.returncode == status
    assert capsys.readouterr().err == (expected or
        "error: JS adoption subprocess failed without a recognized download diagnostic") + "\n"
    assert not list((tmp_path / "adopt").iterdir())


def test_recast_adoption_uses_pinned_upstream_members(tmp_path):
    """Mixed npm origins are not inferred from a local package resolver."""
    from unittest.mock import patch
    module = runpy.run_path(str(BUILDER / "build.py"))
    provider = module["ADOPTED"]["recast"]
    prepare = module["prepare_adopted"]
    with patch.object(prepare.__globals__["_cli"], "run_command") as run:
        prepare("recast", tmp_path / "recast", tmp_path / "adopt.py")
    expected = [
        ("core", "dist/index.mjs"), ("core", "LICENSE"),
        ("generators", "dist/index.mjs"), ("generators", "LICENSE"),
        ("wasm", "dist/recast-navigation.wasm-compat.js"), ("wasm", "LICENSE"),
    ]
    assert run.call_count == len(expected)
    for call, (package, member) in zip(run.call_args_list, expected, strict=True):
        argv = call.args[0].argv
        assert tuple(argv[5:9]) == ("add-npm", "@recast-navigation/" + package, "0.44.0", member)
        assert "--npm-cache-provider" in argv
    assert set(provider["exports"]) >= {"init", "NavMeshQuery", "generateSoloNavMesh"}
    assert provider["notices"] == ("recast-generators-license",)
    assert "@recast-navigation/wasm" in provider["absent"]


def check_recast_browser(output, tool, evidence_dir, observe_module):
    """Actual provider WASM in a temporary browser fixture, never in the emitted bundle."""
    module = runpy.run_path(str(BUILDER / "build.py"))
    adopt, delivered, repeat = output / "adopt", output / "delivered", output / "repeat"
    module["prepare_adopted"]("recast", adopt, tool)
    receipt = module["build_adopted"]("recast", delivered, adopt, tool)
    module["build_adopted"]("recast", repeat, adopt, tool)
    assert {path.name for path in delivered.iterdir()} == {"recast.mjs", "recast.LICENSE.txt", "recast.build.json"}
    for name in ("recast.mjs", "recast.LICENSE.txt", "recast.build.json"):
        assert (delivered / name).read_bytes() == (repeat / name).read_bytes()
    assert receipt["bundle"]["sha256"] == hashlib.sha256((delivered / "recast.mjs").read_bytes()).hexdigest()
    engine = adopt / receipt["sources"]["recast-wasm-fixture"]["destination"]
    # Serve the native factory only in the temporary local test fixture.
    shutil.copyfile(engine, delivered / "recast-navigation.wasm-compat.mjs")
    source = entry_module({
        "./recast.mjs": ("init", "NavMeshQuery", "generateSoloNavMesh"),
        "./recast-navigation.wasm-compat.mjs": {"default": "wasmFactory"},
    }, """
let missing = false;
try { await init(); } catch (error) {
    missing = String(error).includes('caller-supplied WASM factory');
}
await init(wasmFactory);
const geometry = [-10,0,-10, -10,0,10, 10,0,10, 10,0,-10];
const built = generateSoloNavMesh(geometry, [0,1,2,0,2,3]);
if (!built.success) throw new Error(built.error);
const mesh = built.navMesh;
const query = new NavMeshQuery(mesh);
try {
    const route = query.computePath({x:-3,y:0,z:-3}, {x:3,y:0,z:3});
    const outside = query.findNearestPoly({x:1000,y:0,z:1000}, {halfExtents:{x:1,y:1,z:1}});
    window.receipt = {missing, success:route.success, path:route.path, outside:outside.nearestRef};
} finally {
    query.destroy();
    mesh.destroy();
}
""")
    cases = observe_module(delivered, ("recast.mjs", "recast-navigation.wasm-compat.mjs"),
                           source, "<main>Recast</main>")
    for row in cases:
        assert row["missing"] and row["success"] and row["outside"] == 0
        assert len(row["path"]) >= 2
        assert row["path"][0]["x"] == pytest.approx(-3, abs=0.5)
        assert row["path"][0]["z"] == pytest.approx(-3, abs=0.5)
        assert row["path"][-1]["x"] == pytest.approx(3, abs=0.5)
        assert row["path"][-1]["z"] == pytest.approx(3, abs=0.5)
    (evidence_dir / "recast-browser.json").write_text(json.dumps({
        "schema": "makimono-recast-browser/1", "bundle": receipt["bundle"],
        "engine_fixture_sha256": hashlib.sha256(engine.read_bytes()).hexdigest(),
        "sources": receipt["sources"], "cases": cases,
    }, indent=2) + "\n", encoding="utf-8")


def test_mermaid_iife_conversion_is_exact_and_fails_closed(tmp_path):
    module = runpy.run_path(str(BUILDER / "build.py"))
    provider = module["ADOPTED"]["mermaid"]
    entry = module["adopted_entry"]
    raw = tmp_path / "upstream.js"
    body = 'var __esbuild_esm_mermaid_nm = {};'
    raw.write_text(body + "\n" + provider["iife_footer"] + "\n//# sourceMappingURL=mermaid.min.js.map\n")
    assert entry(provider, raw) == body + "\n" + provider["entry"]
    for invalid in (body, body + provider["iife_footer"] + "\nrunUnexpected();"):
        raw.write_text(invalid)
        with pytest.raises(ValueError, match="footer changed"):
            entry(provider, raw)


def test_python_entry_module_without_node(tmp_path):
    data = {"text": '日本語🧬</script>"\\', "__proto__": {"value": 7}}
    source = entry_module("./provider.mjs", "export const observed = input;", data=data)
    assert "</script>" not in source
    assert source.startswith('const load = () => import("./provider.mjs");\n')
    with pytest.raises(ValueError):
        entry_module("./provider.mjs", "", data={"bad": float("nan")})
    with pytest.raises(ValueError):
        entry_module("", "")
    # A separate no-site Python process generates the same source with an empty
    # PATH. This deliberately does not import the package or start an engine.
    provider = ROOT / "makimonolib/browser_entry.py"
    script = (
        "import json, runpy, sys;"
        "f=runpy.run_path(sys.argv[1])['entry_module'];"
        "sys.stdout.write(f('./provider.mjs','export const observed = input;',"
        "data=json.loads(sys.argv[2])))"
    )
    result = CLI.run_command(CLI.Command([sys.executable, "-S", "-c", script,
                                          str(provider), json.dumps(data)]),
                             env={**os.environ, "PATH": ""}, timeout=10, check=True)
    assert result.stdout == source


def test_named_entry_module_contract():
    source = entry_module({"sheet": "./exceljs.mjs", "__proto__": "./</script>.mjs"},
                          "export const observed = input;", data={"values": [3, 5]})
    assert source.startswith("const modules = JSON.parse(")
    assert "Object.hasOwn(modules, name)" in source
    assert "return import(modules[name]);" in source
    assert "</script>" not in source
    for bad in ({}, {"": "./x.mjs"}, {"x": ""}, {"x": 1}, {1: "./x.mjs"}, [], None):
        with pytest.raises(ValueError):
            entry_module(bad, "")


def test_static_entry_module_contract():
    specifiers = {"./exceljs.mjs": ("Workbook",),
                  "./plotly.js": {"default": "Plotly", "newPlot": "newPlot", "a-b": "alias"}}
    body = "export const result = input;"
    source = entry_module(specifiers, body, data={"text": "日本語</script>🧬"})
    assert source.startswith('import { Workbook } from "./exceljs.mjs";\n'
                             'import { default as Plotly, newPlot, "a-b" as alias } from "./plotly.js";\n')
    assert "await load" not in source and "</script>" not in source
    assert source.endswith(body + "\n")
    assert "</script>" not in entry_module({"./</script>.mjs": {"</script>": "safe"}}, "")
    for bad in ({}, {"./x": ()}, {"./x": ["input"]}, {"./x": ["await"]},
                {"./x": ["a;alert(1)"]}, {"./x": ["same"], "./y": ["same"]},
                {"./x": ["same", "same"]}, {"./x": {"default": "default"}},
                {"./x": {3: "x"}}, {"./x": ["x", 5]}, {"name": "./x", "./y": ["Y"]},
                {"": ["A"]}, {"./x": {"": "a"}}, {"./x": ["eval"]}, {"./x": ["arguments"]}):
        with pytest.raises(ValueError):
            entry_module(bad, "")
    # Static entries also generate without Node, site packages or PATH.
    provider = ROOT / "makimonolib/browser_entry.py"
    script = ('import json,runpy,sys;'
              'f=runpy.run_path(sys.argv[1])["entry_module"];'
              'sys.stdout.write(f(json.loads(sys.argv[2]),sys.argv[3],data=json.loads(sys.argv[4])))')
    result = CLI.run_command(CLI.Command([sys.executable, "-S", "-c", script,
        str(provider), json.dumps(specifiers), body, json.dumps({"text": "日本語</script>🧬"})]),
        env={**os.environ, "PATH": ""}, timeout=10, check=True)
    assert result.stdout == source


def test_const_entry_module_contract():
    specifiers = {"./provider.mjs": ("Workbook",)}
    consts = {"label": "日本語</script>🧬", "options": {"__proto__": {"value": 7}, "enabled": True},
              "book": JSExpr("new Workbook()"), "sheet": JSExpr("book.addWorksheet(label)"),
              "value": JSExpr("await Promise.resolve(8)"), "object": JSExpr("{value}")}
    body = "export const result = sheet;"
    source = entry_module(specifiers, body, consts=consts)
    assert "</script>" not in source
    assert source.index("const input") < source.index("const label") < source.index("const book")
    assert "const book = (\nnew Workbook()\n);" in source
    assert "const sheet = (\nbook.addWorksheet(label)\n);" in source
    assert "const value = (\nawait Promise.resolve(8)\n);" in source
    assert "const object = (\n{value}\n);" in source
    assert source.endswith(body + "\n")
    for module, bindings in (
        ("./x", {"load": 1}), ({"named": "./x"}, {"modules": 1}),
        ({"named": "./x"}, {"Object": 1}), ({"named": "./x"}, {"TypeError": 1}),
        (specifiers, {"Workbook": 1}), ("./x", {"input": 1}), ("./x", {"JSON": 1}),
        ("./x", {"await": 1}), ("./x", {"a-b": 1}), ("./x", {3: 1}),
        ("./x", [("a", 1)]), ("./x", {"x": float("nan")}), ("./x", {"x": float("inf")}),
        ("./x", {"x": object()}), ({"./x": ["JSON"]}, None),
    ):
        with pytest.raises((ValueError, TypeError)):
            entry_module(module, "", consts=bindings)
    for expression in ("", " ", 3, '"</SCRIPT>"', '"<!--"'):
        with pytest.raises(ValueError):
            JSExpr(expression)
    provider = ROOT / "makimonolib/browser_entry.py"
    script = ("import runpy,sys;m=runpy.run_path(sys.argv[1]);"
              "sys.stdout.write(m['entry_module']({'./provider.mjs':('Workbook',)},'',"
              "consts={'label':'日本語','book':m['JSExpr']('new Workbook()')}))")
    result = CLI.run_command(CLI.Command([sys.executable, "-S", "-c", script, str(provider)]),
                             env={**os.environ, "PATH": ""}, timeout=10, check=True)
    assert result.stdout == entry_module(specifiers, "", consts={"label": "日本語",
                                                                "book": JSExpr("new Workbook()")})


def test_symbolic_entry_contract():
    imports = {"./provider.mjs": ("Workbook", "newPlot")}
    body = await_(js.newPlot(js.root, [{"type": "bar", "y": js.row,
                                       "__proto__": {"value": 7}}],
                            {"title": {"text": "日本語</script>🧬"}}))
    consts = dict(book=new(js.Workbook), root=js.document.getElementById("chart"),
                  row=js.input.values, first=js.row[0], property=js.root["source"])
    source = entry_module(imports, [body, js.console.log(js.first)],
                          data={"values": [3, 5]}, consts=consts)
    assert source.startswith('import { Workbook, newPlot } from "./provider.mjs";\n')
    assert "</script>" not in source and '["__proto__"]' in source
    assert "const book" in source and "const root" in source and '["source"]' in source
    assert source.index("const root") < source.index("const row") < source.index("await")
    for invalid in (
        lambda: js["a;alert(1)"], lambda: js["await"], lambda: js[1],
        lambda: js.f(float("nan")), lambda: js.f({1: 2}), lambda: js.f(object()),
        lambda: js.f(a=1), lambda: bool(js.foo), lambda: list(js.foo),
        lambda: js.foo == js.foo, lambda: js.foo == js.bar,
        lambda: js.foo != 1, lambda: 1 == js.foo, lambda: js.foo < 1,
        lambda: new("Workbook"), lambda: await_("f()"),
        lambda: entry_module("./x", [js.f(), "raw"]),
        lambda: entry_module("./x", None),
        lambda: entry_module(imports, js.f(), consts={"newPlot": 1}),
    ):
        with pytest.raises((ValueError, TypeError)):
            invalid()
    # Generation is available without a JavaScript engine or site packages.
    provider = ROOT / "makimonolib/browser_entry.py"
    script = ('import runpy,sys;m=runpy.run_path(sys.argv[1]);j=m["js"];'
              'sys.stdout.write(m["entry_module"]("./x",m["await_"](j.work(j.input.values)),'
              'data={"values":[3,5]}))')
    result = CLI.run_command(CLI.Command([sys.executable, "-S", "-c", script, str(provider)]),
                             env={**os.environ, "PATH": ""}, timeout=10, check=True)
    assert result.stdout == entry_module("./x", await_(js.work(js.input.values)),
                                         data={"values": [3, 5]})


def test_symbolic_entry_execution(tmp_path):
    """An offline ESM contract, separate from actual library acceptance below."""
    node = shutil.which("node")
    if not node:
        pytest.skip("Node unavailable for optional ESM execution contract")
    (tmp_path / "provider.mjs").write_text("""
let made = 0;
export class Recorder {
    constructor(label) { made++; this.label = label; this.items = []; this.source = 'property'; }
    async append(value) {
        await new Promise(resolve => setTimeout(resolve, 0));
        this.items.push(value);
        return this;
    }
    finish() { return {made, label: this.label, items: this.items}; }
}
""", encoding="utf-8")
    payload = {"values": [js.first, None, True], "__proto__": {"value": 7},
               "text": "日本語</script>🧬"}
    source = entry_module({"./provider.mjs": ("Recorder",)}, (
        await_(js.recorder.append(js.first)),
        await_(js.recorder.append(payload)),
        js.console.log(js.JSON.stringify({
            "result": js.recorder.finish(), "property": js.recorder["source"],
            "proto_own": js.Object.hasOwn(js.recorder.items[1], "__proto__"),
            "proto_unchanged": js.Object["is"](
                js.Object.getPrototypeOf(js.recorder.items[1]), js.Object.prototype),
            "comment": JSExpr("7 // trailing line comment"),
        })),
    ), consts=dict(recorder=new(js.Recorder, "記録"), first=await_(js.Promise.resolve(3))))
    assert "</script>" not in source
    entry = tmp_path / "entry.mjs"
    entry.write_text(source, encoding="utf-8")
    result = CLI.run_command(CLI.Command([node, str(entry)]), cwd=tmp_path, timeout=10, check=True)
    assert json.loads(result.stdout) == {
        "result": {"made": 1, "label": "記録", "items": [3, {
            "values": [3, None, True], "__proto__": {"value": 7}, "text": "日本語</script>🧬",
        }]}, "property": "property", "proto_own": True, "proto_unchanged": True, "comment": 7,
    }


def test_bundle_measurement_reads_each_input_once(tmp_path, monkeypatch):
    node = shutil.which(os.environ.get("NODE", "node"))
    if not node:
        pytest.skip("Node unavailable for optional ESM execution contract")
    paths = [tmp_path / "empty.mjs", tmp_path / "日本語 binary.mjs"]
    samples = [b"", bytes(range(256)) * 64]
    for path, raw in zip(paths, samples, strict=True):
        path.write_bytes(raw)
    module = runpy.run_path(str(BUILDER / "build.py"))
    measure, original_node = module["_measure"], module["_node"]
    expected = json.loads(original_node("-p",
        "JSON.stringify(process.argv.slice(1).map(f=>require('zlib').gzipSync(require('fs').readFileSync(f)).length))", *paths))

    def observed(flag, expression, *args):
        # Count reads of each requested path inside the actual Node process.
        wrapped = ("(()=>{const fs=require('fs'),read=fs.readFileSync,counts=new Map();"
                   "fs.readFileSync=(f,...a)=>{counts.set(f,(counts.get(f)||0)+1);return read.call(fs,f,...a)};"
                   "const result=(" + expression + ");"
                   "if(process.argv.slice(1).some(f=>counts.get(f)!==1))throw Error('duplicate/missing read');"
                   "return result})()")
        return original_node(flag, wrapped, *args)

    original = Path.open
    def opened(path, *args, **kwargs):
        assert path not in paths, "Python reopened a measured bundle"
        return original(path, *args, **kwargs)

    monkeypatch.setitem(measure.__globals__, "_node", observed)
    monkeypatch.setattr(Path, "open", opened)
    version, rows = measure(*paths)
    assert version == original_node("-p", "process.versions.node").strip()
    assert rows == [{"bytes": len(raw), "gzip_bytes": size, "sha256": hashlib.sha256(raw).hexdigest()}
                    for raw, size in zip(samples, expected, strict=True)]


def _install_browser_modules():
    """Install the locked browser build inputs, only for the opted-in lane."""
    if not os.environ.get("MAKIMONO_JS_ADOPT"):
        return False
    CLI.run_command(CLI.Command(["npm", "ci", "--prefix", str(BUILDER), "--ignore-scripts"]),
                    cwd=ROOT, timeout=180, check=True, max_output_bytes=4_000_000)
    return True


@pytest.fixture(scope="module")
def locked_browser_modules(record_testsuite_property):
    # The builder only reads this shared tree; each test still has its own
    # adopted sources, generated files, browser contexts and assertions.
    # A selected test in a fresh pytest process always gets a fresh npm ci.
    from time import perf_counter
    started = perf_counter()
    if _install_browser_modules():
        record_testsuite_property("browser_modules_npm_ci_count", 1)
        record_testsuite_property("browser_modules_npm_ci_wall_seconds", perf_counter() - started)


def test_locked_browser_modules_install_is_opt_in(monkeypatch):
    calls = []
    monkeypatch.setattr(CLI, "Command", tuple)
    monkeypatch.setattr(CLI, "run_command", lambda command, **kwargs: calls.append((command, kwargs)))
    monkeypatch.delenv("MAKIMONO_JS_ADOPT", raising=False)
    assert not _install_browser_modules()
    assert not calls
    monkeypatch.setenv("MAKIMONO_JS_ADOPT", "/fixture/js_adopt.py")
    assert _install_browser_modules()
    assert calls == [(("npm", "ci", "--prefix", str(BUILDER), "--ignore-scripts"),
                      {"cwd": ROOT, "timeout": 180, "check": True, "max_output_bytes": 4_000_000})]
    def failed(*args, **kwargs):
        raise RuntimeError("npm ci failed")
    monkeypatch.setattr(CLI, "run_command", failed)
    with pytest.raises(RuntimeError, match="npm ci failed"):
        _install_browser_modules()


def test_real_browser_modules_number_input(tmp_path, locked_browser_modules):
    """Read a synthetic pen stroke, never use the inferred result as its expected value."""
    tool = os.environ.get("MAKIMONO_JS_ADOPT")
    if not tool:
        pytest.skip("real browser module lane not requested")
    module = runpy.run_path(str(BUILDER / "build.py"))
    adopt, out = tmp_path / "adopt", tmp_path / "output"
    name = "kana-power-number"
    module["prepare_adopted"](name, adopt, tool)
    receipt = module["build_adopted"](name, out, adopt, tool)
    assert receipt["exports"] == ["readLatin"]
    assert receipt["bundle"]["bytes"] <= 50012
    assert b"form" in (out / (name + ".LICENSE.txt")).read_bytes()
    # The expected 9 describes the stroke before recognition. It is not a
    # handwriting accuracy benchmark or a prediction-derived oracle.
    script = """
import assert from 'node:assert/strict';
import {readLatin} from './kana-power-number.mjs';
const w = 64, h = 80, ink = new Uint8Array(w*h);
const points = [[45,31],[29,38],[14,31],[10,18],[20,8],[35,9],[46,23],[42,49],[30,65],[17,65]];
for (let j=1;j<points.length;j++) {
    const [a,b]=[points[j-1],points[j]], dx=b[0]-a[0], dy=b[1]-a[1];
    for(let k=0;k<=100;k++){
        const x=a[0]+dx*k/100, y=a[1]+dy*k/100;
        for(let v=-2;v<=2;v++)for(let u=-2;u<=2;u++)
            if(u*u+v*v<=4)ink[(Math.round(y)+v)*w+Math.round(x)+u]=1;
    }
}
const box={x:0,y:0,width:w,height:h};
assert.equal(readLatin(ink,w,h,box,'number').text,'9');
assert.equal(readLatin(new Uint8Array(w*h),w,h,box,'number').text,'');
"""
    CLI.run_command(CLI.Command(["node", "--input-type=module", "-e", script]),
                    cwd=out, timeout=30, check=True)


def test_real_browser_modules_qr(tmp_path, locked_browser_modules):
    """🔳 Two independent libraries: what qrcode-generator writes (an address, then digits), qr's reader reads, at sizes and turns drawn
    at random; a damaged picture and one with no code give null, and Python's zlib reads and writes the preset-dictionary stream."""
    tool = os.environ.get("MAKIMONO_JS_ADOPT")
    if not tool:
        pytest.skip("real browser module lane not requested")
    module = runpy.run_path(str(BUILDER / "build.py"))
    adopt, out = tmp_path / "adopt", tmp_path / "output"
    module["prepare_adopted"]("qr", adopt, tool)
    receipt = module["build_adopted"]("qr", out, adopt, tool)
    assert receipt["exports"] == ["qrMatrix", "readQR", "locateQR", "zlibSync", "unzlibSync"] and receipt["bundle"]["gzip_bytes"] < 32000
    notices = (out / "qr.LICENSE.txt").read_text(encoding="utf-8")
    assert all(name in notices for name in ("Kazuhiko Arase", "Paul Miller", "Arjun Barrett"))
    dictionary, raw = "名前と設定の辞書 settings adventure ".encode() * 9, "設定 adventure 🐉 settings".encode()
    coder = zlib.compressobj(9, zdict=dictionary)
    seed = random.SystemRandom().randrange(2**31)
    print("seed", seed)
    script = """
import assert from 'node:assert/strict';
import {qrMatrix, readQR, locateQR, zlibSync, unzlibSync} from './qr.mjs';
let seed = %d; const seed0 = seed; const random = () => (seed = (Math.imul(seed, 1103515245) + 12345) & 0x7fffffff) / 0x7fffffff;
const digits = n => Array.from({length: n}, () => Math.floor(random() * 10)).join('');
// the modules with 4 light ones around them, drawn at `scale` pixels a module and turned by quarter turns
const draw = (rows, scale, turn = 0) => {
    const side = rows.length + 8, size = Math.floor(side * scale), data = new Uint8ClampedArray(size * size * 4).fill(255);
    for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
        const [u, v] = [[x, y], [y, size - 1 - x], [size - 1 - x, size - 1 - y], [size - 1 - y, x]][turn];
        if (rows[Math.floor(v / scale) - 4]?.[Math.floor(u / scale) - 4] === '1') data.fill(0, (y * size + x) * 4, (y * size + x) * 4 + 3);
    }
    return {data, width: size, height: size};
};
const address = 'https://example.org/#spell=';
for (const length of [1, 17, 400, 1000 + Math.floor(random() * 2000), 5000, 7000]) {
    const text = digits(length), code = qrMatrix([[address, 'Byte'], [text, 'Numeric']]);
    const rawScale = 2 + random() * 4, scale = length >= 7000 ? Math.max(3, Math.round(rawScale)) : rawScale, turn = Math.floor(random() * 4);
    const actual = readQR(draw(code, scale, turn));
    assert.equal(actual, address + text,
        `${length} digits, ${code.length} modules, scale ${scale}, turn ${turn}, seed ${seed0}, actual ${actual === null ? 'null' : `${actual.length} chars: ${actual.slice(0, 64)}`}`);
}
assert.equal(qrMatrix([[address, 'Byte'], [digits(7089), 'Numeric']]), null);
const picture = draw(qrMatrix([[address, 'Byte'], [digits(900), 'Numeric']]), 3);
picture.data.fill(255, 0, picture.data.length / 2);
assert.equal(readQR(picture), null);
assert.equal(readQR({data: new Uint8ClampedArray(64 * 64 * 4).fill(255), width: 64, height: 64}), null);
// A camera marker uses one ephemeral paired token; a saved draft or different marker must be refused.
const marker = 'local-marker:0123456789abcdef0123456789abcdef';
const other = 'local-marker:fedcba9876543210fedcba9876543210';
for (const [w, h] of [[320, 240], [640, 480]]) {
    for (const [fx, fy, turn] of [[.05, .05, 0], [.35, .05, 1], [.5, .45, 2]]) {
        const image = draw(qrMatrix([[marker, 'Byte']]), w / 160, turn);
        const x = Math.round(fx * w), y = Math.round(fy * h);
        const data = new Uint8ClampedArray(w * h * 4).fill(255);
        for (let i = 0; i < image.height; i++)
            data.set(image.data.subarray(i * image.width * 4, (i + 1) * image.width * 4),
                ((y + i) * w + x) * 4);
        const frame = {data, width: w, height: h}, p = locateQR(frame, marker);
        assert(p && Math.abs(p.x - (x + image.width / 2) / w) < .02 &&
            Math.abs(p.y - (y + image.height / 2) / h) < .02);
        assert.equal(locateQR(frame, other), null);
        assert.equal(locateQR(frame, address), null);
        assert.equal(readQR(frame), marker);
    }
}
assert.equal(locateQR(picture, marker), null);
assert.equal(locateQR({data: new Uint8ClampedArray(64 * 64 * 4).fill(255), width: 64, height: 64}, marker), null);
const hex = text => Uint8Array.from(Buffer.from(text, 'hex')), dictionary = hex('%s'), raw = hex('%s');
assert.deepEqual(unzlibSync(hex('%s'), {dictionary}), raw);
process.stdout.write(Buffer.from(zlibSync(raw, {level: 9, dictionary})).toString('hex'));
""" % (seed, dictionary.hex(), raw.hex(), (coder.compress(raw) + coder.flush()).hex())
    written = CLI.run_command(CLI.Command(["node", "--input-type=module", "-e", script]), cwd=out, timeout=60, check=True).stdout
    assert zlib.decompressobj(zdict=dictionary).decompress(bytes.fromhex(written)) == raw


def test_real_browser_modules(tmp_path, observe_module, locked_browser_modules):
    """Exercise built ExcelJS in Node and Plotly/ExcelJS in a real browser."""
    tool = os.environ.get("MAKIMONO_JS_ADOPT")
    if not tool:
        pytest.skip("real npm asset lane not requested")
    tool = Path(tool).resolve()
    def run(*argv, cwd=ROOT):
        return CLI.run_command(CLI.Command([str(x) for x in argv]), cwd=cwd,
                               timeout=180, check=True, max_output_bytes=4_000_000).stdout
    adopt = tmp_path / "adopt"
    module = runpy.run_path(str(BUILDER / "build.py"))
    for name in ("exceljs", "plotly", "mermaid"):
        module["prepare_adopted"](name, adopt, tool)
    # Build Tone with its recordings on the first pass; the second checks reproducibility without acquiring them again.
    output = ROOT / "test-results/browser-modules"
    repeat = tmp_path / "repeat"
    module["main"](["tone", str(output), "--adopt-tool", str(tool)])
    for out, names in ((output, ("shiki", "exceljs", "plotly", "mermaid")), (repeat, ("tone", "shiki", "exceljs", "plotly", "mermaid"))):
        for name in names:
            extra = ("--adopt-root", adopt, "--adopt-tool", tool) if name in ("exceljs", "plotly", "mermaid") else ()
            run(sys.executable, "-S", BUILDER / "build.py", name, out, *extra)
    for name in ("tone-studio.min.js", "tone-studio.LICENSE.txt", "tone-studio.build.json",
                 "shiki.mjs", "shiki.LICENSE.txt", "shiki.build.json",
                 "exceljs.mjs", "exceljs.LICENSE.txt", "exceljs.build.json",
                 "plotly.js", "plotly.LICENSE.txt", "plotly.build.json",
                 "mermaid.min.mjs", "mermaid.LICENSE.txt", "mermaid.build.json"):
        assert (output / name).read_bytes() == (repeat / name).read_bytes(), name
    for stem, filename, field in [
        ("tone-studio", "tone-studio.min.js", "subset"), ("shiki", "shiki.mjs", "bundle"),
        ("exceljs", "exceljs.mjs", "bundle"),
        ("plotly", "plotly.js", "bundle"), ("mermaid", "mermaid.min.mjs", "bundle"),
    ]:
        receipt = json.loads((output / (stem + ".build.json")).read_text())
        data = (output / filename).read_bytes()
        assert receipt[field]["bytes"] == len(data)
        assert receipt[field]["sha256"] == hashlib.sha256(data).hexdigest()
        print(stem, json.dumps(receipt[field]))
    # Exercise the pinned release through normal adoption (no license override).
    module["prepare_adopted"]("animate-css", adopt, tool)
    receipt = module["build_adopted"]("animate-css", output, adopt, tool)
    assert receipt["sources"]["animate-css"]["license"] == "MIT"
    css_path = adopt / "assets/animate-css/animate.min.css"
    release_license = (adopt / "assets/animate-css/LICENSE").read_bytes()
    assert b"The MIT License (MIT)" in release_license
    assert b"Copyright (c) 2020 Daniel Eden" in release_license
    assert (output / "animate-css.LICENSE.txt").read_bytes() == release_license
    assert run("node", "--input-type=module", "-e",
               "import css from './animate-css.mjs'; process.stdout.write(css)",
               cwd=output).encode("utf-8") == css_path.read_bytes()
    module["prepare_adopted"]("qoi", adopt, tool)
    qoi = module["build_adopted"]("qoi", output, adopt, tool)
    assert qoi["sources"]["qoi"]["license"] == "MIT"
    assert (output / "qoi.LICENSE.txt").read_bytes() == (adopt / "assets/qoi/LICENSE").read_bytes()
    run("node", "--input-type=module", "-e", """
import assert from 'node:assert/strict';
import * as qoi from './qoi.mjs';
assert.deepEqual(Object.keys(qoi), ['encodeQoiRgba']);
const pixels = Uint8Array.of(10,20,30,0, 10,20,30,0, 10,20,30,255);
const encoded = qoi.encodeQoiRgba(pixels, 3, 1);
// QOI header; an RGBA chunk (including RGB under zero alpha), run of one,
// second RGBA chunk, and the format's eight-byte end marker.
assert.deepEqual([...encoded], [
    113,111,105,102, 0,0,0,3, 0,0,0,1, 4,0,
    255,10,20,30,0, 192, 255,10,20,30,255, 0,0,0,0,0,0,0,1,
]);
assert.deepEqual(qoi.encodeQoiRgba(Buffer.from(pixels), 3, 1), encoded);
assert.equal(qoi.encodeQoiRgba(new Uint8ClampedArray(pixels), 3, 1, 1)[13], 1);
assert.throws(() => qoi.encodeQoiRgba(pixels, 0, 1), RangeError);
assert.throws(() => qoi.encodeQoiRgba(pixels, 1.5, 2), RangeError);
assert.throws(() => qoi.encodeQoiRgba(pixels, 4097, 4096), RangeError);
assert.throws(() => qoi.encodeQoiRgba(pixels.subarray(1), 3, 1), TypeError);
    assert.throws(() => qoi.encodeQoiRgba(pixels, 3, 1, 2), RangeError);
""", cwd=output)
    for name in ("threadfit-patterns", "threadfit-cut", "humanoit-mesh", "press-codecs",
                 "gnm-sec5", "gnm-sec3"):
        module["prepare_adopted"](name, adopt, tool)
        built = module["build_adopted"](name, output, adopt, tool)
        assert module["build_adopted"](name, tmp_path / (name + "-repeat"), adopt, tool) == built
        assert (output / f"{name}.LICENSE.txt").stat().st_size > 0
    run("node", "--input-type=module", "-e", """
import assert from 'node:assert/strict';
import {patternSet, reflections} from './threadfit-patterns.mjs';
import {openCut} from './threadfit-cut.mjs';
import {normals} from './humanoit-mesh.mjs';
import {tableInfo, decodePacket} from './press-codecs.mjs';
const blouse = patternSet(0, 1, 1);
assert.equal(blouse.length, 1);
assert.deepEqual(blouse[0][0], blouse[0].at(-1));
assert.equal(patternSet(9, 1, 1).length, 0);
assert.equal(reflections([[0, 0], [1, 0]], 2, 2, 1).length, 1);
const cut = await openCut();
assert.ok(cut.cut_grid(2, 2, 0.2, 0.2, 0.2, 0) > 0);
assert.ok(cut.cut_count(0) > 0);
const n = normals(new Float32Array([0,0,0, 1,0,0, 0,1,0]), new Uint32Array([0,1,2]));
assert.ok(n[2] > 0.99 && n[5] > 0.99 && n[8] > 0.99);
const payload = new TextEncoder().encode(JSON.stringify({tables: {blocked: {offset: 0, length: 1}}}));
const header = new Uint8Array(4 + payload.length);
new DataView(header.buffer).setUint32(0, payload.length, true);
header.set(payload, 4);
assert.deepEqual(tableInfo(header.buffer).tables.blocked, {offset: 0, length: 1});
const plainHeader = new TextEncoder().encode(JSON.stringify({tables: {}}));
const plainBase = (plainHeader.length + 7) & ~3;
const packet = new Uint8Array(plainBase + 4);
new DataView(packet.buffer).setUint32(0, plainHeader.length, true);
packet.set(plainHeader, 4);
// Two little-endian zigzag samples 0 and 1, stored low byte then high byte.
packet.set([0, 2, 0, 0], plainBase);
decodePacket(packet.buffer, 'plain');
assert.deepEqual([...new Int16Array(packet.buffer, plainBase, 2)], [0, 1]);
""", cwd=output)
    run("node", "--input-type=module", "-e", """
import assert from 'node:assert/strict';
import {eulerYXZToAxisAngle, unpackModelData, mount as mountHead} from './gnm-sec5.mjs';
import {PARTS_SPEC, mount as mountParts} from './gnm-sec3.mjs';
const axis = [9, 9, 9];
eulerYXZToAxisAngle(0, 0, 0, axis, 0);
assert.deepEqual(axis, [0, 0, 0]);
eulerYXZToAxisAngle(0.2, 0, 0, axis, 0);
assert.deepEqual(axis, [0.2, 0, 0]);
assert.throws(() => unpackModelData(null), /GNM_DATA/);
assert.throws(() => mountHead(null, {}), /container/);
assert.equal(PARTS_SPEC[0].id, 'skin');
assert.equal(typeof mountParts, 'function');
""", cwd=output)
    # Import the actual emitted ESM, not a stand-in or installed Node ExcelJS.
    # Check Japanese text, numeric values, a formula, formatting and a merge.
    source = entry_module({"sheet": "./exceljs.mjs", "__proto__": "./exceljs.mjs",
                           "unused": "./not-requested.mjs"}, """
import assert from 'node:assert/strict';
const sheetModule = await load('sheet');
const {Workbook, default: ExcelJS} = sheetModule;
assert.equal(await load('__proto__'), sheetModule);
for (const name of ['constructor', 'missing', null, ['sheet']]) {
    await assert.rejects(load(name), TypeError);
}
assert.equal(Workbook, ExcelJS.Workbook);
const book = new Workbook();
const sheet = book.addWorksheet(input.sheet);
sheet.addRow(input.row);
sheet.getCell('B1').numFmt = '0.00';
sheet.mergeCells('D1:E1');
const buffer = await book.xlsx.writeBuffer();
const restored = new Workbook();
await restored.xlsx.load(buffer);
const result = restored.getWorksheet('売上');
assert.equal(result.getCell('A1').value, '日本語');
assert.equal(result.getCell('B1').value, 42);
assert.equal(result.getCell('B1').numFmt, '0.00');
assert.equal(result.getCell('C1').value.formula, 'B1*2');
assert.equal(result.getCell('C1').value.result, 84);
assert.equal(result.getCell('E1').isMerged, true);
""", data={"sheet": "売上", "row": ["日本語", 42, {"formula": "B1*2", "result": 84}]})
    entry = output / "exceljs-roundtrip.mjs"
    entry.write_text(source, encoding="utf-8")
    run("node", str(entry), cwd=output)
    entry.unlink()
    # 🎛 The registered voices: the emitted module carries the receipt's list, and each names a constructor it exports.
    # 🎼 A sampled voice is a Sampler of its adopted recordings: `tone OUT --adopt-tool` delivers every folder beside
    # the module, and each voice's urls are exactly the .mp3 files there (🎸 one whole octave, black keys too).
    voices = json.loads((output / "tone-studio.build.json").read_text())["voices"]
    stamped = module["STAMPED"]
    assert voices["sine"]["instrument"] == "Synth" and len(voices) == 4 + len(RECORDINGS) + len(stamped) >= 28
    octave = ["C4", "Cs4", "D4", "Ds4", "E4", "F4", "Fs4", "G4", "Gs4", "A4", "As4", "B4"]
    assert list(voices["guitar"]["options"]["urls"]) == [n.replace("s", "#") for n in octave]
    assert list(voices["piano"]["options"]["urls"].values()) == [n + ".mp3" for n in octave]
    served = dict(voices)
    for voice, (_, folder, notes) in module["SAMPLED"].items():
        options = voices[voice]["options"]
        assert (voices[voice]["instrument"], options["baseUrl"]) == ("Sampler", f"./{folder}/")
        receipt = json.loads((output / f"{folder}.build.json").read_text())
        samples = sorted(name for name in receipt["files"] if name.endswith(".mp3"))
        assert samples == sorted(options["urls"].values()) == sorted(note + ".mp3" for note in notes), voice
        for name in samples:
            data = (output / folder / name).read_bytes()
            assert data[:3] == b"ID3" or (data[0] == 0xFF and data[1] & 0xE0 == 0xE0), (voice, name)   # 🎵 MP3 bytes
            assert hashlib.sha256(data).hexdigest() == receipt["files"][name]["sha256"]
        assert "CC-BY 3.0" in (output / f"{folder}.LICENSE.txt").read_text()
        sources = (output / folder / "sample-source-info.txt").read_text()                 # where each was recorded
        assert "Iowa" in sources and "VSO2" in sources and "330410__donyaquick" in sources
        served[voice] = {**voices[voice], "options": {**options, "baseUrl": (output / folder).as_uri() + "/"}}
    # 🥁 💿 The drum kit and the effects: each is a Sampler of recordings its folder holds (FLAC / WAV bytes, as pinned),
    # and the folder's licence statement is delivered beside it. The kit's keys are the General MIDI drum keys.
    assert STAMPS == {"sonic-pi": "CC0-1.0", "esc-10": "CC-BY-3.0"} and sorted(STAMPS) == sorted({row[1] for row in stamped.values()})
    assert list(voices["drums"]["options"]["urls"])[:3] == ["C2", "D2", "F#2"] and voices["scratch"]["options"]["urls"] == {"C4": "vinyl_scratch.flac"}
    for voice, (_, folder, notes) in stamped.items():
        options = voices[voice]["options"]
        assert (voices[voice]["instrument"], options["baseUrl"], options["urls"]) == ("Sampler", f"./{folder}/", notes)
        receipt = json.loads((output / f"{folder}.build.json").read_text())
        for name in notes.values():
            data = (output / folder / name).read_bytes()
            assert data[:4] == (b"fLaC" if name.endswith(".flac") else b"RIFF"), (voice, name)
            assert hashlib.sha256(data).hexdigest() == receipt["files"][name]["sha256"]
        served[voice] = {**voices[voice], "options": {**options, "baseUrl": (output / folder).as_uri() + "/"}}
    assert "Creative Commons 0" in (output / "sonic-pi.LICENSE.txt").read_text() and "vinyl_scratch" in (output / "sonic-pi.LICENSE.txt").read_text()
    credit = (output / "esc-10.LICENSE.txt").read_text()
    assert "ESC-10 subset is licensed as a Creative Commons Attribution 3.0" in credit
    assert "[5-231762-A.ogg]: clip derived from FX_Dog Barking.wav" in credit and "[1-34119-A.ogg]: clip derived from cockeril.wav" in credit
    assert sorted(json.loads((output / "tone-studio.build.json").read_text())["voices"]) == sorted(voices)
    entry = output / "tone-voices.mjs"
    entry.write_text(entry_module({"tone": "./tone-studio.min.js"}, """
import assert from 'node:assert/strict';
const tone = await load('tone');
assert.deepEqual(tone.voices, input);
for (const {instrument} of Object.values(tone.voices)) assert.equal(typeof tone[instrument], 'function');
assert.equal(typeof tone.loaded, 'function');
""", data=served), encoding="utf-8")
    run("node", str(entry), cwd=output)
    entry.unlink()
    # The actual Plotly distribution requires a DOM. Do not pretend a Node
    # import or a fake window validates rendering. Existing optional Playwright
    # is enabled for this one CI lane; the browser is local to the test.
    check_plotly_browser(output, observe_module)
    check_shiki(output, observe_module)
    check_mermaid_browser(output, observe_module)
    check_archify_browser(tmp_path / "archify-svg", tool, output, observe_module)
    check_formframe_browser(tmp_path / "formframe", tool, output, observe_module)
    check_design_modules(output / "design", tool, observe_module)
    check_media_modules(tmp_path / "media", output / "media", tool, observe_module)
    check_recast_browser(tmp_path / "recast", tool, output, observe_module)
    check_pixel_art(tmp_path / "pixels", tool, output / "pixel-art", observe_module)


def check_pixel_art(tmp, tool, output, observe_module):
    """Use upstream colour data and the real sampler helpers without downloading model weights."""
    from pswlib import pixel_grid

    builder = runpy.run_path(str(BUILDER / "build.py"))
    bundles = {}
    for name in ("aseprite", "pixelsprite"):
        root = tmp / name
        builder["prepare_adopted"](name, root, tool)
        receipt = builder["build_adopted"](name, output, root, tool)
        assert builder["build_adopted"](name, tmp / "repeat", root, tool) == receipt
        for suffix in (".mjs", ".build.json", ".LICENSE.txt"):
            assert (output / (name + suffix)).read_bytes() == (tmp / "repeat" / (name + suffix)).read_bytes()
        bundles[name] = receipt["bundle"]
        assert bundles[name]["sha256"] == hashlib.sha256((output / (name + ".mjs")).read_bytes()).hexdigest()
    assert "CC BY-NC 4.0" in (output / "pixelsprite.LICENSE.txt").read_text(encoding="utf-8")
    assert "Çağatay Erkin Eren" in (output / "aseprite.LICENSE.txt").read_text(encoding="utf-8")
    source = entry_module({
        "./aseprite.mjs": ("presets", "drawRows", "drawFrame"),
        "./pixelsprite.mjs": ("SpriteModel", "edgeFlags", "rejected", "modelFiles", "encoderFiles"),
    }, """
const sheet = document.createElement('canvas');
sheet.width = 4; sheet.height = 2;
const src = sheet.getContext('2d'), dst = document.querySelector('canvas').getContext('2d');
const bytes = ctx => Array.from(ctx.getImageData(0, 0, ctx.canvas.width, ctx.canvas.height).data);
const legend = {'猫':presets.pico8[8], '🟦':presets.pico8[12], '-':'#0000'};
src.fillStyle = '#fff'; src.fillRect(0, 0, 4, 2);
drawRows(src, {x:1, rows:['猫.-', '🟦猫-'], legend});
const before = bytes(src);
const frame = {frame:{x:1, y:0, w:3, h:2}, trimmed:true, spriteSourceSize:{x:1, y:0}};
const png = await createImageBitmap(await new Promise(resolve => sheet.toBlob(resolve)));
drawFrame(dst, png, frame, 0, 0, 2);
let failures = 0;
for (const [bad, reason] of [
    [() => drawRows(src, {rows:['猫', '猫猫'], legend}), 'row dimensions'],
    [() => drawRows(src, {rows:['猫x'], legend:{...legend, x:'red'}}), 'hex colour'],
    [() => drawFrame(dst, png, {...frame, rotated:true}), 'invalid or rotated frame'],
    [() => drawFrame(dst, png, {frame:{x:2, y:0, w:3, h:1}}), 'invalid or rotated frame'],
    [() => SpriteModel.prototype.generate({size:23}), 'size must be'],
]) {
    try { await bad(); } catch (e) {
        if (!e.message.includes(reason)) throw e;
        failures++;
    }
}
png.close();
// Palette indices from the sampler: -1 is transparent. Use the provider's own RGBA conversion.
const indices = Int16Array.of(0, 1, -1, 2, 0, -1);
const palette = Uint8Array.of(255,0,77, 255,255,255, 41,173,255);
const rgba = SpriteModel.prototype.rgba.call({palette}, indices);
const isolated = new Int16Array(16 * 16).fill(-1);
const empty = rejected(isolated, 16);
isolated.set([0, 1, 2]); isolated[255] = 0;
window.receipt = {failures, unchanged:bytes(src).every((v,i) => v === before[i]),
    restored:dst.imageSmoothingEnabled && src.fillStyle === '#ffffff',
    palettes:Object.keys(presets).length, pixels:bytes(dst), rgba:[...rgba], empty,
    detached:rejected(isolated, 16), edges:[...edgeFlags(new Uint8Array(9).fill(1), 3)],
    files:[modelFiles('m').weights, encoderFiles('t').tokenizer]};
""")
    cases = observe_module(output, ("aseprite.mjs", "pixelsprite.mjs"), source, '<canvas width="8" height="4"></canvas>')
    grid = {"schema": pixel_grid.PIXEL_GRID_SCHEMA, "width": 3, "height": 2,
            "colors": ["#00000000", "#ff004dff", "#ffffffff", "#29adffff"], "pixels": [[1, 2, 0], [3, 1, 0]]}
    padded = {**grid, "width": 4, "pixels": [[0, *row] for row in grid["pixels"]]}
    for case in cases:
        assert case["failures"] == 5 and case["unchanged"] and case["restored"]
        assert case["palettes"] == 8 and bytes(case["pixels"]) == pixel_grid.pixel_grid_rgba(padded, 2)
        assert bytes(case["rgba"]) == pixel_grid.pixel_grid_rgba(grid)
        assert case["empty"] == "empty" and case["detached"] == "detached_1_2px"
        assert case["edges"] == [1, 1, 1, 1, 0, 1, 1, 1, 1]
        assert case["files"] == ["m/onnx/decoder.f16", "t/tokenizer.json"]
    (output / "browser.json").write_text(json.dumps({
        "schema": "makimono-pixel-art-browser/1", "bundles": bundles, "model_loaded": False,
        "cases": cases}, indent=2) + "\n", encoding="utf-8")


def check_mermaid_browser(output, observe_module):
    """Render the actual upstream provider in Chromium, not a mock DOM."""
    source = entry_module({"./mermaid.min.mjs": {"default": "Mermaid"}}, """
if (Object.hasOwn(globalThis, 'mermaid') || Object.hasOwn(globalThis, '__esbuild_esm_mermaid_nm'))
    throw Error('Mermaid leaked a global export');
const root = document.getElementById('chart');
const diagram = input.diagram;
const observations = [];
for (const theme of ['default', 'dark']) {
    Mermaid.initialize({startOnLoad: false, securityLevel: 'strict', htmlLabels: false,
                        suppressErrorRendering: true, theme, maxTextSize: 65536, maxEdges: 256});
    const result = await Mermaid.render('cache-' + theme, diagram);
    // This input is a trusted static fixture. Untrusted Markdown must use a
    // separate isolated rendering document and image output, not innerHTML.
    root.innerHTML = result.svg;
    const svg = root.querySelector('svg');
    if (!svg || svg.querySelector('script,foreignObject') ||
        !['検査方式', '保存済み', '未保存', '直接探索'].every(label => svg.textContent.includes(label)))
        throw Error('missing SVG or label');
    const bounds = svg.getBoundingClientRect();
    observations.push({theme, width: bounds.width, height: bounds.height});
}
let invalid = false;
try { await Mermaid.parse('flowchart TD\\nA[unfinished'); } catch { invalid = true; }
window.receipt = {observations, invalid, document_width: document.documentElement.scrollWidth,
                  globals: Object.hasOwn(globalThis, 'mermaid')};
""", data={"diagram": "flowchart TD\nA[検査方式] -->|保存済み| B[復元]\nA -.->|未保存| C[直接探索]"})
    evidence = observe_module(output, "mermaid.min.mjs", source,
                              '<main id="chart"></main>', "#chart{min-width:0;width:100%}#chart svg{max-width:100%;height:auto}")
    for observed in evidence:
        assert observed["invalid"] and not observed["globals"]
        assert observed["document_width"] <= observed["width"]
        assert [row["theme"] for row in observed["observations"]] == ["default", "dark"]
        assert all(0 < row["width"] <= observed["width"] and row["height"] > 0
                   for row in observed["observations"])
    receipt = json.loads((output / "mermaid.build.json").read_text())
    notices = receipt["sources"]["mermaid-notices"]
    assert notices["tarball_integrity"] == receipt["sources"]["mermaid"]["tarball_integrity"]
    assert "MIT" in (output / "mermaid.LICENSE.txt").read_text()
    (output / "mermaid.browser.json").write_text(json.dumps({
        "schema": "makimono-mermaid-browser/1",
        "bundle_sha256": receipt["bundle"]["sha256"], "cases": evidence,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def check_plotly_browser(output, observe_module):
    bundle = (output / "plotly.js").read_bytes()
    traces = [
        {"type": "scatter", "x": ["一", "二"], "y": [2, 4]},
        {"type": "bar", "x": ["一", "二"], "y": [2, 4]},
        {"type": "heatmap", "x": ["一", "二"], "y": ["甲", "乙"], "z": [[1, None], [3, 4]], "showscale": False},
        {"type": "pie", "labels": ["一", "二"], "values": [2, 4], "textinfo": "label"},
        {"type": "waterfall", "x": ["一", "二"], "y": [2, 4], "measure": ["relative", "relative"]},
        {"type": "sankey", "node": {"label": ["一", "二"]}, "link": {"source": [0], "target": [1], "value": [2]}},
    ]
    # Python declares both delivered engines and their public exports.
    # No authored loader call or per-library runtime wrapper is necessary.
    body = [
        await_(js.newPlot(js.document.getElementById("chart"),
                         [{"type": "bar", "y": [3, 5, 8]}], js.layout, js.config)),
        await_(js.react(js.root, [{"type": "bar", "y": [8, 5, 3]}], js.layout, js.config)),
    ]
    source = entry_module({"./plotly.js": {"default": "Plotly", "newPlot": "newPlot",
                                               "react": "react", "purge": "purge", "renderFigure": "renderFigure"},
                           "./exceljs.mjs": ("Workbook",)}, body,
        data={"traces": traces, "sheet": "測定値", "row": [3, 5]}, consts={
            "book": new(js.Workbook),
            "sheet": js.book.addWorksheet(js.input.sheet),
            "row": js.sheet.addRow(js.input.row).values.slice(1),
            "root": js.document.getElementById("chart"),
            "observations": [],
            "layout": {"height": 280, "margin": {"l": 45, "r": 20, "t": 25, "b": 40}, "showlegend": False},
            "config": {"displayModeBar": False, "responsive": True},
            "label": "日本語</script>🧬",
            "metadata": {"__proto__": {"value": 7}},
            "initialized": await_(js.Promise.resolve(JSExpr("row[0] + row[1]"))),
        })
    source += """
if (root._fullData[0].type !== 'bar' || root.data[0].y.join(',') !== '8,5,3')
    throw Error('symbolic newPlot/react sequence did not render in order');
purge(root);
for (const trace of input.traces) {
    await newPlot(root, [trace], layout, config);
    if (!root.querySelector('.main-svg') || root._fullData[0].type !== trace.type)
        throw Error('missing rendered trace ' + trace.type);
    if (trace.type === 'heatmap' && root.data[0].z[0][1] !== null)
        throw Error('missing value changed');
    observations.push(root._fullData[0].type);
    purge(root);
}
await newPlot(root, [input.traces[0]], layout, config);
await renderFigure(root, {data: [{...input.traces[0], y: row}], layout, config},
                   {layout: {title: {text: '測定値'}, font: {color: 'rgb(180, 0, 0)'}},
                    config: {displayModeBar: false}});
if (root.data[0].y.join(',') !== '3,5') throw Error('renderFigure did not update');
if (root.layout.title.text !== '測定値') throw Error('caller layout options were lost');
if (root._fullLayout.font.color !== 'rgb(180, 0, 0)') throw Error('theme inheritance must be opt-in');
const themedFigure = {data: [{...input.traces[0], y: row}], config,
                     layout: {...layout, title: {text: '測定値'}, xaxis: {tickangle: 15}, yaxis: {range: [0, 8]}}};
const inherited = {color: getComputedStyle(root).color, family: getComputedStyle(root).fontFamily};
await renderFigure(root, themedFigure, {inheritTheme: true});
if (root._fullLayout.font.color !== inherited.color || root._fullLayout.font.family !== inherited.family ||
    getComputedStyle(root.querySelector('.xtick text')).fill !== inherited.color)
    throw Error('the rendered figure did not inherit the host font and color');
// A later render reads the current host style; caller font family/size and axis
// fields survive partial overrides, while inherited ink owns the final color.
root.style.color = inherited.color === 'rgb(227, 231, 235)' ? 'rgb(23, 27, 31)' : 'rgb(227, 231, 235)';
root.style.fontFamily = 'monospace';
themedFigure.layout.font = {family: 'serif', size: 14, color: 'red'};
const themeOptions = {inheritTheme: true, layout: {font: {size: 17}, xaxis: {zeroline: false}, yaxis: {tickangle: 20}}};
const originals = JSON.stringify([themedFigure.layout, themeOptions]);
await renderFigure(root, themedFigure, themeOptions);
const ink = getComputedStyle(root).color;
if (root._fullLayout.font.family !== 'serif' || root._fullLayout.font.size !== 17 ||
    root._fullLayout.font.color !== ink || getComputedStyle(root.querySelector('.xtick text')).fill !== ink)
    throw Error('inherited color or caller font precedence was lost');
if (root._fullLayout.xaxis.tickangle !== 15 || root._fullLayout.xaxis.zeroline !== false ||
    root._fullLayout.yaxis.tickangle !== 20 || root._fullLayout.yaxis.range.join(',') !== '0,8')
    throw Error('partial theme options lost figure axis fields');
if (root._fullLayout.paper_bgcolor !== 'rgba(0,0,0,0)' || root._fullLayout.plot_bgcolor !== 'rgba(0,0,0,0)' ||
    root._fullLayout.xaxis.gridcolor !== 'rgba(128,128,128,.3)' || root._fullLayout.yaxis.gridcolor !== 'rgba(128,128,128,.3)')
    throw Error('transparent surfaces or inherited grid style were lost');
if (JSON.stringify([themedFigure.layout, themeOptions]) !== originals)
    throw Error('theme application mutated the caller layout or options');
// Lines and ticks are readable too, on every axis, unless the figure names their color.
const many = {data: [{...input.traces[0], y: row}, {...input.traces[0], y: row, yaxis: 'y2'}], config,
              layout: {...layout, xaxis: {range: [0, 1], showline: true, ticks: 'outside'},
                       yaxis2: {overlaying: 'y', color: 'rgb(180, 0, 0)'}}};
await renderFigure(root, many, {inheritTheme: true});
const axes = root._fullLayout;
const lines = [axes.yaxis.zerolinecolor, axes.xaxis.linecolor, axes.xaxis.tickcolor, axes.yaxis2.color, axes.yaxis2.gridcolor];
if (lines.join(' ') !== [ink, ink, ink, 'rgb(180, 0, 0)', 'rgba(128,128,128,.3)'].join(' '))
    throw Error('an axis kept a color its page can hide: ' + lines);
// The page's theme changes after the drawing: ink follows, a reader's zoom stays, and a hidden figure waits until it is shown.
const painted = () => {   // the labels leave the page for a moment while Plotly draws them again
    const label = root.querySelector('.xtick text');
    return label && getComputedStyle(label).fill;
};
const settled = async want => {
    for (let frame = 0; frame < 60 && painted() !== want; frame += 1) await new Promise(requestAnimationFrame);
    if (painted() !== want || root._fullLayout.yaxis.zerolinecolor !== want || root._fullLayout.yaxis2.color !== 'rgb(180, 0, 0)')
        throw Error('the drawn figure did not follow its page: ' + painted() + ' / ' + want);
};
await Plotly.relayout(root, {'xaxis.range': [-0.25, 0.75]});
root.style.color = '';
document.body.style.color = 'rgb(201, 211, 221)';
await settled('rgb(201, 211, 221)');
root.style.display = 'none';
document.body.style.color = 'rgb(31, 41, 51)';
await new Promise(requestAnimationFrame);
const width = root._fullLayout.width;
root.style.display = '';
await settled('rgb(31, 41, 51)');
if (root._fullLayout.xaxis.range.join(',') !== '-0.25,0.75' || root._fullLayout.width !== width)
    throw Error('following the theme lost the zoom or the size');
document.body.style.color = '';
root.style.color = ink;
await renderFigure(root, themedFigure, themeOptions);
const prior = globalThis.__makimonoPriorPlotly;
const actual = Object.getOwnPropertyDescriptor(globalThis, 'Plotly');
if (prior === undefined ? actual !== undefined :
    !actual || actual.value !== prior || actual.enumerable || !actual.configurable || !actual.writable)
    throw Error('Plotly changed the preexisting global descriptor');
const bounds = root.getBoundingClientRect();
window.receipt = {version: Plotly.version, types: observations, updated: [...root.data[0].y],
                  sheet: sheet.name, import_mode: 'static', symbolic_body: true,
                  plotly_global_preexisting: prior !== undefined,
                  theme_inheritance: {initial_color: inherited.color, initial_family: inherited.family,
                                      updated_color: ink, caller_family: root._fullLayout.font.family,
                                      caller_size: root._fullLayout.font.size},
                  label, proto_ok: Object.hasOwn(metadata, '__proto__') &&
                      metadata.__proto__.value === 7 && Object.getPrototypeOf(metadata) === Object.prototype,
                  initializer_value: initialized,
                  chart_width: bounds.width, viewport: innerWidth,
                  document_width: document.documentElement.scrollWidth};
"""

    evidence = observe_module(output, ("plotly.js", "exceljs.mjs"), source,
        '<main id="chart" aria-label="Plotly chart"></main>', "#chart{width:100%;min-width:0}")
    for observed in evidence:
        assert observed["version"] == "4.1.2"
        assert observed["types"] == [trace["type"] for trace in traces]
        assert observed["updated"] == [3, 5]
        assert observed["sheet"] == "測定値" and observed["import_mode"] == "static"
        assert observed["symbolic_body"]
        assert observed["plotly_global_preexisting"] == (observed["width"] == 1280 and observed["theme"] == "github-like")
        assert observed["theme_inheritance"]["initial_color"] != observed["theme_inheritance"]["updated_color"]
        assert observed["theme_inheritance"]["initial_family"]
        assert observed["theme_inheritance"]["caller_family"] == "serif"
        assert observed["theme_inheritance"]["caller_size"] == 17
        assert observed["label"] == "日本語</script>🧬" and observed["proto_ok"]
        assert observed["initializer_value"] == 8
        assert 0 < observed["chart_width"] <= observed["width"]
        assert observed["document_width"] <= observed["width"]
    (output / "plotly.browser.json").write_text(json.dumps({
        "schema": "makimono-plotly-browser/1", "bundle_sha256": hashlib.sha256(bundle).hexdigest(),
        "exceljs_bundle_sha256": hashlib.sha256((output / "exceljs.mjs").read_bytes()).hexdigest(),
        "cases": evidence}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def check_shiki(output, observe_module):
    """🎨 Build time (Python → Node) colors the code; the browser shows that HTML with no highlighter JS or CSS."""
    receipt = json.loads((output / "shiki.build.json").read_text())
    code = 'def 開く(巻物):\n    return "</script>" + 巻物  # 🧬'
    built = call_node(output / "shiki.mjs", "codeToHtml", [code, {"lang": "python"}])
    assert built.startswith('<pre class="shiki') and "</script>" not in built and "開く" in built and "🧬" in built
    assert "light-dark(#D73A49, #F97583)" in built                      # `def`/`return` in both themes, inline
    assert call_node(output / "shiki.mjs", "codeToHtml", [code, {"lang": "py"}]) == built      # alias of python
    plain = call_node(output / "shiki.mjs", "codeToHtml", ["<b>&"])     # no language: escaped text, no colors inside
    assert "&#x3C;b>&#x26;" in plain and "<b>" not in plain
    with pytest.raises(Exception):                                      # an unregistered grammar is refused, not guessed
        call_node(output / "shiki.mjs", "codeToHtml", ["x", {"lang": "cobol"}])
    source = entry_module({"./shiki.mjs": ("codeToHtml", "languages")}, """
root.innerHTML = input.built;
const keyword = [...root.querySelectorAll('span')].find(span => span.textContent === 'def');
const ink = scheme => { root.style.colorScheme = scheme; return getComputedStyle(keyword).color; };
window.receipt = {light: ink('light'), dark: ink('dark'), languages,
    same: codeToHtml(input.code, {lang: 'python'}) === input.built,
    block_width: root.querySelector('pre').getBoundingClientRect().width,
    viewport: innerWidth, document_width: document.documentElement.scrollWidth};
""", data={"code": code, "built": built}, consts={"root": js.document.getElementById("code")})
    cases = observe_module(output, "shiki.mjs", source, '<main id="code" aria-label="Code"></main>',
                           "#code pre{overflow:auto;max-width:100%}")
    for row in cases:
        assert (row["light"], row["dark"]) == ("rgb(215, 58, 73)", "rgb(249, 117, 131)")   # #D73A49 / #F97583
        assert row["same"]                                              # browser and Node: the same bytes, the same HTML
        assert set(receipt["languages"]) <= set(row.pop("languages"))
        assert 0 < row["block_width"] <= row["viewport"] and row["document_width"] <= row["viewport"]
    (output / "shiki.browser.json").write_text(json.dumps({
        "schema": "makimono-shiki-browser/1", "bundle_sha256": receipt["bundle"]["sha256"],
        "cases": cases}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


@pytest.mark.parametrize(("text", "options"), [
    ("", {}), (" \n", {}), (None, {}), ("あ", {"voice": "taro"}), ("あ", {"reading": ""}),
    ("あ", {"speed": 0.2}), ("あ", {"speed": 4.1}), ("あ", {"speed": float("nan")}), ("あ", {"speed": True}),
])
def test_japanese_speech_refuses_bad_arguments_before_node(text, options, tmp_path):
    with pytest.raises(ValueError):
        japanese_speech_wav(text, tmp_path / "missing", **options)


READINGS = "```toon\nreadings[2]{text,reading}:\n  辛い,からい\n  Python,/ˈpaɪθən/\n```\n"


@pytest.fixture
def voice(tmp_path):
    """🔊 The functions of the module a page imports, called in Node with no engine beside it."""
    module = tmp_path / "voice.mjs"
    module.write_text(voice_module(), encoding="utf-8")
    return lambda name, *args: call_node(module, name, args)


def test_speech_voice_catalogue_is_local_and_rejects_unknown_choices(voice):
    from makimono import speech_voice_catalogue
    rows = speech_voice_catalogue()
    assert rows == voice("voiceCatalogue")
    assert [row["id"] for row in rows] == ["mame:mio", "mame:yamato", "mame:heart", "mame:michael"]
    assert [row["languages"] for row in rows] == [["ja", "en"], ["ja", "en"], ["en"], ["en"]]
    assert all(row["speech"] and row["wav"] and not row["singing"] and not row["pitch"] for row in rows)
    assert all(row["license_file"] == "mame-tts.LICENSE.txt" for row in rows)
    # Consumers pass attribution into finished work from the catalogue itself,
    # instead of restating provider terms in each workshop.
    assert all(row["credit"].startswith("mame-tts (Apache-2.0)") for row in rows)
    assert all("mame-tts.LICENSE.txt" in row["credit"] for row in rows)
    assert all(row["source_url"].startswith("https://github.com/shunmoridev/mame-tts/tree/") for row in rows)
    rows[0]["languages"].clear()
    assert speech_voice_catalogue()[0]["languages"] == ["ja", "en"]
    for options in ({"engine": "remote"}, {"engine": "mame", "voice": "full"},
                    {"engine": "kome", "voice": "yamato"}, {"speed": 0.1}, {"speed": True}):
        # These choices refuse before even attempting to load the absent local engines.
        assert "refused" in voice("speak", [[["あ", None]]], options)


def test_a_pronunciation_as_english_sounds_and_as_katakana(voice):
    for ipa, sounds, kana in (
            ("ˈpaɪθən", "P AY1 TH AX0 N", "パイサン"), ("rɛd", "R EH1 D", "レッド"), ("riːd", "R IY1 D", "リード"), ("ðə", "DH AX0", "ザ"),
            ("ˈmjuːzɪk", "M Y UW1 Z IH0 K", "ミュージック"), ("kəmˈpjuːtər", "K AX0 M P Y UW1 T ER0", "カンピューター"), ("kɑːr", "K AA1 R", "カー"),
            ("ˌælɡəˈrɪðəm", "AE2 L G AX0 R IH1 DH AX0 M", "アルガリザム"), ("θæŋk juː", "TH AE1 NG K|Y UW1", "サンク ユー"),
            ("bɔ̃ʒuʁ", "B AO1 N ZH UW0 R", "ボンジューア")):
        words = voice("sounds", ipa)
        assert "|".join(map(" ".join, words)) == sounds and voice("katakana", words) == kana


def test_the_ruby_of_a_manuscript_is_what_the_voice_says(voice):
    title, words = _runs(READINGS + "# 辛い\nPython を{学|まな}ぶ。\n")
    assert voice("pieces", title, False) == [["辛い", "からい"]]
    assert voice("pieces", words, False) == [["Python を学ぶ。", "パイサン をまなぶ。"]]
    assert voice("pieces", words, True) == [{"words": [["P", "AY1", "TH", "AX0", "N"]], "ipa": "/ˈpaɪθən/"}, [" を学ぶ。", " をまなぶ。"]]
    for wrong in ("/ʘ/", "/ˈ/"):
        assert "no sound" in voice("speak", [[["a", wrong]]])["refused"]
    for folder in ("./kome-tts", None):
        with pytest.raises(ValueError, match="ending in /"):
            voice_module(kome=folder)


def test_speech_with_pronunciations(tmp_path, observe_module):
    """🫘 mame-tts, delivered in upstream's own layout, says a pronunciation inside Japanese and tells two readings of a word apart."""
    tool = os.environ.get("MAKIMONO_JS_ADOPT")
    if not tool:
        pytest.skip("real browser asset lane not requested")
    builder = runpy.run_path(str(BUILDER / "build.py"))
    adopt, output = tmp_path / "adopt", tmp_path / "日本語 site"
    builder["prepare_adopted"]("mame-tts", adopt, tool)
    receipt = builder["build_adopted"]("mame-tts", output, adopt, tool)
    folder = output / "mame-tts"
    assert {path.relative_to(folder).as_posix() for path in folder.rglob("*") if path.is_file()} == set(receipt["files"]) >= {
        "src/index.js", "models/english.bin", "NOTICE", "package.json"}
    license_text = (output / "mame-tts.LICENSE.txt").read_text(encoding="utf-8")
    for notice in ("Apache License", "Carnegie Mellon University", "Nara Institute of Science and Technology", "Kokoro-82M"):
        assert notice in license_text

    def speak(text, **options):
        said = save_japanese_speech(text, folder, tmp_path / "a.wav", **options)
        data = (tmp_path / "a.wav").read_bytes()
        assert max(map(abs, memoryview(data[44:]).cast("h"))) > 3000 and len(data) == 44 + 2 * round(said["seconds"] * 24000)
        return data, said["readings"]

    mixed, readings = speak(READINGS + "今日は、Python を学ぶ。辛い料理！")
    assert len(readings) == 2 and "/ˈpaɪθən/" in readings[0] and "カライ" in readings[1]
    assert speak(READINGS + "今日は、Python を学ぶ。辛い料理！")[0] == mixed        # another process, the same bytes
    assert speak("I {read|/riːd/} it.")[0] != speak("I {read|/rɛd/} it.")[0]
    assert len({speak("{Python|/ˈpaɪθən/}です。", voice=voice)[0] for voice in ("mio", "yamato", "heart", "michael")}) == 4
    assert [len(speak(text)[1]) for text in ("{a|/eɪ/}。{b|/biː/}？ 終わり", "{a|/eɪ/}、{b|/biː/}")] == [3, 1]
    for wrong, options, why in (("…🌾", {}, "nothing to read"), ("あ", {"voice": "full"}, "this folder's voice"), ("あ", {"reading": "ア"}, "kome-tts's")):
        with pytest.raises(ValueError, match=why):
            speak(wrong, **options)

    # 🔊 The module a page imports: nothing is fetched until it speaks, and then a pronunciation opens mame-tts, not kome-tts.
    (output / "voice.mjs").write_text(voice_module(), encoding="utf-8")
    sentence = "今日は、{Python|/ˈpaɪθən/}を学ぶ。"
    from makimono import speech_voice_catalogue
    voice_text = "The sample is ready."
    catalogue = speech_voice_catalogue()
    expected = {row["id"]: hashlib.sha256(speak(voice_text, voice=row["voice"])[0]).hexdigest() for row in catalogue}
    assert len(set(expected.values())) == 4
    cases = observe_module(output, ("voice.mjs", *("mame-tts/" + name for name in receipt["files"])), entry_module({"./voice.mjs": ("speak", "voiceCatalogue")}, """
const fetched = () => performance.getEntriesByType('resource').filter(entry => entry.name.includes('-tts/')).length;
const catalogue = voiceCatalogue(), copy = voiceCatalogue(); copy[0].languages.length = 0;
const unknown = await speak(input.voiceRuns, {engine:'mame',voice:'invented'});
const before = fetched(), spoken = await speak(input.runs), random = Math.random();
const hashes = {};
for (const row of catalogue) {
  const result = await speak(input.voiceRuns, {engine:row.engine,voice:row.voice});
  hashes[row.id] = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',result.wav)), b=>b.toString(16).padStart(2,'0')).join('');
}
const fresh = voiceCatalogue();
let missing;
try { await speak([[['あ', null]]]); } catch (error) { missing = true; }
window.receipt = {before, bytes: spoken.wav.length, noise: Math.random() !== random, missing, refused: (await speak([[['a', '/ʘ/']]])).refused,
  hashes, fresh, unknown:unknown.refused};
""", data={"runs": _runs(sentence), "voiceRuns": _runs(voice_text)}), "<main>voice</main>", secure=True, absent="kome-tts")
    assert len(cases) == 4
    for case in cases:
        assert case["before"] == 0 and case["bytes"] == len(speak(sentence)[0]) and case["noise"] and case["missing"] and "ʘ" in case["refused"]
        assert case["fresh"] == catalogue and case["hashes"] == expected and "unknown voice" in case["unknown"]


def test_japanese_speech(tmp_path, observe_module):
    """🌾 kome-tts speaks for real from exactly the delivered files, in Node through Python and in Chromium."""
    tool = os.environ.get("MAKIMONO_JS_ADOPT")
    if not tool:
        pytest.skip("real browser asset lane not requested")
    builder = runpy.run_path(str(BUILDER / "build.py"))
    provider = builder["ADOPTED"]["kome-tts"]
    adopt, output = tmp_path / "adopt", tmp_path / "日本語 site"
    builder["prepare_adopted"]("kome-tts", adopt, tool)
    receipt = builder["build_adopted"]("kome-tts", output, adopt, tool)
    assert builder["build_adopted"]("kome-tts", tmp_path / "repeat", adopt, tool) == receipt
    folder = output / "kome-tts"
    assert {path.name for path in folder.iterdir()} == set(receipt["files"]) == {
        Path(row[1]).name for key, row in provider["files"].items() if key != "kome-tts-license"}
    license_text = (output / "kome-tts.LICENSE.txt").read_text(encoding="utf-8")
    for notice in ("Apache License", "unofficial derivative", "Nara Institute of Science and Technology"):
        assert notice in license_text
    assert builder["summoning_plan"]("kome-tts", output)["route"] == "esm-plus-assets"

    def sound(data):
        with wave.open(io.BytesIO(data)) as audio:
            assert (audio.getframerate(), audio.getsampwidth(), audio.getnchannels()) == (24000, 2, 1)
            assert len(data) == 44 + 2 * audio.getnframes()
            samples = memoryview(audio.readframes(audio.getnframes())).cast("h")
        assert max(map(abs, samples)) > 3000, "silent"
        return len(samples) / 24000

    number = random.randint(1, 10 ** 8)
    texts = {"short": "今日のお米は、とてもおいしい。", "long": "今日はいい天気ですね。" * 20,
             "symbols": f"{number}円（税込）で、-3.5℃、100%！？", "lines": "\n改行\nあり\n", "latin": "TTS test"}
    spoken = {name: japanese_speech_wav(text, folder) for name, text in texts.items()}
    seconds = {name: sound(data) for name, data in spoken.items()}
    assert 1 < seconds["short"] < 6 and seconds["long"] > 20, (number, seconds)
    assert japanese_speech_wav(texts["short"], folder) == spoken["short"]          # another process, the same bytes
    assert len({japanese_speech_wav(texts["short"], folder, voice=voice) for voice in KOME_VOICES}) == 3
    assert sound(japanese_speech_wav(texts["short"], folder, speed=2)) < seconds["short"] < sound(
        japanese_speech_wav(texts["short"], folder, speed=.5))
    for text in ("…🌾", "한국어", "ー", "漢字" * 300):
        with pytest.raises(ValueError, match="cannot read this text"):
            japanese_speech_wav(text, folder)
    corrected = save_japanese_speech("東雲さんです。", folder, tmp_path / "声.wav", reading="シノノメサンデ'ス")
    assert corrected["readings"] == ["シノノメサンデ'ス"] and corrected == json.loads(json.dumps(corrected))
    assert sound((tmp_path / "声.wav").read_bytes()) == pytest.approx(corrected["seconds"])

    names = tuple("kome-tts/" + name for name in receipt["files"])
    cases = observe_module(output, names, entry_module({"./kome-tts/index.js": ("load", "wav")}, """
const kome = await load();
const engine = await (await fetch('./kome-tts/kome.wasm')).arrayBuffer();
const bytes = await crypto.subtle.digest('SHA-256', wav(kome.speak(input)));
window.receipt = {sha256: new Uint8Array(bytes).toHex(), imports: WebAssembly.Module.imports(new WebAssembly.Module(engine)).length};
""", data=texts["short"]), "<main>kome-tts</main>", secure=True)
    assert len(cases) == 4
    for case in cases:      # the engine imports nothing, so it reaches neither network nor files; Node's WAV, byte for byte
        assert case["imports"] == 0 and case["sha256"] == hashlib.sha256(spoken["short"]).hexdigest()
    fixed = [save_japanese_speech(text, folder, tmp_path / "a.wav")["readings"] for text in (
        "辛い料理が好きだ。", "{辛|から}い料理が好きだ。", READINGS + "辛い料理が好きだ。", "{東雲|しののめ}さんです。", "東雲さんです。", "{red|/rɛd/}です。")]
    assert "ツラ" in fixed[0][0] and "カラ" in fixed[1][0] and fixed[1] == fixed[2] and "レッド" in fixed[5][0].replace("'", "")
    assert fixed[3] == fixed[4]     # already read so: the engine keeps the pitch it knows for the word
    with pytest.raises(ValueError, match="this folder's voice"):
        japanese_speech_wav("あ", folder, voice="yamato")
    evidence = ROOT / "test-results/browser-modules/kome-tts"
    evidence.mkdir(parents=True, exist_ok=True)
    (evidence / "speech.json").write_text(json.dumps({
        "schema": "makimono-kome-tts-speech/1", "files": receipt["files"], "seconds": seconds, "number": number,
        "browser": cases}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def test_sculta_native_module(tmp_path, observe_module):
    """Use the native GPL source locally; only the observation is a CI artifact."""
    tool = os.environ.get("MAKIMONO_JS_ADOPT")
    if not tool:
        pytest.skip("real browser asset lane not requested")
    tool = Path(tool).resolve()
    builder = runpy.run_path(str(BUILDER / "build.py"))
    provider = builder["ADOPTED"]["sculta"]
    adopt, local, repeat = tmp_path / "adopt", tmp_path / "local", tmp_path / "repeat"
    builder["prepare_adopted"]("sculta", adopt, tool)
    receipt = builder["build_adopted"]("sculta", local, adopt, tool)
    assert builder["build_adopted"]("sculta", repeat, adopt, tool) == receipt
    assert {p.name for p in local.iterdir()} == {"sculta.mjs", "sculta.LICENSE.txt", "sculta.build.json"}
    for path in local.iterdir():
        assert path.read_bytes() == (repeat / path.name).read_bytes()
    data = (local / "sculta.mjs").read_bytes()
    assert data == (adopt / provider["files"]["sculta"][1]).read_bytes()
    assert receipt["module"]["sha256"] == hashlib.sha256(data).hexdigest()
    assert b"GNU GENERAL PUBLIC LICENSE" in (local / "sculta.LICENSE.txt").read_bytes()
    origin = provider["origin"]
    # The matching GPL runtime stays in the temporary workspace, never in
    # test-results. The receipt separately identifies the exact test binary.
    CLI.run_command(CLI.Command([sys.executable, "-S", str(tool), "--root", str(adopt),
                                  "add", origin["repository"], origin["ref"], "wasm/sculta.wasm",
                                  "--name", "sculta-test-wasm", "--dest", "assets/sculta",
                                  "--license", origin["license"], "--allow-license"]),
                    cwd=adopt, timeout=180, check=True, max_output_bytes=4_000_000)
    wasm = (adopt / "assets/sculta/sculta.wasm").read_bytes()
    assert hashlib.sha1(b"blob " + str(len(wasm)).encode("ascii") + b"\0" + wasm).hexdigest() == (
        "48c3e1498bf185e954d1af8a9bd56edf15ae418a")
    (local / "sculta.wasm").write_bytes(wasm)
    source = entry_module({"./sculta.mjs": ("loadSculta", "renderPng", "drawSvg")}, r"""
const code = 'part = box(2, 3, 4)';
const wasm = await WebAssembly.compileStreaming(fetch('./sculta.wasm'));
const engine = await loadSculta(wasm);
const session = engine.createSession();
let geometry, glb, invalid = false;
try {
    const obs = session.eval(code, {strict: true});
    geometry = {ok: obs.ok, approximate: obs.boolean_approximate, ...session.invariants('part')};
    const bytes = session.exportBytes('glb');
    const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    glb = view.getUint32(0, true) === 0x46546c67 && view.getUint32(4, true) === 2 &&
          view.getUint32(8, true) === bytes.length;
    try {
        invalid = session.eval('part = unknown_function(1)', {strict: true}).ok === false;
    } catch (_) { invalid = true; }
} finally { session.free(); }
let corrupt = false;
try { await loadSculta(new Uint8Array([0, 1, 2])); } catch (_) { corrupt = true; }
const png = await renderPng(code, 128, {wasm, strict: true});
const svg = await drawSvg(code, {wasm, strict: true});
window.receipt = {geometry, glb, invalid, corrupt, imports: WebAssembly.Module.imports(wasm).length,
    png: [137,80,78,71,13,10,26,10].every((value, i) => png[i] === value),
    svg: /<svg\b/.test(svg), noGlobal: typeof window.ScultaEngine === 'undefined'};
""")
    cases = observe_module(local, ("sculta.mjs", "sculta.wasm"), source, '<div></div>')
    for case in cases:
        facts = case["geometry"]
        assert facts["ok"] and not facts["approximate"]
        assert facts["watertight"] and facts["non_manifold_edges"] == 0
        assert facts["size"] == [2, 3, 4] and facts["volume"] == 24 and facts["surface_area"] == 52
        assert case["imports"] == 0
        assert all(case[key] for key in ("glb", "png", "svg", "invalid", "corrupt", "noGlobal"))
    output = ROOT / "test-results/browser-modules/sculta"
    output.mkdir(parents=True, exist_ok=True)
    (output / "browser.json").write_text(json.dumps({
        "schema": "makimono-sculta-browser/1", "module_sha256": receipt["module"]["sha256"],
        "test_wasm_sha256": hashlib.sha256(wasm).hexdigest(), "cases": cases,
    }, indent=2) + "\n", encoding="utf-8")


def test_p2l_native_module(tmp_path, observe_module):
    """Import the real MIT player; the pinned WASM is a temporary test input only."""
    tool = os.environ.get("MAKIMONO_JS_ADOPT")
    if not tool:
        pytest.skip("real browser asset lane not requested")
    tool = Path(tool).resolve()
    builder = runpy.run_path(str(BUILDER / "build.py"))
    provider = builder["ADOPTED"]["p2l"]
    adopt, repeat = tmp_path / "adopt", tmp_path / "repeat"
    output = ROOT / "test-results/browser-modules/p2l"
    builder["prepare_adopted"]("p2l", adopt, tool)
    receipt = builder["build_adopted"]("p2l", output, adopt, tool)
    assert builder["build_adopted"]("p2l", repeat, adopt, tool) == receipt
    assert {p.name for p in repeat.iterdir()} == {"p2l.mjs", "p2l.LICENSE.txt", "p2l.build.json"}
    for p in repeat.iterdir():
        assert p.read_bytes() == (output / p.name).read_bytes()
    data = (output / "p2l.mjs").read_bytes()
    assert data == (adopt / provider["files"]["p2l"][1]).read_bytes()
    assert receipt["module"]["sha256"] == hashlib.sha256(data).hexdigest()
    assert receipt["module"]["bytes"] == len(data)
    assert "PSD2Live contributors" in (output / "p2l.LICENSE.txt").read_text(encoding="utf-8")

    # Acquire the separate upstream MIT runtime only for the test, outside
    # test-results (the CI publication directory). No model/artwork is needed.
    wasm_path = "targets/web/src/main/resources/io/github/psd2live/targets/web/p2l_runtime.wasm"
    origin = provider["origin"]
    CLI.run_command(CLI.Command([sys.executable, "-S", str(tool), "--root", str(adopt),
                                  "add", origin["repository"], origin["ref"], wasm_path,
                                  "--name", "p2l-test-runtime", "--dest", "assets/p2l", "--license", "MIT"]),
                    cwd=adopt, timeout=180, check=True, max_output_bytes=4_000_000)
    wasm = (adopt / "assets/p2l/p2l_runtime.wasm").read_bytes()
    assert hashlib.sha1(b"blob " + str(len(wasm)).encode("ascii") + b"\0" + wasm).hexdigest() == (
        "d36e0bcf4648dd95105223fbd5dceffb86888402")
    (repeat / "p2l_runtime.wasm").write_bytes(wasm)
    source = entry_module({"./p2l.mjs": ("P2LPlayer",)}, """
const response = await fetch('./p2l_runtime.wasm');
const {instance} = await WebAssembly.instantiate(await response.arrayBuffer(), {});
let rejected = false;
try {
    await P2LPlayer.fromBytes(document.querySelector('canvas'), instance.exports, new Uint8Array([1,2,3,4]));
} catch (error) {
    rejected = String(error).includes('The rig could not be loaded:');
}
window.receipt = {
    exports: Object.keys(await import('./p2l.mjs')),
    api: ['create', 'fromBytes'].every(key => typeof P2LPlayer[key] === 'function'),
    motion: ['play', 'lookAt', 'lipSync'].every(key => typeof P2LPlayer.prototype[key] === 'function'),
    noGlobal: typeof window.P2LPlayer === 'undefined',
    rejected,
};
""")
    cases = observe_module(repeat, ("p2l.mjs", "p2l_runtime.wasm"), source, '<canvas></canvas>')
    for case in cases:
        assert case["exports"] == ["P2LPlayer"]
        assert case["api"] and case["motion"] and case["noGlobal"] and case["rejected"]
    (output / "browser.json").write_text(json.dumps({
        "schema": "makimono-p2l-browser/1", "module_sha256": receipt["module"]["sha256"],
        "test_wasm_sha256": hashlib.sha256(wasm).hexdigest(),
        "model_rendered": False, "cases": cases,
    }, indent=2) + "\n", encoding="utf-8")


def check_formframe_browser(root, tool, evidence_dir, observe_module):
    """Exercise the local job interface. Only observations go into the CI artifact."""
    builder = runpy.run_path(str(BUILDER / "build.py"))
    adopt, output, repeat = root / "adopt", root / "output", root / "repeat"
    builder["prepare_adopted"]("formframe", adopt, tool)
    receipt = builder["build_adopted"]("formframe", output, adopt, tool)
    assert builder["build_adopted"]("formframe", repeat, adopt, tool) == receipt
    assert {p.name for p in output.iterdir()} == {"formframe.mjs", "formframe.LICENSE.txt", "formframe.build.json"}
    for path in output.iterdir():
        assert path.read_bytes() == (repeat / path.name).read_bytes()
    module = output / "formframe.mjs"
    assert receipt["bundle"]["sha256"] == hashlib.sha256(module.read_bytes()).hexdigest()
    assert (output / "formframe.LICENSE.txt").read_bytes() == (adopt / "assets/formframe/LICENSE").read_bytes()
    schema = json.loads((adopt / "assets/formframe/job.schema.json").read_bytes())
    model = {"output": "立方体.glb", "script": "cube = box(1, 1, 1)"}
    still = {"model": model["output"], "frame": 0, "width": 96, "height": 96, "output": "静止画.png"}
    sequence = {"model": model["output"], "output": "frames", "format": "png_seq", "width": 96, "height": 96,
                "start_frame": 0, "end_frame": 2, "fps": 24,
                "camera": {"target": [0, 0, 0], "distance": 3, "fov_deg": 45,
                           "orbit_arc": {"yaw_start_deg": 0, "yaw_end_deg": 90, "pitch_deg": 10,
                                         "start_frame": 0, "end_frame": 2}}}
    jobs = [["make-model", model], ["shot", still], ["shot", sequence]]
    expected = [{"op": op, **fields} for op, fields in jobs]
    for args, job in zip(jobs, expected, strict=True):
        assert json.loads(call_node(module, "jobJSON", args)) == job
    source = entry_module({"./formframe.mjs": ("operations", "jobJSON")}, """
const failures = [
    ["constructor"], ["__proto__"], ["unknown"], ["shot", null], ["shot", []],
    ["inspect", {}], ["shot", {op:"inspect"}], ["shot", {modle:"cube.glb"}],
    ["shot", {camera:{distance:NaN}}], ["inspect", {model:undefined}],
    ["shot", {camera:new Map()}], ["shot", {frame:2**53}],
];
window.receipt = {
    jobs: input.map(args => JSON.parse(jobJSON(...args))),
    operations: Object.keys(operations),
    immutable: Object.isFrozen(operations) && Object.isFrozen(operations.shot.fields),
    required: operations.inspect.required,
    rejected: failures.every(args => {
        try { jobJSON(...args); return false; } catch (error) { return error instanceof TypeError; }
    }),
};
""", data=jobs)
    cases = observe_module(output, module.name, source, "<main>FormFrame</main>")
    for case in cases:
        assert case["operations"] == [ref["$ref"].removeprefix("#/$defs/op_") for ref in schema["oneOf"]]
        assert len(case["operations"]) == 42 and case["required"] == ["model"]
        assert case["jobs"] == expected and case["immutable"] and case["rejected"]
    (evidence_dir / "formframe-browser.json").write_text(json.dumps({
        "schema": "makimono-formframe-browser/1", "bundle": receipt["bundle"],
        "sources": receipt["sources"], "cases": cases,
    }, indent=2) + "\n", encoding="utf-8")


def check_media_modules(tmp, evidence, tool, observe_module):
    """Exercise only small local media, with actual delivered modules and the existing browser lane."""
    builder = runpy.run_path(str(BUILDER / "build.py"))
    names = ("mediabunny", "jimp", "tone-midi", "osmd", "gifenc", "crunch-glass")
    output = tmp / "built"
    evidence.mkdir(parents=True, exist_ok=True)
    costs = {}
    for name in names:
        root = tmp / name
        builder["prepare_adopted"](name, root, tool)
        receipt = builder["build_adopted"](name, output, root, tool)
        assert builder["build_adopted"](name, tmp / "repeat", root, tool) == receipt
        provider = builder["ADOPTED"][name]
        metrics = receipt["module" if provider.get("native") else "bundle"]
        data = (output / provider["output"]).read_bytes()
        assert metrics["bytes"] == len(data) and metrics["sha256"] == hashlib.sha256(data).hexdigest()
        assert (output / f"{name}.LICENSE.txt").stat().st_size > 0
        if provider.get("native"):
            assert data == (root / provider["files"][name][1]).read_bytes()
        plan = builder["summoning_plan"]
        costs[name] = plan(name, output, max_bytes=2_000_000, max_joules=10)
        assert costs[name]["route"] == "esm" and costs[name]["decision"] == "review"
        assert costs[name]["artifact"]["raw_bytes"] == len(data)
        assert costs[name]["estimated_joules"] is None
        assert "energy-estimate-unavailable" in costs[name]["reasons"]
        assert "byte-budget-exceeded" in plan(name, output, max_bytes=len(data)-1)["reasons"]
        assert plan(name, output, max_bytes=len(data), max_joules=10,
                    estimated_joules=1, estimate_basis="hypothetical test scenario: 2 W * 0.5 s")["decision"] == "within-budget"
        # Keep evidence, not redistributable provider binaries (MPL source and bundled notices need review).
        shutil.copyfile(output / f"{name}.build.json", evidence / f"{name}.build.json")
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="4.0"><work><work-title>Studio fixture</work-title></work>
<part-list><score-part id="P1"><part-name>Piano</part-name></score-part></part-list>
<part id="P1"><measure number="1"><attributes><divisions>1</divisions>
<key><fifths>0</fifths></key><time><beats>4</beats><beat-type>4</beat-type></time>
<clef><sign>G</sign><line>2</line></clef></attributes>
<note><pitch><step>C</step><octave>4</octave></pitch><duration>1</duration><type>quarter</type></note>
<note><pitch><step>E</step><octave>4</octave></pitch><duration>1</duration><type>quarter</type></note>
<note><pitch><step>G</step><octave>4</octave></pitch><duration>2</duration><type>half</type></note>
</measure></part></score-partwise>"""
    source = entry_module({name: "./" + builder["ADOPTED"][name]["output"] for name in names}, """
const import_ms = {}, operation_ms = {};
const timedImport = async name => {
    const started = performance.now();
    const value = await load(name);
    import_ms[name] = performance.now() - started;
    return value;
};
const refuse = async f => { try { await f(); return false; } catch { return true; } };
const {Midi} = await timedImport("tone-midi");
let started = performance.now();
const midi = new Midi();
midi.header.setTempo(120);
const track = midi.addTrack();
track.name = "Studio";
track.addNote({midi:60, ticks:0, durationTicks:240, velocity:0.5});
track.addNote({midi:67, ticks:240, durationTicks:480, velocity:1});
const midiBytes = midi.toArray();
const restored = new Midi(midiBytes);
const midiResult = {name: restored.tracks[0].name, tempo: restored.header.tempos[0].bpm,
    notes: restored.tracks[0].notes.map(n => [n.midi, n.ticks, n.durationTicks, n.velocity]),
    bytes: midiBytes.length, bad: await refuse(() => new Midi(Uint8Array.of(0,1)))};
operation_ms["tone-midi"] = performance.now() - started;

const {Jimp, JimpMime} = await timedImport("jimp");
started = performance.now();
const picture = new Jimp({width:4, height:3, color:0x0000ffff});
picture.setPixelColor(0xff0000ff, 1, 1);
const cropped = picture.clone().crop({x:1, y:1, w:2, h:2});
const png = await picture.getBuffer(JimpMime.png);
const jpeg = await picture.getBuffer(JimpMime.jpeg);
const restoredPng = await Jimp.read(png);
const jimpResult = {
    crop: [cropped.width, cropped.height],
    cropPixel: cropped.getPixelColor(0, 0),
    png: [png[0], png[1], png[2], png[3]],
    jpeg: [jpeg[0], jpeg[1]],
    read: [restoredPng.width, restoredPng.height, restoredPng.getPixelColor(1, 1)],
    bad: await refuse(() => Jimp.read(Uint8Array.of(0, 1, 2))),
};
operation_ms.jimp = performance.now() - started;

const {OpenSheetMusicDisplay} = await timedImport("osmd");
started = performance.now();
const root = document.getElementById("score");
const score = new OpenSheetMusicDisplay(root, {backend:"svg", autoResize:false, drawTitle:true});
await score.load(input.xml);
score.render();
const osmdResult = {svg:root.querySelectorAll("svg").length,
    paths:root.querySelectorAll("svg path").length,
    title:root.textContent.includes("Studio fixture")};
osmdResult.bad = await refuse(() => score.load(new DOMParser().parseFromString("<bad/>", "application/xml")));
operation_ms.osmd = performance.now() - started;

const {GIFEncoder, quantize, applyPalette} = await timedImport("gifenc");
started = performance.now();
const encoder = GIFEncoder();
for (const color of [[255,0,0,255], [0,0,255,255]]) {
    const rgba = new Uint8Array([...color,...color,...color,...color]);
    const palette = quantize(rgba, 2);
    encoder.writeFrame(applyPalette(rgba,palette),2,2,{palette,delay:100,repeat:0});
}
encoder.finish();
const gifBytes = encoder.bytes();
const decoder = new ImageDecoder({type:"image/gif", data:gifBytes});
await decoder.tracks.ready;
const frames = decoder.tracks.selectedTrack.frameCount;
const canvas = document.createElement("canvas");
canvas.width = canvas.height = 2;
const ctx = canvas.getContext("2d");
const pixels = [], durations = [];
for (let i=0;i<frames;i++) {
    const {image} = await decoder.decode({frameIndex:i});
    ctx.drawImage(image,0,0);
    pixels.push([...ctx.getImageData(0,0,1,1).data]);
    durations.push(image.duration);
    image.close();
}
decoder.close();
const gifResult = {header:new TextDecoder().decode(gifBytes.subarray(0,6)),
    trailer:gifBytes.at(-1), bytes:gifBytes.length, frames, pixels, durations};
operation_ms.gifenc = performance.now() - started;

// 🔊 crunch-code glass: offline render only, so no AudioContext, gesture or speaker output is involved.
const {prepareGlass, breakGlass} = await timedImport("crunch-glass");
started = performance.now();
const offline = new OfflineAudioContext(2, 32000, 32000), voices = [];
const sfx = {ctx:offline, overBudget:volume => volume > 0.1,
    _route:node => node.connect(offline.destination), track:source => voices.push(source)};
breakGlass(sfx, 1, 0);                      // not prepared yet: nothing is scheduled
const unprepared = voices.length;
prepareGlass();
const crash = (breakGlass(sfx, 1, 0), voices[0]?.buffer);
prepareGlass();                             // a second prepare keeps the rendered buffer
breakGlass(sfx, 2, 0);                      // over the caller's voice budget: refused
const rendered = await offline.startRendering();
const peaks = [0, 1].map(c => rendered.getChannelData(c).reduce((m, v) => Math.max(m, Math.abs(v)), 0));
const glassResult = {unprepared, voices:voices.length, channels:crash.numberOfChannels,
    length:crash.length, rate:crash.sampleRate, peaks};
operation_ms["crunch-glass"] = performance.now() - started;

const {Output, BufferTarget, WavOutputFormat, WebMOutputFormat, AudioBufferSource,
       CanvasSource, Input, BufferSource, WAVE, WEBM, canEncodeVideo} = await timedImport("mediabunny");
started = performance.now();
const audioTarget = new BufferTarget();
const wav = new Output({format:new WavOutputFormat(),target:audioTarget});
const audio = new AudioBufferSource({codec:"pcm-s16"});
wav.addAudioTrack(audio);
const buffer = new AudioBuffer({length:800,numberOfChannels:1,sampleRate:8000});
buffer.getChannelData(0).fill(0.25);
await wav.start();
await audio.add(buffer);
audio.close();
await wav.finalize();
const audioInput = new Input({formats:[WAVE],source:new BufferSource(audioTarget.buffer)});
const wavResult = {bytes:audioTarget.buffer.byteLength, duration:await audioInput.computeDuration(),
    audio:!!(await audioInput.getPrimaryAudioTrack())};
audioInput.dispose();
const badInput = new Input({formats:[WAVE],source:new BufferSource(new Uint8Array(64))});
wavResult.bad = await refuse(() => badInput.getFormat());
badInput.dispose();
operation_ms["mediabunny-wav"] = performance.now() - started;

started = performance.now();
const supported = await canEncodeVideo("vp8",{width:32,height:32,bitrate:100000});
let videoResult = {supported};
if (supported) {
    const videoTarget = new BufferTarget();
    const webm = new Output({format:new WebMOutputFormat(),target:videoTarget});
    canvas.width = canvas.height = 32;
    const video = new CanvasSource(canvas,{codec:"vp8",bitrate:100000});
    webm.addVideoTrack(video);
    await webm.start();
    ctx.fillStyle = "red"; ctx.fillRect(0,0,32,32); await video.add(0,0.1);
    ctx.fillStyle = "blue"; ctx.fillRect(0,0,32,32); await video.add(0.1,0.1);
    video.close();
    await webm.finalize();
    const videoInput = new Input({formats:[WEBM],source:new BufferSource(videoTarget.buffer)});
    videoResult = {supported, bytes:videoTarget.buffer.byteLength,
        video:!!(await videoInput.getPrimaryVideoTrack()), duration:await videoInput.computeDuration()};
    videoInput.dispose();
}
operation_ms["mediabunny-webm"] = performance.now() - started;
window.receipt = {secure:window.isSecureContext, import_ms, operation_ms, midi:midiResult,
    jimp:jimpResult, osmd:osmdResult, gif:gifResult, glass:glassResult, wav:wavResult, webm:videoResult};
""", data={"xml": xml})
    cases = observe_module(output, tuple(builder["ADOPTED"][name]["output"] for name in names), source,
                           '<main><div id="score" style="width:280px"></div></main>', secure=True)
    for row in cases:
        assert row["secure"]
        assert set(row["import_ms"]) == set(names)
        assert all(ms >= 0 for ms in (*row["import_ms"].values(), *row["operation_ms"].values()))
        midi = row["midi"]
        assert midi["name"] == "Studio" and midi["tempo"] == pytest.approx(120)
        assert [n[:3] for n in midi["notes"]] == [[60, 0, 240], [67, 240, 480]]
        assert [n[3] for n in midi["notes"]] == pytest.approx([0.5, 1], abs=1/127)
        assert midi["bytes"] > 0 and midi["bad"]
        jimp = row["jimp"]
        assert jimp["crop"] == [2, 2] and jimp["cropPixel"] == 0xff0000ff
        assert jimp["png"] == [137, 80, 78, 71] and jimp["jpeg"] == [255, 216]
        assert jimp["read"] == [4, 3, 0xff0000ff] and jimp["bad"]
        assert row["osmd"]["svg"] > 0 and row["osmd"]["paths"] > 0
        assert row["osmd"]["title"] and row["osmd"]["bad"]
        gif = row["gif"]
        assert (gif["header"], gif["trailer"], gif["frames"]) == ("GIF89a", 59, 2)
        assert gif["pixels"] == [[255, 0, 0, 255], [0, 0, 255, 255]]
        assert gif["durations"] == [100_000, 100_000]
        glass = row["glass"]
        assert (glass["unprepared"], glass["voices"], glass["channels"]) == (0, 1, 2)
        assert (glass["length"], glass["rate"]) == (21760, 32000)   # ceil(32000 * 0.68), stereo
        assert all(0 < peak <= 0.066 for peak in glass["peaks"])        # normalized crash at gain 0.065
        assert row["wav"]["audio"] and row["wav"]["bytes"] > 1600 and row["wav"]["bad"]
        assert row["wav"]["duration"] == pytest.approx(0.1, abs=0.001)
        # Unsupported native codecs remain explicit; never report an unexecuted conversion as success.
        if row["webm"]["supported"]:
            assert row["webm"]["video"] and row["webm"]["bytes"] > 0
            assert row["webm"]["duration"] == pytest.approx(0.2, abs=0.02)
    (evidence / "media.browser.json").write_text(json.dumps({
        "schema": "makimono-media-browser/1", "costs": costs, "cases": cases,
        "scope": "routed local assets, per-page import and bounded operation wall milliseconds",
        "ram_bytes": None, "vram_bytes": None, "joules": None, "acquisition_ms": None,
    }, indent=2) + "\n", encoding="utf-8")


def check_design_modules(output, tool, observe_module):
    """Use the existing optional browser lane; build only once and compose native exports."""
    names = ("three", "anime", "lottie", "roughjs", "motion", "paperkit-2d", "paper-motion")
    builder = runpy.run_path(str(BUILDER / "build.py"))
    assets = {}
    for name in names:
        with tempfile.TemporaryDirectory(prefix="makimono-design-") as tmp:
            builder["prepare_adopted"](name, tmp, tool)
            receipt = builder["build_adopted"](name, output, tmp, tool)
            provider = builder["ADOPTED"][name]
            data = (output / provider["output"]).read_bytes()
            metrics = receipt["module"] if provider.get("native") else receipt["bundle"]
            assert metrics["sha256"] == hashlib.sha256(data).hexdigest()
            assert metrics["bytes"] == len(data)
            assert (output / (name + ".LICENSE.txt")).read_bytes()
            if provider.get("native"):
                assert data == (Path(tmp) / provider["files"][name][1]).read_bytes()
            assets[name] = metrics["sha256"]
    source = entry_module({
        "./three.mjs": ("Scene", "Color", "PerspectiveCamera", "WebGLRenderer", "Vector3"),
        "./anime.mjs": {"animate": "animeAnimate"},
        "./lottie.mjs": {"default": "lottie"},
        "./roughjs.mjs": {"default": "rough"},
        "./motion.mjs": {"animate": "motionAnimate"},
        "./paperkit-2d.mjs": ("paperSheet",),
        "./paper-motion.mjs": ("smootherstep",),
    }, """
const root = document.getElementById('design');
const svg = document.getElementById('sketch');
const sketch = rough.svg(svg);
const path = sketch.rectangle(2, 2, 30, 20, {seed: 123, fill: '#a54'});
svg.appendChild(path);
const repeat = sketch.rectangle(2, 2, 30, 20, {seed: 123, fill: '#a54'});
const paper = paperSheet({size: 32, seed: 17});
const paperAgain = paperSheet({size: 32, seed: 17});
const pixels = c => [...c.getContext('2d').getImageData(0, 0, 32, 32).data];
const target = {x: 0};
const tween = animeAnimate(target, {x: 100, duration: 1000, ease: 'linear', autoplay: false});
tween.seek(500);
const midpoint = target.x;
tween.cancel();
await motionAnimate(root, {opacity: 0.5}, {duration: 0.01});
const opacity = Number(getComputedStyle(root).opacity);
const scene = new Scene();
scene.background = new Color(0xff0000);
const renderer = new WebGLRenderer({antialias: false, preserveDrawingBuffer: true});
renderer.setSize(16, 16, false);
renderer.render(scene, new PerspectiveCamera());
const gl = renderer.getContext();
const pixel = new Uint8Array(4);
gl.readPixels(8, 8, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixel);
renderer.dispose();
const animation = lottie.loadAnimation({
    container: root, renderer: 'svg', loop: false, autoplay: false,
    animationData: {v: '5.12.2', fr: 30, ip: 0, op: 30, w: 32, h: 32, nm: 'fixture', ddd: 0, assets: [], layers: []}
});
if (!animation.isLoaded) await new Promise((resolve, reject) => {
    animation.addEventListener('DOMLoaded', resolve);
    animation.addEventListener('data_failed', reject);
});
animation.goToAndStop(10, true);
const lottieFrame = animation.currentFrame;
const lottieSVG = !!root.querySelector('svg');
animation.destroy();
window.receipt = {
    midpoint, opacity, pixel: [...pixel], length: new Vector3(3, 4, 0).length(),
    rough: path.querySelectorAll('path').length > 0 && path.outerHTML === repeat.outerHTML,
    paper: JSON.stringify(pixels(paper)) === JSON.stringify(pixels(paperAgain)),
    paperSize: [paper.width, paper.height], eased: smootherstep(0, 1, 0.5),
    lottieFrame, lottieSVG, removed: !root.querySelector('svg'),
    viewport: innerWidth, document_width: document.documentElement.scrollWidth
};
""")
    cases = observe_module(output, tuple(builder["ADOPTED"][name]["output"] for name in names), source,
                           '<svg id="sketch" width="40" height="30"></svg><main id="design"></main>',
                           software_gl=True)
    for row in cases:
        assert row["midpoint"] == pytest.approx(50)
        assert row["opacity"] == pytest.approx(0.5)
        assert row["pixel"][0] > 200 and max(row["pixel"][1:3]) < 10
        assert row["length"] == 5 and row["rough"] and row["paper"]
        assert row["paperSize"] == [32, 32] and row["eased"] == pytest.approx(0.5)
        assert row["lottieFrame"] == pytest.approx(10) and row["lottieSVG"] and row["removed"]
        assert row["document_width"] <= row["viewport"]
    (output / "browser.json").write_text(json.dumps({
        "schema": "makimono-design-browser/1", "modules": assets, "cases": cases,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


@contextmanager
def _module_playwright():
    """Lazily own one sync driver; nested sync_playwright() contexts are not supported."""
    with ExitStack() as stack:
        playwright = None

        def playwright_for():
            nonlocal playwright
            if playwright is None:
                from playwright.sync_api import sync_playwright
                playwright = stack.enter_context(sync_playwright())
            return playwright

        yield playwright_for


@contextmanager
def _module_browsers(playwright_for=None):
    """One browser per launch profile within the calling fixture; no shared page state."""
    with ExitStack() as stack:
        if playwright_for is None:
            playwright_for = stack.enter_context(_module_playwright())
        browsers = {}

        def browser_for(software_gl=False):
            profile = software_gl if software_gl == "webgpu" else bool(software_gl)
            if profile not in browsers:
                args = (["--enable-unsafe-webgpu", "--use-gl=angle", "--use-angle=swiftshader",
                         "--enable-unsafe-swiftshader"] if profile == "webgpu" else
                        ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] if profile else [])
                # Use Playwright directly, just as protocol_chromium does. PSWB owns rendering, not browser launch.
                executable_path = os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE") or None
                browser = playwright_for().chromium.launch(executable_path=executable_path, args=args)
                stack.callback(browser.close)
                browsers[profile] = browser
            return browsers[profile]

        yield browser_for


def test_module_browser_launch_reuses_profiles_and_closes(monkeypatch):
    sync_api = pytest.importorskip("playwright.sync_api")
    from unittest.mock import MagicMock, call

    driver = MagicMock()
    playwright = driver.__enter__.return_value
    plain, gl, webgpu = MagicMock(), MagicMock(), MagicMock()
    playwright.chromium.launch.side_effect = [plain, gl, webgpu]
    monkeypatch.setattr(sync_api, "sync_playwright", lambda: driver)
    monkeypatch.setenv("PLAYWRIGHT_CHROMIUM_EXECUTABLE", "/fixture/chromium")
    with _module_browsers() as browser_for:
        assert browser_for() is browser_for() is plain
        assert browser_for(True) is browser_for(True) is gl
        assert browser_for("webgpu") is browser_for("webgpu") is webgpu
        assert playwright.chromium.launch.call_args_list == [
            call(executable_path="/fixture/chromium", args=[]),
            call(executable_path="/fixture/chromium", args=[
                "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"]),
            call(executable_path="/fixture/chromium", args=[
                "--enable-unsafe-webgpu", "--use-gl=angle", "--use-angle=swiftshader",
                "--enable-unsafe-swiftshader"]),
        ]
        plain.close.assert_not_called()
        gl.close.assert_not_called()
        webgpu.close.assert_not_called()
    plain.close.assert_called_once_with()
    gl.close.assert_called_once_with()
    webgpu.close.assert_called_once_with()
    driver.__exit__.assert_called_once()

    # A native plain browser may coexist with independent software and ordinary
    # test browsers, but they must not start a second sync Playwright driver.
    driver = MagicMock()
    start = MagicMock(return_value=driver)
    monkeypatch.setattr(sync_api, "sync_playwright", start)
    chromium = driver.__enter__.return_value.chromium
    shared, software, ordinary = MagicMock(), MagicMock(), MagicMock()
    chromium.launch.side_effect = [shared, software, ordinary]
    with _module_playwright() as playwright_for:
        start.assert_not_called()
        with _module_browsers(playwright_for) as native:
            assert native() is shared
            with _module_browsers(playwright_for) as isolated:
                assert isolated(True) is software
            software.close.assert_called_once_with()
            with _module_browsers(playwright_for) as isolated:
                assert isolated() is ordinary and ordinary is not shared
            ordinary.close.assert_called_once_with()
            assert native() is shared
            shared.close.assert_not_called()
            driver.__exit__.assert_not_called()
        shared.close.assert_called_once_with()
        driver.__exit__.assert_not_called()
    start.assert_called_once_with()
    driver.__exit__.assert_called_once()


@pytest.fixture(scope="module")
def module_playwright_for():
    with _module_playwright() as playwright_for:
        yield playwright_for


@pytest.fixture(scope="module")
def native_browser_for(module_playwright_for):
    # Native ESM cases use the same launch profiles and separate browser contexts.
    # Keep the plain profile shared; software GL/WebGPU remain per-test.
    with _module_browsers(module_playwright_for) as browser_for:
        yield browser_for


@pytest.fixture
def observe_native_module(module_playwright_for, native_browser_for):
    with _module_browsers(module_playwright_for) as isolated:
        def browser_for(software_gl=False):
            return isolated(software_gl) if software_gl else native_browser_for()

        yield partial(_observe_module, browser_for=browser_for)


@pytest.fixture
def observe_module(module_playwright_for):
    # The optional browser lane alone calls this helper. Keep imports and startup
    # lazy so a skipped real-asset test still works in a browserless environment.
    with _module_browsers(module_playwright_for) as browser_for:
        yield partial(_observe_module, browser_for=browser_for)


def _observe_module(output, module, source, markup, css="", *, browser_for, software_gl=False, webgpu=False, absent=None, secure=False):
    """Observe the exact delivered module in the existing Chromium test lane.

    ``absent`` names a folder (below the page) the host does not serve: requests there are answered 404 and listed
    in each case as ``absent``, instead of failing as an unexpected request."""
    from pswlib import page as pagelib, theme as themelib, shared as sharedlib

    origin = "https://module-fixture.test" if secure else "http://module-fixture.test"
    names = (module,) if isinstance(module, str) else module
    bundles = {origin + "/nested/" + name: (output / name).read_bytes() for name in names}
    cases = []
    browser = browser_for("webgpu" if webgpu else software_gl)
    for width in (320, 1280):
        for theme in ("modern", "github-like"):
            with browser.new_context(viewport={"width": width, "height": 720}) as context:
                page = context.new_page()
                errors, external, missing = [], [], []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.add_init_script("""
                    addEventListener("error", e => { window.__makimonoModuleError = e.message || String(e.target?.src || "resource error"); }, true);
                    addEventListener("unhandledrejection", e => { window.__makimonoModuleError = String(e.reason); });
                """)
                if "plotly.js" in names and width == 1280 and theme == "github-like":
                    page.add_init_script("""
                        globalThis.__makimonoPriorPlotly = {marker: 17};
                        Object.defineProperty(globalThis, "Plotly", {
                            value: globalThis.__makimonoPriorPlotly,
                            writable: true, configurable: true, enumerable: false
                        });
                    """)
                document = pagelib.render_document(theme=theme, css=themelib.core_css(theme) + "\n" + css,
                    trusted_html=markup + sharedlib.module_script(source))
                def route(request):
                    url = request.request.url
                    if url == origin + "/nested/index.html":
                        request.fulfill(body=document, content_type="text/html; charset=utf-8")
                    elif url in bundles:
                        request.fulfill(body=bundles[url], content_type="application/wasm" if url.endswith(".wasm")
                                        else "text/javascript")
                    elif url == origin + "/favicon.ico":
                        request.fulfill(status=204, body=b"")
                    elif absent and url.startswith(origin + "/nested/" + absent):
                        missing.append(url.removeprefix(origin + "/nested/"))
                        request.fulfill(status=404, body=b"")
                    else:
                        external.append(url)
                        request.abort()
                page.route("**/*", route)
                page.goto(origin + "/nested/index.html")
                page.wait_for_function("window.receipt !== undefined || window.__makimonoModuleError !== undefined", timeout=30_000)
                module_error = page.evaluate("window.__makimonoModuleError ?? null")
                assert module_error is None and not errors and not external, (module_error, errors, external)
                observed = page.evaluate("window.receipt")
                cases.append({"theme": theme, "width": width, **observed, **({"absent": missing} if absent else {})})

    return cases


def test_browser_module_shared_launch_keeps_receipts_independent(
    tmp_path, module_playwright_for, native_browser_for, observe_native_module
):
    if not os.environ.get("MAKIMONO_JS_ADOPT"):
        pytest.skip("real npm asset lane not requested")
    (tmp_path / "fixture.mjs").write_text("export const label = '日本語';", encoding="utf-8")
    source = entry_module({"./fixture.mjs": ("label",)}, """
const previous = localStorage.getItem('prior');
localStorage.setItem('prior', label);
window.receipt = {label, previous, globals: Object.hasOwn(window, 'oldModule')};
window.oldModule = label;
""")
    def observe(browser_for):
        return _observe_module(tmp_path, "fixture.mjs", source, "<main>Fixture</main>",
                               browser_for=browser_for)
    with _module_browsers(module_playwright_for) as independent:
        independent_browser = independent()
        expected = observe(independent)
    assert not independent_browser.is_connected()
    first = native_browser_for()
    assert observe_native_module(tmp_path, "fixture.mjs", source, "<main>Fixture</main>") == expected
    assert observe_native_module(tmp_path, "fixture.mjs", source, "<main>Fixture</main>") == expected
    assert native_browser_for() is first
    assert not first.contexts
    browser_for = observe_native_module.keywords["browser_for"]
    software = browser_for(True)
    assert software is not first and software is browser_for(True)
    assert browser_for() is first and first.is_connected()
    assert len(expected) == 4
    assert all(row["label"] == "日本語" and row["previous"] is None and not row["globals"]
               for row in expected)


@pytest.mark.parametrize("name,package,version,member,license_id", [
    ("fflate", "fflate", "0.8.3", "esm/browser.js", "MIT"),
    ("wavesurfer", "wavesurfer.js", "8.1.2", "dist/wavesurfer.esm.js", "BSD-3-Clause"),
    ("3dmol", "3dmol", "2.5.5", "build/3Dmol.es6-min.js", "BSD-3-Clause"),
    ("temml", "temml", "0.14.0", "dist/temml.mjs", "MIT"),
    ("flechette", "@uwdata/flechette", "2.8.1", "dist/flechette.mjs", "BSD-3-Clause"),
    ("numpy-ts", "numpy-ts", "1.8.0", "dist/numpy-ts.browser.js", "MIT"),
    ("transformers", "@huggingface/transformers", "4.3.2", "dist/transformers.min.js", "Apache-2.0"),
    ("rapier", "@dimforge/rapier3d-compat", "0.21.0", "dist/rapier.mjs", "Apache-2.0"),
])
def test_native_browser_modules(name, package, version, member, license_id, monkeypatch, observe_native_module):
    """Adopt official ESM byte-for-byte without any JS build."""
    tool = os.environ.get("MAKIMONO_JS_ADOPT")
    if not tool:
        pytest.skip("real npm asset lane not requested")
    output = ROOT / "test-results/browser-modules/native" / name
    builder = runpy.run_path(str(BUILDER / "build.py"))
    with monkeypatch.context() as no_node:
        no_node.setenv("PATH", "")
        builder["prepare_adopted"](name, output, tool)
        built = builder["build_adopted"](name, output / "site", output, tool)
    lock = json.loads((output / "js.lock.json").read_text(encoding="utf-8"))
    rows = {row["name"]: row for row in lock["files"]}
    assert set(rows) == {name, name + "-license"} and len(lock["files"]) == 2
    row = rows[name]
    adopted = "assets/" + name + ".mjs"
    assert (row["package"], row["version"], row["path"], row["destination"]) == (package, version, member, adopted)
    assert row["license"] == rows[name + "-license"]["license"] == license_id
    assert row["tarball_integrity"] == rows[name + "-license"]["tarball_integrity"]
    data = (output / adopted).read_bytes()
    assert len(data) == row["bytes"]
    assert hashlib.sha256(data).hexdigest() == row["sha256"]
    module = "site/" + name + ".mjs"
    assert built["native"] and built["module"]["sha256"] == row["sha256"]
    assert (output / module).read_bytes() == data and (output / "site" / (name + ".LICENSE.txt")).is_file()
    assert row["tarball_integrity"] == builder["ADOPTED"][name]["origin"]["tarball_integrity"]
    if name == "fflate":
        assert row["tarball_integrity"] == "sha512-tbZNuJrLwGUp3zshBtdy4W+ORxZuIh8a5ilyIEQDC5rY1f3U20JMry0Ll3WBzU58EZKsEuJFXhb5gwv8CsPvgA=="
    cases = globals()["check_" + name.replace("-", "_") + "_browser"](output, module, observe_native_module)
    (output / "browser.json").write_text(json.dumps({
        "schema": "makimono-native-browser/1", "module": name,
        "sha256": row["sha256"], "cases": cases,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def check_wavesurfer_browser(output, module, observe_module):
    # Generate one second of mono 8-bit PCM; no real recordings or network.
    with io.BytesIO() as stream:
        with wave.open(stream, "wb") as audio:
            audio.setparams((1, 1, 8000, 0, "NONE", "not compressed"))
            audio.writeframes(bytes(128 + round(80 * math.sin(i * math.tau * 440 / 8000)) for i in range(8000)))
        encoded = base64.b64encode(stream.getvalue()).decode("ascii")
    source = entry_module({"./" + module: {"default": "WaveSurfer"}}, """
const root = document.getElementById('waveform');
const wave = WaveSurfer.create({container: root, height: 64, waveColor: '#58a'});
const pcm = Uint8Array.from(atob(input.wav), ch => ch.charCodeAt(0));
try {
    await wave.loadBlob(new Blob([pcm], {type: 'audio/wav'}));
    const canvas = wave.getWrapper().querySelector('canvas');
    const pixels = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height).data;
    const rect = canvas.getBoundingClientRect();
    const result = {
        duration: wave.getDuration(), painted: pixels.some((value, idx) => idx % 4 === 3 && value > 0),
        canvas_width: rect.width, canvas_height: rect.height, viewport: innerWidth,
        document_width: document.documentElement.scrollWidth, playing: wave.isPlaying(),
    };
    wave.destroy();
    window.receipt = {...result, removed: root.childElementCount === 0};
} catch (error) {
    wave.destroy();
    throw error;
}
""", data={"wav": encoded})
    cases = observe_module(output, module, source, '<main id="waveform"></main>', "#waveform{width:100%;min-width:0}")
    for row in cases:
        assert row["duration"] == pytest.approx(1, abs=0.01)
        assert row["painted"] and row["removed"] and not row["playing"]
        assert 0 < row["canvas_width"] <= row["viewport"] and row["canvas_height"] > 0
        assert row["document_width"] <= row["viewport"]
    return cases


def check_rapier_browser(output, module, observe_module):
    """Await init, drop a ball under gravity, and reject use before init."""
    source = entry_module(
        {"./" + module: ("init", "World", "RigidBodyDesc", "ColliderDesc")},
        """
const refuse = async f => { try { await f(); return false; } catch { return true; } };
const before = await refuse(async () => new World({x: 0, y: -9.81, z: 0}));
await init();
const world = new World({x: 0, y: -9.81, z: 0});
const body = world.createRigidBody(RigidBodyDesc.dynamic().setTranslation(0, 10, 0));
world.createCollider(ColliderDesc.ball(0.5), body);
const start = body.translation().y;
for (let i = 0; i < 60; i++) world.step();
const end = body.translation().y;
world.free();
window.receipt = {before, start, end, fell: end < start - 1};
""",
    )
    cases = observe_module(output, module, source, "<main>Rapier</main>")
    for row in cases:
        assert row["before"] and row["fell"]
        assert row["start"] == pytest.approx(10, abs=1e-6)
        assert row["end"] < 9
    return cases


def check_fflate_browser(output, module, observe_module):
    files = {"日本語/🧬.txt": "核酸\n".encode(), "bytes.bin": bytes(range(256)), "empty": b""}
    with io.BytesIO() as stream:
        with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, data in files.items():
                archive.writestr(name, data)
        original = base64.b64encode(stream.getvalue()).decode("ascii")
    source = entry_module(
        {"./" + module: ("zipSync", "unzipSync")},
        js.Object.assign(js.window, {"receipt": {"read": js.read, "archive": js.to64(js.archive)}}),
        data={"archive": original, "files": {name: base64.b64encode(data).decode("ascii")
                                             for name, data in files.items()}},
        consts={
            "from64": JSExpr("text => Uint8Array.from(atob(text), c => c.charCodeAt(0))"),
            "to64": JSExpr("data => btoa(String.fromCharCode(...data))"),
            "restored": js.unzipSync(js.from64(js.input.archive)),
            "read": js.Object.fromEntries(js.Object.entries(js.restored).map(
                JSExpr("([key, value]) => [key, to64(value)]"))),
            "archive": js.zipSync(js.Object.fromEntries(js.Object.entries(js.input.files).map(
                JSExpr("([key, value]) => [key, from64(value)]")))),
        },
    )
    cases = observe_module(output, module, source, "<main>ZIP</main>")
    for row in cases:
        assert {name: base64.b64decode(data) for name, data in row.pop("read").items()} == files
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(row.pop("archive")))) as archive:
            assert set(archive.namelist()) == set(files)
            assert archive.testzip() is None
            assert {name: archive.read(name) for name in files} == files
        row.update(files=len(files), exact_roundtrip=True)
    return cases


def check_3dmol_browser(output, module, observe_module):
    # Explicit synthetic PDB; this is a delivery/render contract, not a force field.
    pdb = (
        "HETATM    1  C1  LIG A   1       0.125   1.250   2.500  1.00  0.00           C  \n"
        "HETATM    2  O1  LIG A   1       1.375   1.250   2.500  1.00  0.00           O  \n"
        "CONECT    1    2\nCONECT    2    1\nEND\n"
    )
    source = entry_module({"./" + module: ("createViewer",)}, """
viewer.setStyle({}, {stick: {}, sphere: {scale: 0.3}});
viewer.zoomTo();
viewer.render();
const atoms = () => model.selectedAtoms({}).map(a => [a.serial, a.elem, a.x, a.y, a.z]);
const before = atoms();
const view = Array.from(viewer.getView());
viewer.rotate(45, 'y');
viewer.render();
const canvas = root.querySelector('canvas');
if (!canvas) throw Error('no molecular canvas');
const rect = canvas.getBoundingClientRect();
window.receipt = {before, after: atoms(), rotated: JSON.stringify(view) !== JSON.stringify(Array.from(viewer.getView())),
    canvas_width: rect.width, canvas_height: rect.height, viewport: innerWidth,
    document_width: document.documentElement.scrollWidth, png: viewer.pngURI()};
""", data={"pdb": pdb}, consts={
        "root": js.document.getElementById("molecule"),
        "viewer": js.createViewer(js.root, {"backgroundColor": "white"}),
        "model": js.viewer.addModel(js.input.pdb, "pdb", {"keepH": True}),
    })
    cases = observe_module(output, module, source, '<main id="molecule" aria-label="Molecule"></main>',
        "#molecule{position:relative;width:100%;height:280px;min-width:0}", software_gl=True)
    expected = [[1, "C", .125, 1.25, 2.5], [2, "O", 1.375, 1.25, 2.5]]
    for row in cases:
        assert row["before"] == row["after"] == expected
        assert row["rotated"]
        assert 0 < row["canvas_width"] <= row["viewport"] and row["canvas_height"] > 0
        assert row["document_width"] <= row["viewport"]
        image = row.pop("png")
        assert image.startswith("data:image/png;base64,")
        png = base64.b64decode(image.split(",", 1)[1])
        assert png.startswith(b"\x89PNG\r\n\x1a\n")
        (output / f"3dmol-{row['width']}-{row['theme']}.png").write_bytes(png)
        row["fixture"] = "synthetic two-atom PDB"
        row["render_mode"] = "software WebGL requested"
    return cases


def node_bridge(output, module, exports, body):
    """🏗 The build-time side of a delivered module: Python writes a small entry beside it and calls its exports in Node."""
    bridge = output / (module.removesuffix(".mjs") + "-bridge.mjs")
    bridge.write_text(entry_module({"./" + Path(module).name: exports}, body), encoding="utf-8")
    return bridge


def check_temml_browser(output, module, observe_module):
    # 🧮 Build time writes the MathML (Python → Node); the browser lays it out by itself, with no math JS on the page.
    tex = r"x = \frac{-b \pm \sqrt{b^2 - 4ac}}{2a} \text{ （解）}"
    bridge = node_bridge(output, module, {"default": "temml"},
                         "export const mathml = (tex, options) => temml.renderToString(tex, options);")
    built = call_node(bridge, "mathml", [tex, {"displayMode": True}])
    assert built.startswith("<math") and built.endswith("</math>")
    assert all(part in built for part in ("<mfrac>", "<msqrt>", "<msup>", "（解）", 'display="block"'))
    assert call_node(bridge, "mathml", [tex, {"displayMode": True}]) == built
    with pytest.raises(Exception):                                      # a broken formula stops the build when asked to
        call_node(bridge, "mathml", [r"\frac{a", {"throwOnError": True}])
    source = entry_module({"./" + module: {"default": "temml"}}, """
root.innerHTML = input.built;
const rect = selector => root.querySelector(selector).getBoundingClientRect();
const [above, below] = [...root.querySelector('mfrac').children].map(node => node.getBoundingClientRect());
window.receipt = {same: temml.renderToString(input.tex, {displayMode: true}) === input.built, version: temml.version,
    math_width: rect('math').width, math_height: rect('math').height,
    stacked: above.height > 0 && below.height > 0 && above.bottom <= below.top + 1,
    viewport: innerWidth, document_width: document.documentElement.scrollWidth};
""", data={"tex": tex, "built": built}, consts={"root": js.document.getElementById("formula")})
    cases = observe_module(output, module, source, '<main id="formula" aria-label="Formula"></main>')
    for row in cases:
        assert row["same"] and row["version"] == "0.14.0"               # browser and Node: the same MathML text
        assert row["stacked"]                                           # numerator above denominator: a drawn fraction
        assert 0 < row["math_width"] <= row["viewport"] and row["math_height"] > 0
        assert row["document_width"] <= row["viewport"]
    return cases


def check_flechette_browser(output, module, observe_module):
    # 🏹 A table leaves Node as Arrow IPC bytes, passes through Python untouched, and is read back in the browser.
    table = {"名前": ["巻物", "🧬", None], "値": [3.5, None, -0.25], "数": [1, 2, 3]}
    bridge = node_bridge(output, module, ("tableFromArrays", "tableToIPC", "tableFromIPC"), """
const to64 = bytes => btoa(Array.from(bytes, byte => String.fromCharCode(byte)).join(''));
export const write = (columns, format) => to64(tableToIPC(tableFromArrays(columns), {format}));
export const read = text => tableFromIPC(Uint8Array.from(atob(text), c => c.charCodeAt(0))).toArray();
""")
    stream, file = (call_node(bridge, "write", [table, kind]) for kind in ("stream", "file"))
    raw = base64.b64decode(file)
    assert base64.b64decode(stream)[:4] == b"\xff\xff\xff\xff"          # IPC stream: the continuation marker
    assert raw[:8] == b"ARROW1\0\0" and raw[-6:] == b"ARROW1"            # IPC file: Arrow's magic at both ends
    rows = [dict(zip(table, values)) for values in zip(*table.values())]
    assert call_node(bridge, "read", [stream]) == call_node(bridge, "read", [file]) == rows
    with pytest.raises(Exception):                                      # bytes that are not Arrow are refused
        call_node(bridge, "read", [base64.b64encode(b"not arrow").decode()])
    source = entry_module({"./" + module: ("tableFromIPC", "tableToIPC")}, """
const from64 = text => Uint8Array.from(atob(text), c => c.charCodeAt(0));
const tables = [input.stream, input.file].map(text => tableFromIPC(from64(text)));
const again = tableToIPC(tables[0], {format: 'stream'});
window.receipt = {rows: tables.map(table => table.toArray()), names: tables[0].names, count: tables[0].numRows,
    rewritten: btoa(Array.from(again, byte => String.fromCharCode(byte)).join(''))};
""", data={"stream": stream, "file": file})
    cases = observe_module(output, module, source, "<main>Arrow IPC</main>")
    for row in cases:
        assert row.pop("rows") == [rows, rows] and row["names"] == list(table) and row["count"] == 3
        assert call_node(bridge, "read", [row.pop("rewritten")]) == rows   # and back: browser → Python → Node
        row.update(columns=len(table), exact_roundtrip=True)
    return cases


def check_numpy_ts_browser(output, module, observe_module):
    # 🔢 The same module computes in Node and in the browser; plain Python arithmetic is the independent witness.
    dice = random.Random()
    value = lambda: dice.choice((-1, 1)) * dice.randint(1, 9) * 10.0 ** -dice.randint(0, 3)   # A×10^-N, drawn per run
    a, b = ([[value() for _ in range(3)] for _ in range(2)] for _ in range(2))
    names = ("array", "matmul", "mean", "sum", "linspace", "zeros", "log")
    calc = """({a, b}) => {
    const A = array(a), B = array(b);
    return {matmul: matmul(A, B.T).tolist(), mean: mean(A), columns: sum(A, 0).tolist(), shape: A.shape,
            reshaped: A.reshape(3, 2).tolist(), ramp: linspace(0, 1, 5).tolist(), zeros: zeros([2, 2]).tolist(),
            log: log(array([1, Math.E * Math.E])).tolist(), dtype: A.dtype};
}"""
    bridge = node_bridge(output, module, names, "export const calc = " + calc + ";")
    flat = [x for row in a for x in row]
    expected = {"matmul": [[sum(x * y for x, y in zip(row, other)) for other in b] for row in a],
                "mean": sum(flat) / 6, "columns": [sum(column) for column in zip(*a)], "shape": [2, 3],
                "reshaped": [flat[0:2], flat[2:4], flat[4:6]], "ramp": [0, .25, .5, .75, 1],
                "zeros": [[0, 0], [0, 0]], "log": [0, 2], "dtype": "float64"}
    def close(got, want):
        if isinstance(want, list):
            return len(got) == len(want) and all(map(close, got, want))
        return got == want if isinstance(want, str) else math.isclose(got, want, rel_tol=1e-12, abs_tol=1e-12)
    built = call_node(bridge, "calc", [{"a": a, "b": b}])
    assert set(built) == set(expected) and all(close(built[key], expected[key]) for key in expected), (a, b, built)
    with pytest.raises(Exception):                                      # shapes that cannot be multiplied are refused
        call_node(bridge, "calc", [{"a": a, "b": [[1.0, 2.0]]}])
    source = entry_module({"./" + module: names}, "window.receipt = (" + calc + ")(input);", data={"a": a, "b": b})
    cases = observe_module(output, module, source, "<main>numpy-ts</main>")
    for row in cases:
        assert all(close(row[key], expected[key]) for key in expected), (a, b, row)
        assert all(row.pop(key) == built[key] for key in expected)      # browser and Node agree to the last bit
        row.update(a=a, b=b, same_as_node=True)
    return cases


def check_transformers_browser(output, module, observe_module):
    # 🤗 What runs from the delivered module alone: a tokenizer built from a fixture (Python's lookup is the witness).
    # The ONNX Runtime engine is a separate folder (onnxruntime-web, run in test_browser_engines): the page says
    # where it is, and the module asks there and nowhere else. No model runs here.
    vocab = {"[UNK]": 0, "[CLS]": 1, "[SEP]": 2, "巻": 3, "物": 4, "を": 5, "開": 6, "く": 7}
    text = "巻物を開く🧬"
    expected = [vocab["[CLS]"], *(vocab.get(char, vocab["[UNK]"]) for char in text), vocab["[SEP]"]]
    tokenizer = {"version": "1.0", "truncation": None, "padding": None, "added_tokens": [], "normalizer": None,
                 "pre_tokenizer": {"type": "Split", "pattern": {"Regex": ""}, "behavior": "Isolated", "invert": False},
                 "post_processor": {"type": "TemplateProcessing", "pair": [], "single": [
                     {"SpecialToken": {"id": "[CLS]", "type_id": 0}}, {"Sequence": {"id": "A", "type_id": 0}},
                     {"SpecialToken": {"id": "[SEP]", "type_id": 0}}], "special_tokens": {
                     name: {"id": name, "ids": [vocab[name]], "tokens": [name]} for name in ("[CLS]", "[SEP]")}},
                 "decoder": None, "model": {"type": "WordLevel", "vocab": vocab, "unk_token": "[UNK]"}}
    source = entry_module({"./" + module: ("PreTrainedTokenizer", "Tensor", "matmul", "env")}, """
env.allowRemoteModels = false;
env.backends.onnx.wasm.wasmPaths = new URL('./engine/', location.href).href;    // the page names the engine's folder
const tokenizer = new PreTrainedTokenizer(input.tokenizer, {unk_token: '[UNK]', cls_token: '[CLS]', sep_token: '[SEP]'});
const started = performance.now();
const ids = tokenizer.encode(input.text);
const firstMs = performance.now() - started;
const repeatedAt = performance.now();
const repeatedIds = tokenizer.encode(input.text);
const repeatedMs = performance.now() - repeatedAt;
const exactIds = tokenizer.encode(input.text, {add_special_tokens: false});
const square = new Tensor('float32', [1, 2, 3, 4], [2, 2]);
let engine = 'ran';
try { await matmul(square, square); } catch (error) { engine = 'absent'; }
window.receipt = {ids, repeatedIds, exactIds, inputUtf8Bytes: new TextEncoder().encode(input.text).length,
    firstMs, repeatedMs, decoded: tokenizer.decode(ids), version: env.version,
    dims: square.dims, engine};
""", data={"tokenizer": tokenizer, "text": text})
    cases = observe_module(output, module, source, "<main>Transformers.js</main>", absent="engine/")
    for row in cases:
        assert row["ids"] == expected and row["decoded"].replace(" ", "") == "[CLS]巻物を開く[UNK][SEP]"
        assert row["repeatedIds"] == expected
        assert row["exactIds"] == expected[1:-1]
        assert row["inputUtf8Bytes"] == len(text.encode("utf-8"))
        assert all(math.isfinite(row[k]) and row[k] >= 0 for k in ("firstMs", "repeatedMs"))
        assert row["version"] == "4.3.2" and row["dims"] == [2, 2]
        assert row["engine"] == "absent" and row["absent"]              # asked only below the folder the page named
        assert all(name.startswith("engine/ort-wasm-simd-threaded.") for name in row["absent"]), row["absent"]
        row.update(fixture="synthetic 8-token WordLevel vocabulary", model_ran=False,
                   chat_template=False, cache_controlled=False, real_model_token_count=None)
    return cases


def test_browser_engines(tmp_path, observe_module, locked_browser_modules):
    """🦆🤗 The two .wasm engines run for real in Chromium, from exactly the delivered files."""
    tool = os.environ.get("MAKIMONO_JS_ADOPT")
    if not tool:
        pytest.skip("real npm asset lane not requested")
    builder = runpy.run_path(str(BUILDER / "build.py"))
    output, adopt = tmp_path / "site", tmp_path / "adopt"     # 64 MB of .wasm: only the receipt is kept as evidence
    names = ("duckdb", "duckdb-eh", "flechette", "transformers", "onnxruntime-web")
    built, adoption_seconds, build_seconds = {}, {}, {}
    for name in names:
        started = perf_counter()
        builder["prepare_adopted"](name, adopt, tool)
        adoption_seconds[name] = perf_counter() - started
        started = perf_counter()
        built[name] = builder["build_adopted"](name, output, adopt, tool)
        build_seconds[name] = perf_counter() - started
    # The temporary adoption root shares CCCC across recipes, not just across files.
    # Bind each actual cache file to the exact upstream integrity from the verified lock.
    rows = json.loads((adopt / "js.lock.json").read_text(encoding="utf-8"))["files"]
    identities = {r["tarball_integrity"] for r in rows if r.get("source") == "npm"}
    assert len(identities) == 4  # DuckDB module and engine share one tarball.
    keys = {hashlib.sha256(identity.encode("utf-8")).hexdigest() + ".ccz" for identity in identities}
    cache_files = {path.name: path.stat().st_size for path in (adopt / ".js-adopt-cache").glob("*.ccz")}
    assert set(cache_files) == keys
    duckdb_rows = [r for r in rows if r.get("package") == "@duckdb/duckdb-wasm"]
    assert len(duckdb_rows) == 3 and len({r["tarball_integrity"] for r in duckdb_rows}) == 1
    duckdb_key = hashlib.sha256(duckdb_rows[0]["tarball_integrity"].encode("utf-8")).hexdigest() + ".ccz"
    # Same recipe again: no new cache file, unchanged adopted bytes and receipt.
    started = perf_counter()
    builder["prepare_adopted"]("duckdb", adopt, tool)
    warm_seconds = perf_counter() - started
    assert {path.name: path.stat().st_size for path in (adopt / ".js-adopt-cache").glob("*.ccz")} == cache_files
    after = json.loads((adopt / "js.lock.json").read_text(encoding="utf-8"))["files"]
    assert sorted(after, key=lambda r: r["name"]) == sorted(rows, key=lambda r: r["name"])
    started = perf_counter()
    builder["build_adopted"]("duckdb", tmp_path / "repeat", adopt, tool)     # the stubbed bundle is reproducible
    repeat_build_seconds = perf_counter() - started
    assert (output / "duckdb.mjs").read_bytes() == (tmp_path / "repeat/duckdb.mjs").read_bytes()
    for name in ("duckdb", "duckdb-eh", "onnxruntime-web"):                  # the license adopted from the release commit
        assert "Permission is hereby granted" in (output / (name + ".LICENSE.txt")).read_text(encoding="utf-8")
    cases, browser_seconds, model_seconds = {}, {}, {}
    for name, check in (("duckdb", check_duckdb_engine), ("onnxruntime-web", check_onnx_engine)):
        started = perf_counter()
        cases[name] = check(output, built, observe_module)
        browser_seconds[name] = perf_counter() - started
    cases["all-MiniLM-L6-v2"] = check_pretrained_model(output, built, observe_module, model_seconds)
    evidence = ROOT / "test-results/browser-modules/engines"
    evidence.mkdir(parents=True, exist_ok=True)
    (evidence / "browser.json").write_text(json.dumps({
        "schema": "makimono-engines-browser/1", "cases": cases,
        "files": {name: built[name]["files"] for name in ("duckdb-eh", "onnxruntime-web")},
        "duckdb_sha256": built["duckdb"]["bundle"]["sha256"],
        # Elapsed seconds in this CI run. Browser phases include fixture setup and assertions.
        "elapsed_seconds": {"build": build_seconds, "duckdb_repeat_build": repeat_build_seconds,
                            "browser": browser_seconds, "pretrained_model": model_seconds},
        "npm_cache": {"entries": len(cache_files), "stored_bytes": sum(cache_files.values()),
                      "duckdb_stored_bytes": cache_files[duckdb_key], "duckdb_members": len(duckdb_rows),
                      "adoption_seconds": adoption_seconds, "duckdb_repeat_seconds": warm_seconds},
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def check_duckdb_engine(output, built, observe_module):
    # 🦆 One SQL statement in DuckDB's Worker → Arrow IPC bytes → Flechette. SQLite (stdlib) runs the same statement.
    import sqlite3
    dice = random.Random()
    values = [dice.choice((-1, 1)) * dice.randint(1, 9) * 10.0 ** -dice.randint(0, 3) for _ in range(3)]   # A×10^-N
    sql = ("WITH 測定(名前, 値) AS (VALUES ('巻物', %r), ('巻物', %r), ('🧬', NULL), ('🧬', %r)) "
           "SELECT 名前, sum(値) AS 合計, count(値) AS 件数 FROM 測定 GROUP BY 名前 ORDER BY 件数 DESC" % tuple(values))
    expected = [dict(zip(("名前", "合計", "件数"), row)) for row in sqlite3.connect(":memory:").execute(sql)]
    assert [row["件数"] for row in expected] == [2, 1]
    # SakAnalytics owns this statement. Bind the browser receipt to its locked bytes and commit.
    sql_path = "tests/fixtures/team_season.sql"
    lock = json.loads((ROOT / "vendor.lock.json").read_text(encoding="utf-8"))
    season_pin, = (entry for entry in lock["files"] if entry["destination"] == sql_path)
    assert (season_pin["repository"], season_pin["source"]) == (
        "myon-bioinformatics/SakAnalytics", "sakalib/team_season.sql")
    season_bytes = (ROOT / sql_path).read_bytes()
    assert hashlib.sha256(season_bytes).hexdigest() == season_pin["sha256"]
    season_sql = season_bytes.decode("utf-8")
    create = ("CREATE TABLE team_games (season INTEGER, team VARCHAR, team_name VARCHAR, "
              "league VARCHAR, rf INTEGER, ra INTEGER, is_home BOOLEAN)")
    # Small independent fixture, including all-tie and incomplete-score groups.
    pairs = [(3, 2), (2, 1), (4, 2), (6, 1), (1, 2), (0, 8), (2, 2)]
    games = [(2024, "d", "中日", "C", rf, ra, True) for rf, ra in pairs]
    games += [(2024, "g", "巨人", "C", ra, rf, False) for rf, ra in pairs]
    games += [(2024, "t", "阪神", "C", 1, 0, True), (2024, "t", "阪神", "C", 0, 1, False),
              (2024, "u", "広島", "C", 0, 1, False), (2024, "u", "広島", "C", 1, 0, True),
              (2024, "h", "ソフトバンク", "P", 0, 0, True),
              (2024, "h", "ソフトバンク", "P", None, 1, False),
              (2024, "f", "日本ハム", "P", 1, 0, True),
              (2025, "d", "中日", "C", 0, 2, False)]
    # Fixed test literals only: not a production SQL encoder or a query builder.
    values = ", ".join("(" + ", ".join(
        "NULL" if v is None else repr(v) if isinstance(v, str) else str(v) for v in row
    ) + ")" for row in games)
    insert = "INSERT INTO team_games VALUES " + values
    from contextlib import closing
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        db.execute(create)
        db.execute(insert)
        season_expected = [dict(row) for row in db.execute(season_sql)]
    d = next(row for row in season_expected if row["season"] == 2024 and row["team"] == "d")
    assert (d["W"], d["L"], d["T"], d["RF"], d["RA"]) == (4, 2, 1, 18, 18)
    assert d["wpct"] == 2 / 3
    # Known score-band values: equal weight per opposing team, not per game.
    columns = ("rf_def_floor", "rf_def_mid", "rf_def_ceiling", "rf_def_k67", "rf_def_total",
               "rf_def_floor_minus_ceiling", "rf_def_floor_minus_k67")
    assert tuple(d[c] for c in columns) == pytest.approx((2/3, 5/7, 0, 1/21, 29/21, 2/3, 13/21))
    for row in season_expected:
        if row["league"] == "P" or row["season"] == 2025:
            assert all(row[c] is None for c in columns)
    source = entry_module({"./duckdb.mjs": ("open", "queryIPC"), "./flechette.mjs": ("tableFromIPC",)}, """
const started = performance.now();
const database = await open();                       // the engine folder beside the module
const engine_open_ms = performance.now() - started;
const connection = await database.connect();
const setupStarted = performance.now();
await queryIPC(connection, input.create);
await queryIPC(connection, input.insert);
const setup_ms = performance.now() - setupStarted;
const measured = async () => {
    const before = performance.now();
    const result = tableFromIPC(await queryIPC(connection, input.season_sql)).toArray();
    // These bounded fixtures have small integers; convert BigInt for JSON receipts only.
    const rows = JSON.parse(JSON.stringify(result, (_, v) => typeof v === "bigint" ? Number(v) : v));
    return {rows, ms: performance.now() - before};
};
const first = await measured();
const repeat = await measured();
const rows = tableFromIPC(await queryIPC(connection, input.sql)).toArray();
const version = tableFromIPC(await queryIPC(connection, 'SELECT version() AS v')).toArray()[0].v;
const refuse = async work => { try { await work(); return null; } catch (error) { return String(error.message ?? error); } };
window.receipt = {rows, version, season: {first, repeat, engine_open_ms, setup_ms},
    bad_sql: await refuse(() => queryIPC(connection, 'SELEC 1')),
    arrow_js: await refuse(() => connection.query('SELECT 1')),
    no_engine: await refuse(() => open(new URL('./nowhere/', location.href)))};
await connection.close();
await database.terminate();
""", data={"sql": sql, "season_sql": season_sql, "create": create, "insert": insert})
    cases = observe_module(output, ("duckdb.mjs", "flechette.mjs", "duckdb-eh/duckdb-browser-eh.worker.js",
                                    "duckdb-eh/duckdb-eh.wasm"), source, "<main>DuckDB</main>", absent="nowhere/")
    for row in cases:
        got = row.pop("rows")
        assert [(r["名前"], r["件数"]) for r in got] == [(r["名前"], r["件数"]) for r in expected]
        assert all(math.isclose(a["合計"], b["合計"], rel_tol=1e-12, abs_tol=1e-12) for a, b in zip(got, expected))
        assert row["version"].startswith("v") and "syntax error" in row["bad_sql"]
        assert "Arrow JS is not part of duckdb.mjs" in row["arrow_js"]     # the left-out import says so
        assert row["no_engine"] and row["absent"] and all(name.startswith("nowhere/duckdb-") for name in row["absent"])
        season = row["season"]
        for phase in ("first", "repeat"):
            result = season[phase].pop("rows")
            assert len(result) == len(season_expected)
            for got, want in zip(result, season_expected, strict=True):
                assert set(got) == set(want)
                for key, value in want.items():
                    if isinstance(value, float):
                        assert got[key] == pytest.approx(value), key
                    else:
                        assert got[key] == value, key
            assert season[phase]["ms"] >= 0
        season.update(rows=len(season_expected), same_as_sqlite=True,
                      sql_sha256=season_pin["sha256"], source_commit=season_pin["commit"],
                      transport="local routed assets; not network download timing")
        row.update(sql=sql, same_as_sqlite=True)
    return cases


def check_onnx_engine(output, built, observe_module):
    # 🤗 A real ONNX graph (MatMul) runs in ONNX Runtime's .wasm from the folder the page names; plain Python is
    # the witness. Still no pretrained model: models are the host's to acquire.
    a, b = [[1.0, 2.0], [3.0, 4.0]], [[0.5, -1.0], [2.0, 0.25]]
    expected = [sum(x * y for x, y in zip(row, column)) for row in a for column in zip(*b)]
    source = entry_module({"./transformers.mjs": ("Tensor", "matmul", "env")}, """
env.allowRemoteModels = false;
env.backends.onnx.wasm.wasmPaths = new URL('./onnxruntime-web/', location.href).href;
const tensor = rows => new Tensor('float32', rows.flat(), [rows.length, rows[0].length]);
const product = await matmul(tensor(input.a), tensor(input.b));
window.receipt = {dims: product.dims, data: Array.from(product.data), version: env.version};
""", data={"a": a, "b": b})
    engine = sorted(built["onnxruntime-web"]["files"])
    cases = observe_module(output, ("transformers.mjs", *("onnxruntime-web/" + name for name in engine)), source,
                           "<main>ONNX Runtime</main>")
    for row in cases:
        assert row["dims"] == [2, 2] and row["version"] == "4.3.2"
        assert all(math.isclose(got, want, rel_tol=1e-6) for got, want in zip(row["data"], expected, strict=True))
        row.update(graph="MatMul 2×2 (float32)", pretrained_model=False)
    return cases


# 🤗 The lane's one pretrained model: sentence embeddings (BERT, 6 layers, 384 dimensions; Apache-2.0), the 8-bit ONNX
# export Transformers.js publishes. Pinned by Hub commit, byte count and SHA-256; a model is the host's to acquire,
# so this pin is the test's own, not a recipe of the builder.
PRETRAINED = ("Xenova/all-MiniLM-L6-v2", "751bff37182d3f1213fa05d7196b954e230abad9", {
    "config.json": (650, "7135149f7cffa1a573466c6e4d8423ed73b62fd2332c575bf738a0d033f70df7"),
    "tokenizer.json": (711661, "da0e79933b9ed51798a3ae27893d3c5fa4a201126cef75586296df9b4d2c62a0"),
    "tokenizer_config.json": (366, "9261e7d79b44c8195c1cada2b453e55b00aeb81e907a6664974b4d7776172ab3"),
    "onnx/model_quantized.onnx": (22972370, "afdb6f1a0e45b715d0bb9b11772f032c399babd23bfc31fed1c170afc848bdb1"),
})


def check_pretrained_model(output, built, observe_module, elapsed_seconds):
    # 🤗 A pretrained model answers in the page: tokenizer → ONNX Runtime .wasm → pooled sentence vectors, all from
    # served files (no CDN, no Hub at run time). The questions are worded differently from the sentences they
    # match, so nearest-by-cosine is only right if the weights really ran.
    repo, revision, files = PRETRAINED
    cache = ROOT / "test-results/models" / repo                         # verified on every run, downloaded once
    started = perf_counter()
    for path, (size, sha256) in files.items():
        prepare_model_file(f"https://huggingface.co/{repo}/resolve/{revision}/{path}", cache / path,
                           sha256=sha256, size=size)
        served = output / "models" / repo / path
        served.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(cache / path, served)
    elapsed_seconds["materialize"] = perf_counter() - started
    sentences = ["DNA is transcribed into messenger RNA inside the cell nucleus.",
                 "The pitcher struck out the batter with a fastball in the ninth inning.",
                 "Water speeds up when a pipe becomes narrower."]
    questions = ["How does a gene turn into RNA?", "Who was throwing in the baseball game?",
                 "Why does fluid flow faster through a thin tube?"]
    engine = sorted(built["onnxruntime-web"]["files"])
    served = ("transformers.mjs", *("onnxruntime-web/" + name for name in engine),
              *(f"models/{repo}/{path}" for path in files))
    page = """
env.allowRemoteModels = false;                                          // nothing may come from the Hub at run time
env.allowLocalModels = true;
env.localModelPath = new URL('./models/', location.href).pathname;      // a path: a full URL here loads nothing
env.backends.onnx.wasm.wasmPaths = new URL('./onnxruntime-web/', location.href).href;
try {
    const embed = await pipeline('feature-extraction', input.model, {dtype: 'q8', device: input.device});
    const vectors = await embed(input.texts, {pooling: 'mean', normalize: true});
    window.receipt = {dims: vectors.dims, vectors: vectors.tolist(), version: env.version, device: input.device, error: null};
} catch (caught) {
    window.receipt = {dims: null, vectors: null, version: env.version, device: input.device,
                      error: String(caught && caught.message || caught)};
}
"""
    def source_for(device):
        return entry_module({"./transformers.mjs": ("pipeline", "env")}, page,
                            data={"model": repo, "texts": sentences + questions, "device": device})
    dot = lambda a, b: sum(x * y for x, y in zip(a, b, strict=True))

    def accept(cases, device):
        for row in cases:
            vectors = row.pop("vectors")
            assert row["error"] is None and row["device"] == device
            assert row["dims"] == [6, 384] and all(math.isclose(dot(v, v), 1, abs_tol=1e-4) for v in vectors)
            table = [[dot(question, sentence) for sentence in vectors[:3]] for question in vectors[3:]]
            for index, scores in enumerate(table):                      # each question is nearest to its own sentence,
                others = [score for other, score in enumerate(scores) if other != index]
                assert scores[index] > max(others) + 0.2, table         # by a clear margin
            assert vectors == cases[0].get("first", vectors)            # and every run of this device gives the same vectors
            cases[0].setdefault("first", vectors)
            row.update(model=f"{repo}@{revision[:7]}", dtype="q8", cosine=[[round(score, 4) for score in scores]
                                                                            for scores in table])
        cases[0].pop("first")
        return cases

    # WASM stays the default observation, including when no WebGPU adapter is present.
    started = perf_counter()
    wasm = accept(observe_module(output, served, source_for("wasm"), "<main>all-MiniLM-L6-v2</main>",
                                 absent="models/"), "wasm")
    elapsed_seconds["wasm"] = perf_counter() - started
    # WebGPU is exposed only in a secure context; the existing WebGPU checks use the same https fixture.
    started = perf_counter()
    webgpu = accept(observe_module(output, served, source_for("webgpu"), "<main>all-MiniLM-L6-v2</main>",
                                   absent="models/", webgpu=True, secure=True), "webgpu")
    elapsed_seconds["webgpu"] = perf_counter() - started
    started = perf_counter()
    missing = observe_module(output, served, source_for("webgpu"), "<main>all-MiniLM-L6-v2</main>",
                             absent="models/", secure=True)
    for row in missing:
        row.pop("vectors")
        assert row["device"] == "webgpu" and row["dims"] is None
        assert row["error"] and "adapter" in row["error"].lower()
    elapsed_seconds["webgpu_without_adapter"] = perf_counter() - started
    return {"wasm": wasm, "webgpu": webgpu, "webgpu_without_adapter": missing}


def test_webgpu_optional_recipe(tmp_path):
    """Optional WebGPU is a local browser connection; building it needs no adapter."""
    builder = runpy.run_path(str(BUILDER / "build.py"))
    first = builder["build_webgpu"](tmp_path / "first")
    second = builder["build_webgpu"](tmp_path / "second")
    assert first == second
    data = (tmp_path / "first" / "webgpu.mjs").read_bytes()
    assert data == (BUILDER / "webgpu.mjs").read_bytes() == (tmp_path / "second" / "webgpu.mjs").read_bytes()
    assert first["schema"] == "makimono-webgpu-build/1" and first["native"] is True
    assert first["exports"] == ["probeWebGPU", "clearAndRead"]
    assert first["module"]["sha256"] == hashlib.sha256(data).hexdigest()
    assert (tmp_path / "first" / "webgpu.LICENSE.txt").read_bytes() == (ROOT / "LICENSE").read_bytes()
    plan = builder["summoning_plan"]("webgpu", tmp_path / "first")
    assert plan["route"] == "esm" and plan["note"] == "Missing adapter leaves WebGL, Canvas, or text"
    assert plan["artifact"]["raw_bytes"] == len(data)
    assert call_node(tmp_path / "first" / "webgpu.mjs", "probeWebGPU", []) == {
        "available": False, "software": False, "reason": "navigator.gpu missing"}
    with pytest.raises(Exception):
        call_node(tmp_path / "first" / "webgpu.mjs", "clearAndRead", [0, 1, [0, 0, 0, 1]])


def check_webgpu_browser(output, observe_module):
    source = entry_module({"./webgpu.mjs": ("probeWebGPU", "clearAndRead")}, """
const probe = await probeWebGPU();
let pixels = null, error = null;
try {
    const cleared = await clearAndRead(2, 1, [0, 0, 0.5, 1]);
    pixels = [...cleared.pixels];
} catch (caught) { error = String(caught && caught.message || caught); }
window.receipt = {probe, pixels, error};
""")
    missing = observe_module(output, "webgpu.mjs", source, "<main>WebGPU</main>", secure=True)
    rendered = observe_module(output, "webgpu.mjs", source, "<main>WebGPU</main>", secure=True, webgpu=True)
    for row in missing:
        assert row["probe"] == {"available": False, "software": False, "reason": "no adapter"}
        assert row["pixels"] is None and row["error"] == "no adapter"
    for row in rendered:
        assert row["probe"]["available"] is True and row["probe"]["software"] is True
        assert row["probe"]["architecture"] == "swiftshader"
        assert row["error"] is None and row["pixels"] == [0, 0, 128, 255, 0, 0, 128, 255]
    return {"missing": missing, "software": rendered}


def test_webgpu_browser(tmp_path, observe_module):
    if not os.environ.get("MAKIMONO_JS_ADOPT"):
        pytest.skip("real browser asset lane not requested")
    output = ROOT / "test-results/browser-modules/webgpu"
    builder = runpy.run_path(str(BUILDER / "build.py"))
    builder["build_webgpu"](output)
    cases = check_webgpu_browser(output, observe_module)
    (output / "webgpu.browser.json").write_text(json.dumps({
        "schema": "makimono-webgpu-browser/1", "cases": cases,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def test_three_webgpu_browser(tmp_path, observe_module, locked_browser_modules):
    """Same Three.js pin as the WebGL module; SwiftShader WebGPU and the WebGL2 fallback both draw."""
    tool = os.environ.get("MAKIMONO_JS_ADOPT")
    if not tool:
        pytest.skip("real browser asset lane not requested")
    builder = runpy.run_path(str(BUILDER / "build.py"))
    root = tmp_path / "adopt"
    builder["prepare_adopted"]("three-webgpu", root, tool)
    output = ROOT / "test-results/browser-modules/three-webgpu"
    built = builder["build_adopted"]("three-webgpu", output, root, tool)
    assert builder["build_adopted"]("three-webgpu", tmp_path / "repeat", root, tool) == built
    data = (output / "three-webgpu.mjs").read_bytes()
    assert built["bundle"]["sha256"] == hashlib.sha256(data).hexdigest()
    assert "WebGPURenderer" in built["exports"] and (output / "three-webgpu.LICENSE.txt").stat().st_size > 0
    source = entry_module({"./three-webgpu.mjs": (
        "Scene", "Color", "PerspectiveCamera", "WebGPURenderer", "Mesh", "BoxGeometry", "MeshBasicMaterial", "RenderTarget")}, """
const renderer = new WebGPURenderer({antialias: false});
await renderer.init();
const scene = new Scene();
scene.background = new Color(0x000080);
scene.add(new Mesh(new BoxGeometry(1, 1, 1), new MeshBasicMaterial({color: 0xff0000})));
const camera = new PerspectiveCamera();
camera.position.z = 3;
const target = new RenderTarget(16, 16);
renderer.setRenderTarget(target);
renderer.render(scene, camera);
const pixels = await renderer.readRenderTargetPixelsAsync(target, 8, 8, 1, 1);
window.receipt = {pixel: [...pixels], isWebGPU: !!renderer.backend?.isWebGPUBackend};
renderer.dispose();
""")
    software = observe_module(output, "three-webgpu.mjs", source, "<main>Three WebGPU</main>", secure=True, webgpu=True)
    fallback = observe_module(output, "three-webgpu.mjs", source, "<main>Three WebGPU</main>", secure=True, software_gl=True)
    for row in software:
        assert row["pixel"] == [255, 0, 0, 255] and row["isWebGPU"] is True
    for row in fallback:
        assert row["pixel"] == [255, 0, 0, 255] and row["isWebGPU"] is False
    (output / "three-webgpu.browser.json").write_text(json.dumps({
        "schema": "makimono-three-webgpu-browser/1", "bundle_sha256": built["bundle"]["sha256"],
        "software": software, "fallback": fallback,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def test_cvat_canvas_browser(tmp_path, observe_module, locked_browser_modules):
    """CVAT's 2D canvas draws a caller-supplied rectangle; the server and UI stay out."""
    tool = os.environ.get("MAKIMONO_JS_ADOPT")
    if not tool:
        pytest.skip("real browser asset lane not requested")
    builder = runpy.run_path(str(BUILDER / "build.py"))
    root = tmp_path / "adopt"
    builder["prepare_adopted"]("cvat-canvas", root, tool)
    output = ROOT / "test-results/browser-modules/cvat-canvas"
    built = builder["build_adopted"]("cvat-canvas", output, root, tool)
    assert builder["build_adopted"]("cvat-canvas", tmp_path / "repeat", root, tool) == built
    data = (output / "cvat-canvas.mjs").read_bytes()
    assert built["bundle"]["sha256"] == hashlib.sha256(data).hexdigest()
    assert built["exports"] == ["Canvas", "RectDrawingMethod", "CuboidDrawingMethod", "CanvasMode",
                                "CanvasHistorySource", "CanvasEditOperation", "finalizePastedShapePoints"]
    license_text = (output / "cvat-canvas.LICENSE.txt").read_text(encoding="utf-8")
    assert "CVAT.ai Corporation" in license_text and "fabric@5.3.0" in license_text
    source = entry_module({"./cvat-canvas.mjs": ("Canvas",)}, """
const canvas = new Canvas();
const root = canvas.html();
root.style.width = '320px';
root.style.height = '240px';
document.body.appendChild(root);
const frameCanvas = document.createElement('canvas');
frameCanvas.width = 32;
frameCanvas.height = 24;
const frameContext = frameCanvas.getContext('2d');
frameContext.fillStyle = '#ff0000';
frameContext.fillRect(0, 0, 32, 24);
frameContext.fillStyle = '#0000ff';
frameContext.fillRect(4, 3, 16, 12);
const bitmap = await createImageBitmap(frameCanvas);
canvas.setup({
    number: 0, deleted: false, width: 32, height: 24,
    data(done) { done(); return Promise.resolve({renderWidth: 32, renderHeight: 24, imageData: bitmap}); },
}, [{
    clientID: 1, shapeType: 'rectangle', objectType: 'shape', points: [4, 3, 20, 15], rotation: 0,
    occluded: false, hidden: false, outside: false, zOrder: 0, color: '#ff0000',
    attributes: {}, descriptions: [], label: {id: 1, name: 'box', color: '#ff0000', attributes: []},
    group: {id: null, color: '#ff0000'}, lock: false, source: 'manual',
}]);
const started = performance.now();
while (!document.getElementById('cvat_canvas_shape_1') && performance.now() - started < 3000) {
    await new Promise(resolve => setTimeout(resolve, 50));
}
const shape = document.getElementById('cvat_canvas_shape_1');
const box = shape ? shape.getBBox() : null;
const background = document.getElementById('cvat_canvas_background');
const cut = box ? await createImageBitmap(bitmap, box.x, box.y, box.width, box.height) : null;
const cutCanvas = document.createElement('canvas');
let cropPixel = null;
if (cut) {
    cutCanvas.width = cut.width;
    cutCanvas.height = cut.height;
    cutCanvas.getContext('2d').drawImage(cut, 0, 0);
    cropPixel = [...cutCanvas.getContext('2d').getImageData(0, 0, 1, 1).data];
    cut.close();
}
window.receipt = {
    styled: !!document.querySelector('style[data-cvat-canvas]'),
    box: box ? [box.x, box.y, box.width, box.height] : null,
    crop: cut ? [cutCanvas.width, cutCanvas.height] : null,
    cropPixel,
    background: background ? [background.getAttribute('width'), background.getAttribute('height')] : null,
    mode: canvas.mode(),
};
canvas.destroy();
""")
    cases = observe_module(output, "cvat-canvas.mjs", source, "<main>CVAT canvas</main>")
    for row in cases:
        assert row["styled"] and row["box"] == [4, 3, 16, 12]
        assert row["crop"] == [16, 12] and row["cropPixel"] == [0, 0, 255, 255]
        assert row["background"] == ["32px", "24px"] and row["mode"] == "idle"
    (output / "cvat-canvas.browser.json").write_text(json.dumps({
        "schema": "makimono-cvat-canvas-browser/1", "bundle_sha256": built["bundle"]["sha256"],
        "cases": cases,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def test_oss_lists_each_upstream_of_the_named_modules_once():
    oss = runpy.run_path(str(BUILDER / "build.py"))["oss"]
    temml, = oss("temml")                                  # 📜 each row links to its GitHub repository
    assert temml == {"name": "ronkok/Temml", "version": "0.14.0", "license": "MIT", "href": "https://github.com/ronkok/Temml"}
    assert [row["name"] for row in oss("pixelsprite", "aseprite")] == ["umanets/pixelsprite", "asugan/aseprite-mcp-rust"]
    tone = oss("tone")                                     # 🎼 the package, then the recordings its voices play, once each
    assert tone[0]["name"] == "Tonejs/Tone.js" and len({row["href"] for row in tone}) == len(tone)
    assert {"nbrosowsky/tonejs-instruments", "sonic-pi-net/sonic-pi", "karolpiczak/ESC-50"} <= {row["name"] for row in tone}
    plotly, = oss("plotly")                                # a GitHub origin keeps its pinned commit as the version
    assert plotly["href"] == "https://github.com/plotly/plotly.js" and len(plotly["version"]) == 7
    recast, = oss("recast")                                # several packages of one repository: one row
    assert recast["href"] == "https://github.com/isaac-mason/recast-navigation-js"
    sculta, = oss("sculta")
    assert sculta == {"name": "wrong-nebula/sculta", "version": "72f85d5", "license": "GPL-3.0-or-later",
                      "href": "https://github.com/wrong-nebula/sculta"}
    assert [row["name"] for row in oss("mediabunny", "tone-midi", "osmd", "gifenc")] == [
        "Vanilagy/mediabunny", "Tonejs/Midi", "opensheetmusicdisplay/opensheetmusicdisplay", "mattdesl/gifenc"]
    assert oss("crunch-glass") == [{"name": "balaena01/crunch-code", "version": "ace2f05", "license": "MIT",
                                    "href": "https://github.com/balaena01/crunch-code"}]
    rapier, = oss("rapier")
    assert rapier == {"name": "dimforge/rapier", "version": "0.21.0", "license": "Apache-2.0",
                      "href": "https://github.com/dimforge/rapier"}
    every = oss()
    assert {row["href"] for row in oss("temml", "3dmol", "tone")} <= {row["href"] for row in every}
    assert all(set(row) == {"name", "version", "license", "href"} and row["href"] == f"https://github.com/{row['name']}" for row in every)
    with pytest.raises(ValueError):
        oss("nothing-here")


def test_archify_native_pin_catalog_strict_and_ordered(tmp_path, monkeypatch):
    from copy import deepcopy
    from makimonolib.vendor_support import json_structure

    module = runpy.run_path(str(BUILDER / "build.py"))
    codec = json_structure()
    catalog = codec.parse_toon((BUILDER / "archify-pins.toon").read_bytes())
    assert not (BUILDER / "archify.json").exists()
    assert not (BUILDER / "archify-viewer.json").exists()
    assert catalog["schema"] == "makimono-archify-pins/1"
    assert [len(catalog[group]) for group in ("core", "viewer")] == [98, 13]
    for name, groups in (("archify-svg", ("core",)), ("archify-viewer", ("core", "viewer"))):
        provider = module["ADOPTED"][name]
        actual = [(source, provider["git_blobs"][key]) for key, (source, _) in provider["files"].items()]
        assert actual == [(row["path"], row["blob"]) for group in groups for row in catalog[group]]
        assert provider["notices"] == tuple(name + suffix for suffix in ("-notice", "-mit", "-third-party"))

    loader = module["_archify_module"]
    archify = module["_archify"]
    read_pins = archify["source_pins"]
    monkeypatch.setitem(archify, "source_pins", lambda: read_pins(tmp_path / "archify-pins.toon"))
    bad = []
    for group, field, value in (
        ("core", "path", "../outside"), ("viewer", "path", "C:/outside"),
        ("core", "blob", "not-a-sha"), ("viewer", "path", catalog["core"][0]["path"]),
        ("core", "path", "archify/foo/bar"),
    ):
        changed = deepcopy(catalog)
        changed[group][0][field] = value
        if value == "archify/foo/bar":
            changed["viewer"][0]["path"] = "archify/foo-bar"
        bad.append(changed)
    changed = deepcopy(catalog)
    changed["core"] = [row for row in changed["core"] if row["path"] != "LICENSE"]
    bad.append(changed)
    bad.extend([{**catalog, "schema": "unsupported"}, {**catalog, "viewer": []}])
    for changed in bad:
        (tmp_path / "archify-pins.toon").write_text(codec.dump_toon(changed), encoding="utf-8")
        with pytest.raises(ValueError, match="archify"):
            loader("archify-viewer", (), None)


def test_archify_native_stage_uses_the_same_core_pins(tmp_path):
    module = runpy.run_path(str(BUILDER / "build.py"))
    archify = module["_archify"]
    pins = archify["source_pins"]()["core"]
    root, work = tmp_path / "sources", tmp_path / "staged"
    css = []
    for name in pins:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if name.endswith(".json"):
            source = json.dumps({"source": name})
        elif name.endswith(".css"):
            source = "/* " + name + " */"
            css.append(source)
        elif path.name == "brand-marks.mjs":
            source = "const MAX_HTML_BYTES = 0;\nexport function brandMarkFor() { return null; }"
        elif path.name == "diagnostics.mjs":
            source = "const readerSignal = null;\nconst cardAdvice = null;"
        else:
            source = "// " + name
        path.write_text(source, encoding="utf-8")
    entry = archify["stage"](root, work)
    assert entry == "const css = " + json.dumps("\n".join(css)) + ";\n" + (BUILDER / "archify.mjs").read_text(encoding="utf-8")
    expected = {name for name in pins if name.endswith(".mjs")}
    assert {p.relative_to(work).as_posix() for p in work.rglob("*.mjs")} == expected
    assert all((work / name).read_text(encoding="utf-8").startswith("// Modified by makimono") for name in expected)

    viewer = archify["source_pins"]()["viewer"]
    for name in viewer:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("// " + name, encoding="utf-8")
    (root / "archify/assets/template.html").write_text("<html><head></head><body></body></html>", encoding="utf-8")
    (root / "archify/renderers/shared/cli.mjs").write_text("export function renderDiagramHtml(){}\nexport function writeDiagram(){}", encoding="utf-8")
    (root / "archify/story/brand.svg").write_text("<svg/>", encoding="utf-8")
    (root / "archify/story/tool.mjs").write_text(
        "const attr=0;\nfunction read(file, parseOptions){\n  const html='';\n  const diagrams=[];\nreturn diagrams;}\n"
        "function excerpt(){}\n  if(!input||false)return;\n  const briefPath=0;\n  const brandRef=0;\n  const html=attach?0:1;",
        encoding="utf-8",
    )
    viewer_work = tmp_path / "viewer"
    viewer_entry = archify["stage_viewer"](root, viewer_work)
    assert viewer_entry == (BUILDER / "archify-viewer.mjs").read_text(encoding="utf-8")
    generated = {p.relative_to(viewer_work).as_posix() for p in viewer_work.rglob("*.mjs")}
    assert generated == expected | {"svg.mjs", "native.mjs", "story.mjs", "story-plan.mjs", "vendor/html-parser.mjs"}
    assert (viewer_work / "svg.mjs").read_text(encoding="utf-8") == entry + "\nexport {compile};"


def test_archify_exports_only_declared_schemas(tmp_path):
    module = runpy.run_path(str(BUILDER / "build.py"))
    provider = module["ADOPTED"]["archify"]
    expected = set("common architecture workflow sequence dataflow lifecycle erd class tree timeline waterfall".split())
    for key in expected | {"extra"}:
        (tmp_path / f"{key}.schema.json").write_text(json.dumps({"title": key}), encoding="utf-8")
    entry = module["adopted_entry"](provider, tmp_path / "common.schema.json")
    assert json.loads(entry.removeprefix("export const schemas = ").removesuffix(";")) == {
        key: {"title": key} for key in expected
    }


def check_archify_browser(root, tool, output, observe_module):
    builder = runpy.run_path(str(BUILDER / "build.py"))
    builder["prepare_adopted"]("archify-svg", root, tool)
    receipt = builder["build_adopted"]("archify-svg", output, root, tool)
    assert receipt["bundle"]["bytes"] == (output / "archify-svg.mjs").stat().st_size
    source = entry_module({"./archify-svg.mjs": ("renderDiagram", "renderSvg")}, """
const d = {schema_version:1, diagram_type:"tree", meta:{title:"実験", output:"guide.html"},
  nodes:[{id:"root",label:"FFSS"},{id:"child",parent:"root",label:"水槽"}]};
const root = document.getElementById("diagram");
const before = JSON.stringify(d);
const img = await renderDiagram(root, d, innerWidth === 320 ? "dark" : "light");
let rejected = 0;
for (const bad of [{...d,nodes:[]}, {...d,diagram_type:"constructor"}]) {
  try { await renderDiagram(root,bad); } catch { rejected++; }
}
window.receipt = {ok: img.naturalWidth > 0 && img.width <= innerWidth &&
  img === root.firstChild && renderSvg(d).includes("水槽") && JSON.stringify(d) === before && rejected === 2};
""")
    cases = observe_module(output, "archify-svg.mjs", source, '<div id="diagram"></div>')
    assert len(cases) == 4 and all(row["ok"] for row in cases), cases

    # Exercise the actual closed bundle. Keep the expensive WebCodecs probe to one viewport.
    builder["prepare_adopted"]("archify-viewer", root, tool)
    builder["build_adopted"]("archify-viewer", output, root, tool)
    source = entry_module({"./archify-viewer.mjs": ("renderViewer", "renderStory", "exportWebM", "resourceImpact", "renderImpact")}, """
const root = document.getElementById("diagram");
const d = {schema_version:1,diagram_type:"tree",meta:{title:"FFSS"},
  nodes:[{id:"root",label:"FFSS"},{id:"child",label:"水槽",parent:"root"}]};
const diagram = {schema_version:1, diagram_type:'tree', meta:{title:'Audit'},
  nodes:[{id:'root',label:'DRAW'}, {id:'a',parent:'root',label:'Aoi'},
    {id:'b',parent:'root',label:'BTK'}, {id:'c',parent:'root',label:'PSWB'}]};
const cases = ['a','b'].map(id => ({id, brief:{version:2, title:'Audit '+id,
  intro:'Start', outro:'End', scenes:[{title:'Flow', points:[
    {anchor:'root',title:'DRAW',text:'Render'},
    {anchor:id,focus:['root'],title:id,text:'Check'}]}]}}));
const impact = new Map(resourceImpact(diagram,cases).map(row => [row.resource,row.cases]));
if (impact.get('root').join() !== 'a,b' || impact.get('a').join() !== 'a' ||
    impact.get('b').join() !== 'b' || impact.get('c').length) throw Error('Incorrect impact');
for (const invalid of [[],[cases[0],cases[0]],cases.with(0,{...cases[0],brief:{...cases[0].brief,
  scenes:[{title:'Broken',points:[{anchor:'missing',title:'X',text:'X'}]}]}})]) {
  let failed = false;
  try { resourceImpact(diagram,invalid); } catch { failed = true; }
  if (!failed) throw Error('Invalid impact accepted');
}
await renderImpact(root,diagram,cases,'root');
const [resource,flow] = root.querySelectorAll('select');
if (flow.length !== 2) throw Error('Missing cases');
flow.value = 'b';
await flow.onchange();
if (root.querySelector('iframe').title !== 'Audit b') throw Error('Wrong Story');
resource.value = 'a';
const pending = resource.onchange();
resource.value = 'c';
await resource.onchange();
await pending;
if (!flow.disabled || root.querySelector('iframe')) throw Error('Stale Story');
resource.value = 'b';
await resource.onchange();
if (flow.value !== 'b' || flow.length !== 1) throw Error('Filter failed');
const viewer = renderViewer(root,d);
const isolated = viewer.sandbox.contains("allow-scripts") && !viewer.sandbox.contains("allow-same-origin");
let rejected = false;
try { await renderStory(root,d,{version:1,shots:[]}); } catch { rejected = true; }
if (!rejected || root.firstChild !== viewer) throw Error("Invalid plan replaced the diagram");
const frame = await renderStory(root,d,{version:1,title:"FFSS",eyebrow:"Guide",phases:[],
  shots:[{preset:"establish",duration:0.05,phase:-1,headline:"FFSS",caption:"水槽",nodes:[],edges:[],annotations:[]}]});
const controller = new AbortController();
controller.abort();
try { await exportWebM(frame,{signal:controller.signal}); throw Error("Ignored cancellation"); }
catch(e) { if (e.name !== "AbortError") throw e; }
let bytes = 0;
if (innerWidth === 320) {
  const blob = await exportWebM(frame);
  const signature = new DataView(await blob.slice(0,4).arrayBuffer()).getUint32(0);
  if (signature !== 0x1a45dfa3 || blob.type !== "video/webm") throw Error("Missing WebM");
  bytes = blob.size;
}
window.receipt = {ok: isolated && document.querySelectorAll("iframe").length === 1, bytes};
""")
    cases = observe_module(output, "archify-viewer.mjs", source, '<div id="diagram"></div>', secure=True)
    assert len(cases) == 4 and all(row["ok"] and (row["width"] != 320 or row["bytes"] > 0) for row in cases), cases
