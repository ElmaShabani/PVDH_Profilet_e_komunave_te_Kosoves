import importlib
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "phase3"))
dashboard = importlib.import_module("01_build_dashboard")


def references(node):
    """Yield every (table, field) used in a visual."""
    if isinstance(node, dict):
        for kind in ("Column", "Measure"):
            entity = node.get(kind, {}).get("Expression", {}).get("SourceRef", {}).get("Entity") if isinstance(node.get(kind), dict) else None
            if entity:
                yield entity, node[kind]["Property"]
        for value in node.values():
            yield from references(value)
    elif isinstance(node, list):
        for value in node:
            yield from references(value)


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.pages = {page: build() for page, _, build in dashboard.PAGES}

    def test_every_visual_field_exists_in_the_model(self):
        known = {
            (table["name"], field["name"])
            for table in dashboard.model()["model"]["tables"]
            for field in [*table["columns"], *table.get("measures", [])]
        }
        used = {ref for visuals, _ in self.pages.values() for item in visuals for ref in references(item)}
        self.assertTrue(used)
        self.assertEqual(used - known, set())

    def test_visuals_are_unique_and_inside_the_page(self):
        for page, (visuals, interactions) in self.pages.items():
            names = [item["name"] for item in visuals]
            self.assertEqual(len(names), len(set(names)), page)
            self.assertLessEqual({name for pair in interactions for name in pair}, set(names))
            for item in visuals:
                box = item["position"]
                self.assertLessEqual(box["x"] + box["width"], 1280, item["name"])
                self.assertLessEqual(box["y"] + box["height"], 720, item["name"])

    def test_at_least_four_distinct_links(self):
        self.assertGreaterEqual(len({url for _, url in dashboard.LINKS}), 4)


if __name__ == "__main__":
    unittest.main()
