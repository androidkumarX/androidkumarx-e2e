import json
import re
from urllib.parse import urlparse

import pytest
from playwright.sync_api import Page

from conftest import ROUTES

pytestmark = pytest.mark.once

OG_IMAGE = re.compile(r"^https://androidkumarx\.com/og/[a-z]+\.jpg$")


@pytest.mark.parametrize("path", [p for p, _ in ROUTES])
def test_canonical_url_and_working_preview_image(page: Page, path):
    page.goto(path)
    canonical = page.locator('link[rel="canonical"]').get_attribute("href")
    assert canonical == "https://androidkumarx.com" + ("" if path == "/" else path)

    og = page.locator('meta[property="og:image"]').get_attribute("content")
    assert og and OG_IMAGE.match(og)
    # Fetch the local copy of the same file: a real JPEG, under
    # WhatsApp's ~300KB preview cutoff
    img = page.request.get(urlparse(og).path)
    assert img.status == 200
    assert img.headers["content-type"] == "image/jpeg"
    assert len(img.body()) < 300_000


def test_json_ld_parses_and_ama_lists_its_answers(page: Page):
    page.goto("/ama")
    blocks = [
        json.loads(text)
        for text in page.locator('script[type="application/ld+json"]').all_text_contents()
    ]
    assert any(
        node.get("@type") == "Person" for b in blocks for node in b.get("@graph", [])
    )
    faq = next(b for b in blocks if b.get("@type") == "FAQPage")
    assert faq["mainEntity"]


def test_sitemap_lists_real_pages_and_leaves_out_an_empty_blog(page: Page):
    xml = page.request.get("/sitemap.xml").text()
    assert "<loc>https://androidkumarx.com/eats</loc>" in xml
    page.goto("/blog")
    blog_is_empty = page.get_by_text("Nothing published yet").is_visible()
    assert ("/blog</loc>" in xml) == (not blog_is_empty)
