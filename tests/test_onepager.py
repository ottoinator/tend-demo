"""Browser checks for the one-pager. Entry point: run(browser, base_url, check)."""
import json
import pathlib
import re
from urllib.parse import urljoin, urlsplit

REPO = "https://github.com/ottoinator/human-agent-process"
OUT = pathlib.Path(__file__).resolve().parent / ".out"
# Digit groups that may appear outside data-fact elements. Every number on the page is a fact, so none.
ALLOWED_PLAIN_DIGITS = set()
PLAIN_TEXT = """() => {
  const body = document.body.cloneNode(true);
  body.querySelectorAll('[data-fact], script, style').forEach(e => e.remove());
  const attributes = [...document.querySelectorAll('[alt],[aria-label],[title],meta[name=description]')]
    .flatMap(e => ['alt', 'aria-label', 'title', 'content'].map(a => e.getAttribute(a) || ''));
  return [body.textContent, document.title, ...attributes].join(' ');
}"""
NOTE = "Built by AI agents under one owner's direction. Not yet tested with real users."

SMALL_TARGETS = """() => [...document.querySelectorAll('a,button,input,select,summary,[role=button]')]
  .filter(e => e.getClientRects().length)
  .map(e => { const r = e.getBoundingClientRect(); return [e.textContent.trim(), r.width, r.height]; })
  .filter(x => x[1] < 43.99 || x[2] < 43.99)"""

LOW_CONTRAST = """() => {
  const rgb = s => s.match(/[\\d.]+/g).map(Number);
  const lum = c => c.slice(0, 3).map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; })
    .reduce((a, v, i) => a + v * [.2126, .7152, .0722][i], 0);
  const background = e => { for (; e; e = e.parentElement) { const c = rgb(getComputedStyle(e).backgroundColor);
    if (c.length < 4 || c[3] === 1) return c; } return [255, 255, 255]; };
  return [...document.querySelectorAll('body *')]
    .filter(e => e.getClientRects().length && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()))
    .map(e => { const a = lum(rgb(getComputedStyle(e).color)), b = lum(background(e));
      return [e.textContent.trim().slice(0, 40), (Math.max(a, b) + .05) / (Math.min(a, b) + .05)]; })
    .filter(x => x[1] < 4.5);
}"""


def run(browser, base_url, check):
    # Every check is reported exactly once, so the number of checks never varies.
    names = [
        "page returns 200", "facts.json loads", "visible digits are all facts",
        "data-fact elements equal facts.json", "every fact is shown", "process repo link present",
        "app link present", "app link returns 200", "honesty note visible",
        "no horizontal scroll at 390 px", "no horizontal scroll at 1280 px",
        "tap targets at least 44 px (390 px)", "tap targets at least 44 px (1280 px)",
        "text contrast at least 4.5:1", "only same-origin requests", "all assets return 200",
        "no console errors",
    ]
    results = {}

    def record(name, condition, detail=""):
        results[name] = (bool(condition), "" if condition else str(detail))

    origin = urlsplit(base_url)[:2]
    requests, bad, errors = [], [], []
    context = browser.new_context(viewport={"width": 390, "height": 844}, service_workers="block")
    try:
        page = context.new_page()
        page.on("request", lambda r: requests.append(r.url))
        page.on("requestfailed", lambda r: bad.append(f"failed {r.url}"))
        page.on("response", lambda r: bad.append(f"{r.status} {r.url}") if r.status >= 400 else None)
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))

        response = page.goto(base_url, wait_until="networkidle")
        record("page returns 200", response and response.status == 200, response and response.status)
        page.evaluate("() => document.fonts.ready.then(() => true)")

        reply = context.request.get(urljoin(base_url, "facts.json"))
        record("facts.json loads", reply.status == 200, reply.status)
        facts = json.loads(reply.text())

        text = page.inner_text("body")
        unknown = sorted(set(re.findall(r"\d+", page.evaluate(PLAIN_TEXT))) - ALLOWED_PLAIN_DIGITS)
        record("visible digits are all facts", not unknown, unknown)

        shown = page.eval_on_selector_all("[data-fact]", "els => els.map(e => [e.dataset.fact, e.innerText.trim()])")
        wrong = [(k, t) for k, t in shown
                 if facts.get(k) is None or t.lower() != str(facts[k]).lower()]
        record("data-fact elements equal facts.json", shown and not wrong, wrong)
        missing = sorted(set(facts) - {k for k, _ in shown})
        record("every fact is shown", "checks" in facts and type(facts["checks"]) is int and not missing, missing)

        hrefs = page.eval_on_selector_all("a[href]", "els => els.map(e => e.getAttribute('href'))")
        record("process repo link present", REPO in hrefs, hrefs)
        record("app link present", "app/" in hrefs, hrefs)
        app = context.request.get(urljoin(base_url, "app/"))
        record("app link returns 200", app.status == 200, app.status)
        record("honesty note visible", NOTE in text, "note missing")

        for width in (390, 1280):
            page.set_viewport_size({"width": width, "height": 844})
            scroll = page.evaluate("() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]")
            record(f"no horizontal scroll at {width} px", scroll[0] <= scroll[1], scroll)
            small = page.evaluate(SMALL_TARGETS)
            record(f"tap targets at least 44 px ({width} px)", not small, small)
            page.screenshot(path=str(OUT / f"onepager-{width}.png"), full_page=True)
        low = page.evaluate(LOW_CONTRAST)
        record("text contrast at least 4.5:1", not low, low)

        page.wait_for_load_state("networkidle")
        foreign = [u for u in requests if urlsplit(u)[:2] != origin]
        record("only same-origin requests", requests and not foreign, foreign)
        record("all assets return 200", requests and not bad, bad)
        record("no console errors", not errors, errors)
    except Exception as error:  # report the remaining checks as failed
        for name in names:
            results.setdefault(name, (False, f"aborted: {error}"))
    finally:
        context.close()
    for name in names:
        check(name, *results.get(name, (False, "not run")))
