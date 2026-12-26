"""Optional offline smoke tests using Chrome + Playwright (no external requests)."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe", headless=True,
        args=["--disable-background-networking", "--disable-component-update", "--no-first-run"])
    for width in (320,390,1280):
        page=browser.new_page(viewport={"width":width,"height":950},offline=True)
        page.route("http**/*", lambda route: route.abort())
        errors=[]
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto((root/"index.html").as_uri())
        visible=page.locator(".item:visible")
        visible.first.wait_for()
        assert visible.count()==16
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.locator("#metrics").is_visible()
        page.locator("#category").select_option("SEO")
        assert visible.count()==5
        page.locator("#query").fill("検索結果")
        assert visible.count()==1
        visible.first.locator("summary").click()
        assert visible.first.get_attribute("open") is not None
        page.locator("#query").fill("")
        assert visible.count()==5
        page.locator("#query").fill("検索結果")
        assert visible.first.get_attribute("open") is not None
        page.locator("#query").fill("NOTFOUND999")
        assert page.locator("#empty").is_visible()
        page.locator("#clear").click()
        assert visible.count()==16
        page.locator(".stat.high").click()
        assert page.locator("#severity").input_value()=="high"
        assert visible.count()>0 and visible.count()<16
        page.locator("#clear").click()
        page.locator("#open").focus()
        assert page.locator("#open").evaluate("(e)=>document.activeElement===e")
        payload={"schema_version":1,"source":"<script>alert(1)</script>","findings":[{"code":"X","category":"SEO","severity":"high","title":"<img src=x onerror=alert(1)>","count":1,"detail":"Sample","recommendation":"Test"}]}
        with page.expect_file_chooser() as chooser:
            page.locator("#open").click()
        chooser.value.set_files({"name":"report.json","mimeType":"application/json","buffer":json.dumps(payload).encode()})
        page.locator("#source").filter(has_text="<script>").wait_for()
        assert page.locator(".item img").count()==0
        assert visible.count()==1
        page.locator("#import").set_input_files({"name":"bad.json","mimeType":"application/json","buffer":b"{"})
        page.locator("#error").wait_for()
        assert visible.count()==1
        page.locator("#reset").click()
        assert visible.count()==16
        assert not page.locator("#error").is_visible()
        assert not errors,errors
        print(f"{width}px: fixture, layout, metrics, category, search, details preserved, empty state, severity, focus, upload/XSS, invalid JSON and reset PASS")
        if width==1280:
            page.screenshot(path=root/"docs"/"screenshot.png",full_page=False)
        page.close()
    browser.close()

