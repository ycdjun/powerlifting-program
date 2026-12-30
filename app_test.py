"""Tests the phone app parts: on-device saving, offline launch, backup and restore.

Same setup as smoke_test.py. Set SHOTS to a folder to save screenshots.
"""
import functools
import json
import os
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
IPHONE = ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 "
          "(KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1")


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(HERE)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/"
    errors = []
    get = "k => JSON.parse(localStorage.getItem('lift:' + k))"
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROME_PATH"))
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, user_agent=IPHONE, has_touch=True,
                                  is_mobile=True, device_scale_factor=2, accept_downloads=True)

        def open_page():
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(url)
            page.wait_for_selector("#work button:enabled")
            return page

        def shot(page, name):
            if os.environ.get("SHOTS"):
                page.screenshot(path=str(Path(os.environ["SHOTS"]) / f"{name}.png"))

        def day(page, week, d):
            page.evaluate("location.hash = 'train'")
            page.click(f'[data-w="{week}"]')
            page.click(f'[data-d="{d}"]')

        # first launch has the right starting numbers and asks to be installed
        page = open_page()
        assert page.is_visible("#install")
        day(page, 1, 1)
        assert "120 kg (265 lb) × 5" in page.inner_text("#r-s1-0")
        page.evaluate("navigator.serviceWorker.ready.then(() => 1)")
        shot(page, "train")

        # a ticked set is saved, and typing is saved if the app closes before the usual half second
        page.fill("#i-s1-0-e", "7")
        page.click("#r-s1-0 button")
        page.fill("#note", "felt good")
        page.evaluate("dispatchEvent(new Event('pagehide'))")
        log = page.evaluate(get, "logs/w01d1")
        assert log["ex"]["s1"][0] == {"e": "7", "done": True, "w": "120", "r": "5"}, log
        assert log["note"] == "felt good"
        page.close()

        # no signal: the app still opens with the log in it, and still saves
        server.shutdown()
        server.server_close()
        ctx.set_offline(True)
        page = open_page()
        day(page, 1, 1)
        assert page.input_value("#note") == "felt good"
        page.wait_for_function("[...document.fonts].some(f => f.family.includes('Barlow') && f.status === 'loaded')")
        assert "done" in page.get_attribute("#r-s1-0", "class")
        page.click("#r-s1-1 button")
        assert page.evaluate(get, "logs/w01d1")["ex"]["s1"][1]["done"] is True

        # backup, change things, restore
        page.evaluate("location.hash = 'plan'")
        page.evaluate("navigator.canShare = undefined")
        with page.expect_download() as dl:
            page.click("#bk-save")
        backup = Path(dl.value.path()).read_text(encoding="utf-8")
        assert "logs/w01d1" in json.loads(backup)["docs"]
        shot(page, "backup")
        day(page, 1, 2)
        page.fill("#note", "not in the backup")
        page.wait_for_timeout(700)
        assert page.evaluate(get, "logs/w01d2")

        def restore(text):
            page.evaluate("location.hash = 'plan'")
            page.set_input_files("#bk-file", {"name": "b.json", "mimeType": "application/json", "buffer": text.encode()})

        # bad files change nothing
        for bad in ("nope", "{}", '{"app":"lift-tracker","docs":{"other/x":{}}}'):
            restore(bad)
            page.wait_for_function("document.querySelector('#bk-msg').textContent.startsWith('That')")
            assert page.evaluate(get, "logs/w01d2")
        page.on("dialog", lambda d: d.accept())
        with page.expect_event("load"):
            restore(backup)
        page.wait_for_selector("#v-plan button:enabled")
        assert page.evaluate(get, "logs/w01d2") is None
        assert page.evaluate(get, "logs/w01d1")["note"] == "felt good"
        for tab in ("progress", "review"):
            page.evaluate(f"location.hash = '{tab}'")
            page.wait_for_timeout(200)
            shot(page, tab)
        browser.close()
    assert not errors, errors
    print("All app checks passed")


if __name__ == "__main__":
    main()
