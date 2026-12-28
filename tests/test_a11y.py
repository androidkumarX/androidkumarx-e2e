"""WCAG 2.1 AA scan of every page in both themes.

Uses the official axe-core engine (node_modules/axe-core, the same build
@axe-core/playwright wraps), injected straight into the page.
"""

import pytest
from playwright.sync_api import Page, expect

from conftest import ROOT, ROUTES

pytestmark = pytest.mark.a11y

AXE = ROOT / "node_modules" / "axe-core" / "axe.min.js"
TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]

# Reveal entrances start at opacity 0 and fade in on scroll. Scroll the
# whole page so everything gets scanned
SCROLL_THROUGH = """async () => {
  for (let y = 0; y < document.body.scrollHeight; y += innerHeight / 2) {
    scrollTo(0, y);
    await new Promise((r) => setTimeout(r, 60));
  }
  scrollTo(0, 0);
}"""

# ...then wait until nothing is mid-fade (half-transparent text measures as
# low contrast). "Settled" = no opacity changed for 30 drawn frames, so static
# partial opacity (the languages panel ghosts) is fine. Frames, not time: a
# busy computer can go a while without drawing one
SETTLED = """() => {
  const now = [...document.querySelectorAll('[style*="opacity"]')]
    .map((el) => getComputedStyle(el).opacity)
    .join();
  window.__still = now === window.__ops ? (window.__still ?? 0) + 1 : 0;
  window.__ops = now;
  return window.__still >= 30;
}"""

# Decorative text that is exempt from contrast (WCAG 1.4.3 "incidental"):
# the languages panel ghosts are aria-hidden, faint by design, and the
# proficiency they whisper is spelled out in full right beside them
DECORATIVE = ['[class*="langGhost"]']

RUN_AXE = """async ([tags, exclude]) => {
  const { violations } = await axe.run(
    { exclude: exclude.map((s) => [s]) },
    { runOnly: { type: "tag", values: tags } }
  );
  return violations.map(
    (v) => `${v.impact} ${v.id}: ${v.nodes.length} node(s) - ${v.nodes[0]?.target.join(" ")}`
  );
}"""


def scan(page: Page, path: str, theme: str) -> list[str]:
    page.emulate_media(color_scheme=theme, reduced_motion="reduce")
    page.goto(path)
    page.wait_for_load_state("load")
    page.evaluate(SCROLL_THROUGH)
    page.wait_for_function(SETTLED, polling="raf")
    # Guards the scan itself: it once checked light mode twice
    assert page.locator("html").get_attribute("data-theme") == theme
    page.add_script_tag(path=AXE)
    return page.evaluate(RUN_AXE, [TAGS, DECORATIVE])


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("path", [p for p, _ in ROUTES])
def test_page_passes_axe(page: Page, path, theme):
    assert scan(page, path, theme) == []


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("design", ["terminal", "plate", "frames"])
def test_eats_fallback_passes_axe(page: Page, design, theme):
    page.route("**/api/eats", lambda route: route.fulfill(json={"posts": []}))
    page.add_init_script(f"sessionStorage.setItem('eats-fallback', '{design}')")
    for path in ("/eats", "/"):
        assert scan(page, path, theme) == []
        assert page.locator(f"[data-eats-fallback={design}]").count() == 1


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("query", ["burger halal", "xyzzy"], ids=["results", "nothing-found"])
def test_eats_search_passes_axe(page: Page, query, theme):
    assert scan(page, f"/eats?search={query}", theme) == []
    expect(page.get_by_role("status")).to_contain_text(query)


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_eats_loading_passes_axe(page: Page, theme):
    page.route("**/api/eats", lambda route: None)
    for path in ("/eats", "/"):
        assert scan(page, path, theme) == []
        assert page.get_by_text("plating the latest eats").count() == 1
