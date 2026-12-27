"""Regenerate the UI screenshots and animated GIFs used by the READMEs.

Drives the REAL running stack (http://localhost by default) with the `agent-browser` CLI and
assembles GIFs from screenshot frame sequences with Pillow. Nothing is mocked.

Usage (stack running on a FRESH data volume, e.g. `docker compose -p sdf-docs up -d`):
    pip install pillow
    npm i -g agent-browser && agent-browser install
    python docs/assets/capture/capture_ui.py [--base http://localhost] [--out docs/assets]

Needs internet only for the Swagger page (/docs loads Swagger UI from a CDN).
The AI assistant is NOT captured: it needs a real GROQ key (the button is hidden without one).
"""

import argparse
import os
import shutil
import subprocess
import tempfile
import time

from PIL import Image

ENV = dict(os.environ, AGENT_BROWSER_SESSION="sdf-capture")
DEMO_USER, DEMO_PASS = "demo", "demo-pass-123"

JS_LIB = r"""
window.alert = () => {}; window.confirm = () => true; window.prompt = (m, d) => d;
window.$sdf = {
  set(el, v) { el.value = v; el.dispatchEvent(new Event(el.tagName === 'SELECT' ? 'change' : 'input', {bubbles: true})); },
  click(sel, text) {
    const els = [...document.querySelectorAll(sel)].filter(e => !text || e.textContent.includes(text));
    if (!els.length) throw new Error('no element ' + sel + ' ' + text);
    els[0].click();
  },
  rows() { return [...document.querySelectorAll('.field-item')]; },
};
"""


def _bin():
    """On Windows the npm shim is a .cmd that mangles quotes; call the native binary directly."""
    exe = shutil.which("agent-browser")
    if os.name == "nt" and exe:
        native = os.path.join(os.path.dirname(exe), "node_modules", "agent-browser", "bin", "agent-browser-win32-x64.exe")
        if os.path.exists(native):
            return native
    return exe or "agent-browser"


def ab(*args, timeout=90):
    r = subprocess.run([_bin(), *args], env=ENV, capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(f"agent-browser {args[:2]} failed: {r.stdout} {r.stderr}")
    return r.stdout.strip()


def js(code):
    return ab("eval", code)


def sdf(code):
    return js("(()=>{" + code + "})()")


class Cap:
    def __init__(self, base, out):
        self.base, self.out = base.rstrip("/"), out
        self.tmp = tempfile.mkdtemp(prefix="sdfcap-")
        self.n = 0
        os.makedirs(out, exist_ok=True)

    def load(self, path="/"):
        ab("open", self.base + path)
        time.sleep(0.8)
        js(JS_LIB)

    def raw(self, path):
        ab("screenshot", path)

    def shot(self, name):
        """Save an optimised PNG screenshot into the assets dir."""
        tmp = os.path.join(self.tmp, "s.png")
        self.raw(tmp)
        im = Image.open(tmp).convert("RGB").quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        dest = os.path.join(self.out, name)
        im.save(dest, optimize=True)
        print(f"{name}: {os.path.getsize(dest) // 1024} KB")

    def frame(self, frames, hold=0.5):
        self.n += 1
        p = os.path.join(self.tmp, f"f{self.n:04d}.png")
        self.raw(p)
        frames.append((p, int(hold * 1000)))

    def gif(self, frames, name, width=960, colors=96):
        imgs, durs = [], []
        for p, d in frames:
            im = Image.open(p).convert("RGB")
            im = im.resize((width, int(im.height * width / im.width)), Image.LANCZOS)
            imgs.append(im.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE))
            durs.append(d)
        dest = os.path.join(self.out, name)
        imgs[0].save(dest, save_all=True, append_images=imgs[1:], duration=durs, loop=0, optimize=True, disposal=1)
        print(f"{name}: {len(imgs)} frames, {os.path.getsize(dest) / 1024 / 1024:.2f} MB")

    # ---- UI helpers -------------------------------------------------------------------
    def tab(self, label):
        sdf(f"$sdf.click('.nav-tabs .nav-link', {label!r})")
        time.sleep(0.4)

    def launch(self):
        sdf("$sdf.click('button', 'LANZAR')")

    def auth(self, mode, user, pw, submit=True):
        sdf("const m=document.querySelector('.modal.show');"
            f"if(!m.textContent.includes({'Crear cuenta' if mode == 'register' else 'Iniciar sesión'!r}) && false){{}}")
        title = js("document.querySelector('.modal.show .modal-title').textContent.trim()")
        want = "Crear" if mode == "register" else "Iniciar"
        if want not in title:
            sdf("document.querySelector('.modal.show .modal-header .btn-outline-secondary').click()")
            time.sleep(0.3)
        sdf(f"$sdf.set(document.querySelector('.modal.show input[type=text]'), {user!r});"
            f"$sdf.set(document.querySelector('.modal.show input[type=password]'), {pw!r});")
        if submit:
            sdf("document.querySelector('.modal.show .modal-footer .btn-primary').click()")
            time.sleep(1.0)

    def clear_fields(self):
        while int(js("$sdf.rows().length")):
            sdf("$sdf.rows()[0].querySelector('.btn-outline-danger').click()")
            time.sleep(0.05)

    def add_field(self, name, ftype, values=None, null_pct=None):
        """values: list of strings typed into the type-specific inputs (in DOM order)."""
        sdf("$sdf.click('.card-header button', '+ Campo')")
        time.sleep(0.2)
        i = int(js("$sdf.rows().length")) - 1
        sdf(f"$sdf.set($sdf.rows()[{i}].querySelector('input'), {name!r});")
        sdf(f"$sdf.set($sdf.rows()[{i}].querySelector('select'), {ftype!r});")
        time.sleep(0.2)
        for k, v in enumerate(values or [], start=1):
            sdf(f"$sdf.set($sdf.rows()[{i}].querySelectorAll('input')[{k}], {str(v)!r});")
        if null_pct is not None:
            sdf(f"const ins=$sdf.rows()[{i}].querySelectorAll('input'); $sdf.set(ins[ins.length-1], {str(null_pct)!r});")
        time.sleep(0.2)

    def set_cfg(self, name, records, delay, fmt="csv"):
        sdf(f"const ins=document.querySelectorAll('#main input.form-control'); $sdf.set(ins[0], {name!r});"
            f"$sdf.set(ins[1], {str(records)!r}); $sdf.set(ins[2], {str(delay)!r});")
        sdf("$sdf.click('.sink-option', 'file')" if False else "document.querySelector('.sink-option').click()")
        time.sleep(0.2)
        sdf(f"$sdf.set(document.querySelector('#main select.form-select'), {fmt!r});")

    def wait_status(self, words, timeout=120):
        end = time.time() + timeout
        while time.time() < end:
            txt = js("document.querySelector('#sidebar').innerText")
            if any(w in txt for w in words):
                return txt
            time.sleep(0.4)
        raise TimeoutError(words)


def build_schema(c, frames=None):
    c.clear_fields()
    steps = [
        ("nombre", "name", None, None),
        ("email", "email", None, 5),
        ("edad", "int", ["18", "65"], None),
        ("plan", "choice", ["free,pro,enterprise", "0.7,0.2,0.1"], None),
        ("creado_en", "datetime", None, None),
        ("temperatura", "timeseries", ["20", "0.05", "5", "50", "0.5"], None),
    ]
    for name, t, vals, nulls in steps:
        c.add_field(name, t, vals, nulls)
        if frames is not None:
            c.frame(frames, 0.9)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), ".."))
    a = ap.parse_args()
    c = Cap(a.base, os.path.abspath(a.out))
    c.load()
    ab("set", "viewport", "1280", "800")
    js("localStorage.clear()")
    c.load()

    # 1. login / register modal
    time.sleep(0.5)
    c.shot("01-login.png")
    hero = []
    c.auth("register", DEMO_USER, DEMO_PASS, submit=False)
    c.shot("02-register.png")
    c.frame(hero, 1.2)
    c.auth("register", DEMO_USER, DEMO_PASS, submit=True)
    time.sleep(1)
    c.shot("03-main-config.png")

    # 2. schema builder (own GIF + hero frames)
    sb = []
    c.clear_fields()
    c.frame(sb, 0.8)
    build_schema(c, sb)
    c.frame(sb, 2.0)
    c.gif(sb, "schema-builder.gif")
    c.shot("04-schema-builder.png")
    for f in sb[::2]:
        hero.append(f)

    # 3. preview
    sdf("$sdf.click('button', 'Vista Previa')")
    time.sleep(1.0)
    c.shot("05-preview.png")
    sdf("document.querySelector('.modal.show .btn-close').click()")
    time.sleep(0.4)

    # 4. run with progress (hero + screenshot)
    c.set_cfg("clientes_demo", 120, 0.1, "csv")
    c.frame(hero, 1.0)
    c.launch()
    time.sleep(1.0)
    run_frames = []
    for _ in range(6):
        c.frame(run_frames, 0.5)
        time.sleep(0.9)
    c.shot("06-running.png")
    hero.extend(run_frames)
    c.wait_status(["completed"], 60)
    c.frame(hero, 1.0)
    c.tab("Archivos")
    time.sleep(1.5)
    c.frame(hero, 1.0)
    c.shot("09-files.png")
    sdf("document.querySelector('.bi-cloud-download-fill').closest('a').click()")
    time.sleep(0.8)
    c.frame(hero, 1.5)
    c.gif(hero, "hero.gif")

    # 5. run / pause / resume / stop GIF
    c.tab("Activas")
    ctl = []
    c.set_cfg("control_demo", 300, 0.2, "json")
    c.launch()
    time.sleep(1.5)
    c.frame(ctl, 0.8)
    c.frame(ctl, 0.8)
    sdf("$sdf.click('#sidebar .btn-outline-warning', '') ")
    time.sleep(1.2)
    c.frame(ctl, 1.0)
    c.shot("07-paused.png")
    sdf("document.querySelector('#sidebar .btn-outline-success').click()")
    time.sleep(1.2)
    c.frame(ctl, 0.8)
    c.frame(ctl, 0.8)
    sdf("document.querySelector('#sidebar .btn-outline-danger').click()")
    time.sleep(0.4)
    c.frame(ctl, 0.8)
    c.wait_status(["stopped"], 30)
    c.frame(ctl, 1.5)
    c.gif(ctl, "run-control.gif")

    # 6. more runs so Dashboard / History have data
    for nm, n, fmt in [("logs_json", 500, "json"), ("sensores_xml", 300, "xml"), ("usuarios_csv", 800, "csv")]:
        c.set_cfg(nm, n, 0, fmt)
        c.launch()
        time.sleep(0.5)
    time.sleep(5)
    c.tab("Plantillas")
    sdf("document.querySelector('#sidebar .btn-primary.w-100').click()")
    time.sleep(0.4)
    sdf("$sdf.set(document.querySelector('.modal.show input[type=text]'), 'Clientes demo');"
        "$sdf.click('.modal.show .btn-primary', '')")
    time.sleep(1.2)
    c.shot("08-templates.png")
    c.tab("Dashboard")
    time.sleep(1.2)
    c.shot("10-dashboard.png")
    c.tab("Histórico")
    time.sleep(1.2)
    c.shot("11-history.png")
    c.tab("Activas")

    # 7. Swagger
    c.load("/docs")
    time.sleep(4)
    c.shot("12-swagger.png")
    ab("close")


if __name__ == "__main__":
    main()
