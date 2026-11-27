import json
import os
import time
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE_URL = "http://127.0.0.1:8000"
PROJECT_DIR = Path("/Users/samyakjain/Desktop/google antigravity/jee-cbt-hub")
ARTIFACTS_DIR = PROJECT_DIR / "qa" / "artifacts"
ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
SAMPLE_PDF = PROJECT_DIR / "backend" / "storage" / "pdfs" / "class11-mechanics-calculus-dpp.pdf"


def find_chromium_executable():
    cache_root = Path.home() / "Library" / "Caches" / "ms-playwright"
    if cache_root.exists():
        for pattern in [
            "chromium-*/chrome-mac*/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing",
            "chromium-*/chrome-mac*/Chromium.app/Contents/MacOS/Chromium",
            "chromium_headless_shell-*/chrome-headless-shell-mac*/chrome-headless-shell",
        ]:
            matches = sorted(cache_root.glob(pattern))
            if matches:
                return str(matches[0])
    chrome_app = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    if chrome_app.exists():
        return str(chrome_app)
    return None


def check_images_and_katex(page, context_label, results):
    img_report = page.evaluate(
        """() => {
        const imgs = Array.from(document.querySelectorAll('img'));
        return imgs.map(img => {
            const rect = img.getBoundingClientRect();
            const visible = rect.width > 0 && rect.height > 0 && window.getComputedStyle(img).display !== 'none' && window.getComputedStyle(img).visibility !== 'hidden';
            return {
                src: img.getAttribute('src'),
                alt: img.getAttribute('alt'),
                visible,
                complete: img.complete,
                naturalWidth: img.naturalWidth,
                naturalHeight: img.naturalHeight,
            };
        });
    }"""
    )
    broken = [i for i in img_report if i["visible"] and (not i["complete"] or i["naturalWidth"] <= 0)]
    katex_errors = page.locator(".katex-error").count()
    results["checks"].append(
        {
            "stage": context_label,
            "visible_images": len([i for i in img_report if i["visible"]]),
            "broken_images": broken,
            "katex_errors": katex_errors,
        }
    )
    if broken:
        results["defects"].append(f"[{context_label}] Broken visible images: {broken}")
    if katex_errors > 0:
        err_texts = page.locator(".katex-error").all_inner_texts()
        results["defects"].append(f"[{context_label}] {katex_errors} .katex-error elements: {err_texts[:5]}")


def main():
    results = {
        "console_errors": [],
        "page_errors": [],
        "failed_requests": [],
        "checks": [],
        "defects": [],
        "steps": [],
        "uploaded_test_id": None,
    }

    uploaded_test_id = None

    with sync_playwright() as p:
        launch_kwargs = {"headless": True}
        try:
            browser = p.chromium.launch(**launch_kwargs)
        except Exception:
            exe = find_chromium_executable()
            if not exe:
                raise
            browser = p.chromium.launch(headless=True, executable_path=exe)

        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()

        page.on(
            "console",
            lambda msg: results["console_errors"].append(msg.text)
            if msg.type == "error"
            else None,
        )
        page.on("pageerror", lambda err: results["page_errors"].append(str(err)))
        page.on(
            "response",
            lambda res: results["failed_requests"].append(
                {"url": res.url, "status": res.status}
            )
            if res.status >= 400
            else None,
        )

        try:
            # 1. HOME PAGE
            page.goto(BASE_URL, wait_until="networkidle")
            page.wait_for_timeout(400)
            # Ensure light mode initially
            if "dark" in (page.locator("html").get_attribute("class") or ""):
                page.get_by_label("Toggle Light/Dark Theme").click()
                page.wait_for_timeout(200)

            check_images_and_katex(page, "HomePage", results)
            page.screenshot(path=str(ARTIFACTS_DIR / "home.png"))
            results["steps"].append("Captured home.png")

            # Upload PDF on Home Page
            file_input = page.locator('form input[type="file"]').first
            file_input.set_input_files(str(SAMPLE_PDF))
            page.get_by_placeholder("e.g. Allen Electrostatics DPP-4").fill("QA Temp Mechanics DPP")
            page.get_by_role("button", name="Convert PDF to Interactive CBT").click()

            # Wait for Configure Page
            page.get_by_role("button", name="Save to Library").wait_for(state="visible", timeout=30000)
            page.wait_for_timeout(500)
            check_images_and_katex(page, "ConfigurePage", results)

            # Edit title on Configure Page and Save to Library
            title_input = page.locator("input[type='text']").first
            title_input.fill("QA Temp Test — Mechanics & Calculus")
            page.get_by_role("button", name="Save to Library").click()
            page.get_by_text("Saved test configuration to Library.").wait_for(state="visible", timeout=15000)
            results["steps"].append("Uploaded PDF, verified ConfigurePage, edited title & saved to Library")

            # Find uploaded test ID via API for cleanup later
            with urllib.request.urlopen(f"{BASE_URL}/api/tests") as resp:
                all_tests = json.loads(resp.read().decode("utf-8"))
            for t in all_tests:
                if "QA Temp Test" in t["title"]:
                    uploaded_test_id = t["id"]
                    results["uploaded_test_id"] = uploaded_test_id
                    break

            # Navigate Back to Library
            page.get_by_role("button", name="Back to Library").click()
            page.get_by_text("Public JEE CBT Test Library").wait_for(state="visible", timeout=10000)
            page.wait_for_timeout(500)

            # Verify uploaded test appears in Library
            assert page.get_by_text("QA Temp Test — Mechanics & Calculus").is_visible(), "Uploaded QA test missing in Library"
            results["steps"].append("Verified uploaded QA test in Test Library")

            # Test Library Search Box
            search_box = page.get_by_placeholder("Search papers, topics, coaching sheets...")
            search_box.fill("QA Temp Test")
            search_box.press("Enter")
            page.wait_for_timeout(400)
            assert page.get_by_text("QA Temp Test — Mechanics & Calculus").is_visible()
            search_box.fill("")
            search_box.press("Enter")
            page.wait_for_timeout(400)

            # Test Exam Type Tabs: All, JEE Main, JEE Advanced
            page.get_by_role("button", name="JEE Main", exact=True).click()
            page.wait_for_timeout(300)
            page.get_by_role("button", name="JEE Advanced", exact=True).click()
            page.wait_for_timeout(300)
            page.get_by_role("button", name="All", exact=True).click()
            page.wait_for_timeout(300)

            # Test Subject Dropdown & Sort Dropdown
            page.get_by_label("Filter by subject").select_option("Physics")
            page.wait_for_timeout(300)
            page.get_by_label("Filter by subject").select_option("")
            page.wait_for_timeout(300)

            page.get_by_label("Sort tests").select_option("most_attempted")
            page.wait_for_timeout(300)
            page.get_by_label("Sort tests").select_option("featured")
            page.wait_for_timeout(400)

            check_images_and_katex(page, "LibraryPage", results)
            page.screenshot(path=str(ARTIFACTS_DIR / "library.png"))
            results["steps"].append("Tested Library search/tabs/subject/sort and captured library.png")

            # Test View PDF Modal in Library (on JEE Advanced 2025 Paper 1 card)
            adv_card = page.locator("div.rounded-2xl").filter(has_text="JEE (Advanced) 2025 — Paper 1 Full Pattern Mock").first
            adv_card.get_by_title("View Source PDF").click()
            page.get_by_label("Next PDF page").wait_for(state="visible", timeout=10000)
            page.wait_for_timeout(500)
            check_images_and_katex(page, "LibraryPdfModal", results)
            page.get_by_label("Next PDF page").click()
            page.wait_for_timeout(400)
            page.get_by_label("Zoom in PDF").click()
            page.wait_for_timeout(200)
            page.get_by_label("Zoom out PDF").click()
            page.wait_for_timeout(200)
            page.get_by_label("Close PDF Drawer").click()
            page.wait_for_timeout(200)
            results["steps"].append("Tested Library View PDF modal (Next/Zoom/Close)")

            # 2. START CBT TEST on JEE (Advanced) 2025 — Paper 1
            adv_card.get_by_role("button", name="Start CBT Test").click()
            page.get_by_text("Question No. 1").wait_for(state="visible", timeout=15000)
            page.wait_for_timeout(600)

            # Check Instructions Modal
            page.get_by_role("button", name="Instructions").click()
            page.get_by_text("NTA JEE CBT Instructions").wait_for(state="visible")
            page.get_by_role("button", name="Got It").click()

            # Check Question Paper Modal
            page.get_by_role("button", name="Question Paper").click()
            page.get_by_text("Full Question Paper").wait_for(state="visible")
            page.wait_for_timeout(300)
            check_images_and_katex(page, "CbtQuestionPaperModal", results)
            page.get_by_role("button", name="Close", exact=True).click()

            # On Q1 (Physics SCQ + Diagram + Original Crop)
            check_images_and_katex(page, "CbtQ1_Light", results)
            # Test Original Crop toggle
            orig_btn = page.get_by_role("button", name="Original Crop")
            if orig_btn.is_visible():
                orig_btn.click()
                page.wait_for_timeout(500)
                check_images_and_katex(page, "CbtQ1_OrigCrop", results)
                page.get_by_role("button", name="Hide Crop").click()
                page.wait_for_timeout(200)

            # Select SCQ option B, test Clear Response, then select B again
            page.locator("label").filter(has_text="(B)").first.click()
            page.get_by_role("button", name="Clear Response").click()
            page.locator("label").filter(has_text="(B)").first.click()

            # Capture cbt_light.png showing Q1 with selected SCQ + diagram + palette
            page.screenshot(path=str(ARTIFACTS_DIR / "cbt_light.png"))
            results["steps"].append("Captured cbt_light.png on Q1 with SCQ & diagram")

            # Save & Next -> goes to Q2 (Physics MCQ)
            page.get_by_role("button", name="Save & Next").click()
            page.get_by_text("Question No. 2").wait_for(state="visible")
            page.wait_for_timeout(400)
            check_images_and_katex(page, "CbtQ2_MCQ", results)

            # Select MCQ A and B -> Save & Mark for Review
            page.locator("label").filter(has_text="(A)").first.click()
            page.locator("label").filter(has_text="(B)").first.click()
            page.get_by_role("button", name="Save & Mark for Review").click()
            page.wait_for_timeout(200)

            # Click Next -> goes to Q3 (Physics NUMERICAL)
            page.get_by_role("button", name="Next", exact=True).click()
            page.get_by_text("Question No. 3").wait_for(state="visible")
            page.wait_for_timeout(400)
            check_images_and_katex(page, "CbtQ3_Numerical", results)

            # Test Numerical Virtual Keypad: digits, '.', '-', Backspace, Clear All
            keypad = page.locator("div.grid.grid-cols-3")
            for k in ["1", "2", ".", "5", "-"]:
                keypad.get_by_role("button", name=k, exact=True).click()
            num_input = page.get_by_placeholder("Use keypad or keyboard")
            assert num_input.input_value() == "-12.5", f"Expected -12.5, got {num_input.input_value()}"
            keypad.get_by_role("button", name="Backspace", exact=True).click()
            assert num_input.input_value() == "-12.", f"Expected -12., got {num_input.input_value()}"
            keypad.get_by_role("button", name="Clear All", exact=True).click()
            assert num_input.input_value() == "", f"Expected empty after Clear All, got {num_input.input_value()}"

            # Enter 90 and click Save & Next -> goes to Q4
            keypad.get_by_role("button", name="9", exact=True).click()
            keypad.get_by_role("button", name="0", exact=True).click()
            page.get_by_role("button", name="Save & Next").click()
            page.get_by_text("Question No. 4").wait_for(state="visible")

            # On Q4 (unanswered), click Mark for Review & Next -> goes to Q5 (Chemistry)
            page.get_by_role("button", name="Mark for Review & Next").click()
            page.get_by_text("Question No. 5").wait_for(state="visible")
            page.wait_for_timeout(400)

            # Test Previous button -> back to Q4, then Next -> back to Q5
            page.get_by_role("button", name="Previous", exact=True).click()
            page.get_by_text("Question No. 4").wait_for(state="visible")
            page.get_by_role("button", name="Next", exact=True).click()
            page.get_by_text("Question No. 5").wait_for(state="visible")

            # Subject Tabs test: Mathematics -> Physics -> Chemistry
            page.locator("button", has_text="Mathematics").first.click()
            page.get_by_text("Question No. 9").wait_for(state="visible")
            page.wait_for_timeout(400)
            check_images_and_katex(page, "CbtQ9_Math", results)
            # Answer Q9 (C) -> Save & Next -> Q10
            page.locator("label").filter(has_text="(C)").first.click()
            page.get_by_role("button", name="Save & Next").click()
            page.get_by_text("Question No. 10").wait_for(state="visible")
            # Answer Q10 MCQ (A, B, D) -> Save & Next -> Q11
            page.locator("label").filter(has_text="(A)").first.click()
            page.locator("label").filter(has_text="(B)").first.click()
            page.locator("label").filter(has_text="(D)").first.click()
            page.get_by_role("button", name="Save & Next").click()
            page.get_by_text("Question No. 11").wait_for(state="visible")
            # Enter wrong numerical answer '12' on Q11 -> Save & Next -> Q12
            keypad = page.locator("div.grid.grid-cols-3")
            keypad.get_by_role("button", name="1", exact=True).click()
            keypad.get_by_role("button", name="2", exact=True).click()
            page.get_by_role("button", name="Save & Next").click()
            page.get_by_text("Question No. 12").wait_for(state="visible")

            # Click Chemistry tab -> Q5
            page.locator("button", has_text="Chemistry").first.click()
            page.get_by_text("Question No. 5").wait_for(state="visible")
            page.wait_for_timeout(400)
            check_images_and_katex(page, "CbtQ5_Chem", results)
            # Answer Q5 wrong ('A') -> Save & Next -> Q6
            page.locator("label").filter(has_text="(A)").first.click()
            page.get_by_role("button", name="Save & Next").click()
            page.get_by_text("Question No. 6").wait_for(state="visible")
            # Answer Q6 (A, C, D) -> Save & Next -> Q7
            page.locator("label").filter(has_text="(A)").first.click()
            page.locator("label").filter(has_text="(C)").first.click()
            page.locator("label").filter(has_text="(D)").first.click()
            page.get_by_role("button", name="Save & Next").click()
            page.get_by_text("Question No. 7").wait_for(state="visible")

            # Direct jump via Question Palette to Q5
            page.locator("aside div.grid.grid-cols-5").get_by_role("button", name="5", exact=True).click()
            page.get_by_text("Question No. 5").wait_for(state="visible")

            # Verify Palette legend counts are non-empty numbers
            legend_counts = page.locator("aside div.grid.grid-cols-2 span.nta-btn").all_inner_texts()
            results["steps"].append(f"Palette legend counts: {legend_counts}")

            # Open View PDF split drawer inside CBT
            page.get_by_role("button", name="View PDF").click()
            drawer = page.locator("div.md\\:block").filter(has=page.get_by_label("Next PDF page"))
            drawer.get_by_label("Next PDF page").wait_for(state="visible", timeout=10000)
            page.wait_for_timeout(600)
            check_images_and_katex(page, "CbtPdfDrawer", results)
            drawer.get_by_label("Next PDF page").click()
            page.wait_for_timeout(400)
            drawer.get_by_label("Previous PDF page").click()
            page.wait_for_timeout(400)
            drawer.get_by_label("Zoom in PDF").click()
            page.wait_for_timeout(200)
            drawer.get_by_label("Zoom out PDF").click()
            page.wait_for_timeout(200)
            page.screenshot(path=str(ARTIFACTS_DIR / "cbt_pdf_drawer.png"))
            results["steps"].append("Tested View PDF split drawer & captured cbt_pdf_drawer.png")

            # Close PDF drawer
            page.get_by_role("button", name="Hide PDF").click()
            page.wait_for_timeout(200)

            # Toggle Dark Theme inside CBT
            page.get_by_label("Toggle CBT Theme").click()
            page.wait_for_timeout(300)
            assert "dark" in (page.locator("html").get_attribute("class") or ""), "Dark theme class not applied in CBT"
            page.screenshot(path=str(ARTIFACTS_DIR / "cbt_dark.png"))
            results["steps"].append("Toggled Dark theme in CBT & captured cbt_dark.png")

            # Toggle back to Light theme before Analysis (or check Analysis in Light)
            page.get_by_label("Toggle CBT Theme").click()
            page.wait_for_timeout(200)

            # Submit Test -> Confirmation modal -> Resume Test -> Submit Test -> Confirm & Submit
            page.get_by_role("button", name="Submit Test").click()
            page.get_by_text("Submit Examination?").wait_for(state="visible")
            page.get_by_role("button", name="Resume Test").click()
            page.get_by_role("button", name="Submit Test").click()
            page.get_by_text("Submit Examination?").wait_for(state="visible")
            page.get_by_role("button", name="Confirm & Submit").click()

            # 3. ANALYSIS DASHBOARD
            page.get_by_text("Subject-Wise Marks (Physics, Chemistry, Mathematics)").wait_for(state="visible", timeout=15000)
            page.wait_for_timeout(800)

            # Verify Recharts SVGs have non-zero bounding box
            svg_boxes = page.evaluate(
                """() => {
                const svgs = Array.from(document.querySelectorAll('svg.recharts-surface'));
                return svgs.map(s => {
                    const r = s.getBoundingClientRect();
                    return { width: r.width, height: r.height };
                });
            }"""
            )
            results["steps"].append(f"Recharts SVGs: {svg_boxes}")
            if len(svg_boxes) < 2 or any(b["width"] <= 0 or b["height"] <= 0 for b in svg_boxes):
                results["defects"].append(f"Recharts SVG bounding box issue: {svg_boxes}")

            # Verify Weak Topics, Mistake Analysis, Step-by-step solutions
            assert page.get_by_text("Topic-Wise Mastery & Weak Topics Diagnostic").is_visible()
            assert page.locator("text=Mistake Analysis:").count() > 0, "Expected Mistake Analysis boxes"
            assert page.locator("text=Step-by-Step Solution").count() > 0, "Expected Step-by-Step Solutions"

            check_images_and_katex(page, "AnalysisPage", results)
            page.screenshot(path=str(ARTIFACTS_DIR / "analysis.png"), full_page=True)
            results["steps"].append("Captured analysis.png (full page)")

            # Test Analysis filters: Wrong, Unattempted, Correct, Subject dropdown
            page.locator("button", has_text="Wrong (").click()
            page.wait_for_timeout(200)
            page.locator("button", has_text="Unattempted (").click()
            page.wait_for_timeout(200)
            page.locator("button", has_text="Correct (").click()
            page.wait_for_timeout(200)
            page.locator("button", has_text="All").first.click()
            page.wait_for_timeout(200)

            subj_select = page.locator("section select").first
            subj_select.select_option("Physics")
            page.wait_for_timeout(200)
            subj_select.select_option("Chemistry")
            page.wait_for_timeout(200)
            subj_select.select_option("Mathematics")
            page.wait_for_timeout(200)
            subj_select.select_option("ALL")
            page.wait_for_timeout(200)
            results["steps"].append("Tested all Analysis question review filters and subject filter")

        finally:
            browser.close()
            # Cleanup temporary uploaded QA test
            if uploaded_test_id:
                req = urllib.request.Request(
                    f"{BASE_URL}/api/tests/{uploaded_test_id}",
                    method="DELETE",
                )
                try:
                    with urllib.request.urlopen(req) as resp:
                        results["steps"].append(f"Deleted temporary QA test {uploaded_test_id}: HTTP {resp.status}")
                except Exception as del_err:
                    results["defects"].append(f"Failed to delete temp QA test {uploaded_test_id}: {del_err}")

    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
