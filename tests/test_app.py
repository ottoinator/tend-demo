"""App checks: the known answers of SPEC.md, the real interface, storage, offline and quality."""
import datetime
import json
import os
import pathlib
import re
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo

BERLIN = ZoneInfo("Europe/Berlin")
OUT = pathlib.Path(__file__).resolve().parent / ".out"
NOTICE = ("Your browser isn't saving data right now. "
          "Changes will be lost when you close this page.")
ASSETS = ["app/", "app/index.html", "app/app.js", "app/style.css", "app/sw.js", "app/manifest.webmanifest",
          "app/icons/icon.svg", "app/icons/icon-192.png", "app/icons/icon-512.png",
          "assets/tokens.css", "assets/plant.svg",
          "assets/fonts/merriweather.woff2", "assets/fonts/plusjakartasans.woff2"]

# Builds a state with one habit and returns its numbers for "today" taken from the injected clock.
STREAK = """([created, days]) => {
  const L = TendLogic, today = L.today();
  const s = {version: 1, habits: [{id: "h1", name: "Read 10 pages", icon: "book", created}], log: {}};
  for (const d of days) s.log[d] = ["h1"];
  const h = s.habits[0];
  return {today, current: L.currentStreak(s, h, today), best: L.bestStreak(s, h, today),
          rate: L.rate30(s, h, today), tended: L.countDone(s, today) + " of " + s.habits.length};
}"""

CONTRAST = """() => {
  const rgb = (c) => (c.match(/[\\d.]+/g) || []).map(Number);
  const lum = (c) => { const [r, g, b] = c.map((v) => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; });
    return .2126 * r + .7152 * g + .0722 * b; };
  const background = (node) => { for (; node; node = node.parentElement) {
      const c = rgb(getComputedStyle(node).backgroundColor); if (c.length === 3 || c[3] === 1) return c.slice(0, 3); }
    return [251, 249, 244]; };
  const bad = [];
  for (const node of document.querySelectorAll("body *")) {
    const own = [...node.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
    if (!own || !node.getClientRects().length || node.closest(".sr-only, :disabled")) continue;
    const a = lum(rgb(getComputedStyle(node).color).slice(0, 3)), b = lum(background(node));
    const ratio = (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
    if (ratio < 4.5) bad.push(node.textContent.trim().slice(0, 30) + " " + ratio.toFixed(2));
  }
  return bad;
}"""

SMALL = """() => [...document.querySelectorAll("button, a[href], input:not([type=hidden])")]
  .filter((n) => n.getClientRects().length)
  .map((n) => { const r = n.getBoundingClientRect(); return [n.getAttribute("aria-label") || n.textContent, r.width, r.height]; })
  .filter(([, w, h]) => w < 43.9 || h < 43.9)"""


def at(year, month, day, hour=19, minute=0):
    return datetime.datetime(year, month, day, hour, minute, tzinfo=BERLIN)


def requested_files(open_page, tab, base_url, app):
    """Every own file a visit needs: network requests plus what the page, styles and manifest refer to."""
    context, page = open_page(at(2026, 11, 30))
    seen = []
    page.on("request", lambda r: seen.append(r.url))
    page.reload()
    page.wait_for_selector("#view h1")
    page.get_by_role("button", name="Load example habits").click()
    for name in ["progress", "about", "today"]:
        tab(page, name)
    page.evaluate("() => document.fonts.ready.then(() => true)")
    seen += page.eval_on_selector_all("link[href], script[src], img[src]", "(n) => n.map((e) => e.href || e.src)")
    css = base_url + "assets/tokens.css"
    seen += [urljoin(css, u) for u in re.findall(r'url\("([^"]+)"\)', context.request.get(css).text())]
    manifest = context.request.get(app + "manifest.webmanifest").json()
    seen += [urljoin(app, i["src"]) for i in manifest["icons"]]
    files = {u.split("?")[0].split("#")[0] for u in seen if u.startswith(base_url)}
    return files - {app + "sw.js"}


def run(browser, base_url, check):
    app = base_url + "app/"
    url = app + "?cb=" + os.environ.get("TEND_CB", "1")
    origin = "{0.scheme}://{0.netloc}".format(urlsplit(base_url))
    errors, foreign, contexts = [], [], []

    def open_page(now, width=390, init=None):
        context = browser.new_context(viewport={"width": width, "height": 844}, timezone_id="Europe/Berlin",
                                      locale="en-GB", accept_downloads=True)
        contexts.append(context)
        context.on("request", lambda r: foreign.append(r.url)
                   if not r.url.startswith((origin + "/", "data:", "blob:")) else None)
        if init:
            context.add_init_script(init)
        page = context.new_page()
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.clock.set_fixed_time(now)
        page.goto(url)
        page.wait_for_selector("#view h1")
        return context, page

    def tab(page, name):
        page.click(f'.tab[data-view="{name}"]')
        page.wait_for_selector(f'#view[data-view="{name}"]')

    def plant(page, name):
        page.get_by_role("button", name="Plant", exact=False).first.click()
        page.fill("#habit-name", name)
        page.click('dialog button[type="submit"]')

    # ----- Known answers -----
    cases = [
        ("done yesterday and today: streak 2", at(2026, 11, 26), "2026-11-25",
         ["2026-11-25", "2026-11-26"], 2),
        ("Wednesday forgiven: streak 3", at(2026, 11, 26), "2026-11-23",
         ["2026-11-23", "2026-11-24", "2026-11-26"], 3),
        ("two misses in one week: streak 1", at(2026, 11, 27), "2026-11-23",
         ["2026-11-23", "2026-11-24", "2026-11-27"], 1),
        ("Monday of a new week forgiven: streak 2", at(2026, 11, 24), "2026-11-22",
         ["2026-11-22", "2026-11-24"], 2),
        ("rest day in two weeks in a row, one each: streak 4", at(2026, 11, 24), "2026-11-19",
         ["2026-11-19", "2026-11-21", "2026-11-22", "2026-11-24"], 4),
        ("today unchecked is not a miss: streak 1", at(2026, 11, 26), "2026-11-25", ["2026-11-25"], 1),
        ("year boundary: streak 3", at(2027, 1, 1), "2026-12-30",
         ["2026-12-30", "2026-12-31", "2027-01-01"], 3),
        ("daylight-saving day: no gap", at(2026, 3, 30, 0, 30), "2026-03-28",
         ["2026-03-28", "2026-03-29", "2026-03-30"], 3),
    ]
    for name, now, created, days, expected in cases:
        _, page = open_page(now)
        got = page.evaluate(STREAK, [created, days])
        check(name, got["current"] == expected and got["today"] == now.date().isoformat(), str(got))

    _, page = open_page(at(2026, 3, 30, 0, 5))
    got = page.evaluate("""() => [TendLogic.today(), TendLogic.addDays(TendLogic.today(), -1),
        TendLogic.addDays(TendLogic.today(), -2), TendLogic.addDays('2026-10-26', -1)]""")
    check("day keys are local calendar steps around midnight and clock changes",
          got == ["2026-03-30", "2026-03-29", "2026-03-28", "2026-10-25"], str(got))
    got = page.evaluate("""() => { TendLogic.clock = () => new Date(2030, 4, 6, 12); return TendLogic.today(); }""")
    check("the clock can be injected", got == "2030-05-06", got)

    _, page = open_page(at(2026, 11, 26))
    got = page.evaluate("""() => {
      const L = TendLogic, t = L.today();
      let s = L.addHabit(L.emptyState(), "Read 10 pages", "book", "2026-11-20").state;
      for (const d of ["2026-11-20", "2026-11-21", "2026-11-22", "2026-11-25", "2026-11-26"]) s.log[d] = ["h1"];
      const before = L.currentStreak(s, s.habits[0], t);
      const filled = L.toggle(s, "h1", "2026-11-23", t).state;
      const young = L.addHabit(L.emptyState(), "Walk", "walk", t).state;
      return {before, after: L.currentStreak(filled, filled.habits[0], t),
        undo: (() => {
          const today = L.toggle(young, "h1", t, t).state;
          const back = L.toggle(today, "h1", "2026-11-23", t).state;
          const undone = L.toggle(back, "h1", "2026-11-23", t).state;
          return [today, back, undone].map((x) => [L.rate30(x, x.habits[0], t), L.startOf(x, x.habits[0]), x.habits[0].created]);
        })(),
        tomorrow: L.toggle(young, "h1", "2026-11-27", t).ok,
        seven: L.toggle(young, "h1", "2026-11-19", t).ok,
        six: L.toggle(young, "h1", "2026-11-20", t).ok};
    }""")
    check("backfilling a gap 3 days ago recomputes the streak", got["before"] == 2 and got["after"] == 6, str(got))
    check("a backfill before the start counts from that day",
          got["undo"][1] == [50, "2026-11-23", "2026-11-26"], str(got["undo"]))
    check("tick then untick of a backfill restores rate and start",
          got["undo"][0] == got["undo"][2] == [100, "2026-11-26", "2026-11-26"], str(got["undo"]))
    check("toggling tomorrow is rejected", got["tomorrow"] is False, str(got))
    check("toggling 7 days ago is rejected", got["seven"] is False, str(got))
    check("toggling 6 days ago is allowed", got["six"] is True, str(got))

    got = page.evaluate("""() => {
      const L = TendLogic, t = L.today();
      let s = L.addHabit(L.emptyState(), "Read 10 pages", "book", t).state;
      const dup = L.addHabit(s, "  read   10 pages ", "book", t);
      const empty = L.addHabit(s, "", "book", t), spaces = L.addHabit(s, "    ", "book", t);
      const long40 = L.addHabit(s, "a".repeat(40), "book", t).ok, long41 = L.addHabit(s, "a".repeat(41), "book", t).ok;
      for (let i = 2; i <= 6; i++) s = L.addHabit(s, "Habit " + i, "leaf", t).state;
      return {dup: [dup.ok, dup.error], empty: empty.ok, spaces: spaces.ok, long40, long41,
              six: s.habits.length, seventh: L.addHabit(s, "Habit 7", "leaf", t).ok};
    }""")
    check("adding a 7th habit is rejected", got["six"] == 6 and got["seventh"] is False, str(got))
    check("duplicate name is rejected with a message", got["dup"][0] is False and bool(got["dup"][1]), str(got))
    check("empty and blank names are rejected", got["empty"] is False and got["spaces"] is False, str(got))
    check("names are limited to 40 characters", got["long40"] is True and got["long41"] is False, str(got))

    got = page.evaluate("""() => {
      const L = TendLogic, t = L.today();
      const h = {id: "h1", name: "A", icon: "leaf", created: "2026-11-23"};
      const s = {version: 1, habits: [h], log: {"2026-11-23": ["h1"], "2026-11-25": ["h1"], "2025-01-01": ["h1"]}};
      const old = {version: 1, habits: [{...h, created: "2026-01-01"}], log: {}};
      for (let i = 0; i < 15; i++) old.log[L.addDays(t, -i)] = ["h1"];
      for (let i = 50; i < 70; i++) old.log[L.addDays(t, -i)] = ["h1"];
      const recent = {...s, log: {"2026-11-23": ["h1"], "2026-11-25": ["h1"]}};
      return {young: L.rate30(recent, h, t), old: L.rate30(old, old.habits[0], t),
        best: L.bestStreak(old, old.habits[0], t), current: L.currentStreak(old, old.habits[0], t),
        week: L.garden(recent, t), stages: [0, 19, 20, 39, 40, 59, 60, 79, 80, 100].map(L.stageOf),
        pruned: Object.keys(L.prune(s, t).log)};
    }""")
    check("30-day rate counts days since the start", got["young"] == 50, str(got["young"]))
    check("30-day rate uses at most 30 days", got["old"] == 50, str(got["old"]))
    check("best streak covers the whole history", got["best"] == 20 and got["current"] == 15, str(got))
    check("garden percent is checks over habits times days", got["week"]["percent"] == 50, str(got["week"]))
    check("plant has five growth stages", got["stages"] == [1, 1, 2, 2, 3, 3, 4, 4, 5, 5], str(got["stages"]))
    check("entries older than 400 days are pruned", got["pruned"] == ["2026-11-23", "2026-11-25"], str(got["pruned"]))

    # ----- Real interface: first start, add, check, persist, edit -----
    context, page = open_page(at(2026, 11, 30))
    check("empty state offers examples and a first habit",
          page.get_by_role("button", name="Load example habits").is_visible()
          and page.get_by_role("button", name="Plant your first habit").is_visible())
    check("date and greeting follow the clock", page.inner_text("h1") == "Good evening"
          and "monday, 30 november" in page.inner_text(".date").lower())
    plant(page, "Drink water")
    button = page.get_by_role("button", name="Mark Drink water done for Monday 30 November")
    check("check button has an accessible name and is not pressed", button.get_attribute("aria-pressed") == "false")
    button.click()
    check("check button is pressed after a tap", button.get_attribute("aria-pressed") == "true")
    check("new habit checked today: streak 1", "1 day streak" in page.inner_text(".habit"))
    check("new habit checked today: 1 of 1 tended", page.inner_text("#tended") == "1 of 1 tended")
    stored = page.evaluate("() => JSON.parse(localStorage.getItem('tend.v1'))")
    check("data is stored in the documented format",
          stored["version"] == 1 and stored["log"] == {"2026-11-30": [stored["habits"][0]["id"]]}, str(stored))
    page.reload()
    page.wait_for_selector(".habit")
    check("reload keeps habit and check", button.get_attribute("aria-pressed") == "true"
          and page.is_hidden("#notice"))
    check("future days are disabled", page.locator('.day[data-day="2026-12-01"]').is_disabled())
    page.click(".week-switch")
    check("last week stops at six days ago", page.locator('.day[data-day="2026-11-23"]').is_disabled()
          and page.locator('.day[data-day="2026-11-24"]').is_enabled())
    page.click('.day[data-day="2026-11-29"]')
    page.get_by_role("button", name="Mark Drink water done for Sunday 29 November").click()
    check("backfill through the interface updates the streak", "2 day streak" in page.inner_text(".habit"))
    page.click(".week-switch")
    page.get_by_role("button", name="Plant a new habit").click()
    page.fill("#habit-name", "  drink   WATER ")
    page.click('dialog button[type="submit"]')
    check("duplicate shows a friendly message in the dialog",
          "already" in page.inner_text("#habit-error") and page.locator(".habit").count() == 1)
    page.keyboard.press("Escape")
    tab(page, "progress")
    page.get_by_role("button", name="Edit Drink water").click()
    page.fill("#habit-name", "Drink more water")
    page.click('dialog button[type="submit"]')
    check("a habit can be renamed", page.inner_text(".progress-card h2") == "Drink more water")
    page.get_by_role("button", name="Edit Drink more water").click()
    page.get_by_role("button", name="Delete habit").click()
    page.get_by_role("button", name="Cancel").click()
    check("delete asks first and can be cancelled", page.locator(".progress-card").count() == 1)
    page.get_by_role("button", name="Edit Drink more water").click()
    page.get_by_role("button", name="Delete habit").click()
    page.click('[data-action="confirm"]')
    check("a habit can be deleted", page.locator(".progress-card").count() == 0)

    # ----- Date rollover -----
    _, page = open_page(at(2026, 11, 30, 23, 59))
    plant(page, "Stretch")
    page.click(".check")
    page.clock.set_fixed_time(at(2026, 12, 1, 0, 1))
    page.evaluate("() => window.dispatchEvent(new Event('focus'))")
    check("date rollover re-renders for the new day",
          "tuesday, 1 december" in page.inner_text(".date").lower()
          and page.get_attribute(".check", "aria-pressed") == "false")

    # ----- Example data, screens, layout -----
    context, page = open_page(at(2026, 11, 30))
    page.get_by_role("button", name="Load example habits").click()
    page.wait_for_selector(".habit")
    check("example data shows four habits, three tended",
          page.locator(".habit").count() == 4 and page.inner_text("#tended") == "3 of 4 tended")
    for name in ["today", "progress", "about"]:
        tab(page, name)
        widths = page.evaluate("() => [document.documentElement.scrollWidth, innerWidth]")
        check(f"{name}: no horizontal scroll at 390 px", widths[0] <= widths[1] == 390, str(widths))
        small = page.evaluate(SMALL)
        check(f"{name}: tap targets are at least 44 px", not small, str(small))
        low = page.evaluate(CONTRAST)
        check(f"{name}: text contrast is at least 4.5 to 1", not low, str(low[:5]))
    tab(page, "progress")
    check("progress shows 12 weeks per habit with labels",
          page.locator(".progress-card .heat .cell").count() == 4 * 84
          and page.locator('.cell.done[aria-label$=": done"]').count() > 0)
    tab(page, "about")
    check("about links to the one-pager",
          page.get_by_role("link", name="How this app was built").get_attribute("href") == "../")
    tab(page, "today")
    page.get_by_role("button", name="Plant a new habit").click()
    small = page.evaluate(SMALL.replace('"button, a[href], input:not([type=hidden])"', '"dialog button, dialog input"'))
    check("dialog: tap targets are at least 44 px", not small, str(small))
    page.keyboard.press("Escape")

    for width in [390, 1280]:
        page.set_viewport_size({"width": width, "height": 844})
        for name in ["today", "progress"]:
            tab(page, name)
            page.evaluate("() => { document.activeElement.blur(); scrollTo(0, 0); }")
            page.evaluate("() => document.fonts.ready.then(() => true)")
            page.wait_for_timeout(700)
            # A tall viewport keeps the fixed navigation at the bottom of the picture.
            height = page.evaluate("() => document.documentElement.scrollHeight")
            page.set_viewport_size({"width": width, "height": max(844, height)})
            page.screenshot(path=str(OUT / f"app-{name}-{width}.png"))
            page.set_viewport_size({"width": width, "height": 844})
        widths = page.evaluate("() => [document.documentElement.scrollWidth, innerWidth]")
        check(f"no horizontal scroll at {width} px after resizing", widths[0] <= widths[1], str(widths))

    # ----- Export, reset, import -----
    page.set_viewport_size({"width": 390, "height": 844})
    tab(page, "about")
    with page.expect_download() as download:
        page.get_by_role("button", name="Export to JSON").click()
    exported = json.loads(pathlib.Path(download.value.path()).read_text(encoding="utf-8"))
    check("export delivers the data as JSON", exported["version"] == 1 and len(exported["habits"]) == 4)
    page.get_by_role("button", name="Reset all data").click()
    page.get_by_role("button", name="Cancel").click()
    check("reset asks first and can be cancelled",
          len(page.evaluate("() => JSON.parse(localStorage.getItem('tend.v1')).habits")) == 4)
    page.get_by_role("button", name="Reset all data").click()
    page.click('[data-action="confirm"]')
    check("reset removes all data",
          page.evaluate("() => JSON.parse(localStorage.getItem('tend.v1')).habits") == [])

    def upload(content):
        page.evaluate("() => { const m = document.querySelector('.message'); if (m) m.remove(); }")
        page.set_input_files("#import-file", files=[{"name": "data.json", "mimeType": "application/json",
                                                     "buffer": content.encode()}])
        page.wait_for_selector(".message")
        return page.get_attribute(".message", "class"), page.evaluate("() => localStorage.getItem('tend.v1')")

    good = {"version": 1, "habits": [{"id": "x1", "name": "  <img src=x   onerror=alert(1)> ", "icon": "nope",
                                      "created": "2026-11-01", "extra": 1}],
            "log": {"2026-11-30": ["x1", "ghost"]}, "unknown": True}
    before = page.evaluate("() => localStorage.getItem('tend.v1')")
    kind, after = upload(json.dumps({**good, "padding": "x" * (201 * 1024)}))
    check("import rejects a file over 200 KB", "error" in kind and after == before, kind)
    kind, after = upload("not json {")
    check("import rejects invalid JSON", "error" in kind and after == before, kind)
    for label, bad in [("unknown version", {**good, "version": 2}),
                       ("habits that are not a list", {**good, "habits": {}}),
                       ("impossible date", {**good, "log": {"2026-02-30": ["x1"]}}),
                       ("seven habits", {**good, "habits": [{"id": f"i{i}", "name": f"n{i}", "created": "2026-11-01"}
                                                            for i in range(7)]})]:
        kind, after = upload(json.dumps(bad))
        check(f"import rejects {label}", "error" in kind and after == before, kind)
    kind, after = upload(json.dumps(good))
    data = json.loads(after)
    check("import normalises names and drops unknown fields",
          "ok" in kind and data == {"version": 1, "habits": [{"id": "x1", "name": "<img src=x onerror=alert(1)>",
                                    "icon": "leaf", "created": "2026-11-01"}], "log": {"2026-11-30": ["x1"]}}, after)
    tab(page, "today")
    check("imported markup is shown as text",
          page.inner_text(".habit h3") == "<img src=x onerror=alert(1)>" and page.locator(".habit img").count() == 0)

    # ----- Storage problems -----
    blocked = """Object.defineProperty(window, 'localStorage', {configurable: true,
        get() { throw new DOMException('blocked', 'SecurityError'); }});"""
    full = """Storage.prototype.setItem = function () { throw new DOMException('full', 'QuotaExceededError'); };"""
    for label, init in [("blocked storage", blocked), ("full storage", full)]:
        _, page = open_page(at(2026, 11, 30), init=init)
        check(f"{label} shows the notice", page.is_visible("#notice") and page.inner_text("#notice") == NOTICE)
        plant(page, "Walk")
        page.click(".check")
        check(f"{label}: the app keeps working in memory", page.get_attribute(".check", "aria-pressed") == "true")
    for label, value in [("corrupt value", "{oops"), ("unknown version", '{"version":9,"habits":[],"log":{}}')]:
        _, page = open_page(at(2026, 11, 30))
        page.evaluate("(v) => localStorage.setItem('tend.v1', v)", value)
        page.reload()
        page.wait_for_selector("#view h1")
        check(f"{label} shows the notice", page.is_visible("#notice") and page.inner_text("#notice") == NOTICE)
        plant(page, "Walk")
        check(f"{label}: app works and the stored value is left alone",
              page.locator(".habit").count() == 1
              and page.evaluate("() => localStorage.getItem('tend.v1')") == value)
        tab(page, "about")
        page.get_by_role("button", name="Load example habits").click()
        asked = page.is_visible("dialog")
        page.get_by_role("button", name="Cancel").click()
        check(f"{label}: loading examples asks before overwriting",
              asked and page.evaluate("() => localStorage.getItem('tend.v1')") == value)
        page.reload()
        page.wait_for_selector("#view h1")
        page.set_input_files("#import-file", files=[{"name": "data.json", "mimeType": "application/json",
                                                     "buffer": json.dumps(good).encode()}])
        page.wait_for_selector("dialog[open]")
        page.get_by_role("button", name="Cancel").click()
        check(f"{label}: import asks before overwriting",
              page.evaluate("() => localStorage.getItem('tend.v1')") == value)

    # ----- Assets and offline -----
    context, page = open_page(at(2026, 11, 30))
    for path in ASSETS:
        response = context.request.get(base_url + path + "?cb=" + os.environ.get("TEND_CB", "1"))
        check(f"asset responds with 200: {path}", response.status == 200, str(response.status))
    manifest = context.request.get(app + "manifest.webmanifest").json()
    check("manifest lists reachable icons", len(manifest["icons"]) >= 3 and all(
        context.request.get(urljoin(app, i["src"])).status == 200 for i in manifest["icons"]))
    page.evaluate("() => navigator.serviceWorker.ready.then(() => true)")
    plant(page, "Read")
    page.click(".check")
    sw = context.request.get(app + "sw.js?cb=" + os.environ.get("TEND_CB", "1")).text()
    version = "".join(re.findall(r'(?:PREFIX = |VERSION = PREFIX \+ )"([^"]+)"', sw))
    listed = {urljoin(app, f) for f in re.findall(r'"([^"]*)"', re.search(r"FILES = \[(.*?)\]", sw, re.S).group(1))}
    cached = set(page.evaluate("""(v) => caches.open(v).then((c) => c.keys()).then((k) => k.map((r) => r.url))""", version))
    check("the offline cache holds every listed file",
          len(listed) >= 12 and listed <= cached, str(sorted(listed - cached)))
    needed = requested_files(open_page, tab, base_url, app)
    check("the offline list covers every file the app requests",
          len(needed) >= 8 and needed <= listed, str(sorted(needed - listed)))
    fresh = page.evaluate("""async (v) => {
        const cache = await caches.open(v), url = new URL('style.css', location.href).href;
        await cache.put(url, new Response('/* stale */', {headers: {'Content-Type': 'text/css'}}));
        const served = await (await fetch('style.css')).text();
        let stored = '';
        for (let i = 0; i < 50; i++) {
          stored = await (await cache.match(url)).text();
          if (!stored.includes('stale')) break;
          await new Promise((r) => setTimeout(r, 100));
        }
        return [served.includes('stale'), stored.includes('stale')];
    }""", version)
    check("a stale cached file is replaced from the network", fresh == [False, False], str(fresh))
    errors_before = len(errors)
    # Routing also stops the worker's own requests, which "offline" emulation alone lets through.
    cut = lambda route: route.abort("internetdisconnected")
    context.route("**/*", cut)
    context.set_offline(True)
    page.reload()
    page.wait_for_selector(".habit")
    check("offline reload shows the app with its data", page.get_attribute(".check", "aria-pressed") == "true")
    offline = page.evaluate("""async () => {
        await document.fonts.ready;
        const plant = [...document.querySelectorAll('img.plant')].every((i) => i.complete && i.naturalWidth > 0);
        const fonts = [...document.fonts].filter((f) => f.status === 'loaded').length;
        return {plant, fonts, styled: getComputedStyle(document.querySelector('.check')).borderRadius};
    }""")
    check("offline reload includes shared styles, fonts and plant",
          offline["plant"] and offline["fonts"] >= 2 and offline["styled"] == "50%", str(offline))

    reached = page.evaluate("() => fetch('../facts.json?offline-probe').then(() => true, () => false)")
    check("offline really cuts the worker off the network", reached is False)
    del errors[errors_before:]  # the probe above is meant to fail and may be logged
    tab(page, "about")
    page.get_by_role("link", name="How this app was built").click()
    page.wait_for_selector(".message")
    check("offline: the how-it-was-built link explains instead of failing",
          page.url.startswith(app) and "needs a connection" in page.inner_text(".message"), page.url)
    context.unroute("**/*", cut)
    context.set_offline(False)
    page.get_by_role("link", name="How this app was built").click()
    page.wait_for_url(base_url)
    check("online: the how-it-was-built link opens the one-pager", page.url == base_url, page.url)

    # ----- Narrow phones -----
    _, page = open_page(at(2026, 11, 30), width=320)
    page.get_by_role("button", name="Load example habits").click()
    page.wait_for_selector(".habit")
    spill = page.evaluate("""() => [...document.querySelectorAll('.habit')].flatMap((card) => {
        const box = card.getBoundingClientRect(), pad = parseFloat(getComputedStyle(card).paddingRight);
        return [...card.querySelectorAll('.squares, .sq, .streak, .check')]
          .filter((n) => { const r = n.getBoundingClientRect(); return r.right > box.right - pad + .5 || r.left < box.left + pad - .5; })
          .map((n) => n.className); })""")
    check("320 px: habit card content stays inside the padding", not spill, str(spill))
    heights = page.eval_on_selector_all(".streak", "(n) => n.map((e) => e.getBoundingClientRect().height)")
    check("320 px: streak badges stay on one line", heights and max(heights) < 30, str(heights))
    for name in ["today", "progress", "about"]:
        tab(page, name)
        widths = page.evaluate("() => [document.documentElement.scrollWidth, innerWidth]")
        check(f"{name}: no horizontal scroll at 320 px", widths[0] <= widths[1] == 320, str(widths))
    tab(page, "today")
    page.set_viewport_size({"width": 320, "height": page.evaluate("() => document.documentElement.scrollHeight")})
    page.screenshot(path=str(OUT / "app-today-320.png"))

    check("no requests to other origins", not foreign, str(foreign[:5]))
    check("no console errors", not errors, str(errors[:5]))
    for context in contexts:
        context.close()
