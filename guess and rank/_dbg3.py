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
        msgs = []
        page.on('console', lambda m: msgs.append(f'{m.type}:{m.text}'))
        page.on('pageerror', lambda e: msgs.append(f'PAGEERR:{e}'))
        page.on('requestfailed', lambda r: msgs.append(f'REQFAIL:{r.url} :: {r.failure}'))
        resp = page.goto(url, wait_until='load', timeout=60000)
        page.wait_for_timeout(5000)
        # get more details
        err = page.evaluate('() => window.__QUIZ_ERROR__ || null')
        print('err=', err)
        # check manifest
        for m in msgs:
            print(m[:800])
        # try fetch manifest manually
        status = page.evaluate("""async () => {
            try { const r = await fetch('manifest.json'); return {ok:r.ok,status:r.status,txt:(await r.text()).slice(0,80)} } catch(e){ return {e:String(e)} }
        }""")
        print('manifest fetch:', status)
        context.close(); browser.close()
