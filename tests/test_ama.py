import base64
import io
import re

import pytest
from PIL import Image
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


@pytest.mark.once
def test_long_answer_opens_and_closes(page: Page):
    page.goto("/ama")
    answer = page.locator("[class*=answeredCard] [class*=answeredAnswer]")
    clipped = "e => e.scrollHeight > e.clientHeight + 1"
    assert answer.evaluate(clipped)
    page.get_by_role("button", name="read full answer").click()
    assert not answer.evaluate(clipped)
    page.get_by_role("button", name="show less").click()
    assert answer.evaluate(clipped)


# Stands in for the phone's share menu and the clipboard, and keeps the picture
CATCH_STICKER = """(phone) => {
  const keep = async (blob) => {
    const bytes = new Uint8Array(await blob.arrayBuffer());
    window.sticker = btoa(Array.from(bytes, (b) => String.fromCharCode(b)).join(""));
  };
  const swap = (target, name, value) => Object.defineProperty(target, name, { value, configurable: true });
  swap(navigator, "canShare", () => phone);
  swap(navigator, "share", ({ files }) => keep(files[0]));
  swap(navigator, "clipboard", { write: async ([item]) => keep(await item.getType("image/png")) });
}"""


def test_share_sticker_makes_a_complete_picture(page: Page):
    phone = page.viewport_size["width"] < 680
    page.goto("/ama")
    page.evaluate(CATCH_STICKER, phone)
    page.get_by_role("button", name="Share as sticker").first.click()
    page.wait_for_function("() => window.sticker")
    picture = Image.open(io.BytesIO(base64.b64decode(page.evaluate("sticker")))).convert("RGBA")
    spot = page.evaluate("""() => {
      const card = document.querySelector("[class*=stickerStage] > div").getBoundingClientRect();
      const face = document.querySelector("[class*=stickerAvatar]").getBoundingClientRect();
      return { width: card.width, box: [face.left - card.left, face.top - card.top, face.right - card.left, face.bottom - card.top] };
    }""")
    scale = picture.width / spot["width"]
    assert picture.getpixel((0, 0))[3] == 0, "the corners should be see-through"
    # Safari can leave photos out of pictures made this way
    face = picture.crop([round(v * scale) for v in spot["box"]])
    assert len(face.convert("RGB").getcolors(1 << 24)) > 500, "the photo is missing"
    if not phone:
        expect(page.get_by_text("Sticker copied")).to_be_visible()
