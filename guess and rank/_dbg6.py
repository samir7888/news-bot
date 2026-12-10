from pathlib import Path
from src.rendering.web_renderer import serve_directory, find_browser
from playwright.sync_api import sync_playwright

browser_path = find_browser()
with serve_directory(Path.cwd(), port=0) as base:
    url = base + '/web/index.html'
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=browser_path, headless=True)
        context = browser.new_context(viewport={'width':1080,'height':1920})
        page = context.new_page()
        fails=[]
        page.on('requestfailed', lambda r: fails.append(f'{r.url} :: {r.failure}'))
        page.on('pageerror', lambda e: fails.append(f'PAGEERR:{e}'))
        page.goto(url, wait_until='load', timeout=120000)
        page.wait_for_function('() => window.__QUIZ_READY__ === true', timeout=120000)
        page.wait_for_timeout(1000)
        for t,name in [(0,'fix_t0.png'),(2.5,'fix_t2_5.png'),(5,'fix_t5.png'),(12,'fix_t12.png')]:
            page.evaluate('(t)=>window.renderAtTime(t)', t)
            page.wait_for_timeout(200)
            page.screenshot(path=f'temp/{name}', clip={'x':0,'y':0,'width':1080,'height':1920})
        print('fails:', [f for f in fails if 'favicon' not in f.lower()][:10])
        context.close(); browser.close()
