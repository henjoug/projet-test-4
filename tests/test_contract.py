import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location("smoke", ROOT / "channel" / "browser_smoke.py")
smoke = importlib.util.module_from_spec(spec)
spec.loader.exec_module(smoke)


class TestInputPolicy(unittest.TestCase):
    def test_valid_cloud(self):
        for url in ("https://demo.streamlit.app", "https://app-one.streamlit.app/"):
            self.assertEqual(smoke.validate_target(url, "cloud"), url)

    def test_valid_local(self):
        self.assertEqual(smoke.validate_target("http://127.0.0.1:8501/", "local"), "http://127.0.0.1:8501/")

    def test_bad_remote(self):
        for url in ("http://demo.streamlit.app", "https://streamlit.app", "https://demo.streamlit.app.evil.com", "https://demo.streamlit.app:8443", "https://x@demo.streamlit.app", "https://demo.streamlit.app/?token=x", "https://demo.streamlit.app/foo", "https://a_b.streamlit.app", "https://127.0.0.1", "https://demo.streamlit.app/#secret", " https://demo.streamlit.app"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                smoke.validate_target(url, "cloud")

    def test_bad_local(self):
        for url in ("http://localhost:8501/", "http://127.0.0.1:8502", "http://0.0.0.0:8501", "https://127.0.0.1:8501"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                smoke.validate_target(url, "local")

    def test_invalid_mode(self):
        with self.assertRaises(ValueError):
            smoke.validate_target("http://127.0.0.1:8501", "other")

    def test_workflow_structure(self):
        yml = (ROOT / ".github/workflows/reusable-streamlit.yml").read_text()
        self.assertIn("workflow_call:", yml)
        self.assertIn("ref: ${{ job.workflow_sha }}", yml)
        self.assertIn("permissions:\n  contents: read", yml)
        self.assertNotIn("upload-artifact", yml)
        self.assertNotIn("secrets: inherit", yml)
        self.assertIn("persist-credentials: false", yml)
        try:
            import yaml
        except ImportError:
            return
        d = yaml.load(yml, Loader=yaml.BaseLoader)
        self.assertIn("workflow_call", d["on"])
        self.assertEqual(d["jobs"]["verify"]["timeout-minutes"], "20")


if __name__ == "__main__":
    unittest.main()
