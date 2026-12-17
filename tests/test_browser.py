import os
from datetime import datetime, time, timedelta
from pathlib import Path
import socket
from threading import Thread
from time import monotonic, sleep
from urllib.parse import parse_qs, urlsplit

import pytest
import uvicorn
from playwright.sync_api import Error, expect, sync_playwright

from app.config import Settings
from app.content import SERVICES
from app.main import create_app, migrate
from app.presentation import PAGES
from app.schemas.appointment import CLINIC_TIMEZONE, clinic_today
from tests.conftest import PASSWORD, USERNAME, add_admin

@pytest.fixture(scope="module")
def browser_site(tmp_path_factory):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        origin = f"http://127.0.0.1:{port}"
        database = tmp_path_factory.mktemp("browser") / "test.sqlite3"
        app = create_app(Settings(base_url=origin, database_url=f"sqlite:///{database}"))
        migrate(app.state.engine)
        add_admin(app)
        server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_level="error", ws="none"))
        thread = Thread(target=server.run, kwargs={"sockets":[listener]}, daemon=True)
        thread.start()
        end = monotonic() + 7
        while not server.started and monotonic() < end:
            sleep(.05)
        assert server.started, "The test server did not start"
        try:
            yield origin
        finally:
            server.should_exit = True
            thread.join(7)

@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as play:
        channel = os.environ.get("JISHNU_BROWSER_CHANNEL")
        try:
            instance = play.chromium.launch(channel=channel) if channel else play.chromium.launch()
        except Error as exc:
            if "Executable doesn't exist" in str(exc) or "distribution" in str(exc):
                pytest.skip("Install a Playwright Chromium browser or set JISHNU_BROWSER_CHANNEL=chrome")
            raise
        yield instance
        instance.close()

def monitor(page):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
    page.on("response", lambda response: errors.append(f"{response.status} {response.url}") if
            response.status >= 400 and "/static/" in response.url else None)
    return errors

def test_home_intro_reveals_homepage_once_per_tab(browser, browser_site):
    page = browser.new_page(reduced_motion="no-preference")
    errors = monitor(page)
    try:
        page.goto(browser_site, wait_until="commit")
        intro = page.get_by_role("dialog", name="Welcome to Jishnu Health Centre")
        expect(intro).to_be_visible()
        expect(intro).to_have_css("animation-duration", "2s")
        expect(intro).to_be_hidden(timeout=3500)
        expect(page.get_by_role("heading", level=1)).to_be_visible()

        page.reload(wait_until="domcontentloaded")
        expect(intro).to_be_hidden()
        assert not errors
    finally:
        page.close()

def test_home_intro_can_be_skipped_with_keyboard(browser, browser_site):
    page = browser.new_page(reduced_motion="no-preference")
    try:
        page.goto(browser_site, wait_until="commit")
        expect(page.get_by_role("button", name="Skip intro")).to_be_focused()
        page.keyboard.press("Escape")
        expect(page.locator("[data-home-intro]")).to_be_hidden()
        expect(page.locator("main")).to_be_focused()
    finally:
        page.close()

@pytest.mark.parametrize("width,height", [(320,740),(375,812),(390,844),(425,932),(768,1024),(1024,768),(1440,900),(1920,1080),(2560,1440)])
def test_home_at_viewports(browser, browser_site, width, height):
    page = browser.new_page(viewport={"width":width,"height":height}, reduced_motion="reduce")
    errors = monitor(page)
    assert page.goto(browser_site).status == 200
    expect(page.get_by_role("heading", level=1)).to_have_text("Comprehensive Healthcare for You and Your Family")
    page.locator(".hero-frame img").wait_for()
    page.wait_for_function("() => document.querySelector('.hero-frame img').naturalWidth > 0")
    page.evaluate("document.fonts.ready")
    assert page.evaluate("document.documentElement.scrollWidth") <= width, f"Horizontal overflow at {width}"
    for locator in (".hero-copy",".hero-frame",".access-grid"):
        box = page.locator(locator).bounding_box()
        assert box and box["x"] >= 0 and box["x"] + box["width"] <= width + 1
    if width in {390,768,1440,1920}:
        target = os.environ.get("JISHNU_SCREENSHOT_DIR")
        if target:
            Path(target).mkdir(parents=True, exist_ok=True)
            page.screenshot(path=f"{target}/home-{width}.png")
    for path in ("/doctor", "/services", "/medical-certificates"):
        assert page.goto(browser_site + path).status == 200
        page.evaluate("document.fonts.ready")
        assert page.evaluate("document.documentElement.scrollWidth") <= width, (path, width)
        expect(page.get_by_role("heading", level=1)).to_be_visible()
        if width == 1024:
            brand = page.locator(".nav-shell > .brand-logo").bounding_box()
            nav = page.locator(".main-nav").bounding_box()
            appointment = page.locator(".nav-appointment").bounding_box()
            assert brand["x"] + brand["width"] <= nav["x"]
            assert nav["x"] + nav["width"] <= appointment["x"]
    assert not errors
    page.close()

def test_public_links_and_images(browser, browser_site):
    page = browser.new_page(viewport={"width":390,"height":844}, reduced_motion="reduce")
    errors = monitor(page)
    expected = {*PAGES, *(f'/services/{s["slug"]}' for s in SERVICES)}
    seen = set()
    for path in sorted(expected):
        assert page.goto(browser_site + path).status == 200
        assert page.evaluate("document.documentElement.scrollWidth") <= 390, path
        broken = page.evaluate("""async () => {
            const images = [...document.images].filter(img => img.hasAttribute('src'));
            images.forEach(img => { img.loading = 'eager'; });
            await Promise.allSettled(images.map(img => img.decode()));
            return images.filter(img => !img.naturalWidth).map(img => img.currentSrc);
        }""")
        assert not broken, (path, broken)
        for link in page.locator("a[href]").evaluate_all("links => links.map(link => link.href)"):
            url = urlsplit(link)
            if link.startswith(browser_site):
                if url.path.startswith("/static/"):
                    expect(page.locator(f'a[href="{url.path}"]').first).to_be_attached()
                else:
                    assert url.path in expected
                    seen.add(url.path)
                    if url.path == path and url.fragment:
                        assert page.locator(f"#{url.fragment}").count()
            elif url.scheme == "tel":
                assert url.path == "+919884239777"
            else:
                assert url.netloc in {"www.google.com","www.spironova-ai.com","wa.me"}
                if url.netloc == "wa.me":
                    assert url.path == "/919884239777"
    assert expected == seen
    assert not errors
    page.close()

def test_navigation_gallery_and_accordion(browser, browser_site):
    desktop = browser.new_page(viewport={"width":1440,"height":900})
    errors = monitor(desktop)
    desktop.goto(browser_site)
    desktop.locator(".services-menu > summary").click()
    expect(desktop.locator(".services-dropdown")).to_be_visible()
    desktop.keyboard.press("Escape")
    expect(desktop.locator(".services-dropdown")).to_be_hidden()
    desktop.locator(".services-menu > summary").click()
    desktop.locator(".services-dropdown").get_by_role("link", name="Ultrasound Scan").click()
    expect(desktop).to_have_url(browser_site+"/services/ultrasound")
    desktop.goto(browser_site+"/gallery")
    desktop.locator("[data-gallery]").first.click()
    expect(desktop.get_by_role("dialog")).to_be_visible()
    desktop.keyboard.press("ArrowRight")
    expect(desktop.locator("[data-caption-text]")).to_contain_text("2 / 5")
    desktop.get_by_role("button", name="Previous image").click()
    expect(desktop.locator("[data-caption-text]")).to_contain_text("1 / 5")
    desktop.keyboard.press("Escape")
    expect(desktop.get_by_role("dialog")).to_be_hidden()
    assert not errors
    desktop.close()

    mobile = browser.new_page(viewport={"width":390,"height":844}, has_touch=True, is_mobile=True)
    errors = monitor(mobile)
    mobile.goto(browser_site)
    mobile.locator(".mobile-nav summary").click()
    mobile.locator(".mobile-nav nav").get_by_role("link", name="About Us").click()
    expect(mobile).to_have_url(browser_site+"/about")
    mobile.locator(".mobile-nav summary").click()
    mobile.locator(".mobile-nav nav").get_by_role("link", name="Medical Certificates").click()
    expect(mobile).to_have_url(browser_site+"/medical-certificates")
    expect(mobile.locator(".features article")).to_have_count(6)
    assert "medical certificate examination" in parse_qs(urlsplit(
        mobile.get_by_role("link", name="WhatsApp Enquiry", exact=True).get_attribute("href"),
    ).query)["text"][0]
    mobile.goto(browser_site+"/patient-information")
    question = mobile.get_by_text("What are the clinic’s opening hours?", exact=True)
    question.click()
    expect(question.locator("../..")).to_have_attribute("open","")
    expect(question.locator("../..").get_by_text("Open 24 Hours · Monday to Sunday", exact=True)).to_be_visible()
    assert mobile.locator(".mobile-actions a").count() == 3
    assert not errors
    mobile.close()

def test_no_javascript_appointment_and_staff(browser, browser_site):
    page = browser.new_page(java_script_enabled=False, viewport={"width":390,"height":844})
    page.goto(browser_site)
    expect(page.get_by_role("heading", name="Comprehensive Healthcare for You and Your Family")).to_be_visible()
    page.goto(browser_site + "/appointment?service=ultrasound")
    expect(page.get_by_text("Demonstration mode")).to_be_visible()
    expect(page.get_by_label("Patient full name")).to_have_value("Demo Patient")
    page.get_by_label("Service required").select_option("ultrasound")
    page.get_by_label("Preferred date").fill(clinic_today().isoformat())
    page.get_by_label("I agree to the clinic", exact=False).check()
    page.get_by_role("button", name="Send Appointment Request").click()
    expect(page.get_by_role("heading", name="Request received")).to_be_visible()
    reference = page.locator(".reference strong").inner_text()
    page.goto(browser_site+"/admin")
    page.get_by_label("Username").fill(USERNAME)
    page.get_by_label("Password").fill(PASSWORD)
    page.get_by_role("button", name="Sign in").click()
    row = page.get_by_role("row").filter(has_text=reference)
    expect(row).to_be_visible()
    row.get_by_label(f"Status for {reference}").select_option("confirmed")
    row.get_by_role("button", name="Save").click()
    expect(row.locator(".status-chip")).to_have_text("Confirmed")
    row.get_by_role("link", name="Edit details").click()
    page.get_by_label("Preferred session").select_option("evening")
    page.get_by_role("button", name="Save Changes").click()
    expect(row).to_contain_text("Evening preference")
    page.get_by_role("button", name="Sign out").click()
    expect(page).to_have_url(browser_site+"/admin/login")
    page.close()

@pytest.mark.parametrize("javascript", [True, False])
def test_whatsapp_handoff_and_consultation_dropdown(browser, browser_site, javascript):
    page = browser.new_page(java_script_enabled=javascript, viewport={"width":390,"height":844})
    draft_urls = []

    def capture_handoff(route):
        # Exercise the real form handler without following its external redirect.
        response = route.fetch(max_redirects=0)
        if response.status == 303:
            draft_urls.append(response.headers["location"])
            route.fulfill(status=200, body="WhatsApp handoff captured")
        else:
            route.fulfill(response=response)

    page.route("**/appointment/whatsapp", capture_handoff)
    errors = monitor(page)
    today = clinic_today()
    page.clock.set_fixed_time(datetime.combine(today, time(12, 1), tzinfo=CLINIC_TIMEZONE))
    page.goto(browser_site + "/appointment")
    page.get_by_label("Patient Full Name").fill("Browser Test")
    page.get_by_label("Mobile Number").fill("9000000001")
    date = page.get_by_label("Preferred Consultation Date")
    time_menu = page.get_by_label("Preferred Consultation Time", exact=False)
    if javascript:
        date.fill(today.isoformat())
        assert time_menu.locator("option[value='00:00']").count() == 0
    date.fill((today + timedelta(days=1)).isoformat())
    assert time_menu.locator("option").count() == 97
    time_menu.select_option("00:00")
    page.get_by_label("I agree to share these details", exact=False).check()
    page.get_by_role("button", name="Continue to WhatsApp").click()
    expect(page.get_by_text("WhatsApp handoff captured")).to_be_visible()
    assert len(draft_urls) == 1
    url = urlsplit(draft_urls[0])
    assert url.netloc == "wa.me" and url.path == "/919884239777"
    text = parse_qs(url.query)["text"][0]
    assert "Browser Test" in text and "12:00 AM" in text
    assert not errors
    page.close()
