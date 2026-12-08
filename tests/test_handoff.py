#!/usr/bin/env python3
"""Unit tests for the handoff: parse, save, render, budget.

Pure functions only: no model, no git, no network. The pipeline tests cover
"does the plan actually reach the coding prompt"; these cover the rules that
decide what a handoff may contain.
"""

from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "harness"))

from agentteam import handoff  # noqa: E402

PLAN = {
    "goal": "add a dry-run flag",
    "relevant_paths": ["tools/samplecli.py"],
    "steps": [{"action": "parse --dry-run", "rationale": "it is the switch"}],
    "risks": ["default behaviour must not change"],
    "verification": "python tools/samplecli.py --dry-run",
}


class BuildTests(unittest.TestCase):
    def test_a_fenced_plan_is_still_found(self):
        message = "Here is the plan:\n\n```json\n%s\n```\n" % json.dumps(PLAN)
        artifact = handoff.build("research", "pass", message)
        self.assertEqual(artifact.kind, "json")
        self.assertEqual(artifact.payload["goal"], "add a dry-run flag")

    def test_prose_keeps_its_text_and_has_no_payload(self):
        artifact = handoff.build("coding", "pass", "## Changed\n- sample.py\n")
        self.assertIsNone(artifact.payload)
        self.assertTrue(artifact.text.startswith("## Changed"))

    def test_an_empty_message_is_empty(self):
        artifact = handoff.build("review", "error", "   \n")
        self.assertTrue(artifact.empty)
        self.assertIsNone(artifact.payload)


class SaveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_structured_artifact_becomes_json(self):
        artifact = handoff.build("research", "pass", json.dumps(PLAN))
        saved = handoff.save(self.dir, artifact)
        self.assertEqual(saved.name, "artifact.json")
        self.assertEqual(json.loads(saved.read_text(encoding="utf-8"))["goal"],
                         "add a dry-run flag")

    def test_prose_becomes_markdown(self):
        artifact = handoff.build("debug", "pass", "## Root cause\nnothing\n")
        saved = handoff.save(self.dir, artifact)
        self.assertEqual(saved.name, "artifact.md")
        self.assertIn("Root cause", saved.read_text(encoding="utf-8"))

    def test_an_empty_artifact_writes_nothing(self):
        self.assertIsNone(handoff.save(self.dir, handoff.build("test", "fail", "")))

    def test_load_round_trips_either_shape(self):
        handoff.save(self.dir, handoff.build("research", "pass", json.dumps(PLAN)))
        loaded = handoff.load(self.dir, "research")
        self.assertEqual(loaded.payload["goal"], "add a dry-run flag")

    def test_load_of_an_untouched_directory_is_none(self):
        self.assertIsNone(handoff.load(self.dir, "research"))


class RenderTests(unittest.TestCase):
    def test_nothing_to_hand_over_renders_nothing(self):
        self.assertEqual(handoff.render([]), "")
        self.assertEqual(handoff.render([handoff.build("review", "error", "")]), "")

    def test_the_plan_is_rendered_as_a_list_not_as_json(self):
        text = handoff.render([handoff.build("research", "pass", json.dumps(PLAN))])
        self.assertIn("### research (pass)", text)
        self.assertIn("goal: add a dry-run flag", text)
        self.assertIn("1. parse --dry-run", text)
        self.assertNotIn('"relevant_paths"', text)

    def test_the_plan_comes_before_later_stages(self):
        text = handoff.render([
            handoff.build("coding", "pass", "## Changed\n- sample.py\n"),
            handoff.build("research", "pass", json.dumps(PLAN)),
        ])
        self.assertLess(text.index("### research"), text.index("### coding"))

    def test_a_verdict_is_rendered_with_its_findings(self):
        payload = {
            "verdict": "fail",
            "summary": "the flag is parsed twice",
            "findings": [{
                "severity": "major", "file": "tools/samplecli.py", "line": 12,
                "issue": "two parsers disagree", "suggestion": "reuse one",
            }],
            "checks": ["git diff --stat"],
        }
        text = handoff.render([handoff.build("review", "fail", json.dumps(payload))])
        self.assertIn("verdict: fail", text)
        self.assertIn("[major] tools/samplecli.py:12: two parsers disagree", text)
        self.assertIn("- git diff --stat", text)

    def test_an_over_long_plan_is_truncated_not_dropped(self):
        long_plan = dict(PLAN, risks=["r%d" % index for index in range(40000)])
        text = handoff.render([handoff.build("research", "pass", json.dumps(long_plan))])
        self.assertIn("### research (pass)", text)
        self.assertIn("truncated by the harness", text)
        self.assertLess(len(text), handoff.MAX_PLAN_CHARS + 200)

    def test_the_reserved_text_is_charged_against_the_budget(self):
        long_plan = dict(PLAN, risks=["r%d" % index for index in range(40000)])
        artifact = handoff.build("research", "pass", json.dumps(long_plan))
        reserved = "x" * (handoff.MAX_TOTAL_CHARS - 400)
        text = handoff.render([artifact], reserved=reserved)
        self.assertLess(len(text), handoff.MAX_TOTAL_CHARS - 400 + 120)

    def test_a_stage_that_would_get_nothing_is_named_instead_of_silent(self):
        long_plan = dict(PLAN, risks=["r%d" % index for index in range(40000)])
        artifacts = [handoff.build("research", "pass", json.dumps(long_plan))]
        for index in range(4):
            artifacts.append(handoff.build("debug", "pass", "d%d %s" % (index, "y" * 5000)))
        text = handoff.render(artifacts)
        self.assertIn("handoff budget is exhausted", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)