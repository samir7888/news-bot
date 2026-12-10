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
        errs=[]
        page.on('pageerror', lambda e: errs.append(str(e)))
        page.on('console', lambda m: errs.append(f'{m.type}:{m.text}'))
        page.on('requestfailed', lambda r: errs.append(f'REQFAIL:{r.url}'))
        page.goto(url, wait_until='load', timeout=120000)
        page.wait_for_function('() => window.__QUIZ_READY__ === true', timeout=120000)
        page.wait_for_timeout(1000)
        for t,name in [(0,'dbg_t0.png'),(2.5,'dbg_t2_5.png'),(5,'dbg_t5.png'),(10,'dbg_t10.png')]:
            page.evaluate('(t)=>window.renderAtTime(t)', t)
            page.wait_for_timeout(200)
            page.screenshot(path=f'temp/{name}', clip={'x':0,'y':0,'width':1080,'height':1920})
            print('shot', name)
        # also check DOM state
        visible = page.evaluate("""() => {
            const ids=['title','introMain','introBig','introSub','difficulty','progress','countdownWrap','countryName'];
            const o={};
            for(const id of ids){ const el=document.getElementById(id); const s=getComputedStyle(el); o[id]={d:s.display, v:s.visibility, o:s.opacity, text:(el.innerText||'').slice(0,30)}; }
            return o;
        }""")
        print(visible)
        print('errs:', [e for e in errs if '404' not in e and 'deprecated' not in e.lower()][:10])
        context.close(); browser.close()
