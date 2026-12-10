from pathlib import Path
from src.rendering.web_renderer import serve_directory, find_browser
from playwright.sync_api import sync_playwright

browser_path = find_browser()
with serve_directory(Path.cwd(), port=8765) as base:
    url = base + '/web/index.html'
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=browser_path, headless=True)
        context = browser.new_context(viewport={'width':540,'height':960})
        page = context.new_page()
        fails = []
        page.on('requestfailed', lambda r: fails.append(f'{r.url} :: {r.failure}'))
        page.on('pageerror', lambda e: fails.append(f'PAGEERR:{e}'))
        page.goto(url, wait_until='load', timeout=60000)
        page.wait_for_timeout(5000)
        print('ready=', page.evaluate('() => window.__QUIZ_READY__'))
        print('err=', page.evaluate('() => window.__QUIZ_ERROR__ || null'))
        for f in fails[:20]:
            print(f[:400])
        context.close(); browser.close()
