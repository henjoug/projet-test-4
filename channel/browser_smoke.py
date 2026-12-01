"""Read-only, dependency-light Streamlit browser smoke check; no screenshots/artifacts."""
import argparse
import re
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
    """Fail closed until an authenticated private-Drive runner is proven."""
    fixtures = {
        "channel/fixtures/synthetic_app_a.py": "CANAL fixture A",
        "channel/fixtures/synthetic_app_b.py": "CANAL fixture B",
        "models.py": "CANAL-VERIF",
    }
    if (
        repository != "henjoug/projet-test-4"
        or app_entry not in fixtures
        or requirements_file != "channel/fixtures/requirements.txt"
        or expected_text != fixtures.get(app_entry)
        # Public status smoke is the only permitted network target; no caller app URL.
        or (cloud_url and (app_entry != "models.py" or cloud_url != "https://projet-test-4.streamlit.app/"))
        or str(run_project_pytest).lower() != "false"
    ):
        raise ValueError("Synthetic-only channel: private Drive execution is not enabled")


def assert_expected(page, expected_text: str) -> None:
    """Require an expected non-secret, visible fixture label when provided."""
    if not expected_text:
        return
    if len(expected_text) > 160 or any(ord(c) < 32 or ord(c) == 127 for c in expected_text):
        raise ValueError("Invalid expected text")
    page.get_by_text(expected_text, exact=True).first.wait_for(state="visible", timeout=15000)


def run(url: str, mode: str, expected_text: str = "") -> None:
    validate_target(url, mode)
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            context = browser.new_context(ignore_https_errors=False)
            try:
                page = context.new_page()
                page.goto(url, wait_until="domcontentloaded", timeout=45000)
                page.locator('[data-testid="stApp"]').wait_for(state="visible", timeout=60000)
                page.wait_for_timeout(1500)
                if page.locator('[data-testid="stException"]').count():
                    raise RuntimeError("Streamlit exception visible")
                assert_expected(page, expected_text)
                print(f"PASS {mode}: Streamlit visible; no in-app exception; expected label checked if provided")
            finally:
                context.close()
        finally:
            browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--mode", choices=("local", "cloud"), required=True)
    parser.add_argument("--expected-text", default="")
    args = parser.parse_args()
    try:
        run(args.url, args.mode, args.expected_text)
    except Exception:
        print(f"FAIL {args.mode}: browser smoke check (inspect locally)")
        raise SystemExit(1)
