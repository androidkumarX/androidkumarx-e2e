import re

import pytest
from playwright.sync_api import Page, Request, expect

NAME = "Your name or social handle"
QUESTION = "Your question"


@pytest.fixture
def sent(page: Page) -> list[Request]:
    """Every question is intercepted: none ever reaches the real Sheet."""
    captured: list[Request] = []

    def handle(route):
        captured.append(route.request)
        route.fulfill(json={"ok": True})

    page.route("**/api/ama", handle)
    return captured


@pytest.mark.smoke
def test_enter_submits_name_and_question(page: Page, sent: list[Request]):
    page.goto("/ama")
    page.get_by_label(NAME).fill("playwright")
    page.get_by_label(QUESTION).fill("Does this site test itself?")
    page.get_by_label(NAME).press("Enter")

    expect(page.get_by_text("Question sent! Thanks for asking.")).to_be_visible()
    assert len(sent) == 1
    assert sent[0].method == "POST"
    assert sent[0].post_data_json == {"name": "playwright", "question": "Does this site test itself?"}


@pytest.mark.parametrize("failure", ["refused", "offline"])
def test_a_question_that_is_not_saved_never_says_sent(page: Page, failure):
    page.route(
        "**/api/ama",
        lambda route: route.abort() if failure == "offline" else route.fulfill(status=502, json={"ok": False}),
    )
    page.goto("/ama")
    page.get_by_label(NAME).fill("playwright")
    page.get_by_label(QUESTION).fill("Did this arrive?")
    page.get_by_role("button", name="Submit question").click()

    expect(page.get_by_role("alert").filter(has_text="didn't go through")).to_be_visible()
    expect(page.get_by_text("Question sent!")).to_have_count(0)
    # Nothing typed is lost, and trying again doesn't mean waiting
    expect(page.get_by_label(QUESTION)).to_have_value("Did this arrive?")
    expect(page.get_by_role("button", name="Submit question")).to_be_enabled()


def test_submit_stays_disabled_until_both_fields_are_filled(page: Page):
    page.goto("/ama")
    submit = page.get_by_role("button", name="Submit question")
    expect(submit).to_be_disabled()
    page.get_by_label(QUESTION).fill("Only a question")
    expect(submit).to_be_disabled()
    page.get_by_label(NAME).fill("someone")
    expect(submit).to_be_enabled()


def test_a_filled_honeypot_sends_nothing(page: Page, sent: list[Request]):
    page.goto("/ama")
    page.locator('input[name="website"]').fill("bot", force=True)
    page.get_by_label(NAME).fill("bot")
    page.get_by_label(QUESTION).fill("spam")
    page.get_by_role("button", name="Submit question").click()
    page.wait_for_timeout(300)
    assert sent == []


def test_cooldown_blocks_a_second_question(page: Page, sent: list[Request]):
    page.goto("/ama")
    page.get_by_label(NAME).fill("playwright")
    page.get_by_label(QUESTION).fill("First")
    page.get_by_role("button", name="Submit question").click()
    page.get_by_role("button", name="Ask another").click()
    expect(page.get_by_role("button", name=re.compile(r"^Wait \d+s$"))).to_be_disabled()


def test_question_is_capped_at_500_characters(page: Page):
    page.goto("/ama")
    q = page.get_by_label(QUESTION)
    q.fill("x" * 500)
    q.press("y")
    expect(q).to_have_value("x" * 500)
    expect(page.get_by_text("500/500")).to_be_visible()
