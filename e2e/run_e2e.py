"""End-to-end browser test of GoldenHour against a running server (default http://127.0.0.1:8000).

Usage: python e2e/run_e2e.py [base_url] [chrome_path]
Needs the demo data loaded and these users:
  admin@goldenhour.local / ChangeMe123!, dispatch@goldenhour.local / Dispatch123!, planner@goldenhour.local / Planner123!
"""
import sys
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
CHROME = sys.argv[2] if len(sys.argv) > 2 else None
OUT = Path(__file__).parent / "screenshots"
OUT.mkdir(exist_ok=True)
results: list[tuple[str, bool, str]] = []
console_errors: list[str] = []


def check(name, fn):
    try:
        fn()
        results.append((name, True, ""))
        print(f"PASS  {name}")
    except Exception as e:  # noqa: BLE001
        results.append((name, False, str(e).splitlines()[0][:300]))
        try:
            page.screenshot(path=OUT / f"FAIL_{len(results):02d}.png")
        except Exception:  # noqa: BLE001
            pass
        print(f"FAIL  {name}: {str(e).splitlines()[0][:300]}")


def login(page, email, pw):
    page.goto(f"{BASE}/login")
    page.get_by_label("Email").fill(email)
    page.get_by_label("Password").fill(pw)
    page.get_by_role("button", name="Sign in").click()


def logout(page):
    page.get_by_role("button", name="Sign out").click()
    expect(page.get_by_role("button", name="Sign in")).to_be_visible()


def map_click(page, map_locator, fx, fy):
    box = map_locator.bounding_box()
    page.mouse.click(box["x"] + box["width"] * fx, box["y"] + box["height"] * fy)


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=CHROME) if CHROME else p.chromium.launch()
    ctx = browser.new_context(viewport={"width": 1440, "height": 900})
    page = ctx.new_page()
    page.on("console", lambda m: m.type == "error" and "tile.openstreetmap" not in m.text
            and "ERR_TUNNEL" not in m.text and "net::" not in m.text
            and "Failed to load resource" not in m.text  # expected 401/422 responses the tests trigger on purpose
            and console_errors.append(m.text))
    page.on("pageerror", lambda e: console_errors.append(f"pageerror: {e}"))
    page.on("dialog", lambda d: d.accept())

    # ---- login
    def t_bad_login():
        login(page, "admin@goldenhour.local", "wrong-password")
        expect(page.get_by_role("alert")).to_contain_text("Incorrect email or password")
    check("Login rejects a wrong password", t_bad_login)

    def t_admin_login():
        login(page, "admin@goldenhour.local", "ChangeMe123!")
        expect(page).to_have_url(f"{BASE}/coverage")
        expect(page.get_by_role("heading", name="Golden-hour coverage")).to_be_visible()
        expect(page.get_by_text("Demo data.")).to_be_visible()
    check("Admin logs in and lands on coverage", t_admin_login)

    # ---- coverage
    def t_coverage():
        expect(page.get_by_text("Highway within 60 min of trauma care")).to_be_visible()
        page.wait_for_function("document.querySelectorAll('.leaflet-overlay-pane canvas').length > 0")
        rows = page.locator(".side-card table tbody tr")
        expect(rows).to_have_count(3)
        page.get_by_role("button", name="By highway").click()
        expect(page.locator(".side-card table tbody tr").first).to_be_visible()
        page.wait_for_timeout(800)
        page.screenshot(path=OUT / "01_coverage.png")
    check("Coverage stats, district table and map render", t_coverage)

    def t_segment_popup():
        page.get_by_role("button", name="By district").click()
        m = page.locator(".leaflet-container").first
        # click the middle of the map repeatedly until a segment popup opens (segments are drawn on canvas)
        for fx, fy in [(0.5, 0.5), (0.48, 0.5), (0.52, 0.5), (0.5, 0.45), (0.5, 0.55), (0.3, 0.48), (0.7, 0.5)]:
            map_click(page, m, fx, fy)
            page.wait_for_timeout(250)
            if page.locator(".leaflet-popup-content").count():
                break
        expect(page.locator(".leaflet-popup-content").first).to_be_visible()
    check("Clicking the map opens a segment or hospital popup", t_segment_popup)

    def t_hide_bands():
        page.keyboard.press("Escape")
        page.locator(".chip-toggle", has_text="≤ 30 min").locator("input").uncheck()
        page.locator(".chip-toggle", has_text="Hospitals").locator("input").uncheck()
        expect(page.locator(".leaflet-marker-icon")).to_have_count(0)
        page.locator(".chip-toggle", has_text="Hospitals").locator("input").check()
        page.locator(".chip-toggle", has_text="≤ 30 min").locator("input").check()
        expect(page.locator(".leaflet-marker-icon").first).to_be_visible()
    check("Band and hospital toggles work", t_hide_bands)

    def t_whatif():
        page.locator(".chip-toggle", has_text="Hospitals").locator("input").uncheck()  # so clicks reach the map
        page.get_by_role("button", name="What-if planner").click()
        expect(page.get_by_text("Click on the map to add a site.")).to_be_visible()
        m = page.locator(".leaflet-container").first
        map_click(page, m, 0.12, 0.5)   # western end of the network (Ghatshil side, a red area)
        map_click(page, m, 0.5, 0.75)   # southern part of the network
        expect(page.locator(".site-list li")).to_have_count(2)
        page.get_by_role("button", name="Compute impact").click()
        expect(page.locator(".whatif-result")).to_contain_text("moves to a better band", timeout=15000)
        page.wait_for_timeout(500)
        page.screenshot(path=OUT / "02_what_if.png")
        page.get_by_role("button", name="Exit planner").click()
        page.locator(".chip-toggle", has_text="Hospitals").locator("input").check()
    check("What-if planner computes improvement for new sites", t_whatif)

    # ---- gaps
    def t_gaps():
        page.get_by_role("link", name="Golden-hour gaps").click()
        rows = page.locator("table tbody tr")
        expect(rows.first).to_be_visible()
        rows.first.click()
        expect(page.locator(".detail")).to_contain_text("beyond the golden hour")
        page.wait_for_timeout(500)
        page.screenshot(path=OUT / "03_gaps.png")
    check("Gaps list ranks stretches and shows details", t_gaps)

    # ---- dispatch
    def t_dispatch_manual():
        page.get_by_role("link", name="Dispatch").click()
        page.get_by_label("Latitude").fill("18.55")
        page.get_by_label("Longitude").fill("70.10")
        page.get_by_text("Critical", exact=True).click()
        page.get_by_role("button", name="Find best hospital").click()
        expect(page.locator(".result-card")).to_have_count(3, timeout=15000)
        expect(page.locator(".result-card").first).to_contain_text("Demo City Trauma Centre")
        expect(page.locator(".results .alert")).to_contain_text("Arvali Sub-District Hospital")
        page.locator(".result-card").nth(1).click()
        expect(page.locator(".result-card").nth(1)).to_have_class("result-card active")
        expect(page.locator(".history li").first).to_contain_text("critical")
        page.wait_for_timeout(500)
        page.screenshot(path=OUT / "04_dispatch.png")
    check("Dispatch from typed coordinates ranks L1 hospitals and explains the nearest", t_dispatch_manual)

    def t_dispatch_gap_by_click():
        m = page.locator(".leaflet-container").first
        page.get_by_label("Latitude").fill("17.76")
        page.get_by_label("Longitude").fill("70.55")
        page.get_by_role("button", name="Find best hospital").click()
        expect(page.locator(".results .alert")).to_contain_text("Golden-hour gap", timeout=15000)
        expect(page.locator(".results .alert")).to_contain_text("Fulgaon Health Centre")
        map_click(page, m, 0.5, 0.5)
        expect(page.get_by_label("Latitude")).not_to_have_value("17.76")
        page.screenshot(path=OUT / "05_dispatch_gap.png")
    check("Dispatch flags a golden-hour gap and map clicks set the location", t_dispatch_gap_by_click)

    def t_dispatch_error():
        page.get_by_label("Latitude").fill("25")
        page.get_by_label("Longitude").fill("60")
        page.get_by_role("button", name="Find best hospital").click()
        expect(page.get_by_role("alert")).to_contain_text("too far from any road")
    check("Dispatch shows a clear error for an off-network point", t_dispatch_error)

    # ---- hospitals
    def t_hospital_crud():
        page.get_by_role("link", name="Hospitals").click()
        expect(page.locator("table tbody tr").first).to_be_visible()
        page.get_by_role("button", name="Add hospital").click()
        dlg = page.get_by_role("dialog")
        dlg.get_by_label("Name").fill("E2E Test Hospital")
        dlg.get_by_role("button", name="Save hospital").click()
        expect(dlg.get_by_role("alert")).to_contain_text("Set the location")
        dlg.get_by_label("Latitude").fill("18.95")
        dlg.get_by_label("Longitude").fill("70.90")
        for cap in ("CT scan", "X-ray", "General surgery", "Neurosurgery"):
            dlg.get_by_label(cap).check()
        dlg.get_by_label("Cashless scheme designated").select_option("yes")
        dlg.get_by_role("button", name="Save hospital").click()
        expect(dlg).to_have_count(0)
        page.get_by_label("Search").fill("E2E Test")
        row = page.locator("table tbody tr", has_text="E2E Test Hospital")
        expect(row).to_contain_text("L1 Trauma")
        expect(row).to_contain_text("Demo North")
        row.get_by_role("button", name="Edit").click()
        page.get_by_role("dialog").get_by_label("CT scan").uncheck()
        page.get_by_role("dialog").get_by_role("button", name="Save hospital").click()
        expect(row).to_contain_text("L2 Emergency")
        row.get_by_role("button", name="Delete").click()
        expect(page.locator("table tbody tr", has_text="E2E Test Hospital")).to_have_count(0)
        page.get_by_label("Search").fill("")
    check("Hospital add (with validation), edit and delete", t_hospital_crud)

    def t_hospital_filter_import():
        page.get_by_label("Level").select_option("L1")
        expect(page.locator(".pager")).to_contain_text("4 hospitals")
        page.get_by_label("Level").select_option("")
        stamp = int(time.time())
        csv = Path("/tmp/e2e_import.csv")
        csv.write_text(f"name,lat,lon,emergency_24x7,has_ct,has_xray,general_surgery,neurosurgery,orthopaedics,"
                       f"scheme_designated,data_confidence\nCSV E2E Clinic {stamp},18.2,70.3,yes,no,no,no,no,no,unknown,low\n"
                       "Broken Row,xx,70.3,yes,no,no,no,no,no,unknown,low\n")
        page.get_by_role("button", name="Import CSV").click()
        page.get_by_label("CSV file").set_input_files(str(csv))
        page.get_by_role("button", name="Upload").click()
        expect(page.get_by_role("dialog")).to_contain_text("1 added, 0 updated, 1 rows skipped")
        expect(page.get_by_role("dialog")).to_contain_text("Line 3")
        page.screenshot(path=OUT / "06_import.png")
        page.locator(".form-actions").get_by_role("button", name="Close").click()
        page.get_by_label("Search").fill(f"CSV E2E Clinic {stamp}")
        row = page.locator("table tbody tr", has_text=f"CSV E2E Clinic {stamp}")
        expect(row).to_contain_text("L3 Stabilise")
        row.get_by_role("button", name="Delete").click()
        expect(page.locator("table tbody tr", has_text=f"CSV E2E Clinic {stamp}")).to_have_count(0)
        page.get_by_label("Search").fill("")
        page.screenshot(path=OUT / "07_hospitals.png")
    check("Hospital filters and CSV import with row errors", t_hospital_filter_import)

    # ---- settings
    def t_settings():
        page.get_by_role("link", name="Settings & runs").click()
        f = page.get_by_label("Speed calibration factor")
        expect(f).to_have_value("1.3")
        f.fill("1.35")
        page.get_by_role("button", name="Save settings").click()
        expect(page.get_by_text("Saved. Dispatch uses the new values")).to_be_visible()
        page.get_by_label("Green threshold (min)").fill("90")
        page.get_by_role("button", name="Save settings").click()
        expect(page.get_by_role("alert")).to_contain_text("green threshold must be below")
        page.get_by_label("Green threshold (min)").fill("30")
        f.fill("1.3")
        page.get_by_role("button", name="Save settings").click()
        expect(page.get_by_text("Saved.")).to_be_visible()
        page.get_by_role("button", name="Run coverage now").click()
        expect(page.locator(".run-btn")).to_contain_text("completed", timeout=30000)
        page.screenshot(path=OUT / "08_settings.png")
    check("Settings save, validation and a coverage run from the UI", t_settings)

    # ---- users
    def t_users():
        page.get_by_role("link", name="Users").click()
        page.get_by_role("button", name="Add user").click()
        dlg = page.get_by_role("dialog")
        dlg.get_by_label("Full name").fill("E2E Person")
        dlg.get_by_label("Email").fill(f"e2e{int(time.time())}@goldenhour.local")
        dlg.get_by_label("Temporary password").fill("TempPass123")
        dlg.get_by_role("button", name="Create user").click()
        row = page.locator("tr", has_text="E2E Person")
        expect(row).to_be_visible()
        row.get_by_role("combobox").select_option("planner")
        row.get_by_role("button", name="Deactivate").click()
        expect(row.get_by_role("button", name="Activate")).to_be_visible()
        row.get_by_role("button", name="Delete").click()
        expect(page.locator("tr", has_text="E2E Person")).to_have_count(0)
        me = page.locator("tr", has_text="admin@goldenhour.local")
        me.get_by_role("combobox").select_option("planner")
        expect(page.get_by_role("alert")).to_contain_text("last active admin")
        page.screenshot(path=OUT / "09_users.png")
    check("User create, role change, deactivate, delete; last admin protected", t_users)

    # ---- roles
    def t_dispatcher_role():
        logout(page)
        login(page, "dispatch@goldenhour.local", "Dispatch123!")
        expect(page).to_have_url(f"{BASE}/dispatch")
        expect(page.get_by_role("link", name="Users")).to_have_count(0)
        expect(page.get_by_role("link", name="Dispatch")).to_be_visible()
        page.goto(f"{BASE}/users")
        expect(page.get_by_text("You do not have access to this page.")).to_be_visible()
        page.goto(f"{BASE}/hospitals")
        expect(page.get_by_role("button", name="Add hospital")).to_have_count(0)
        page.goto(f"{BASE}/coverage")
        expect(page.get_by_role("button", name="What-if planner")).to_have_count(0)
    check("Dispatcher sees dispatch, cannot manage users or hospitals", t_dispatcher_role)

    def t_planner_role():
        logout(page)
        login(page, "planner@goldenhour.local", "Planner123!")
        expect(page).to_have_url(f"{BASE}/coverage")
        expect(page.get_by_role("link", name="Dispatch")).to_have_count(0)
        expect(page.get_by_role("button", name="What-if planner")).to_be_visible()
        page.goto(f"{BASE}/settings")
        expect(page.get_by_label("Speed calibration factor")).to_be_disabled()
    check("Planner sees what-if, no dispatch, read-only settings", t_planner_role)

    def t_session_persists_and_expired_token():
        page.reload()
        expect(page.get_by_role("heading", name="Settings and coverage runs")).to_be_visible()
        page.evaluate("localStorage.setItem('goldenhour.token', 'invalid')")
        page.reload()
        expect(page.get_by_role("button", name="Sign in")).to_be_visible()
    check("Session survives reload; an invalid token sends the user to login", t_session_persists_and_expired_token)

    # ---- mobile
    def t_mobile():
        m = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        mp = m.new_page()
        login(mp, "dispatch@goldenhour.local", "Dispatch123!")
        expect(mp).to_have_url(f"{BASE}/dispatch")
        mp.screenshot(path=OUT / "10_mobile_dispatch.png", full_page=False)
        mp.get_by_role("button", name="Open menu").click()
        mp.get_by_role("link", name="Coverage map").click()
        expect(mp.get_by_text("Highway within 60 min of trauma care")).to_be_visible()
        mp.wait_for_timeout(600)
        mp.screenshot(path=OUT / "11_mobile_coverage.png", full_page=True)
        m.close()
    check("Mobile layout: menu, dispatch and coverage", t_mobile)

    browser.close()

print()
passed = sum(1 for _, ok, _ in results if ok)
print(f"{passed}/{len(results)} checks passed")
if console_errors:
    print("Browser console errors:")
    for e in console_errors:
        print("  ", e[:300])
sys.exit(0 if passed == len(results) and not console_errors else 1)
