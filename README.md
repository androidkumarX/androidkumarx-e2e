# androidkumarx-e2e

[![E2E](https://github.com/androidkumarX/androidkumarx-e2e/actions/workflows/e2e.yml/badge.svg)](https://github.com/androidkumarX/androidkumarx-e2e/actions/workflows/e2e.yml)

The tests that guard [androidkumarx.com](https://androidkumarx.com), my own
website. It's listed on the site's [Projects page](https://androidkumarx.com/projects)
next to the suites I rebuilt from past jobs. This is the one I use today.

Python, Playwright and pytest, with axe-core for accessibility.

## How it runs

- **Before every deploy.** The site's code is private, but its CI runs this
  suite against each new build. If a test fails, nothing goes live.
- **Here**, against the live site: on every push and once a week.

Instagram, Spotify and the question form are faked, so results don't depend on
them and no test question ever reaches my inbox. A separate daily check in the
site's repo watches the real ones.

## What it covers

125 checks. Repeated over browsers and screen sizes, that makes 539 runs:

| Browser | Desktop | Phone |
|---|---|---|
| Chromium | 125 | 117 |
| WebKit (Safari's engine) | 99 | 99 |
| Firefox | 99 | Playwright has no phone mode for it |

Tags decide what runs where, so repeats only happen where browsers can differ:

| Tag | What it is |
|---|---|
| `smoke` | Pages load, the nav works, a question sends |
| `a11y` | WCAG 2.1 AA scans in light and dark, and using the site with only a keyboard |
| `looks` | Screenshots against approved copies, Chromium only |
| `once` | Search and link-preview data: the same everywhere, so one browser at one size |

Everything else (the career deck, themes, the Eats feed and its search, the form) has no
tag and runs everywhere.

## Run it

Needs [uv](https://docs.astral.sh/uv/) and Node.

```bash
npm ci
uv sync
uv run playwright install

uv run pytest                                    # live site, Chromium
uv run pytest -m smoke                           # the quick check
uv run pytest --browser webkit --browser firefox
SITE_DIR=/path/to/built/site uv run pytest       # a local build instead
```

After a design change on purpose, approve the new screenshots with
`UPDATE_LOOKS=1 uv run pytest -m looks`, and look at them before committing.
Linux and Windows have their own copies of some, explained in `tests/test_looks.py`.
On Windows, WebKit leaves out the tests that Tab through links, because it skips them there.

## What it doesn't cover

- Real iPhones and the real Safari app. WebKit is close, not identical.
- Screen readers. Scans and keyboard tests catch a lot, but not everything.
