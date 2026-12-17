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
    shots = HERE.parent / "docs" if os.getenv("RADAR_SCREENSHOTS") else Path(tmp)
    db = Path(tmp) / "browser.sqlite3"
    store.initialize(db)
    http = app.server(db, port=0)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"), headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 960})
    page.set_default_timeout(4000)
    errors = []
    page.on("pageerror",lambda error: errors.append(str(error)))
    page.goto(f"http://127.0.0.1:{http.server_port}/")
    page.wait_for_selector(".row")
    if page.locator("#switch").inner_text().startswith("正式"):
        page.locator("#switch").click()
        page.locator("[data-action=demo]").click()
        expect(page.locator("#switch")).to_contain_text("演示")
    page.screenshot(path=shots/"desktop.png")
    page.set_viewport_size({"width":390,"height":860})
    page.screenshot(path=shots/"mobile.png")
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    assert page.locator("h1").bounding_box()["height"] < 40
    page.locator("[data-view=watch]").click()
    page.locator("[data-preset=automation]").click()
    page.locator("[name=min_budget]").fill("500")
    page.locator("button[type=submit]").click()
    expect(page.locator(".sub-card.chosen b")).to_have_text("高意向自动化需求")
    expect(page.locator(".row")).to_have_count(3)
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    page.locator("[data-action=mark-read]").click()
    expect(page.locator(".sub-card.chosen small")).to_have_text("0 未读")
    page.locator("#unread-only").check()
    expect(page.locator(".empty")).to_contain_text("未读")
    page.locator("[data-action=show-read]").click()
    page.locator("[data-action=toggle-watch]").first.click()
    expect(page.locator(".empty")).to_contain_text("暂停")
    page.locator(".empty button").click()
    expect(page.locator(".row")).to_have_count(3)
    page.locator("[data-action=edit-watch]").click()
    page.locator("[name=min_budget]").fill("")
    page.locator("[name=exclude]").fill("开源")
    page.locator("[type=submit]").click()
    expect(page.locator("#modal")).not_to_be_visible()
    page.set_viewport_size({"width":1380,"height":930})
    page.locator("[data-action=new-watch]").click()
    page.locator("[name=name]").fill("采购与招标")
    page.locator("[name=category]").select_option("招标采购")
    page.locator("[type=submit]").click()
    expect(page.locator(".sub-card.chosen b")).to_have_text("采购与招标")
    page.locator("[data-rule=active]").click()
    expect(page.locator(".sub-card.chosen b")).to_have_text("全部订阅")
    if os.getenv("RADAR_SCREENSHOTS"):
        page.locator("#toast").wait_for(state="hidden",timeout=6000)
    page.screenshot(path=shots/"monitor.png")
    page.locator("#actions [data-action=brief]").click()
    expect(page.locator("#brief-text")).to_contain_text("商机日报")
    with page.expect_download() as download:
        page.locator("[data-action=download-brief]").click()
    content=download.value.path().read_text()
    assert "全部启用的订阅" in content and "采购与招标" in content
    page.keyboard.press("Escape")
    page.locator("#navigation [data-view=all]").click()
    expect(page.locator("h1")).to_have_text("今日机会榜")
    page.set_viewport_size({"width":390,"height":860})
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
    page.keyboard.press("Escape")
    page.locator(".row-heading button").first.click()
    page.locator("[data-action=edit-record]").click()
    page.locator("[name=title]").fill("手工修正案例")
    page.locator("[name=budget]").fill("15000.30")
    page.locator("[type=submit]").click()
    expect(page.locator("#results")).to_contain_text("手工修正案例")
    expect(page.locator("#results")).to_contain_text("15,000.3")
    page.locator(".row-heading button").first.click()
    page.locator("[data-action=archive]").click()
    page.locator("[type=submit]").click()
    expect(page.locator(".empty")).to_contain_text("没有数据")
    page.locator("#admin [data-action=management]").click()
    with page.expect_download() as download:
        page.locator("[data-action=backup]").click()
    snapshot=Path(tmp)/"restored.db"
    store.copy_checked(download.value.path(),snapshot,restore=True)
    with store.connect(snapshot) as check:
        assert store.query(check, {"demo":"0","view":"trash"})["matches"]==1
    page.locator("[data-action=trash]").click()
    page.locator("[data-action=restore-record]").click()
    expect(page.locator(".empty")).to_contain_text("回收站为空")
    page.locator("#navigation [data-view=all]").click()
    expect(page.locator("#results")).to_contain_text("手工修正案例")
    assert not errors,errors
    browser.close()
    http.shutdown()
    http.server_close()
    print("Desktop, mobile, subscriptions, brief, pipeline, report, import, correction, trash and snapshot restore passed.")
