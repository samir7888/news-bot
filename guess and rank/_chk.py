import pathlib, subprocess, tempfile, re
html = pathlib.Path('web/index.html').read_text(encoding='utf-8')
m = re.search(r'<script>(.*?)</script>\s*</body>', html, re.S)
if not m:
    # try last script
    scripts = re.findall(r'<script>(.*?)</script>', html, re.S)
    js = scripts[-1]
else:
    js = m.group(1)
p = pathlib.Path('temp/_check.js')
p.write_text(js, encoding='utf-8')
r = subprocess.run(['node','--check',str(p)], capture_output=True, text=True)
print(r.returncode)
print(r.stdout[-500:])
print(r.stderr[-1000:])
