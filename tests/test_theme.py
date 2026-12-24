import pytest
from playwright.sync_api import Browser, Page, expect

from conftest import ROUTES, collect_errors, install_stubs


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_first_visit_follows_system_preference(browser: Browser, browser_context_args, scheme):
    context = browser.new_context(**browser_context_args, color_scheme=scheme)
    install_stubs(context)
    page = context.new_page()
    page.goto("/")
    expect(page.locator("html")).to_have_attribute("data-theme", scheme)
    context.close()


def test_toggle_flips_theme_survives_reload_and_repaints_browser_bar(page: Page):
    errors = collect_errors(page)
    page.emulate_media(color_scheme="light")
    page.goto("/about")
    html = page.locator("html")
    bar = page.locator('meta[name="theme-color"]')
    expect(html).to_have_attribute("data-theme", "light")
    light_bar = bar.get_attribute("content")

    page.get_by_role("button", name="Switch to dark mode").click()
    # The page crossfades, which a computer without a graphics card (GitHub's)
    # draws very slowly in WebKit
    expect(html).to_have_attribute("data-theme", "dark", timeout=30_000)
    expect(bar).not_to_have_attribute("content", light_bar or "")

    page.reload()
    expect(html).to_have_attribute("data-theme", "dark")
    expect(page.get_by_role("button", name="Switch to light mode")).to_be_visible()
    assert errors == []


@pytest.mark.parametrize("path", [p for p, _ in ROUTES])
def test_dark_theme_survives_reduced_motion(page: Page, page_errors: list[str], path):
    """Reduced motion must not change the first client render: a hydration
    mismatch makes React redraw the whole page and drop data-theme."""
    page.emulate_media(color_scheme="dark", reduced_motion="reduce")
    page.goto(path)
    page.wait_for_load_state("networkidle")
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    assert page_errors == []
