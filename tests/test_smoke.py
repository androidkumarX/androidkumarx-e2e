import re

import pytest
from playwright.sync_api import Page, expect

from conftest import POSTS, ROUTES


@pytest.mark.smoke
@pytest.mark.parametrize(("path", "h1"), ROUTES, ids=[p for p, _ in ROUTES])
def test_page_renders_without_errors(page: Page, page_errors: list[str], path, h1):
    res = page.goto(path)
    assert res and res.status == 200
    expect(page.get_by_role("heading", level=1)).to_contain_text(h1)
    expect(page.locator("nav")).to_be_visible()
    expect(page.locator("footer")).to_be_visible()
    # Let hydration finish before judging
    page.wait_for_load_state("load")
    assert page_errors == []


def test_unknown_paths_get_the_branded_404(page: Page):
    res = page.goto("/definitely-not-a-page")
    assert res and res.status == 404
    expect(page.get_by_role("heading", level=1)).to_have_text("Nothing lives here")
    page.get_by_role("link", name=re.compile("Back home")).click()
    expect(page).to_have_url(re.compile(r"/$"))


@pytest.mark.smoke
def test_nav_links_reach_every_page(page: Page):
    page.goto("/")
    for label, path in [
        ("About", "/about"),
        ("Projects", "/projects"),
        ("SVK Eats", "/eats"),
        ("Blog", "/blog"),
        ("AMA", "/ama"),
    ]:
        page.locator("nav").get_by_role("link", name=label, exact=True).click()
        expect(page).to_have_url(re.compile(f"{path}$"))


def test_eats_grid_links_every_post_to_instagram(page: Page):
    page.goto("/eats")
    cards = page.locator('section a[href*="instagram.com"]')
    expect(cards).to_have_count(len(POSTS))
    hrefs = cards.evaluate_all(
        "els => els.map(e => e.getAttribute('href'))"
    )
    assert hrefs
    assert all(h.startswith("https://www.instagram.com/") for h in hrefs)


def test_homepage_eats_spread_links_to_eats_not_instagram(page: Page):
    page.goto("/")
    cards = page.locator("#eats").get_by_role("link", name="See all posts on SVK Eats")
    expect(cards).to_have_count(3)
    hrefs = cards.evaluate_all("els => els.map(e => e.getAttribute('href'))")
    assert hrefs
    assert set(hrefs) == {"/eats"}


def test_homepage_shows_projects_before_eats(page: Page):
    """Projects on the left and Eats on the right; stacked in that order on a phone."""
    page.goto("/")
    projects = page.locator("#projects").bounding_box()
    eats = page.locator("#eats").bounding_box()
    assert projects and eats
    if (page.viewport_size or {})["width"] > 680:
        assert projects["y"] == eats["y"] and projects["x"] < eats["x"]
    else:
        assert projects["y"] < eats["y"]


def test_nav_highlight_moves_from_projects_to_eats_on_scroll(page: Page):
    page.emulate_media(reduced_motion="reduce")
    page.goto("/")
    page.wait_for_load_state("networkidle")
    # The plain career list replaces the deck just after loading, which moves everything
    expect(page.locator("[class*=chapterList]")).to_be_visible()
    for section, label, offset in [("projects", "Projects", 40), ("eats", "SVK Eats", -40)]:
        # Put the section's middle just below, then just above, the 42% line the nav watches
        page.evaluate(
            """([id, offset]) => {
              const r = document.getElementById(id).getBoundingClientRect();
              scrollBy({ top: (r.top + r.bottom) / 2 - innerHeight * 0.42 - offset, behavior: 'instant' });
            }""",
            [section, offset],
        )
        expect(page.locator("nav [class*=linkActive]")).to_have_attribute("aria-label", label)


def test_projects_page_lists_active_before_past(page: Page):
    page.goto("/projects")
    expect(page.get_by_role("heading", level=2)).to_have_text(["Active", "Past"])
    active = page.get_by_role("region", name="Active")
    expect(active.get_by_role("heading", level=3)).to_have_text(["androidkumarx-e2e"])
    expect(active.get_by_role("link", name="Repository")).to_have_attribute("href", re.compile("/androidkumarx-e2e$"))
    past = page.get_by_role("region", name="Past").locator("article")
    expect(past).to_have_count(4)
    for card in past.all():
        expect(card.get_by_role("link", name="Repository")).to_have_attribute("href", re.compile("github.com/"))
