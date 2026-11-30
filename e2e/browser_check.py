"""Real Chromium tests: read-only on deployed app, mutations only on isolated CI app."""
import argparse
from pathlib import Path
import re
import traceback
from playwright.sync_api import sync_playwright, expect

parser = argparse.ArgumentParser()
parser.add_argument("url")
parser.add_argument("--local", action="store_true")
parser.add_argument("--output", required=True)
args = parser.parse_args()
out = Path(args.output)
out.mkdir(parents=True, exist_ok=True)

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    context = browser.new_context(viewport={"width": 1440, "height": 1000})
    context.tracing.start(screenshots=True, snapshots=True)
    page = context.new_page()
    page.set_default_timeout(30000)
    step = 'opening application'
    try:
        page.goto(args.url, wait_until="domcontentloaded", timeout=120000)
        # Cloud wraps the application in an iframe; local Streamlit does not.
        ui = page
        if not args.local:
            frame = page.locator("iframe").first
            frame.wait_for(state="attached", timeout=30000)
            ui = frame.content_frame
        # Streamlit Community Cloud may display a wake-up button.
        wake = ui.get_by_role("button", name="Yes, get this app back up!")
        try:
            wake.wait_for(state="visible", timeout=5000)
            wake.click()
        except Exception:
            pass
        expect(ui.get_by_role("heading", name="Suivi des tâches IA", exact=True)).to_be_visible(timeout=180000)
        expect(ui.get_by_text("prototype V0.4", exact=False)).to_be_visible()
        expect(ui.get_by_text("Mode SIMULATION", exact=False)).to_be_visible()
        step = "search controls"
        search = ui.get_by_test_id("stTextInput").filter(has_text="Rechercher par ID ou texte").locator("input")
        expect(search).to_be_visible()
        search.fill("CI-NO-MATCH-4F29E8")
        search.press("Enter")
        expect(ui.get_by_text("Aucune tâche ne correspond aux filtres.")).to_be_visible()
        expect(ui.get_by_role("heading", name="Fiche de tâche")).to_have_count(0)
        search.fill("")
        search.press("Enter")
        expect(ui.get_by_role("heading", name="Fiche de tâche")).to_be_visible()
        step = "status filter"
        status = ui.get_by_test_id("stSelectbox").filter(has=ui.get_by_text("Statut", exact=True))
        status.get_by_role("combobox").click()
        ui.get_by_role("option", name="Fait", exact=True).click()
        expect(ui.get_by_role("heading", name="Fiche de tâche")).to_be_visible()
        expect(ui.get_by_text("Statut : Fait", exact=True)).to_be_visible()
        if args.local:
            step = "create isolated task"
            # Fresh checkout, isolated fictitious JSON; no production writes.
            ui.get_by_text("Créer une tâche dans la simulation (jamais dans le vrai planning)", exact=True).click()
            ui.get_by_role("textbox", name="Description de la nouvelle tâche").fill("CI browser task")
            ui.get_by_role("textbox", name="Instruction et critères").fill("Test navigateur isolé")
            checkbox = ui.get_by_test_id("stCheckbox").filter(has_text="J’ai vérifié".replace("’", "'"))
            checkbox.get_by_text("J'ai vérifié la nécessité et l'absence de doublon", exact=True).click()
            expect(checkbox.get_by_role("checkbox")).to_be_checked()
            ui.get_by_role("button", name="Créer en simulation").click()
            step = "find created task"
            # Reload to synchronize with the completed form rerun and reset filters.
            page.reload(wait_until="domcontentloaded")
            expect(ui.get_by_role("heading", name="Fiche de tâche")).to_be_visible()
            expect(status.get_by_role("combobox")).to_have_value("Tous")
            search.fill("CI browser task")
            search.press("Enter")
            expect(ui.get_by_text("Tâche à réaliser : CI browser task", exact=True)).to_be_visible()
            step = "append journal"
            ui.get_by_role("textbox", name="Justification / transmission").fill("CI journal browser")
            ui.get_by_role("button", name="Appliquer uniquement à la simulation").click()
            expect(ui.get_by_role("textbox", name="H — Commentaire IA (intégral, lecture seule)")).to_have_value(re.compile("CI journal browser"))
        expect(ui.get_by_test_id("stException")).to_have_count(0)
        print("PASS:", args.url)
        page.screenshot(path=str(out / "success.png"), full_page=True)
    except Exception:
        diagnostic = f"FAILED STEP: {step}\nURL: {page.url}\n{traceback.format_exc()}"
        print(diagnostic, flush=True)
        (out / "error.txt").write_text(diagnostic, encoding="utf-8")
        page.screenshot(path=str(out / "failure.png"), full_page=True)
        raise
    finally:
        context.tracing.stop(path=str(out / "trace.zip"))
        browser.close()
