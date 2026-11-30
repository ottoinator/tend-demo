# Tend: build specification

This is the spec the lead agent wrote for the builder agents. It is public on purpose: it shows how work is handed over.

## Product

Tend is a small, calm habit tracker. It runs entirely in the browser, stores data only on the device, and works offline.
Design source: the Stitch screens "Today" (mobile) and the one-pager (desktop); tokens in `assets/tokens.css`.

## Data

- One localStorage key `tend.v1`: `{ "version": 1, "habits": [{ "id", "name", "icon", "created" }], "log": { "YYYY-MM-DD": ["habitId", ...] } }`.
- All dates are **local calendar dates** built from `getFullYear/getMonth/getDate`. Never `toISOString()` for day keys. Day arithmetic uses calendar steps (`setDate(d-1)`), never `±86400000 ms` (daylight-saving days).
- Log entries older than 400 days are pruned on save. Names are at most 40 characters. At most 6 habits.
- If storage is unavailable (private mode, quota, blocked) or the stored value is corrupt or has an unknown version, the app keeps working in memory and shows a visible notice: "Your browser isn't saving data right now. Changes will be lost when you close this page."

## Rules (with known answers)

Let `today` be the local date. A habit is *done* on a day if its id is in `log[day]`.

1. **Checking**: today and the previous 6 days can be toggled. Future days and days older than 6 days are rejected.
   A backfilled day before `created` counts: the habit is measured from its earliest log entry. `created` keeps the planting date, so unticking undoes this.
2. **Names**: trimmed, inner whitespace collapsed, 1 to 40 characters. Duplicates are compared case-insensitively after normalising. Empty and duplicate names are rejected with a friendly message.
3. **Rest day (forgiveness)**: in each ISO week (Monday to Sunday) the first missed day is forgiven. A forgiven day neither adds to nor breaks a streak. A second missed day in the same ISO week breaks it.
4. **Current streak**: walk backwards from today; if today is not done yet, start from yesterday (today is never a miss). Count done days, skip forgiven days, stop at the first unforgiven miss or before `created`. Everything is recomputed from the log, so backfills update streaks immediately.
5. **Best streak**: the longest streak under the same rules over the whole history.
6. **30-day rate**: done days in the last 30 days including today, divided by `min(30, days since created including today)`, rounded to whole percent.
7. **Garden (week progress)**: all done checks from Monday to today divided by (number of habits × days elapsed this week, today included). The plant illustration grows in 5 stages (0–19 %, 20–39 %, 40–59 %, 60–79 %, 80–100 %).
8. **Date rollover**: when the date changes while the page is open (checked on `visibilitychange`, `focus` and every 60 s) the view re-renders for the new day.

Known answers (tests must cover them, with an injected clock):

| Case | Expected |
|---|---|
| New habit, check today | streak 1, "1 of 1 tended" |
| Done yesterday and today | streak 2 |
| Done Mon, Tue, missed Wed, done Thu (same week), today Thu | streak 3 (Wed forgiven) |
| Missed Wed and Thu in the same week, done Fri, today Fri | streak 1 |
| Done Sun, missed Mon (new week), done Tue, today Tue | streak 2 (Mon forgiven) |
| Today unchecked, done yesterday | streak 1 (today not a miss) |
| Backfill a gap 3 days ago | streak recomputed |
| Toggle tomorrow | rejected |
| Toggle 7 days ago | rejected |
| Add a 7th habit | rejected |
| Add "  read   10 pages " when "Read 10 pages" exists | rejected as duplicate |
| Add "" or only spaces | rejected |
| Year boundary: done 30, 31 Dec, 1 Jan, today 1 Jan | streak 3 |
| DST day (last Sunday of March, Europe/Berlin) done before and after | no gap |

## Screens

- **Today**: date and greeting by time of day, garden card with plant and percent, week strip (Mon–Sun; tapping a past day within 6 days selects it for backfill, future days disabled), habit cards (icon, name, streak badge, 7-day mini row, large round check button), gentle rest-day note, "Plant a new habit".
- **Progress**: per habit current streak, best streak, 30-day rate, and a 12-week heatmap (rows Mon–Sun). Not colour-only: done cells carry a mark and an accessible label.
- **About**: "Your data stays on this device", export to JSON, import from JSON (size limit 200 KB, schema check, names normalised, unknown fields dropped), load example habits, reset (with confirmation), link back to the one-pager ("How this app was built").
- First start: empty state with "Load example habits" and "Plant your first habit".

## Quality

- Mobile first (390 px wide, no horizontal scroll), works up to desktop (centred column).
- Tap targets at least 44 px; real `<button>` elements; check buttons use `aria-pressed` and an accessible name ("Mark Drink water done for Monday 30 November"); visible focus; status not by colour alone; `prefers-reduced-motion` respected; text contrast at least 4.5:1.
- User text is rendered with `textContent` only (never `innerHTML`), because imported files are untrusted.
- Offline: service worker with a versioned cache, old caches deleted on activate, network-first for HTML, relative paths only (the site lives under `/tend-demo/`). Manifest with icons.
- No requests to other origins (no web fonts from CDNs, no analytics). Fonts ship in `assets/fonts` with their OFL licences.
- No console errors.

## Acceptance

`tests/run.sh` runs everything in Docker (Playwright). Against a local server by default, or against the public site with `TEND_URL=...`.
It reports the number of passing checks and fails on any red check.
