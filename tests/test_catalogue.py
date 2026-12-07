"""Run with Python Playwright and Chromium on PATH. No Proxmox host required."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil
import os
from threading import Thread
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


def main():
    docs = Path(__file__).resolve().parents[1] / "docs"
    handler = partial(SimpleHTTPRequestHandler, directory=str(docs))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(executable_path=os.environ.get("CATALOGUE_CHROMIUM") or shutil.which("chromium"))
        context = browser.new_context(viewport={"width": 320, "height": 700},
                                      permissions=["clipboard-read", "clipboard-write"])
        page = context.new_page()
        page.goto(f"http://127.0.0.1:{server.server_port}/index.html")
        cards = page.locator("article:visible")
        expect(cards).to_have_count(11)
        launcher = page.locator(".launcher")
        launcher.get_by_role("button", name="Copy launcher command").click()
        expect(launcher.locator(".feedback")).to_have_text("Copied.")
        assert page.evaluate("navigator.clipboard.readText()") == launcher.locator(".command").text_content()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.get_by_label("Search").fill("  DNS ")
        expect(cards).to_have_count(1)
        expect(cards).to_contain_text("AdGuard Home")
        page.get_by_label("Category", exact=True).select_option("VM")
        expect(page.locator("#count")).to_contain_text("No matching entries")
        page.get_by_label("Search").fill("")
        expect(cards).to_have_count(2)
        page.get_by_label("Status", exact=True).select_option("Live-verified")
        expect(cards).to_have_count(0)
        page.get_by_label("Status", exact=True).select_option("Experimental with automated tests")
        page.get_by_label("Category", exact=True).select_option("")
        expect(cards).to_have_count(11)
        cards.first.get_by_role("button", name="Copy command").click()
        expect(cards.first.locator(".feedback")).to_have_text("Copied.")
        assert page.evaluate("navigator.clipboard.readText()") == cards.first.locator(".command").text_content()
        page.evaluate("() => { navigator.clipboard.writeText = () => Promise.reject(); }")
        cards.first.get_by_role("button", name="Copy command").click()
        expect(cards.first.locator(".feedback")).to_contain_text("manually")
        for link in page.locator("a").all():
            url = urlsplit(link.get_attribute("href"))
            if url.scheme:
                assert url.scheme == "https" and url.hostname
            else:
                assert context.request.get(link.evaluate("a => a.href")).ok
        page.get_by_role("link", name="Stable release checklist").click()
        page.get_by_role("link", name="live-test checklist").click()
        expect(page.get_by_role("heading", level=1)).to_contain_text("Disposable Proxmox")
        page.get_by_role("link", name="Catalogue", exact=True).click()
        expect(page.locator("#count")).to_have_text("11 of 11 entries")
        browser.close()
        server.shutdown()


if __name__ == "__main__":
    main()
