"""Build the offline editor for Windows and a Chromium MV3 extension."""
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'build' / 'inkling-extension'


def build(out=OUT):
    out.mkdir(exist_ok=True, parents=True)
    for name in ('popup.html', 'popup.js', 'manifest.json'):
        shutil.copyfile(ROOT / 'extension' / name, out / name)
    shutil.copyfile(ROOT / 'cloud/static/favicon.svg', out / 'inkling.svg')
    shutil.copyfile(ROOT / 'cloud/static/vendor/jszip.min.js', out / 'jszip.min.js')
    html, script = (ROOT / 'web/index.html').read_text(encoding='utf8').split('<script>\n')
    html = re.sub(r'^<link .*$', '', html, flags=re.M)
    html = re.sub(r'<script src="https:.*?</script>', '<script src="jszip.min.js"></script>', html)
    # No remote modules or inline scripts in extension pages.
    script = script[:script.index('function loadHarper()')] + 'function loadHarper() {}\n' + script[script.index('function osa('):]
    script = script.split('</script>')[0]
    (out / 'index.html').write_text(html + '<script src="editor.js"></script>', encoding='utf8')
    (out / 'editor.js').write_text(script, encoding='utf8')
    # Reuse the editor's deterministic rules, without its DOM or autosave.
    rules = script[script.index('const GROUPS'):script.index('/* ---------- defined terms')]
    helpers = '\n'.join(line for line in script.splitlines() if line.startswith(('const reEsc =', 'const clamp =')))
    (out / 'rules.js').write_text('const store = {get: (_, fallback) => fallback};\n' + helpers + '\n' + rules, encoding='utf8')


if __name__ == '__main__':
    build()
