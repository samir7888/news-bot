from pathlib import Path
from src.rendering.web_renderer import serve_directory, find_browser
from playwright.sync_api import sync_playwright

browser_path = find_browser()
print('browser', browser_path)
with serve_directory(Path.cwd(), port=8765) as base:
    url = base + '/web/index.html'
    print(url)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=browser_path, headless=True)
        context = browser.new_context(viewport={'width':540,'height':960})
        page = context.new_page()
        page.goto(url, wait_until='load', timeout=60000)
        print('loaded')
        # wait a bit
        page.wait_for_timeout(3000)
        ready = page.evaluate('() => window.__QUIZ_READY__')
        err = page.evaluate('() => window.__QUIZ_ERROR__ || null')
        print('ready=', ready, 'err=', err)
        page.screenshot(path='temp/debug_frame.png')
        context.close(); browser.close()
print('ok')
