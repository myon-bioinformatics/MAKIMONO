"""The scroll defines source selection, not HTML rendering or package resolution."""
import json
import re
import unittest
from pathlib import Path

from makimonolib.vendor_support import json_structure

ROOT = Path(__file__).resolve().parents[1]


class RenderSourceDefinitionTests(unittest.TestCase):
    def test_rich_markdown_definition_is_complete_and_explicit(self):
        definition = json_structure().parse_toon((ROOT / "makimonolib/render_sources.toon").read_bytes())
        self.assertEqual(definition["schema"], "makimono-render-sources/1")
        providers = definition["providers"]
        recipe = definition["recipes"]["rich-markdown"]
        selected = recipe["required"] + recipe["optional"]
        self.assertEqual(len(selected), len(set(selected)))
        self.assertEqual(set(selected), set(providers))
        self.assertEqual(set(recipe["required"]), {"markdown", "mathml", "pswb-blocks", "pswb-parts"})
        for name, provider in providers.items():
            with self.subTest(provider=name):
                self.assertRegex(provider["repository"], r"^[\w.-]+/[\w.-]+$")
                self.assertTrue(all(part.isidentifier() for part in provider["module"].split(".")))
                self.assertTrue(provider["exports"])
                self.assertEqual(len(provider["exports"]), len(set(provider["exports"])))
                self.assertTrue(all(export.isidentifier() for export in provider["exports"]))
                if provider["placement"] == "host":
                    self.assertNotIn("commit", provider)
                    self.assertNotIn("files", provider)
                    self.assertEqual(provider["repository"], "myon-bioinformatics/PySaiyanWeBoo")
                    self.assertTrue(provider["source"].endswith(".py"))
                else:
                    self.assertEqual(provider["placement"], "source")
                    self.assertRegex(provider["commit"], r"^[0-9a-f]{40}$")
                    files = provider["files"]
                    self.assertTrue(files)
                    paths = [item["path"] for item in files]
                    self.assertEqual(len(paths), len(set(paths)))
                    for item in files:
                        self.assertRegex(item["blob_sha"], r"^[0-9a-f]{40}$")
                        self.assertTrue(all(part not in ("", ".", "..") for part in item["path"].split("/")))
        # 🕸️ what the columns are to a knowledge graph is written once (ONTO's table_graph reads it), on columns that are there
        graph = definition["graph"]
        self.assertEqual({row["table"] for row in graph["nodes"]}, {"providers", "recipes"})
        for edge in graph["edges"]:
            self.assertTrue(all(row.get(edge["column"]) for row in definition[edge["table"]].values()), edge)
        self.assertIn("toon_fence_renderer", providers["markdown"]["exports"])
        self.assertTrue({"section", "table", "details"}.issubset(providers["markdown"]["exports"]))
        self.assertEqual(providers["mathml"]["module"], "ironlib.mathml")
        self.assertEqual(providers["mathml"]["source"], "vendor/ironlib/mathml.py")
        self.assertIn("formula", providers["mathml"]["exports"])
        # The same sparse source set serves PSWB's --heatmap integration.
        self.assertTrue({"vendor/ironmate/ironlib/json_structure.py", "dragolib/static_svg.py"}.issubset(
            {item["path"] for item in providers["DRAgoWing"]["files"]}))
        self.assertIn("loads", providers["toon"]["exports"])
        self.assertIn("LICENSE", [item["path"] for item in providers["toon"]["files"]])
        self.assertFalse((ROOT / "makimonolib/rich_markdown.py").exists())

    def test_host_mathml_resolves_the_installed_canonical_module(self):
        import importlib
        from importlib.metadata import distribution
        definition = json_structure().parse_toon((ROOT / "makimonolib/render_sources.toon").read_bytes())
        provider = definition["providers"]["mathml"]
        host = distribution("pysaiyanweboo")
        expected = Path(host.locate_file("ironlib/mathml.py")).resolve()
        module = importlib.import_module(provider["module"])
        self.assertEqual(Path(module.__file__).resolve(), expected)
        self.assertTrue(all(callable(getattr(module, export)) for export in provider["exports"]))
        for name in ("pswb-blocks", "pswb-parts"):
            entry = definition["providers"][name]
            provider_module = importlib.import_module(entry["module"])
            self.assertEqual(Path(provider_module.__file__).resolve(), Path(host.locate_file(entry["source"])).resolve())
            self.assertTrue(all(callable(getattr(provider_module, export)) for export in entry["exports"]))
        self.assertIn("<mfrac>", module.formula({"frac": [1, 2]}))
        self.assertIn("<mi>x</mi>", module.mathml_fence_html("<math><mi>x</mi></math>"))
        with self.assertRaises(ValueError):
            module.mathml_fence_html("<math><script>bad</script></math>")

    def test_align_render_receipts_follows_a_moved_lock_and_leaves_the_rest(self):
        import importlib.util
        import shutil
        import tempfile

        spec = importlib.util.spec_from_file_location("makimono_ci_checks", ROOT / "scripts/ci_checks.py")
        checks = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(checks)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "makimonolib").mkdir()
            shutil.copy(ROOT / "makimonolib/render_sources.toon", root / "makimonolib/render_sources.toon")
            lock = json.loads((ROOT / "vendor.lock.json").read_text(encoding="utf-8"))
            moved = {"myon-bioinformatics/markdown": ("a" * 40, "b" * 40), "myon-bioinformatics/ascii_artist": ("c" * 40, "d" * 40)}
            for row in lock["files"]:
                if row["repository"] in moved and row["source"].endswith(".py"):
                    row["commit"], row["blob_sha"] = moved[row["repository"]]
            (root / "vendor.lock.json").write_text(json.dumps(lock), encoding="utf-8")
            toon = json_structure()
            before = toon.parse_toon((root / "makimonolib/render_sources.toon").read_bytes())
            self.assertEqual(checks.cmd_align_render_receipts(root=root), 0)
            raw = (root / "makimonolib/render_sources.toon").read_text(encoding="utf-8")
            after = toon.parse_toon(raw)
            self.assertEqual(raw, toon.dump_toon(after))
            for name in ("markdown", "ascii_artist"):
                commit, blob = moved[after["providers"][name]["repository"]]
                self.assertEqual(after["providers"][name]["commit"], commit)
                self.assertEqual(after["providers"][name]["files"], [{"path": name + ".py", "blob_sha": blob}])
                before["providers"][name] = after["providers"][name]
            self.assertEqual(after, before)  # DRAgoWing, toon, host entries and recipes are untouched

    def test_adopted_source_receipts_match_and_retired_api_is_absent(self):
        import ast
        import hashlib

        manifest = json_structure().parse_toon((ROOT / "makimonolib/render_sources.toon").read_bytes())
        lock = json.loads((ROOT / "vendor.lock.json").read_text(encoding="utf-8"))
        for name in ("ascii_artist", "markdown"):
            with self.subTest(provider=name):
                provider = manifest["providers"][name]
                rows = [row for row in lock["files"] if row["repository"] == provider["repository"]
                        and row["source"] == name + ".py"]
                row, = rows
                self.assertEqual(provider["commit"], row["commit"])
                self.assertEqual(provider["files"], [{"path": row["source"], "blob_sha": row["blob_sha"]}])
                source = (ROOT / row["destination"]).read_bytes()
                self.assertEqual(hashlib.sha256(source).hexdigest(), row["sha256"])
                tree = ast.parse(source)
                definitions = {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}
                definitions.update(target.id for node in tree.body if isinstance(node, ast.Assign)
                                   for target in node.targets if isinstance(target, ast.Name))
                self.assertTrue(set(provider["exports"]) <= definitions)
                if name == "ascii_artist":
                    self.assertNotIn("inventory", definitions)
