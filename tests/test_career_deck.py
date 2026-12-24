"""Homepage career deck end to end: newest role on top, peeling away on scroll.

The deck is scroll-driven, so these tests scroll to exact points along its
runway and check what a visitor would see there: where the heading sits,
which card is showing, and that the section below never leaves a gap.
"""

import pytest
from playwright.sync_api import Browser, Page, expect

from conftest import install_stubs

ROLES_NEWEST_FIRST = ["Decube", "Virtuals Protocol", "Hiredly"]

# Positions come from elements that never animate: the headings themselves
# sit inside <Reveal>, whose one-off slide-in would skew any measurement
# taken while it plays. The career heading's spot is the section's top edge
# plus its top padding; the position below the deck is
# the (unanimated) wrapper of Projects, the first thing there.
GEOMETRY = """() => {
  const r = (s) => document.querySelector(s).getBoundingClientRect();
  const career = document.querySelector('#career');
  const cards = [...career.querySelectorAll('article')];
  return {
    nav: r('nav').bottom,
    heading: r('#career').top + parseFloat(getComputedStyle(career).paddingTop),
    belowTop: r('#projects').top,
    lastCard: Math.max(...cards.map((c) => c.getBoundingClientRect().bottom)),
    viewport: innerHeight,
    opacity: cards.map((c) => +getComputedStyle(c).opacity),
    activeDot: [...document.querySelectorAll('[class*=deckDots] span')]
      .findIndex((d) => d.className.includes('deckDotOn')),
  };
}"""


def runway_point(page: Page, fraction: float) -> float:
    """Scroll offset `fraction` of the way through the peel (0 = just pinned)."""
    return page.evaluate(
        """(f) => {
          // Measure from the runway (the pin's parent): it never sticks, so
          // its position is the same however far the page is scrolled
          const pin = document.querySelector('[class*=deckPin]');
          const runway = pin.parentElement;
          const travel = document.querySelector('[class*=deckTravel]');
          const start = runway.getBoundingClientRect().top + scrollY - parseFloat(getComputedStyle(pin).top);
          return start + travel.offsetHeight * f;
        }""",
        fraction,
    )


def scroll_to(page: Page, fraction: float) -> dict:
    # Instant jump: the site uses smooth scrolling, and a glide still under
    # way would be measured mid-flight (WebKit glides slowly enough to fail)
    page.evaluate("(y) => scrollTo({ top: y, behavior: 'instant' })", runway_point(page, fraction))
    # The deck updates on the next animation frame after a scroll event
    page.evaluate("() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))")
    return page.evaluate(GEOMETRY)


@pytest.fixture
def home(page: Page) -> Page:
    page.goto("/")
    page.wait_for_load_state("load")
    return page


def companies(page: Page) -> list[str]:
    return [t.split(" ·")[0] for t in page.locator("#career article h3 + p").all_inner_texts()]


def test_current_role_is_the_top_card(home: Page):
    assert companies(home) == ROLES_NEWEST_FIRST
    top = home.locator("#career article").first
    expect(top.get_by_text("Current", exact=True)).to_be_visible()
    expect(top.get_by_role("heading", name="QA Engineer")).to_be_visible()


def test_heading_pins_just_below_the_nav_through_the_whole_peel(home: Page):
    for f in (0.0, 0.25, 0.5, 0.75, 1.0):
        g = scroll_to(home, f)
        gap = g["heading"] - g["nav"]
        assert 8 <= gap <= 32, f"at {f:.0%} the heading sits {gap:.0f}px below the nav"


def test_cards_peel_away_one_at_a_time(home: Page):
    # Sub-pixel scroll positions leave opacities a hair off whole numbers
    close = lambda values: pytest.approx(values, abs=0.02)  # noqa: E731

    g = scroll_to(home, 0.0)
    assert g["activeDot"] == 0 and g["opacity"] == close([1, 1, 1])

    g = scroll_to(home, 0.5)  # first card fully gone, Virtuals on top
    assert g["activeDot"] == 1 and g["opacity"] == close([0, 1, 1])

    g = scroll_to(home, 1.0)  # Hiredly, the last card, stays
    assert g["activeDot"] == 2 and g["opacity"] == close([0, 0, 1])


def test_projects_stay_in_view_below_the_deck(home: Page):
    for f in (0.0, 0.5, 1.0):
        g = scroll_to(home, f)
        # On most iPhones the deck itself fills the screen: that's no gap either
        filled = g["belowTop"] < g["viewport"] or g["lastCard"] > g["viewport"] - 40
        assert filled, f"empty gap below the deck at {f:.0%}"


def test_page_scrolls_on_once_the_last_card_is_reached(home: Page):
    pinned = scroll_to(home, 1.0)
    after = scroll_to(home, 1.3)
    assert after["heading"] < pinned["heading"] - 50
    # Everything moves together: no jump between the deck and the section below
    moved_heading = pinned["heading"] - after["heading"]
    moved_below = pinned["belowTop"] - after["belowTop"]
    assert abs(moved_heading - moved_below) <= 2


def test_peeled_cards_do_not_block_clicks(home: Page):
    scroll_to(home, 1.0)
    events = home.locator("#career article").evaluate_all(
        "els => els.map(e => getComputedStyle(e).pointerEvents)"
    )
    assert events == ["none", "none", "auto"]


def test_reduced_motion_gets_a_plain_newest_first_list(browser: Browser, browser_context_args):
    context = browser.new_context(**browser_context_args, reduced_motion="reduce")
    install_stubs(context)
    page = context.new_page()
    page.goto("/")
    expect(page.locator("[class*=deckPin]")).to_have_count(0)
    expect(page.locator("[class*=chapterList] article")).to_have_count(len(ROLES_NEWEST_FIRST))
    assert companies(page) == ROLES_NEWEST_FIRST
    context.close()
