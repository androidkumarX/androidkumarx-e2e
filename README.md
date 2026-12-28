# androidkumarx-e2e

[![E2E](https://github.com/androidkumarX/androidkumarx-e2e/actions/workflows/e2e.yml/badge.svg)](https://github.com/androidkumarX/androidkumarx-e2e/actions/workflows/e2e.yml)

This suite tests [androidkumarx.com](https://androidkumarx.com), my own website.
Every change I make has to get past it before anyone sees it.

My other [projects](https://androidkumarx.com/projects) look back at how I
tested in past jobs. This one is how I test today.

## What I'm really testing

Things that break quietly. If a page is down, I'll hear about it. If it looks
fine but is impacting something else, nobody will say a word. This suite exists
to surface those problems before a visitor runs into them.

Then there's how it feels to use. Nothing should jump, drift, or only work for
people who browse the way I do.

## Principles

**Risk decides the effort.** Not everything deserves equal attention. Most of it
goes to what would do the most damage if it was wrong and nobody noticed. Visual
polish gets a lighter check.

**Test behaviour, not implementation.** Wherever possible, tests describe what a
visitor can see and do. Code underneath should be free to change without
rewriting them.

**Plan for outages.** Some of my content comes from services I don't control,
and they will go down at some point. I decide what visitors see when that
happens, and test it like any other feature.

**Accessibility is a requirement.** If a page can't be used with a keyboard, or
read in either theme, it isn't working.

**Results have to be trusted.** Outside services are replaced during tests, so a
failure points to my site and not to someone else's. Those services are
monitored separately, every day.

**Coverage is a decision, not a count.** A test only repeats across browsers if
a browser could change the result. Cutting a quarter of the runs made room for
features that had no tests, and one of those new tests found a bug on its first
run.

**Nothing ships on a failure.** That applies to every change, however small.

## What it won't tell me

- How it feels on a real iPhone. Safari's engine gets me close, but it took my
  own phone to notice that some sticker text came out too big.
- What it's like with a screen reader. Automated checks only go so far.
- Whether my design is any good. It can only tell me that it changed.

That part still takes a person.

## Run it

Python, Playwright and pytest, with axe-core for accessibility. You'll need
[uv](https://docs.astral.sh/uv/) and Node.

```bash
npm ci
uv sync
uv run playwright install

uv run pytest -m smoke        # quick check
uv run pytest -k eats         # one area
uv run pytest                 # everything, in Chromium

SITE_DIR=/path/to/build uv run pytest        # a local build, not the live site
UPDATE_LOOKS=1 uv run pytest -m looks        # approve new screenshots
```

Add `--browser webkit --browser firefox` for other browsers. If something
fails, `test-results/` has a recording of what happened.
