"""Run against an isolated local database in both languages."""

import os
import tempfile
import threading
import unittest
import logging
from pathlib import Path

from playwright.sync_api import sync_playwright, expect
from werkzeug.serving import make_server

logging.getLogger("werkzeug").setLevel(logging.ERROR)


class Interface(unittest.TestCase):
    def test_arabic(self):
        self.flow("ar", "rtl")

    def test_english(self):
        self.flow("en", "ltr")

    def flow(self, lang, direction):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        os.environ["AURA_DB"] = str(Path(tmp.name) / "ui.db")
        import app

        app.DB = Path(os.environ["AURA_DB"])
        app.init()
        password = "temporary-test-only"
        result = app.app.test_cli_runner().invoke(
            args=["user", "owner", "admin"], input=(password + "\n") * 2
        )
        self.assertEqual(result.exit_code, 0, result.output)
        server = make_server("127.0.0.1", 0, app.app)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        errors = []
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            p = browser.new_page()
            p.set_default_timeout(4000)
            p.on("pageerror", lambda e: errors.append(str(e)))
            p.on(
                "response",
                lambda r: (
                    errors.append(r.url)
                    if r.status >= 400 and r.status != 422
                    else None
                ),
            )
            loc = p.locator

            def check():
                expect(loc("html")).to_have_attribute("lang", lang)
                expect(loc("body")).to_have_css("direction", direction)
                expect(loc("[role=alert]:visible")).to_have_count(0)

            def names(f, n):
                f.locator("[name=name_ar]").fill("اختبار " + n)
                f.locator("[name=name_en]").fill(n)

            def click(button):
                with p.expect_navigation():
                    button.click()
                check()

            p.goto(f"http://127.0.0.1:{server.server_port}/login")
            click(loc(f'a[href="?lang={lang}"]'))
            loc("[name=username]").fill("owner")
            loc("[name=password]").fill(password)
            click(loc("button"))
            click(loc(f'header a[href="/?lang={lang}"]'))
            ops = loc('a[href^="/operations"]')
            home = loc('a[href^="/?lang="]').first
            click(ops)
            with p.expect_navigation():
                loc(".language").click()
            expect(loc("html")).to_have_attribute(
                "lang", "ar" if lang == "en" else "en"
            )
            click(loc(".language"))
            expect(loc("#supplier,[name=supplier_id],[name=phone]")).to_have_count(0)
            service = loc("#service")
            n = "Cut"
            f = service.locator("form").first
            click(f.locator("a"))
            names(f, n)
            f.locator("[name=unit]").select_option("piece")
            f.locator("[name=price]").fill("14")
            click(f.locator("button"))
            expect(service.locator("tr")).to_contain_text(n)
            click(service.locator('a[href*="edit="]'))
            names(f, n + "2")
            click(f.locator("button"))
            expect(service.locator("tr")).to_contain_text(n + "2")
            click(home)
            f = loc("#item-dialog form")
            p.set_viewport_size({"width": 390, "height": 844})
            self.assertLessEqual(
                p.evaluate("document.documentElement.scrollWidth"), 390
            )
            loc("#add-item").click()
            expect(f).to_be_visible()
            p.keyboard.press("Escape")
            expect(f).not_to_be_visible()
            p.set_viewport_size({"width": 1280, "height": 720})
            loc("#add-item").click()
            click(f.locator("a"))
            loc("#add-item").click()
            names(f, "Oak")
            f.locator("[name=price]").fill("15.25")
            expect(f.locator("[name=supplier_id]")).to_have_count(0)
            f.locator("[name=grain]").check()
            for field in ["length_mm", "width_mm", "thickness_mm"]:
                f.locator("[name=" + field + "]").fill("18")
            codes = {}
            for k in ["unit", "category"]:
                d = loc("dialog#" + k)
                op = loc("[data-open=" + k + "]")
                op.click()
                d.locator("button").last.click()
                op.click()
                names(d, "Piece" if k == "unit" else "Boards")
                d.locator("button").first.click()
                expect(d.locator("[role=alert]")).not_to_be_empty()
                names(d, "Custom" + k)
                d.locator("button").first.click()
                expect(d).not_to_be_visible()
                codes[k] = f.locator("select[name=" + k + "]").input_value()
                expect(f.locator("[name=name_en]")).to_have_value("Oak")
                expect(f.locator("[name=grain]")).to_be_checked()
            click(f.locator("button").last)
            expect(loc("table")).to_contain_text("Customunit")
            loc("#find").fill("oAk")
            expect(loc("#matches")).to_have_text("1")
            loc("#filter-status").select_option("0")
            expect(loc("#empty")).to_be_visible()
            loc("#clear").click()
            expect(loc("#matches")).to_have_text("1")
            for k in codes:
                details = loc("#manage-" + k)
                row = details.locator("form").last
                for action in ["rename", "off", "on", "off"]:
                    details.locator("summary").click()
                    if action == "rename":
                        names(row, "Renamed" + k)
                        click(row.locator("button").first)
                    else:
                        click(row.locator("button").last)
                expect(loc("table")).to_contain_text("Renamed" + k)
            click(ops)
            click(service.locator('a[href*="edit="]'))
            service.locator("[name=price]").fill("16")
            click(service.locator("form button").first)
            click(service.locator('a[href*="history="]'))
            for value in ["14.00", "16.00"]:
                expect(loc("section").last).to_contain_text(value)
            for _ in range(2):
                click(service.locator("tr button"))
            click(home)
            click(loc('table a[href*="edit="]'))
            for k, v in dict(codes, price="15.25", length_mm="18").items():
                expect(f.locator("[name=" + k + "]")).to_have_value(v)
            f.locator("[name=price]").fill("22")
            click(f.locator("button").last)
            click(loc('table a[href*="history="]'))
            for value in ["15.25", "22.00"]:
                expect(loc("section").last).to_contain_text(value)
            for _ in range(2):
                click(loc("table button"))
            loc("#add-item").click()
            names(f, "Birch")
            f.locator("[name=category]").select_option("board")
            f.locator("[name=unit]").select_option("sheet")
            for k, v in dict(
                length_mm=2440, width_mm=1220, thickness_mm=18, price=250
            ).items():
                f.locator("[name=" + k + "]").fill(str(v))
            click(f.locator("button").last)
            click(loc('a[href^="/rules?"]'))
            editor = loc("#editor")
            names(editor, "Carcass")
            editor.locator("[name=cost_cut]").select_option("1")
            editor.locator("[name=kerf]").fill("3")
            editor.locator("select[name=joint]").select_option("between")
            for k, v in dict(
                doors=2,
                gap=2,
                door_thickness=18,
                threshold=1996,
                low=3,
                high=4,
                back_thickness=6,
                back_inset=1,
                corners=2,
                lights=2,
                offset=10,
                width=36,
                height=2000,
                depth=600,
                side=18,
                rail=20,
                edge=1,
                trim=2,
            ).items():
                editor.locator("[name=" + k + "]").fill(str(v))
            editor.locator("[name=side_id]").select_option("2")
            loc("button[value=preview]").click()
            expect(loc("[role=alert]")).to_be_visible()
            expect(editor.locator("[name=height]")).to_have_value("2000")
            editor.locator("[name=width]").fill("1000")
            click(loc("button[value=preview]"))
            expect(loc("#result")).to_contain_text("964.0 × 600.0")
            loc("#tape-details summary").click()
            expect(loc("#tape-details")).to_contain_text("5.1980 × 2 = 10.3960")
            click(loc("button[value=save]"))
            click(loc("button[value=publish]"))
            expect(loc("#cost-total")).to_have_text("362.00")
            expect(loc("#unpriced")).to_be_visible()
            expect(loc("#cost-lines")).to_contain_text("Cut2")
            expect(loc("#result")).to_contain_text("968.0 × 603.0")
            for value in ["1996.0 × 497.0", "1998.0 × 998.0", "Birch"]:
                expect(loc("#result")).to_contain_text(value)
            for k, v in dict(hinges="6", brackets="8", lighting="1888.0").items():
                expect(loc("#" + k + " b")).to_have_text(v)
            click(loc('#designs a[href$="draft=1"]'))
            editor.locator("select[name=joint]").select_option("full")
            click(loc("button[value=save]"))
            expect(loc("#result")).to_contain_text("1000.0 × 600.0")
            click(loc('#designs a[href$="revision=1"]'))
            expect(loc("#result")).to_contain_text("964.0 × 600.0")
            expect(loc("#quote")).to_have_count(0)
            expect(loc("#workshop")).to_have_count(0)
            expect(loc("#price-blocked")).to_be_visible()
            expect(loc("#sale")).to_have_count(0)
            click(loc('a[href^="/rules?"]'))
            names(editor, "Price")
            photo = loc("#quote-photo")
            photo.set_input_files("docs/login.jpg")
            expect(loc("#photo-preview")).to_be_visible()
            loc("[name=remove_photo]").check()
            expect(loc("#photo-preview")).to_be_hidden()
            photo.set_input_files("docs/library-ar360.jpg")
            editor.locator("[name=quote_customer]").fill("Sample Client")
            editor.locator("[name=vat]").fill("14")
            editor.locator("[name=joint]").select_option("between")
            for k, v in dict(
                width=1000,
                height=1000,
                depth=500,
                side=18,
                rail=18,
                edge=0,
                trim=0,
                transport=30,
                expenses=20,
                rate=20,
            ).items():
                editor.locator("[name=" + k + "]").fill(str(v))
            for k in ("side_id", "rail_id"):
                editor.locator("[name=" + k + "]").select_option("2")
            editor.locator("[name=method]").select_option("markup")
            click(loc("button[value=preview]"))
            expect(loc("#sale")).to_have_text("360.00")
            expect(loc("#photo-preview")).to_be_visible()
            editor.locator("[name=method]").select_option("margin")
            click(loc("button[value=save]"))
            click(loc("button[value=publish]"))
            expect(loc("#all-cost")).to_have_text("300.00")
            expect(loc("#profit")).to_have_text("75.00")
            expect(loc("#sale")).to_have_text("375.00")
            expect(loc(".published-photo")).to_be_visible()
            expect(loc("#result")).to_contain_text("427.50")
            for target in ["#order", "#internal"]:
                with p.expect_download() as pdf:
                    loc(target).click()
                assert pdf.value.path().read_bytes().startswith(b"%PDF")
            with p.expect_download() as download:
                loc("#quote").click()
            assert download.value.path().read_bytes().startswith(b"%PDF")
            with p.expect_download() as download:
                loc("#csv").click()
            rows = download.value.path().read_text(encoding="utf-8-sig").splitlines()
            self.assertEqual(len(rows), 5)
            click(loc("#workshop"))
            expect(loc("article")).to_have_count(1)
            expect(loc("svg .blank")).to_have_count(4)
            expect(loc("svg text")).to_have_text(["1", "2", "3", "4"])
            expect(loc("article tr")).to_have_count(5)
            click(loc("nav a").first)
            search = loc("#design-search")
            search.fill("Sample Client D٠٠٠٢")
            expect(loc(".design-row:visible")).to_have_count(2)
            search.fill("missing-client")
            expect(loc("#no-design")).to_be_visible()
            search.fill("")
            click(loc("#copy-current"))
            expect(loc("#copy-notice")).to_be_visible()
            for key in (
                "draft",
                "generation",
                "quote_customer",
                "quote_phone",
                "rate",
                "vat",
                "transport",
                "expenses",
                "name_ar",
                "name_en",
            ):
                expect(editor.locator("[name=" + key + "]")).to_have_value("")
            expect(loc("#photo-preview")).to_be_hidden()
            expect(editor.locator("[name=side_id]")).to_have_value("2")
            editor.locator("[name=name_ar]").fill("دولاب جديد")
            editor.locator("[name=quote_customer]").fill("سارة")
            editor.locator("[name=height]").fill("1100")
            click(loc("button[value=preview]"))
            click(loc("button[value=save]"))
            expect(loc("#design-code")).to_contain_text("سارة")
            expect(loc("#design-code")).to_contain_text("D0003")
            click(loc('.design-row[data-kind=draft][data-id="2"] .copy-design'))
            expect(editor.locator("[name=height]")).to_have_value("1000.0")
            expect(editor.locator("[name=quote_customer]")).to_have_value("")
            click(loc('#designs a[href$="draft=2"]'))
            for k, v in dict(
                bays=2,
                shelves=2,
                drawers=1,
                face_height=180,
                drawer_gap=2,
                box_height=120,
                box_depth=400,
                wall=18,
                floor=18,
                slide=13,
                doors=2,
                door_thickness=18,
                gap=2,
            ).items():
                editor.locator("[name=" + k + "]").fill(str(v))
            for k in [
                "divider",
                "shelf",
                "face",
                "box_side",
                "box_end",
                "bottom",
                "door",
            ]:
                editor.locator("[name=" + k + "_id]").select_option("2")
            click(loc("button[value=save]"))
            expect(loc("#price-blocked")).to_be_visible()
            expect(loc("#slides b")).to_have_text("2")
            expect(loc("#cabinet .divider")).to_have_count(1)
            expect(loc("#cabinet .shelf")).to_have_count(4)
            expect(loc("#cabinet .drawer")).to_have_count(2)
            loc("#pull").check()
            expect(loc(".box-side")).to_have_count(4)
            expect(loc(".bottom")).to_have_count(2)
            if os.getenv("AURA_CAPTURE"):
                loc("#model-stage").screenshot(
                    path=Path(os.environ["AURA_CAPTURE"]) / f"model-{lang}.png"
                )
            loc("#front").click()
            expect(loc("#angle")).to_have_value("0")
            loc("#doors-visible").check()
            expect(loc("#cabinet .door")).to_have_count(2)
            loc("#doors-visible").uncheck()
            loc("#perspective").click()
            expect(loc("#angle")).to_have_value("-26")
            click(loc("button[value=publish]"))
            expect(loc("#cabinet .drawer")).to_have_count(2)
            click(loc("#workshop"))
            expect(loc("svg .blank")).to_have_count(23)
            click(loc("nav a").first)
            click(loc('#designs a[href$="draft=2"]'))
            for k, v in dict(
                bay_1_drawers=0,
                bay_1_shelves=0,
                bay_1_rod=80,
                rod_diameter=25,
                rod_inset=5,
                bay_2_drawers=2,
            ).items():
                editor.locator("[name=" + k + "]").fill(str(v))
            for k, v in dict(
                body_color="walnut", front_color="sage", finish="wood"
            ).items():
                editor.locator("[name=" + k + "]").select_option(v)
            click(loc("button[value=save]"))
            expect(editor.locator("[name=bay_1_drawers]")).to_have_value("0")
            expect(editor.locator("[name=finish]")).to_have_value("wood")
            expect(loc("#bay-summary")).to_contain_text("463.0")
            click(loc("button[value=publish]"))
            expect(loc("#cabinet .rod")).to_have_count(1)
            expect(loc("#cabinet .shelf")).to_have_count(2)
            expect(loc("#cabinet .drawer")).to_have_count(2)
            expect(loc("#cabinet .drawer .surface").first).to_have_css(
                "background-color", "rgb(139, 164, 149)"
            )
            if os.getenv("AURA_CAPTURE"):
                loc("#model-stage").screenshot(
                    path=Path(os.environ["AURA_CAPTURE"]) / f"mixed-{lang}.png"
                )
            click(loc("#workshop"))
            expect(loc("svg .blank")).to_have_count(21)
            click(loc("nav a").first)
            click(loc('#designs a[href$="draft=2"]'))
            loc("#front").click()

            def drag(selector, dx, dy):
                grip = loc(selector).first
                grip.scroll_into_view_if_needed()
                box = grip.bounding_box()
                x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
                p.mouse.move(x, y)
                p.mouse.down()
                p.mouse.move(x + dx, y + dy, steps=5)
                with p.expect_navigation():
                    p.mouse.up()
                check()

            drag(".grip.x", 24, 0)
            first = float(loc("[name=bay_1_width]").input_value())
            second = float(loc("[name=bay_2_width]").input_value())
            self.assertGreater(first, 473)
            self.assertAlmostEqual(first + second, 946)
            drag(".grip.y", 0, 12)
            heights = loc("[name=bay_2_heights]").input_value()
            self.assertEqual(len(heights.split(",")), 2)
            if os.getenv("AURA_CAPTURE"):
                loc("#model-stage").screenshot(
                    path=Path(os.environ["AURA_CAPTURE"]) / f"drag-{lang}.png"
                )
            click(loc("button[value=save]"))
            expect(loc("[name=bay_2_heights]")).to_have_value(heights)
            click(loc("button[value=publish]"))
            expect(loc("#bay-summary")).to_contain_text(str(first))
            loc("#front").click()
            expect(loc(".grip")).to_have_count(0)
            click(loc("#workshop"))
            expect(loc("svg .blank")).to_have_count(21)
            click(loc("nav a").first)
            click(loc('#designs a[href$="draft=2"]'))
            editor.locator("[name=front_mode]").select_option("hinged")
            for k, v in dict(bay_1_door="left", bay_2_door="right").items():
                editor.locator("[name=" + k + "]").select_option(v)
            for k, v in dict(hinge_projection=3, threshold=1200, low=2, high=3).items():
                editor.locator("[name=" + k + "]").fill(str(v))
            loc("button[value=preview]").click()
            expect(loc("#conflict")).to_contain_text("2")
            expect(loc("#sale")).to_have_count(0)
            editor.locator("[name=hinge_projection]").fill("1")
            click(loc("button[value=save]"))
            expect(loc("#leaves tr")).to_have_count(3)
            expect(loc("#hinges b")).to_have_text("4")
            click(loc("button[value=publish]"))
            loc("#doors-visible").check()
            expect(loc("#cabinet .door")).to_have_count(2)
            click(loc('#designs a[href$="draft=2"]'))
            editor.locator("[name=front_mode]").select_option("sliding")
            for k, v in dict(overlap=30, track_deduction=40, track_gap=6).items():
                editor.locator("[name=" + k + "]").fill(str(v))
            click(loc("button[value=save]"))
            expect(loc("#leaves")).to_contain_text("513.0 × 960.0")
            expect(loc("#hinges")).to_have_count(0)
            click(loc("button[value=publish]"))
            loc("#travel").fill("100")
            expect(loc("#cabinet .door")).to_have_count(2)
            expect(loc("#doors-visible")).to_be_checked()
            if os.getenv("AURA_CAPTURE"):
                loc("#model-stage").screenshot(
                    path=Path(os.environ["AURA_CAPTURE"]) / f"sliding-{lang}.png"
                )
            click(loc("#workshop"))
            expect(loc("svg .blank")).to_have_count(21)
            click(loc("nav a").first)
            click(ops)
            expect(loc("[data-pending]")).to_have_count(25)
            loc("#pending-query").fill("Drawer assembly")
            click(loc("[data-pending]:visible a"))
            expect(loc("#basis")).to_have_value("drawers")
            expect(service.locator("[name=price]")).to_have_value("")
            service.locator("[name=price]").fill("18")
            click(service.locator("form button").first)
            expect(loc("[data-pending]")).to_have_count(24)
            click(loc('a[href^="/rules?"]'))
            click(loc('#designs a[href$="draft=2"]'))
            editor.locator("[name=extra_2]").check()
            click(loc("button[value=preview]"))
            expect(loc("#cost-lines")).to_contain_text("36.00")
            click(home)
            expect(loc("[data-pending]")).to_have_count(37)
            click(loc('[data-pending*="MDF board"] a'))
            expect(loc("#item-dialog [name=price]")).to_have_value("")
            expect(loc("#item-dialog [name=category]")).to_have_value("board")
            p.keyboard.press("Escape")
            click(loc('form[action="/logout"] button'))
            expect(loc("[name=password]")).to_be_visible()
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
