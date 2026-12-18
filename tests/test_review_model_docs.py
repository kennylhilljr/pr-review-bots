"""Issue 56: the docs explain the Claude model check and the subagent files each review leaves behind."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class ReviewModelDocs(unittest.TestCase):
    def test_readme_explains_the_model_check(self):
        readme = (ROOT / "README.md").read_text()
        for phrase in ("Model check", "subagents/*.meta.json", "--no-session-persistence"):
            self.assertIn(phrase, readme)

    def test_design_explains_the_model_check(self):
        design = (ROOT / "DESIGN.md").read_text()
        for phrase in ("stream-json", "Model check", "modelUsage"):
            self.assertIn(phrase, design)

    def test_no_em_or_en_dashes(self):
        for name in ("README.md", "DESIGN.md"):
            text = (ROOT / name).read_text()
            self.assertNotIn("\u2014", text, name)
            self.assertNotIn("\u2013", text, name)


if __name__ == "__main__":
    unittest.main()
