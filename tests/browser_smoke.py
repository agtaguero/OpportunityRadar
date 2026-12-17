"""Optional visual workflow check. Requires playwright and a Chromium browser."""
import os
import threading
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright, expect

HERE = Path(__file__).resolve().parent

sys.path.insert(0, str(HERE.parent))
import app
import store

with tempfile.TemporaryDirectory(dir=HERE) as tmp, sync_playwright() as p:
    db = Path(tmp) / "browser.sqlite3"
    store.initialize(db)
    http = app.server(db, port=0)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"), headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 960})
    page.set_default_timeout(4000)
    page.on("pageerror", lambda error: print(f"Error: {error}"))
    page.goto(f"http://127.0.0.1:{http.server_port}/")
    page.wait_for_selector(".row")
    if page.locator("#switch").inner_text().startswith("正式"):
        page.locator("#switch").click()
        page.locator("[data-action=demo]").click()
        expect(page.locator("#switch")).to_contain_text("演示")
    page.screenshot(path=Path(tmp)/"desktop.png")
    page.set_viewport_size({"width":390,"height":860})
    page.screenshot(path=Path(tmp)/"mobile.png")
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    assert page.locator("h1").bounding_box()["height"] < 40
    page.locator(".row-heading button").first.click()
    page.locator("select[name=stage]").select_option("已成交")
    page.locator("[name=revenue]").fill("1200.30")
    page.locator("[name=cost]").fill("99.10")
    page.locator("[name=note]").fill("验收通过")
    page.locator("[type=submit]").click()
    expect(page.locator(".metric").last).to_contain_text("1,101.2")
    page.locator("#navigation [data-view=report]").click()
    expect(page.locator("#report")).to_contain_text("1,101.2")
    page.set_viewport_size({"width":1280,"height":800})
    page.locator("button[data-action=import]").click()
    page.locator("[name=title]").fill("<script>导入回归测试</script>")
    page.locator("[type=submit]").click()
    expect(page.locator("#switch")).to_contain_text("正式")
    expect(page.locator("#results")).to_contain_text("<script>导入回归测试</script>")
    if page.locator(".star.yes").count() == 0:
        page.locator(".star").first.click()
    expect(page.locator(".metric").nth(1)).to_contain_text("1")
    page.locator("[data-action=export]").click()
    with page.expect_download() as download:
        page.locator("a[download]").last.click()
    assert "导入回归测试" in download.value.path().read_text()
    browser.close()
    http.shutdown()
    http.server_close()
    print("Desktop, mobile, pipeline, report, import, favorite and export passed.")
