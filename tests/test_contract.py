import importlib.util
from pathlib import Path
import unittest
from unittest.mock import Mock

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

    def test_expected_label_present(self):
        page = Mock()
        smoke.assert_expected(page, "CANAL fixture A")
        page.get_by_text.assert_called_once_with("CANAL fixture A", exact=True)
        page.get_by_text.return_value.first.wait_for.assert_called_once_with(state="visible", timeout=15000)

    def test_expected_label_optional(self):
        page = Mock()
        smoke.assert_expected(page, "")
        page.get_by_text.assert_not_called()

    def test_expected_label_rejects_controls(self):
        for t in ("x\nprivate", "x\x00a", "x" * 161):
            with self.subTest(t=t[:20]), self.assertRaises(ValueError):
                smoke.assert_expected(Mock(), t)

    def test_allowed_synthetic_requests(self):
        for suffix, text in (("a", "A"), ("b", "B")):
            smoke.validate_synthetic_request(
                "henjoug/projet-test-4",
                f"channel/fixtures/synthetic_app_{suffix}.py",
                "channel/fixtures/requirements.txt",
                "",
                "false",
                f"CANAL fixture {text}",
            )

    def test_allowed_public_status_page(self):
        smoke.validate_synthetic_request(
            "henjoug/projet-test-4", "app.py",
            "channel/fixtures/requirements.txt", "", "false", "CANAL-VERIF",
        )

    def test_allowed_public_status_cloud_smoke(self):
        smoke.validate_synthetic_request(
            "henjoug/projet-test-4", "app.py",
            "channel/fixtures/requirements.txt", "https://projet-test-4.streamlit.app/",
            "false", "CANAL-VERIF",
        )

    def test_fixtures_cannot_use_cloud_url(self):
        for suffix, label in (("a", "A"), ("b", "B")):
            with self.subTest(suffix=suffix), self.assertRaises(ValueError):
                smoke.validate_synthetic_request(
                    "henjoug/projet-test-4",
                    f"channel/fixtures/synthetic_app_{suffix}.py",
                    "channel/fixtures/requirements.txt",
                    "https://projet-test-4.streamlit.app/", "false", f"CANAL fixture {label}",
                )

    def test_status_page_cannot_enable_private_modes(self):
        baseline = ["henjoug/projet-test-4", "app.py",
                    "channel/fixtures/requirements.txt", "", "false", "CANAL-VERIF"]
        for index, bad in ((0, "other/project"), (3, "https://test.streamlit.app"),
                           (4, "true"), (5, "SECRET")):
            case = baseline.copy()
            case[index] = bad
            with self.subTest(index=index), self.assertRaises(ValueError):
                smoke.validate_synthetic_request(*case)

    def test_reject_other_repository(self):
        with self.assertRaisesRegex(ValueError, "Synthetic-only"):
            smoke.validate_synthetic_request(
                "another/consumer", "channel/fixtures/synthetic_app_a.py",
                "channel/fixtures/requirements.txt", "", "false", "CANAL fixture A",
            )

    def test_reject_nonsynthetic_inputs(self):
        baseline = ["henjoug/projet-test-4", "channel/fixtures/synthetic_app_a.py",
                    "channel/fixtures/requirements.txt", "", "false", "CANAL fixture A"]
        for index, bad in ((1, "app.py"), (2, "requirements.txt"),
                           (3, "https://example.streamlit.app"),
                           (4, "true"), (5, "PRIVATE DATA")):
            case = baseline.copy()
            case[index] = bad
            with self.subTest(index=index), self.assertRaisesRegex(ValueError, "Synthetic-only"):
                smoke.validate_synthetic_request(*case)

    def test_safe_failure_shows_phase_without_raw_error(self):
        raw = TimeoutError("private-secret https://untrusted.example/path?token=secret")
        message = smoke.safe_failure_message("cloud", "streamlit_visible", raw)
        self.assertEqual(message, "FAIL cloud: phase=streamlit_visible; reason=timeout")
        self.assertNotIn("secret", message)
        self.assertNotIn("https:", message)

    def test_safe_failure_rejects_unrecognized_stage_and_mode(self):
        raw = RuntimeError("API_KEY=do-not-print")
        self.assertEqual(
            smoke.safe_failure_message("do-not-print", "API_KEY=do-not-print", raw),
            "FAIL unknown: phase=unknown; reason=error",
        )

    def test_public_sleep_wake_only_for_exact_public_status(self):
        page = Mock()
        page.url = "https://projet-test-4.streamlit.app/"
        page.get_by_role.return_value.is_visible.return_value = True
        self.assertTrue(smoke.wake_public_status_if_sleeping(
            page, smoke.PUBLIC_STATUS_URL, "cloud"
        ))
        page.get_by_role.assert_called_once_with(
            "button", name="Yes, get this app back up!", exact=True
        )
        page.get_by_role.return_value.click.assert_called_once_with(timeout=10000)

    def test_public_sleep_wake_never_uses_other_urls_or_redirects(self):
        for target, mode, current in (
            ("https://other.streamlit.app/", "cloud", "https://other.streamlit.app/"),
            ("http://127.0.0.1:8501/", "local", "http://127.0.0.1:8501/"),
            (smoke.PUBLIC_STATUS_URL, "cloud", "https://unknown.example/"),
        ):
            page = Mock()
            page.url = current
            self.assertFalse(smoke.wake_public_status_if_sleeping(page, target, mode))
            page.get_by_role.assert_not_called()

    def test_public_sleep_wake_missing_button_is_read_only(self):
        page = Mock()
        page.url = smoke.PUBLIC_STATUS_URL
        page.get_by_role.return_value.is_visible.return_value = False
        self.assertFalse(smoke.wake_public_status_if_sleeping(
            page, smoke.PUBLIC_STATUS_URL, "cloud"
        ))
        page.get_by_role.return_value.click.assert_not_called()

    def test_cloud_diagnostic_redacts_redirect_and_bounds_frame_sampling(self):
        page = Mock()
        page.url = "https://other.example/private?secret=hidden"
        same = Mock()
        same.url = smoke.PUBLIC_STATUS_URL
        same.locator.return_value.first.is_visible.return_value = True
        same.get_by_role.return_value.first.is_visible.return_value = False
        foreign = Mock()
        foreign.url = page.url
        unknown = Mock()
        unknown.url = "about:blank"
        page.frames = [foreign, same, unknown] + [foreign] * 7
        result = smoke.cloud_diagnostic(page, smoke.PUBLIC_STATUS_URL)
        self.assertIn("origin=other; frames_sampled=8; frames_truncated=1", result)
        self.assertIn("same_origin=1; foreign_origin=6; unknown_origin=1", result)
        self.assertIn("app_visible=1; exception_visible=1; wake_visible=0", result)
        self.assertNotIn("https:", result)
        self.assertNotIn("secret", result)
        foreign.locator.assert_not_called()
        unknown.locator.assert_not_called()

    def test_cloud_diagnostic_expected_origin_and_wake_visible(self):
        page = Mock()
        page.url = smoke.PUBLIC_STATUS_URL
        frame = Mock()
        frame.url = page.url
        frame.locator.return_value.first.is_visible.return_value = False
        frame.get_by_role.return_value.first.is_visible.return_value = True
        page.frames = [frame]
        result = smoke.cloud_diagnostic(page, smoke.PUBLIC_STATUS_URL)
        self.assertIn("origin=expected", result)
        self.assertIn("app_visible=0; exception_visible=0; wake_visible=1", result)
        frame.get_by_role.return_value.first.click.assert_not_called()

    def test_cloud_diagnostic_unavailable_never_exposes_error(self):
        page = Mock()
        page.url = smoke.PUBLIC_STATUS_URL
        page.frames = None
        self.assertEqual(smoke.cloud_diagnostic(page, smoke.PUBLIC_STATUS_URL),
                         "INFO cloud: diagnostic_unavailable")

    def test_public_wake_rejects_same_host_wrong_scheme_or_port(self):
        for current in ("http://projet-test-4.streamlit.app/",
                        "https://projet-test-4.streamlit.app:8443/"):
            page = Mock()
            page.url = current
            self.assertFalse(smoke.wake_public_status_if_sleeping(
                page, smoke.PUBLIC_STATUS_URL, "cloud"
            ))
            page.get_by_role.assert_not_called()

    def test_cloud_app_found_in_same_origin_child_frame(self):
        page = Mock(url=smoke.PUBLIC_STATUS_URL)
        main = Mock(url=page.url)
        main.locator.return_value.first.is_visible.return_value = False
        foreign = Mock(url="https://other.example/")
        child = Mock(url=page.url + "embedded")
        child.locator.return_value.first.is_visible.return_value = True
        child.is_detached.return_value = False
        page.frames = [main, foreign, child]
        selected = smoke.wait_for_cloud_app_frame(page, page.url, 1000)
        self.assertIs(selected, child)
        foreign.locator.assert_not_called()
        smoke.assert_cloud_frame_origin(page, selected, page.url)
        smoke.assert_expected(selected, "CANAL-VERIF")
        child.get_by_text.assert_called_once_with("CANAL-VERIF", exact=True)
        page.get_by_text.assert_not_called()

    def test_cloud_app_foreign_and_detached_frames_are_not_accepted(self):
        page = Mock(url=smoke.PUBLIC_STATUS_URL)
        foreign = Mock(url="https://other.example/")
        detached = Mock(url=page.url)
        detached.locator.return_value.first.is_visible.return_value = True
        detached.is_detached.return_value = True
        page.frames = [foreign, detached]
        self.assertIsNone(smoke.find_cloud_app_frame(page, page.url))
        foreign.locator.assert_not_called()
        with self.assertRaises(TimeoutError):
            smoke.wait_for_cloud_app_frame(page, page.url, 0)

    def test_cloud_app_redirect_and_frame_navigation_are_rejected(self):
        page = Mock(url="https://other.example/")
        with self.assertRaises(RuntimeError):
            smoke.find_cloud_app_frame(page, smoke.PUBLIC_STATUS_URL)
        page.url = smoke.PUBLIC_STATUS_URL
        child = Mock(url="https://other.example/")
        with self.assertRaises(RuntimeError):
            smoke.assert_cloud_frame_origin(page, child, page.url)

    def test_cloud_app_frame_scan_is_bounded(self):
        page = Mock(url=smoke.PUBLIC_STATUS_URL)
        foreign = Mock(url="https://other.example/")
        ninth = Mock(url=page.url)
        page.frames = [foreign] * 8 + [ninth]
        self.assertIsNone(smoke.find_cloud_app_frame(page, page.url))
        foreign.locator.assert_not_called()
        ninth.locator.assert_not_called()

    def test_workflow_structure(self):
        yml = (ROOT / ".github/workflows/reusable-streamlit.yml").read_text()
        self.assertFalse((ROOT / ".github/workflows/streamlit-browser.yml").exists(), "obsolete demo workflow must stay disabled")
        self.assertIn("workflow_call:", yml)
        self.assertIn('CALLER_REPOSITORY: ${{ github.repository }}', yml)
        self.assertIn('if [ "$CALLER_REPOSITORY" != "henjoug/projet-test-4" ]; then', yml)
        self.assertIn("mod.validate_synthetic_request(", yml)
        self.assertIn("ref: ${{ job.workflow_sha }}", yml)
        self.assertIn("permissions:\n  contents: read", yml)
        self.assertNotIn("upload-artifact", yml)
        self.assertNotIn("secrets: inherit", yml)
        self.assertIn("persist-credentials: false", yml)
        self.assertIn("expected_text:", yml)
        self.assertIn('EXPECTED_TEXT: ${{ inputs.expected_text }}', yml)
        self.assertIn('--expected-text "$EXPECTED_TEXT"', yml)
        selftest = (ROOT / ".github/workflows/canal-selftest.yml").read_text()
        self.assertIn('entry: app.py', selftest)
        self.assertIn("      - 'app.py'", selftest)
        self.assertIn('expected: CANAL fixture A', selftest)
        self.assertIn('expected: CANAL fixture B', selftest)
        self.assertIn('expected_text: ${{ matrix.expected }}', selftest)
        self.assertIn("github.event_name != 'pull_request'", selftest)
        self.assertIn('pull_request:', selftest)
        self.assertIn('cloud: https://projet-test-4.streamlit.app/', selftest)
        try:
            import yaml
        except ImportError:
            return
        d = yaml.load(yml, Loader=yaml.BaseLoader)
        self.assertIn("workflow_call", d["on"])
        self.assertEqual(d["jobs"]["verify"]["timeout-minutes"], "20")


class TestPublicEntrypoint(unittest.TestCase):
    def test_deployed_app_delegates_to_public_status_only(self):
        import runpy
        import sys
        from types import ModuleType
        from unittest.mock import patch

        fake_models = ModuleType("models")
        fake_models.render_channel_status = Mock()
        with patch.dict(sys.modules, {"models": fake_models}):
            runpy.run_path(str(ROOT / "app.py"), run_name="__main__")
        fake_models.render_channel_status.assert_called_once_with()

    def test_deployed_app_has_no_legacy_imports_or_data_access(self):
        import ast
        tree = ast.parse((ROOT / "app.py").read_text())
        imports = [node for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))]
        self.assertEqual(len(imports), 1)
        self.assertIsInstance(imports[0], ast.ImportFrom)
        self.assertEqual(imports[0].module, "models")
        self.assertEqual([alias.name for alias in imports[0].names], ["render_channel_status"])


if __name__ == "__main__":
    unittest.main()
