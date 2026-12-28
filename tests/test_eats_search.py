"""The search on /eats, over a small made-up set of reviews (see conftest)."""

import re

import pytest
from playwright.sync_api import Page, expect

from conftest import POSTS

CARDS = "section a[href*='instagram.com/']"


@pytest.fixture
def eats(page: Page) -> Page:
    page.goto("/eats")
    expect(page.locator(CARDS)).to_have_count(len(POSTS))
    return page


def box(page: Page):
    return page.get_by_role("textbox", name="Search all reviews")


def button(page: Page, name: str):
    return page.get_by_role("button", name=name, exact=True)


@pytest.mark.once
@pytest.mark.parametrize(
    "query, found",
    [
        ("nasi lemak", ["Nasi lemak"]),
        ("tosai", ["Vegetarian"]),
        ("thosai cafe", ["Vegetarian"]),
        ("pj", ["Nasi lemak"]),
        # The one that only mentions a burger is newest, and still comes last
        ("burger", ["Smash burger", "Burger lunch", "Ramen"]),
        ("halal", ["Burger lunch"]),
        ("non halal", ["Smash burger"]),
        ("muslim friendly", ["Nasi lemak"]),
    ],
)
def test_search_finds_the_right_reviews_in_order(eats: Page, query: str, found: list[str]):
    box(eats).fill(query)
    expect(eats.locator(CARDS)).to_have_text([re.compile(f"^{start}") for start in found])
    expect(eats.get_by_role("status")).to_contain_text(f"for {query}")


def test_a_typo_is_corrected_and_says_so(eats: Page):
    box(eats).fill("nasi lemmak")
    expect(eats.get_by_role("status")).to_have_text("1 review for nasi lemak (nothing for nasi lemmak)")


def test_label_buttons_narrow_down_and_let_go(eats: Page):
    cards, note = eats.locator(CARDS), eats.get_by_text("Check with the shop")
    button(eats, "burger").click()
    expect(cards).to_have_count(3)
    expect(note).to_be_hidden()
    button(eats, "halal").click()
    expect(button(eats, "halal")).to_have_attribute("aria-pressed", "true")
    expect(cards).to_have_text([re.compile("^Burger lunch")])
    expect(note).to_be_visible()
    button(eats, "halal").click()
    expect(cards).to_have_count(3)


def test_no_match_says_so_and_clearing_brings_the_latest_back(eats: Page):
    box(eats).fill("xyzzy")
    expect(eats.get_by_role("status")).to_have_text("nothing for xyzzy yet")
    expect(eats.locator(CARDS)).to_have_count(0)
    button(eats, "Clear search").click()
    expect(eats.locator(CARDS)).to_have_count(len(POSTS))
    expect(box(eats)).to_be_focused()


def test_long_results_come_two_dozen_at_a_time(eats: Page):
    box(eats).fill("laksa")
    expect(eats.locator(CARDS)).to_have_count(24)
    button(eats, "Show more").click()
    expect(eats.locator(CARDS)).to_have_count(30)
    expect(button(eats, "Show more")).to_be_hidden()


def test_a_search_can_be_shared(eats: Page):
    box(eats).fill("nasi lemak")
    expect(eats).to_have_url(re.compile(r"/eats\?search=nasi%20lemak$"))
    eats.reload()
    expect(box(eats)).to_have_value("nasi lemak")
    expect(eats.locator(CARDS)).to_have_count(1)


def test_old_reviews_only_load_once_someone_searches(page: Page):
    asked: list[str] = []
    page.on("request", lambda r: "?year=" in r.url and asked.append(r.url[-4:]))
    page.goto("/eats")
    page.wait_for_load_state("networkidle")
    assert asked == []
    box(page).fill("burger")
    expect(page.locator(CARDS)).to_have_count(3)
    assert "2018" in asked and len(asked) == len(set(asked))


def test_search_says_when_instagram_is_down(page: Page):
    page.route(re.compile(r"/api/eats\?year="), lambda route: route.fulfill(status=500, body="down"))
    page.goto("/eats")
    box(page).fill("burger")
    expect(page.get_by_role("status")).to_have_text("couldn't load the reviews")
    expect(page.get_by_text("Try again in a few minutes")).to_be_visible()


def test_search_says_when_some_years_are_missing(page: Page):
    page.route(re.compile(r"/api/eats\?year=2024"), lambda route: route.fulfill(status=500, body="down"))
    page.goto("/eats")
    box(page).fill("burger")
    expect(page.get_by_role("status")).to_contain_text("2 reviews for burger. Some older reviews didn't load")
