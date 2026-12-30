"""Smoke test for index.html using a fake in-memory database.

Setup: pip install playwright && playwright install chromium
Set CHROME_PATH to use a Chrome you already have.
"""
import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
SETTINGS = json.loads((HERE / "settings.json").read_text())

FAKE_DB = """
window.__subs = [];
const S = window.__store, col = p => p.split('/')[0];
const snap = c => ({metadata: {fromCache: false}, docs: Object.keys(S).filter(k => col(k) === c)
  .map(k => ({id: k.split('/')[1], exists: true, data: () => JSON.parse(JSON.stringify(S[k]))}))});
const fire = c => __subs.filter(s => s.c === c).forEach(s => setTimeout(() => s.f(snap(c)), 5));
window.claude = {use: async n => n === 'db' ? {
  doc: p => ({set: async d => { S[p] = JSON.parse(JSON.stringify(d)); fire(col(p)); }}),
  collection: c => ({limit: () => ({onSnapshot: f => { __subs.push({c, f}); fire(c); }})})
} : null};
"""


def hip_log(week, day, pain, morning):
    return {"week": week, "day": day, "ex": {}, "names": {}, "hip": {"during": pain, "next": morning}}


def main():
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROME_PATH"), args=["--no-sandbox"])

        def open_page(extra=None, width=390):
            store = {"settings/main": SETTINGS, **(extra or {})}
            page = browser.new_page(viewport={"width": width, "height": 844})
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.add_init_script(f"window.__store = {json.dumps(store)};" + FAKE_DB)
            page.goto((HERE / "index.html").as_uri(), wait_until="domcontentloaded")
            page.wait_for_selector("#r-s1-0 button:enabled")
            return page

        def show(page, week, day):
            page.click(f'[data-w="{week}"]')
            page.click(f'[data-d="{day}"]')

        page = open_page(width=360)
        show(page, 1, 1)
        assert "120 kg (265 lb) × 5" in page.inner_text("#r-s1-0")

        # going over the cap drops the later sets
        page.fill("#i-s1-0-e", "9")
        page.click("#r-s1-0 button")
        assert "down 5%" in page.inner_text("#x-s1")
        page.wait_for_timeout(700)
        assert page.evaluate("__store['logs/w01d1'].ex.s1[0].done") is True

        # nothing scrolls sideways on a small phone
        for tab in ("progress", "review", "plan", "train"):
            page.evaluate(f"location.hash = '{tab}'")
            page.wait_for_timeout(150)
            assert page.evaluate("document.documentElement.scrollWidth") <= 360, tab

        # clear hip checks unlock the week 4 single, bad ones do not
        for pain, morning, expected in (("2", "yes", "170 kg"), ("5", "no", "135 kg")):
            page = open_page({"logs/w03d1": hip_log(3, 1, pain, morning), "logs/w03d4": hip_log(3, 4, pain, morning)})
            show(page, 4, 4)
            assert expected in page.inner_text("#r-s2-0")
            page.evaluate("location.hash = 'review'")
            page.click("#build")
            page.wait_for_timeout(200)
            assert page.evaluate("__store['blocks/2'].hold") is (morning == "no")

        browser.close()
    assert not errors, errors
    print("All checks passed")


if __name__ == "__main__":
    main()
