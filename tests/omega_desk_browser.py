"""Run from the repository root with Playwright and Chromium. No remote requests."""

import http.server
import os
import threading
from collections import Counter

from playwright.sync_api import sync_playwright


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{srv.server_port}/public/"


def intercept(r):
    key = r.request.url.split("/")[-1]
    if key in {"data-status.json", "health.json"} and r.request.url.startswith("https://raw.githubusercontent.com/"):
        return r.fulfill(status=404, headers={"Access-Control-Allow-Origin": "*"})
    count[key] += 1
    if key == "data-status.json" and count[key] == 2:
        return r.abort()
    if key == "public_macro.json" and count[key] == 1:
        return r.fulfill(status=503, headers={"Access-Control-Allow-Origin": "*"})
    if key == "daily_plan.json":
        return r.fulfill(status=403, headers={"Access-Control-Allow-Origin": "*"})
    if key == "source_log.json":
        return r.fulfill(status=429, headers={"Access-Control-Allow-Origin": "*"})
    u = r.request.url
    if u == url + "data/data-status.json":
        return r.fulfill(
            json={
                "generated_at": "2025-01-01T00:00:00Z",
                "source_status": {"active_stock_sources": 0, "active_option_sources": 0},
                "shared_price_blocker": "SPY_BARS_TERMS_BLOCKED",
            }
        )
    if u == url + "data/health.json":
        return r.fulfill(
            json={
                "generated_at": "2025-01-01T00:00:00Z",
                "checks": {"critical_pipeline_error_count": 2},
            }
        )
    if u.startswith(url):
        return r.continue_()
    if u.startswith("https://raw.githubusercontent.com/"):
        return r.fulfill(status=404, headers={"Access-Control-Allow-Origin": "*"})
    r.abort()


with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"), args=["--disable-gpu"])
    for w in [390, 320, 768, 1366]:
        count = Counter()
        p = b.new_page(viewport={"width": w, "height": 850}, service_workers="block")
        errors = []
        p.on("pageerror", lambda x, errors=errors: errors.append(str(x)))
        p.route("**/*", intercept)
        p.set_default_timeout(2500)
        p.goto(url)
        p.wait_for_selector('[data-gr-symbol="SPY"]', timeout=12000)
        assert "تقرير سابق" in p.locator("#gm-coverage").inner_text()
        print(w, errors, p.locator("#gm-coverage").inner_text())
        assert p.locator(".gm-grid strong").all_text_contents() == ["0", "0", "2"]

        def check(p=p, w=w, errors=errors):
            assert p.evaluate("document.documentElement.scrollWidth <= innerWidth"), (w, p.url)
            assert not errors, errors

        check()
        for t in ["ai", "health", "alerts"]:
            p.click('[data-desk="' + t + '"]')
            assert p.locator("#gr-extra").inner_text().strip()
            check()
            p.click('[data-gr-section="market"]')
        assert (
            count["public_macro.json"] == 2
            and count["daily_plan.json"] == count["source_log.json"] == 1
        )
        p.click("#gm-check")
        p.wait_for_function(
            "document.querySelector('#gm-coverage').textContent.includes('تعذّر التحديث')"
        )
        assert p.locator(".gm-grid strong").all_text_contents() == ["0", "0", "2"]
        p.evaluate(
            "window.dispatchEvent(new Event('online'));window.dispatchEvent(new Event('online'))"
        )
        p.wait_for_function(
            "!document.querySelector('#gm-coverage').textContent.includes('تعذّر التحديث')"
        )
        assert count["data-status.json"] == 3
        p.click('[data-fund="SPY"]')
        p.click('[data-interval="5"]')
        p.click(".gr-chart-bar button:last-child")
        for frame in ["5", "15"]:
            p.click('[data-interval="' + frame + '"]')
            assert (
                p.evaluate(
                    "JSON.parse(document.querySelector('.gr-chart-slot script').textContent).interval"
                )
                == frame
            )
        p.click("#gr-d-watch")
        if w < 1024:
            p.click("#gr-d-back")
            p.wait_for_timeout(250)
        for t in ["watch", "small", "leaders", "indices"]:
            p.click('[data-gr-tab="' + t + '"]')
            check()
        for t in ["news", "radar", "options", "more", "market"]:
            p.click('[data-gr-section="' + t + '"]')
            check()
        p.fill("#gr-q", "SPY")
        p.wait_for_selector("#gr-suggest li")
        check()
        p.close()
    b.close()
srv.shutdown()
