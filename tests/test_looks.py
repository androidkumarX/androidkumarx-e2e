"""Screenshots of the parts that hold still, compared with approved copies in
tests/looks/.

Both pictures are averaged into 24px patches, and the patch that changed most
decides. That smooths out hairline font differences, and still catches one
missing nav icon or a slightly wrong background. Chromium only: one browser is enough to
spot a design change, and each extra one is another set to approve.

After a design change on purpose:
    UPDATE_LOOKS=1 uv run pytest tests/test_looks.py
then look at the changed pictures before committing them.

Linux spaces letters a few pixels wider than a Mac. Where that adds up to
too much, tests/looks/linux/ has its own copy, which GitHub uses. After a
design change, take those from the failed run's "failed-chromium" download.
Windows draws light text on dark a little bolder: its copies are in
tests/looks/win32/, and come from test-results/looks/ after a failed run there.
"""

import io
import os
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from PIL import Image, ImageChops
from playwright.sync_api import Locator, Page, expect

from conftest import ROOT, ROUTES

LOOKS = Path(__file__).parent / "looks"
FAILED = ROOT / "test-results" / "looks"
PATCH = 24
# Out of 255. A missing nav icon scores 14, a title 10px too low 41
ALLOWED = 10


pytestmark = pytest.mark.looks


def difference(a: Image.Image, b: Image.Image) -> int:
    """How far the most changed patch is off, 0 to 255."""
    if abs(a.width - b.width) > 3 or abs(a.height - b.height) > 3:
        return 255
    # A height can round differently by a pixel: compare what both have
    w, h = min(a.width, b.width), min(a.height, b.height)
    grid = (w // PATCH, h // PATCH)
    a, b = (i.convert("RGB").crop((0, 0, w, h)).resize(grid, Image.Resampling.BOX) for i in (a, b))
    return max(high for _, high in ImageChops.difference(a, b).getextrema())


def check(page: Page, take: Callable[[], bytes], name: str) -> None:
    approved = LOOKS / f"{name}.png"
    own = LOOKS / sys.platform / approved.name
    if own.exists():
        approved = own
    if os.environ.get("UPDATE_LOOKS"):
        page.wait_for_timeout(1000)
        approved.parent.mkdir(exist_ok=True)
        approved.write_bytes(take())
        return
    assert approved.exists(), f"no approved picture for {name}: see the top of this file"
    # A picture taken a moment too early gets a few more chances
    for _ in range(8):
        shot = take()
        changed = difference(Image.open(approved), Image.open(io.BytesIO(shot)))
        if changed <= ALLOWED:
            return
        page.wait_for_timeout(300)
    FAILED.mkdir(parents=True, exist_ok=True)
    (FAILED / f"{name}.png").write_bytes(shot)
    pytest.fail(f"{name} looks different (off by {changed}, allowed {ALLOWED}); see test-results/looks/")


# Sections fade in after loading, so wait until this one is fully there
FADED_IN = """(el) => {
  for (let e = el; e; e = e.parentElement) if (getComputedStyle(e).opacity !== '1') return false;
  return true;
}"""


def faded_in(page: Page, target: Locator) -> None:
    page.wait_for_function(FADED_IN, arg=target.element_handle())


def settle(page: Page, path: str, theme: str) -> None:
    page.emulate_media(color_scheme=theme, reduced_motion="reduce")
    page.goto(path)
    page.wait_for_load_state("networkidle")
    page.evaluate("() => document.fonts.ready")
    # Every system draws emoji its own way: leave them out
    page.add_style_tag(content=".bgShapes text { visibility: hidden }")
    page.evaluate("""() => document.querySelectorAll("h1 span span").forEach((s) => {
      if (/\\p{Extended_Pictographic}/u.test(s.textContent)) s.style.visibility = "hidden";
    })""")
    expect(page.locator("html")).to_have_attribute("data-theme", theme)
    faded_in(page, page.get_by_role("heading", level=1))


def screen(page: Page) -> str:
    return "desktop" if (page.viewport_size or {})["width"] > 680 else "phone"


def still(target: Page | Locator, **options) -> bytes:
    return target.screenshot(animations="disabled", caret="hide", scale="css", **options)


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("path", [p for p, _ in ROUTES])
def test_page_header_looks_the_same(page: Page, path: str, theme: str):
    settle(page, path, theme)
    heading = page.get_by_role("heading", level=1).bounding_box()
    assert heading
    # The nav down to just under the page title: nothing in it changes daily
    clip = {"x": 0, "y": 0, "width": page.viewport_size["width"], "height": round(heading["y"] + heading["height"]) + 8}
    check(page, lambda: still(page, clip=clip), f"header-{path.strip('/') or 'home'}-{screen(page)}-{theme}")


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("design", ["terminal", "plate", "frames"])
def test_eats_placeholder_looks_the_same(page: Page, design: str, theme: str):
    page.route("**/api/eats", lambda route: route.fulfill(json={"posts": []}))
    page.add_init_script(f"sessionStorage.setItem('eats-fallback', '{design}')")
    settle(page, "/eats", theme)
    card = page.locator(f"[data-eats-fallback={design}]")
    expect(card).to_be_visible()
    faded_in(page, card)
    check(page, lambda: still(card), f"eats-{design}-{screen(page)}-{theme}")
