import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from analysis import analyse_batch, merge_batches, split_batches
from app import build
from market import snapshot
from models import Brief, Request
from nodes import intake
from preferences import Preferences


class Extensions(unittest.TestCase):
    def test_reverse_completion_keeps_all_215_ids_in_order(self):
        state = {"posts": [{"id":str(i), "text":"Postgres SQL"} for i in range(215)], "warnings":[]}
        tasks = split_batches(state)
        self.assertEqual(len(tasks), 11)
        state["chunks"] = [analyse_batch(t, None)["chunks"][0] for t in reversed(tasks)]
        rows = merge_batches(state)["posts"]
        self.assertEqual([r["id"] for r in rows], [str(i) for i in range(215)])
        self.assertTrue(all(r["skills"] == ["PostgreSQL", "SQL"] for r in rows))

    def test_preference_survives_restart_and_clear(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "preferences.sqlite"
            first = Preferences(path)
            first.save("a", "EUR")
            self.assertIsNone(first.load("b"))
            self.assertEqual(first.load("a"), "EUR")
            second = Preferences(path)
            self.assertEqual(second.load("a"), "EUR")
            second.save("a", None)
            self.assertIsNone(second.load("a"))
            self.assertIsNone(Preferences(path).load("a"))

    def test_examples_have_traceable_counts(self):
        import statistics
        for name in ("clear", "ambiguous"):
            path = Path(__file__).parents[1] / "samples" / name / "brief.json"
            b = Brief.model_validate_json(path.read_text(encoding="utf-8"))
            self.assertEqual(b.metrics.total, len({p["id"] for p in b.evidence}))
            for skill, n in b.metrics.skills.items():
                self.assertEqual(n, sum(skill in p["skills"] for p in b.evidence))
            mids = [(p["pay"]["minValue"]+p["pay"]["maxValue"])/2 for p in b.evidence]
            self.assertEqual(b.metrics.annual_median, statistics.median(mids))
            self.assertEqual(bool(b.run_notes.clarifications), name == "ambiguous")

    @unittest.skipUnless(build, "Graph packages required")
    def test_graph_send_and_real_tool_with_scripted_model(self):
        from types import SimpleNamespace
        from analysis import Emphasis, Extraction, Row
        from nodes import Review, Variants
        from langgraph.store.memory import InMemoryStore
        from preferences import preferences
        self.assertIsInstance(preferences.store, InMemoryStore)

        class Model:
            def with_structured_output(self, schema):
                def invoke(messages):
                    if schema is Review:
                        return Review(role_question="", location_question="")
                    if schema is Variants:
                        return Variants(titles=[])
                    payload = json.loads(messages[1][1])
                    if schema is Emphasis:
                        return Emphasis(insight=0, skill_order=payload["skills"])
                    return Extraction(rows=[Row(index=p["index"], skills=["Python"]) for p in payload])
                stub = SimpleNamespace(invoke=invoke)
                stub.with_retry = lambda **kwargs: stub
                return stub

            def bind_tools(self, tools, tool_choice):
                def invoke(messages):
                    args = json.loads(messages[1][1])["allowed"]
                    return SimpleNamespace(tool_calls=[{"name":tools[0].name,"args":args}])
                return SimpleNamespace(invoke=invoke)

        model = Model()
        state = intake(Request(role="Software Engineer", location="New York City"), model)
        state["today"] = "2026-12-15"
        jobs = [dict(snapshot()["ramp"][0], id=str(i), location="New York City",
                     title="Software Engineer", publishedAt="2026-12-12",
                     jobUrl=f"https://example.org/{i}", descriptionPlain="Python")
                for i in range(215)]
        with patch.dict("os.environ", {"BOARDS":"ramp"}), patch("market.board", return_value=jobs):
            result = build(model).invoke(state, {"configurable":{"thread_id":"send"}, "max_concurrency":4})
        self.assertEqual(len(result["chunks"]), 11)
        self.assertEqual(result["brief"]["metrics"]["skills"], {"Python":215})
        self.assertEqual(result["attempts"][0]["selection"], "model")
        self.assertEqual(result["warnings"], [])
