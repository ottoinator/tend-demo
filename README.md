# Tend

A small, calm habit tracker, built as a demo of the [human agent dev system](https://github.com/ottoinator/human-agent-process): one human sets the goal, a team of AI agents plans, builds, reviews and tests.

- **How it was built (one page):** https://ottoinator.github.io/tend-demo/
- **The app:** https://ottoinator.github.io/tend-demo/app/

## What the app does

Add up to six habits, tick them off with one tap, backfill the last week, watch streaks and a plant that grows with your week. One missed day per week is forgiven. Your data stays in your browser: no account, no server, no tracking. It works offline and you can export or import your data as a file.

## Repository

| Path | Content |
|---|---|
| `index.html`, `facts.json` | The one-pager and the numbers it shows |
| `app/` | The app (plain HTML, CSS and JavaScript) |
| `assets/` | Shared colours, fonts (OFL licences included) and the plant illustration |
| `tests/` | Automated browser tests with known answers |
| `SPEC.md` | The specification the lead agent handed to the builder agents |

## Run the tests

Requires Docker.

```sh
tests/run.sh                                                        # local
TEND_URL=https://ottoinator.github.io/tend-demo/ tests/run.sh       # published site
```

## Status

A demo built by AI agents under one owner's direction. It has not been tested with real users yet.

## Licence

Code: MIT (see `LICENSE`). Fonts: SIL Open Font License (see `assets/fonts/`).
