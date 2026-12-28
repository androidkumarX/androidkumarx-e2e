"""/eats with a faked feed (see conftest), and when Instagram is unavailable."""

import re

import pytest
from playwright.sync_api import Page, expect

from conftest import POSTS

CARDS = "section a[href*='instagram.com/']"


@pytest.fixture
def cards(page: Page):
    page.goto("/eats")
    cards = page.locator(CARDS)
    expect(cards).to_have_count(len(POSTS))
    return cards


def test_every_photo_comes_from_instagram_and_loads(page: Page, cards):
    for i, photo in enumerate(cards.locator("img").all()):
        expect(photo).to_have_attribute("src", POSTS[i]["image"])
        photo.scroll_into_view_if_needed()
        page.wait_for_function("img => img.complete && img.naturalWidth > 0", arg=photo.element_handle())


def test_photos_render_square(cards):
    box = cards.locator("img").first.bounding_box()
    assert box and abs(box["width"] - box["height"]) <= 1


@pytest.mark.once
def test_posts_are_newest_first_with_machine_readable_dates(cards):
    stamps = cards.locator("time").evaluate_all("els => els.map(e => e.getAttribute('datetime'))")
    assert stamps == [p["timestamp"] for p in POSTS]


@pytest.mark.once
def test_first_row_loads_eagerly_and_the_rest_lazily(cards):
    loading = cards.locator("img").evaluate_all("els => els.map(e => e.getAttribute('loading'))")
    assert loading == ["eager"] * 3 + ["lazy"] * (len(POSTS) - 3)


@pytest.mark.once
def test_every_photo_has_alt_text(cards):
    for img in cards.locator("img").all():
        assert (img.get_attribute("alt") or "").strip()


@pytest.mark.once
def test_cards_open_instagram_in_a_new_tab_safely(cards):
    for card in cards.all():
        assert card.get_attribute("target") == "_blank"
        assert "noopener" in (card.get_attribute("rel") or "")


FALLBACK = "[data-eats-fallback]"
DESIGNS = {"terminal", "plate", "frames"}


def feed_down(page: Page, **reply) -> None:
    page.route("**/api/eats", lambda route: route.fulfill(**(reply or {"json": {"posts": []}})))


def design(page: Page, path: str) -> str:
    page.goto(path)
    expect(page.locator(FALLBACK)).to_have_count(1)
    return page.locator(FALLBACK).get_attribute("data-eats-fallback") or ""


@pytest.mark.parametrize("reply", [{"json": {"posts": []}}, {"status": 500, "body": "down"}], ids=["empty", "error"])
def test_unavailable_feed_points_to_instagram(page: Page, page_errors: list[str], reply):
    feed_down(page, **reply)
    for path in ("/eats", "/"):
        design(page, path)
        expect(page.locator(FALLBACK).get_by_role("link", name=re.compile("Instagram"))).to_have_attribute(
            "href", re.compile("instagram.com/droidxeats")
        )
        # Leaving mid-prefetch logs an aborted download, which isn't a fault
        page.wait_for_load_state("networkidle")
    assert page_errors == []


def test_fallback_hides_the_tap_hint_and_duplicate_button(page: Page, cards):
    hint, more = page.get_by_text("Tap any post"), page.get_by_text("More on @droidxeats")
    expect(hint).to_be_visible()
    expect(more).to_be_visible()
    feed_down(page)
    design(page, "/eats")
    expect(hint).to_be_hidden()
    expect(more).to_be_hidden()


@pytest.mark.once
def test_fallback_design_sticks_for_a_visit_and_rotates_on_the_next(page: Page):
    feed_down(page)
    seen = []
    for _ in range(4):
        shown = {design(page, path) for path in ("/eats", "/", "/eats")}
        assert len(shown) == 1, "the design changed mid-visit"
        seen += shown
        page.evaluate("sessionStorage.clear()")  # what closing the tab does
    assert set(seen[:3]) == DESIGNS
    assert seen[3] == seen[0]


def foods(page: Page) -> list[str]:
    return page.locator("[data-food]").evaluate_all("els => els.map(e => e.dataset.food)")


def test_nothing_jumps_when_posts_arrive(page: Page):
    waiting = []
    page.route("**/api/eats", lambda route: waiting.append(route))
    page.goto("/eats")
    line = page.get_by_role("status").filter(has_text="plating the latest eats")
    expect(line).to_be_visible()
    grid = page.locator("[class*=eats_grid]")
    before = grid.bounding_box()
    waiting[0].fulfill(json={"posts": POSTS})
    expect(page.locator(CARDS)).to_have_count(len(POSTS))
    expect(line).to_have_count(0)
    after = grid.bounding_box()
    assert before and after and abs(before["y"] - after["y"]) <= 1


@pytest.mark.once
def test_loading_food_shuffles(page: Page):
    page.route("**/api/eats", lambda route: None)
    page.goto("/eats")
    seen = page.evaluate("""async () => {
      const cards = [...document.querySelectorAll("[data-food]")];
      const seen = cards.map((c) => [c.dataset.food]);
      cards.forEach((c, i) => new MutationObserver(() => seen[i].push(c.dataset.food))
        .observe(c, { attributes: true, attributeFilter: ["data-food"] }));
      while (seen.some((s) => s.length < 5)) await new Promise((r) => setTimeout(r, 50));
      return seen;
    }""")
    assert len(seen) == 12
    for card in seen:
        assert set(card) <= {"bowl", "burger", "coffee"}
        assert all(a != b for a, b in zip(card, card[1:])), "a card kept its drawing"
    # Rows are not copies of each other
    assert any(seen[i] != seen[i + 3] for i in range(9))


@pytest.mark.once
def test_loading_food_stays_still_with_reduced_motion(page: Page):
    page.emulate_media(reduced_motion="reduce")
    page.route("**/api/eats", lambda route: None)
    for path in ("/eats", "/"):
        page.goto(path)
        expect(page.get_by_text("plating the latest eats")).to_be_visible()
        page.wait_for_timeout(300)
        first = foods(page)
        page.wait_for_timeout(1800)
        assert foods(page) == first


@pytest.mark.once
def test_plating_line_is_backspaced_away_once_the_posts_arrive(page: Page):
    waiting = []
    page.route("**/api/eats", lambda route: waiting.append(route))
    page.goto("/eats")
    expect(page.locator("[data-plating]")).to_have_css("opacity", "1")
    page.evaluate("""() => {
      window.steps = [];
      const line = document.querySelector("[data-plating]");
      new MutationObserver(() => steps.push(line.textContent.slice(0, -1)))
        .observe(line, { characterData: true, childList: true, subtree: true });
    }""")
    waiting[0].fulfill(json={"posts": POSTS})
    expect(page.locator(CARDS)).to_have_count(len(POSTS))
    expect(page.locator("[data-plating]")).to_have_count(0)
    text = "$ plating the latest eats"
    steps = list(dict.fromkeys(page.evaluate("steps")))
    assert steps == [text[:n] for n in range(len(text) - 1, -1, -1)]
