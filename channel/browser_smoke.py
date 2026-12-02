"""Read-only, dependency-light Streamlit browser smoke check; no screenshots/artifacts."""
import argparse
import re
import time
from urllib.parse import urlsplit


def validate_target(url: str, mode: str) -> str:
    if not isinstance(url, str) or len(url) > 512 or any(c.isspace() for c in url):
        raise ValueError("Invalid target")
    p = urlsplit(url)
    if p.username or p.password or p.query or p.fragment or p.path not in ("", "/"):
        raise ValueError("No credentials, paths, queries, or fragments permitted")
    if mode == "cloud":
        if p.scheme != "https" or p.port is not None or not p.hostname or not re.fullmatch(
            r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.streamlit\.app", p.hostname
        ):
            raise ValueError("Only https://<name>.streamlit.app/ is permitted")
    elif mode == "local":
        if p.scheme != "http" or p.hostname != "127.0.0.1" or p.port != 8501:
            raise ValueError("Only local Streamlit on port 8501 is permitted")
    else:
        raise ValueError("Invalid mode")
    return url


def validate_synthetic_request(
    repository: str,
    app_entry: str,
    requirements_file: str,
    cloud_url: str,
    run_project_pytest: str,
    expected_text: str,
) -> None:
    """Keep the central workflow restricted to channel-owned synthetic fixtures."""
    fixtures = {
        "channel/fixtures/synthetic_app_a.py": "CANAL fixture A",
        "channel/fixtures/synthetic_app_b.py": "CANAL fixture B",
        "app.py": "CANAL-VERIF",
    }
    if (
        repository != "henjoug/projet-test-4"
        or app_entry not in fixtures
        or requirements_file != "channel/fixtures/requirements.txt"
        or expected_text != fixtures.get(app_entry)
        # Public status smoke is the only permitted network target; no caller app URL.
        or (cloud_url and (app_entry != "app.py" or cloud_url != "https://projet-test-4.streamlit.app/"))
        or str(run_project_pytest).lower() != "false"
    ):
        raise ValueError("Synthetic-only channel: run consumer tests in their own authorized environment")


def assert_expected(page, expected_text: str) -> None:
    """Require an expected non-secret, visible fixture label when provided."""
    if not expected_text:
        return
    if len(expected_text) > 160 or any(ord(c) < 32 or ord(c) == 127 for c in expected_text):
        raise ValueError("Invalid expected text")
    page.get_by_text(expected_text, exact=True).first.wait_for(state="visible", timeout=15000)


# A sleeping public Community Cloud app may answer 200 without an stApp element.
# Only the hardcoded, public status page may receive this one fixed wake action.
# No forms, arbitrary targets, consumer projects, or private data are involved.
PUBLIC_STATUS_URL = "https://projet-test-4.streamlit.app/"
PUBLIC_WAKE_LABEL = "Yes, get this app back up!"


def _origin(url: str):
    """Compare origins without logging any URL or path."""
    try:
        p = urlsplit(url)
        if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password:
            return None
        return p.scheme, p.hostname, p.port or (443 if p.scheme == "https" else 80)
    except (TypeError, ValueError):
        return None


def cloud_diagnostic(page, target: str) -> str:
    """Bounded, read-only diagnostics: fixed labels and counts, no page data."""
    expected = _origin(target)
    try:
        actual = _origin(page.url)
        origin = "expected" if expected and actual == expected else "other" if actual else "unknown"
        frames = page.frames
        sampled = frames[:8]
        same = foreign = unknown = app = exception = wake = 0
        for frame in sampled:
            current = _origin(frame.url)
            if not current:
                unknown += 1
                continue
            if current != expected:
                foreign += 1
                continue
            same += 1
            try:
                app += int(frame.locator('[data-testid="stApp"]').first.is_visible())
                exception += int(frame.locator('[data-testid="stException"]').first.is_visible())
                wake += int(frame.get_by_role("button", name=PUBLIC_WAKE_LABEL, exact=True).first.is_visible())
            except Exception:
                pass
        return (
            f"INFO cloud: origin={origin}; frames_sampled={len(sampled)}; "
            f"frames_truncated={int(len(frames) > len(sampled))}; "
            f"same_origin={same}; foreign_origin={foreign}; unknown_origin={unknown}; "
            f"app_visible={app}; exception_visible={exception}; wake_visible={wake}"
        )
    except Exception:
        return "INFO cloud: diagnostic_unavailable"


def find_cloud_app_frame(page, target: str):
    """Select a visible app in the expected origin only; never inspect foreign frames."""
    expected = _origin(target)
    if not expected or _origin(page.url) != expected:
        raise RuntimeError("Unexpected cloud origin")
    for frame in page.frames[:8]:
        if _origin(frame.url) != expected:
            continue
        try:
            visible = frame.locator('[data-testid="stApp"]').first.is_visible()
        except Exception:
            # A frame can disappear while the app initializes; poll again.
            continue
        if visible and _origin(frame.url) == expected and not frame.is_detached():
            return frame
    return None


def wait_for_cloud_app_frame(page, target: str, timeout_ms: int):
    """Poll the bounded same-origin frame set under one shared deadline."""
    deadline = time.monotonic() + timeout_ms / 1000
    while True:
        frame = find_cloud_app_frame(page, target)
        if frame is not None:
            return frame
        remaining_ms = int((deadline - time.monotonic()) * 1000)
        if remaining_ms <= 0:
            raise TimeoutError("Cloud app not visible")
        page.wait_for_timeout(min(100, remaining_ms))


def assert_cloud_frame_origin(page, frame, target: str) -> None:
    expected = _origin(target)
    if (not expected or _origin(page.url) != expected
            or _origin(frame.url) != expected or frame.is_detached()):
        raise RuntimeError("Unexpected cloud frame origin")


def wake_public_status_if_sleeping(page, url: str, mode: str) -> bool:
    if mode != "cloud" or url != PUBLIC_STATUS_URL:
        return False
    # A redirect must never authorize interaction on another origin.
    if _origin(page.url) != _origin(PUBLIC_STATUS_URL):
        return False
    button = page.get_by_role("button", name=PUBLIC_WAKE_LABEL, exact=True)
    if not button.is_visible():
        return False
    button.click(timeout=10000)
    return True


# These identifiers are safe to expose in a *public* GitHub Actions job.
# Never print raw Playwright errors, page contents, screenshots, redirects, or URLs.
_DIAGNOSTIC_PHASES = frozenset((
    "validate_target", "launch_browser", "navigate_document",
    "check_http_status", "streamlit_visible", "cloud_wake", "streamlit_exception",
    "expected_text",
))


def safe_failure_message(mode: str, phase: str, exc: Exception) -> str:
    """Describe where a smoke failed without echoing any untrusted detail."""
    safe_mode = mode if mode in ("local", "cloud") else "unknown"
    safe_phase = phase if phase in _DIAGNOSTIC_PHASES else "unknown"
    reason = "timeout" if type(exc).__name__ == "TimeoutError" else "error"
    return f"FAIL {safe_mode}: phase={safe_phase}; reason={reason}"


class BrowserSmokeFailure(RuntimeError):
    """A sanitized error message, safe for public Actions logs."""


def run(url: str, mode: str, expected_text: str = "") -> None:
    phase = "validate_target"
    try:
        validate_target(url, mode)
        from playwright.sync_api import sync_playwright

        phase = "launch_browser"
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            try:
                context = browser.new_context(ignore_https_errors=False)
                try:
                    page = context.new_page()
                    phase = "navigate_document"
                    response = page.goto(url, wait_until="domcontentloaded", timeout=45000)
                    phase = "check_http_status"
                    if response is None:
                        raise RuntimeError("No document response")
                    # Only a numeric status is logged; do not expose the
                    # final URL or the server's potentially private response.
                    print(f"INFO {mode}: document_http_status={int(response.status)}", flush=True)
                    if response.status >= 400:
                        raise RuntimeError("Document response not successful")
                    phase = "streamlit_visible"
                    timeout_ms = 60000
                    if mode == "cloud":
                        page.wait_for_timeout(1500)
                        if wake_public_status_if_sleeping(page, url, mode):
                            # Only a fixed action label is used; never log page contents.
                            print("INFO cloud: public_sleep_wake_attempted", flush=True)
                            phase = "cloud_wake"
                            timeout_ms = 120000
                    try:
                        if mode == "cloud":
                            app_scope = wait_for_cloud_app_frame(page, url, timeout_ms)
                        else:
                            page.locator('[data-testid="stApp"]').wait_for(
                                state="visible", timeout=timeout_ms
                            )
                            app_scope = page
                    except Exception:
                        if mode == "cloud":
                            print(cloud_diagnostic(page, url), flush=True)
                        raise
                    # A visible widget on an unexpected redirect cannot validate this target.
                    if mode == "cloud":
                        assert_cloud_frame_origin(page, app_scope, url)
                    page.wait_for_timeout(1500)
                    phase = "streamlit_exception"
                    if mode == "cloud":
                        assert_cloud_frame_origin(page, app_scope, url)
                    if app_scope.locator('[data-testid="stException"]').count():
                        raise RuntimeError("Streamlit exception visible")
                    phase = "expected_text"
                    assert_expected(app_scope, expected_text)
                    if mode == "cloud":
                        assert_cloud_frame_origin(page, app_scope, url)
                        if (not app_scope.locator('[data-testid="stApp"]').first.is_visible()
                                or app_scope.locator('[data-testid="stException"]').count()):
                            raise RuntimeError("Cloud app no longer healthy")
                    print(f"PASS {mode}: Streamlit visible; no in-app exception; expected label checked if provided")
                finally:
                    context.close()
            finally:
                browser.close()
    except Exception as exc:
        raise BrowserSmokeFailure(safe_failure_message(mode, phase, exc)) from None


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--mode", choices=("local", "cloud"), required=True)
    parser.add_argument("--expected-text", default="")
    args = parser.parse_args()
    try:
        run(args.url, args.mode, args.expected_text)
    except BrowserSmokeFailure as exc:
        print(str(exc))
        raise SystemExit(1)
