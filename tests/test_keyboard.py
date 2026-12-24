"""The site without a mouse: what Tab reaches, in what order, and whether you
can see where you are."""

import re
import sys

import pytest
from playwright.sync_api import Page, expect

from conftest import ROUTES

pytestmark = pytest.mark.a11y

# What a focused element looks like. Compared with the same element once
# focus has moved on, so a style that never changes doesn't count
LOOK = """async (el) => {
  // Give the style two frames to land
  await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
  const s = getComputedStyle(el);
  const outline = s.outlineStyle === 'none' || s.outlineWidth === '0px' ? 'none' : s.outline;
  return [outline, s.borderColor, s.boxShadow].join('|');
}"""


@pytest.fixture
def tab(browser_name: str) -> str:
    """On a Mac, Safari's plain Tab skips links; Option+Tab visits everything."""
    return "Alt+Tab" if browser_name == "webkit" and sys.platform == "darwin" else "Tab"


@pytest.fixture(autouse=True)
def no_animations(page: Page) -> None:
    page.emulate_media(reduced_motion="reduce")


def open_page(page: Page, path: str) -> None:
    page.goto(path)
    page.wait_for_load_state("networkidle")


def focused_name(page: Page) -> str:
    return page.evaluate("() => document.activeElement.ariaLabel || document.activeElement.innerText || ''")


def test_tab_walks_the_nav_in_order(page: Page, tab: str):
    open_page(page, "/")
    names = []
    for _ in range(8):
        page.keyboard.press(tab)
        names.append(focused_name(page))
    assert names[:7] == ["androidkumarx home", "Home", "About", "Projects", "SVK Eats", "Blog", "AMA"]
    assert re.match("Switch to (dark|light) mode", names[7])


@pytest.mark.parametrize("path", [p for p, _ in ROUTES])
def test_every_stop_is_visible_and_none_is_a_trap(page: Page, tab: str, path: str):
    open_page(page, path)
    stops, previous = 0, None
    page.evaluate("() => { window.seen = new Set(); }")
    while True:
        page.keyboard.press(tab)
        el = page.evaluate_handle("() => document.activeElement").as_element()
        assert el
        # Firefox leaves the last link marked as focused when Tab leaves the page
        if previous and el.evaluate("(e, last) => e === last", previous[0]):
            break
        if previous:
            old, look, name = previous
            assert old.evaluate(LOOK) != look, f"no visible focus on {name!r}"
        # Back at the start (or out of the page): every stop has been visited
        if el.evaluate("(e) => e === document.body || e === document.documentElement || seen.has(e)"):
            break
        el.evaluate("(e) => seen.add(e)")
        previous = (el, el.evaluate(LOOK), focused_name(page))
        stops += 1
        assert stops < 200, "Tab never got to the end of the page"
    # The footer's email link is the last thing on every page
    assert previous and previous[2] == "Email"


def test_theme_toggle_works_from_the_keyboard(page: Page):
    page.emulate_media(color_scheme="light")
    open_page(page, "/about")
    for key, theme in [("Enter", "dark"), ("Space", "light")]:
        page.get_by_role("button", name=f"Switch to {theme} mode").press(key)
        expect(page.locator("html")).to_have_attribute("data-theme", theme)


def test_ama_can_be_sent_without_a_mouse(page: Page, tab: str):
    sent = []

    def handle(route):
        sent.append(route.request.post_data_json)
        route.fulfill(json={"ok": True})

    page.route("**/api/ama", handle)
    open_page(page, "/ama")
    page.get_by_label("Your name or social handle").focus()
    page.keyboard.type("keyboard")
    page.keyboard.press(tab)
    page.keyboard.type("No mouse needed?")
    page.keyboard.press(tab)
    expect(page.get_by_role("button", name="Submit question")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.get_by_text("Question sent!")).to_be_visible()
    # The hidden bot trap was skipped, or nothing would have been sent
    assert sent == [{"name": "keyboard", "question": "No mouse needed?"}]


def test_code_preview_keeps_focus_inside_and_gives_it_back(page: Page, tab: str):
    open_page(page, "/projects")
    opener = page.get_by_role("button", name=re.compile("^Preview .* code$")).first
    opener.focus()
    page.keyboard.press("Enter")
    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_role("button", name="Close preview")).to_be_focused()
    inside = "() => !!document.activeElement.closest('[role=dialog]')"
    back = "Shift+" + tab
    for key in [back] + [tab] * 12:
        page.keyboard.press(key)
        assert page.evaluate(inside), f"{key} left the open preview"
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    expect(opener).to_be_focused()
