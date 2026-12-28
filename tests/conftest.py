"""Shared fixtures: which site to test, desktop + phone runs, and stubs.

By default the tests visit https://androidkumarx.com. With SITE_DIR set to a
built copy of the site, they serve and test that instead, the way Cloudflare
would (clean URLs, 404.html for unknown paths). The site's own CI does this
before every deploy.
"""

import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
from playwright.sync_api import BrowserContext, Page

ROOT = Path(__file__).resolve().parent.parent
LIVE = "https://androidkumarx.com"

ROUTES = [
    ("/", re.compile("Saachin here")),
    ("/about", re.compile("Saachin VK")),
    ("/eats", re.compile("SVK Eats")),
    ("/projects", re.compile("Projects")),
    ("/blog", re.compile("Blog")),
    ("/ama", re.compile("Got a question")),
]

# What the Worker's /api/eats returns: 12 posts, newest first, photos on
# Instagram's CDN
POSTS = [
    {
        "id": str(i),
        "permalink": f"https://www.instagram.com/p/post{i}/",
        "caption": f"Food review number {i}",
        "image": f"https://scontent.cdninstagram.com/v/{i}.jpg?oe=1",
        "timestamp": f"2026-12-{20 - i:02d}T12:00:00+0000",
    }
    for i in range(12)
]

# What /api/eats?year= returns: the search on /eats loads every year this way
ARCHIVE = [
    ("2026-05-01", "Smash burger night in Bangsar (NON-HALAL)", ""),
    ("2025-04-01", "Nasi lemak breakfast in Petaling Jaya [Muslim-friendly]", "#nasilemak"),
    ("2024-03-01", "Burger lunch in Shah Alam (HALAL)", ""),
    ("2023-02-01", "Vegetarian dinner @thosaicafe, best thosai around", ""),
    # Only mentions a burger, and the shop itself has no label
    ("2026-06-01", "Ramen in Sunway. " + "The broth was rich and the noodles had bite. " * 4
     + "A burger for my halal mates next time.", ""),
    *((f"2022-01-{day:02d}", f"Laksa number {day} in Penang", "") for day in range(1, 31)),
]


def year_of_posts(year: str) -> list[dict]:
    return [
        {
            "id": f"a{i}",
            "permalink": f"https://www.instagram.com/p/old{i}/",
            "caption": caption,
            "tags": tags,
            "image": f"https://scontent.cdninstagram.com/v/old{i}.jpg?oe=1",
            "timestamp": f"{date}T12:00:00+0000",
        }
        for i, (date, caption, tags) in enumerate(ARCHIVE)
        if date.startswith(year)
    ]


# 1x1 PNG standing in for third-party images
PIXEL = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010804000000b51c0c02"
    "0000000b4944415478da63fcff1f0003030200efa2a75b0000000049454e44ae426082"
)


def _wait_for_port(port: int, timeout: float = 20) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return
        time.sleep(0.2)
    raise RuntimeError(f"serve did not start on port {port}")


# Playwright's WebKit on Windows skips links when Tab is pressed, and has no
# other key that reaches them
NEEDS_TAB_TO_REACH_LINKS = {"test_tab_walks_the_nav_in_order", "test_every_stop_is_visible_and_none_is_a_trap"}


def pytest_collection_modifyitems(config, items):
    """Leaves out combinations that make no sense, so they are never counted."""
    keep, drop = [], []
    for item in items:
        params = item.callspec.params if hasattr(item, "callspec") else {}
        browser, screen = params.get("browser_name", "chromium"), params.get("browser_context_args", "desktop")
        pointless = (
            # Playwright's Firefox has no phone mode
            (browser == "firefox" and screen == "mobile")
            or ((item.get_closest_marker("looks") or item.get_closest_marker("chromium")) and browser != "chromium")
            or (item.get_closest_marker("once") and (browser, screen) != ("chromium", "desktop"))
            or (sys.platform == "win32" and browser == "webkit" and item.originalname in NEEDS_TAB_TO_REACH_LINKS)
        )
        (drop if pointless else keep).append(item)
    config.hook.pytest_deselected(items=drop)
    items[:] = keep


@pytest.fixture(scope="session")
def base_url():
    """The live site, or one `serve` of SITE_DIR per xdist worker."""
    site = os.environ.get("SITE_DIR")
    if not site:
        yield LIVE
        return
    if not (Path(site) / "index.html").exists():
        pytest.exit(f"no index.html in SITE_DIR ({site}): build the site first")
    worker = os.environ.get("PYTEST_XDIST_WORKER", "gw0")
    port = 4173 + int(worker.removeprefix("gw"))
    server = subprocess.Popen(
        ["node", ROOT / "node_modules/serve/build/main.js", site, "-l", str(port), "--no-port-switching"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        _wait_for_port(port)
        yield f"http://localhost:{port}"
    finally:
        server.terminate()
        server.wait()


@pytest.fixture(scope="session", params=["desktop", "mobile"])
def browser_context_args(browser_context_args, playwright, browser_name, request):
    """Every test runs twice: a desktop window and a phone (an iPhone in
    WebKit, a Pixel in Chromium)."""
    if request.param == "desktop":
        return {**browser_context_args, "viewport": {"width": 1280, "height": 720}}
    device = dict(playwright.devices["iPhone 15" if browser_name == "webkit" else "Pixel 7"])
    device.pop("default_browser_type", None)
    return {**browser_context_args, **device}


def install_stubs(target: Page | BrowserContext) -> None:
    """Same answers every time: Spotify, the Instagram feed and its photos are
    faked, whichever site is being tested."""
    # Whatever version of the site this is, a test question must never reach
    # the real Google Form
    target.route(re.compile(r"docs\.google\.com|forms\.gle"), lambda route: route.abort())
    target.route("**/api/ama", lambda route: route.abort())
    target.route("**/api/now-playing", lambda route: route.fulfill(json={"isPlaying": False}))
    target.route("**/api/eats", lambda route: route.fulfill(json={"posts": POSTS}))
    target.route(
        re.compile(r"/api/eats\?year="),
        lambda route: route.fulfill(json={"posts": year_of_posts(route.request.url[-4:])}),
    )
    target.route(
        re.compile(r"cdninstagram\.com|fbcdn\.net"),
        lambda route: route.fulfill(content_type="image/png", body=PIXEL),
    )


# The pages arrive as finished HTML, and React takes them over a moment later.
# On a slow computer a test can click or type before that, and nothing
# happens. Ready = React's own tree has no part left that it hasn't taken over
REACT_READY = """() => {
  const key = Object.keys(document).find((k) => k.startsWith('__reactContainer$'));
  const root = key && document[key]?.stateNode?.current;
  if (!root || root.memoizedState.isDehydrated) return false;
  const todo = [root.child];
  while (todo.length) {
    const fiber = todo.pop();
    if (!fiber) continue;
    if (fiber.memoizedState?.dehydrated) return false;
    todo.push(fiber.sibling, fiber.child);
  }
  return true;
}"""


def wait_for_react(page: Page) -> None:
    """Makes every page load in this tab wait until the page really works."""

    def then_wait(load):
        def wrapped(*args, **kwargs):
            response = load(*args, **kwargs)
            page.wait_for_function(REACT_READY)
            return response

        return wrapped

    page.goto = then_wait(page.goto)
    page.reload = then_wait(page.reload)


def collect_errors(page: Page) -> list[str]:
    """Uncaught exceptions plus console errors, minus resource-load noise."""
    errors: list[str] = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.on(
        "console",
        lambda msg: msg.type == "error"
        and not msg.text.startswith("Failed to load resource")
        and errors.append(msg.text),
    )
    return errors


@pytest.fixture
def page(page: Page) -> Page:
    install_stubs(page)
    wait_for_react(page)
    return page


@pytest.fixture
def page_errors(page: Page) -> list[str]:
    return collect_errors(page)
