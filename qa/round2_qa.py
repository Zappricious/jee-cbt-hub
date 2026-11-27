import json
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
        "uploaded_question_count": None,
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

            # Check parsed question count via API
            with urllib.request.urlopen(f"{BASE_URL}/api/tests") as resp:
                all_tests = json.loads(resp.read().decode("utf-8"))
            for t in all_tests:
                if "QA Temp Test" in t["title"]:
                    uploaded_test_id = t["id"]
                    results["uploaded_test_id"] = uploaded_test_id
                    results["uploaded_question_count"] = t["question_count"]
                    if t["question_count"] != 6:
                        results["defects"].append(
                            f"PDF parser extracted {t['question_count']} questions instead of 6 from class11-mechanics-calculus-dpp.pdf"
                        )
                    break
            results["steps"].append(
                f"Uploaded PDF, parsed {results['uploaded_question_count']} questions, edited title & saved to Library"
            )

            # Navigate Back to Library
            page.get_by_role("button", name="Back to Library").click()
            page.get_by_text("Public JEE CBT Test Library").wait_for(state="visible", timeout=10000)
            page.wait_for_timeout(500)
            assert page.get_by_text("QA Temp Test — Mechanics & Calculus").is_visible(), "Uploaded QA test missing in Library"

            # Verify debounced live search on typing WITHOUT pressing Enter!
            search_box = page.get_by_placeholder("Search papers, topics, coaching sheets...")
            search_box.fill("QA Temp Test")
            page.wait_for_timeout(700)
            visible_cards_filtered = page.locator("button", has_text="Start CBT Test").count()
            if visible_cards_filtered != 1:
                results["defects"].append(f"Library live search without Enter returned {visible_cards_filtered} cards (expected 1)")
            search_box.fill("")
            page.wait_for_timeout(700)
            visible_cards_all = page.locator("button", has_text="Start CBT Test").count()
            if visible_cards_all < 5:
                results["defects"].append(f"Library live search clear returned {visible_cards_all} cards (expected >= 5)")
            results["steps"].append(f"Verified debounced live search without Enter ({visible_cards_filtered} -> {visible_cards_all} cards)")

            # Check singular/plural grammar on Library cards (e.g. '1 fig' instead of '1 figs')
            if page.locator("text=1 figs").count() > 0 or page.locator("text=1 Qs").count() > 0:
                results["defects"].append("Singular/plural grammar issue still present ('1 figs' or '1 Qs')")

            # Test Exam Type Tabs & Subject & Sort
            page.get_by_role("button", name="JEE Main", exact=True).click()
            page.wait_for_timeout(300)
            page.get_by_role("button", name="JEE Advanced", exact=True).click()
            page.wait_for_timeout(300)
            page.get_by_role("button", name="All", exact=True).click()
            page.wait_for_timeout(300)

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
            results["steps"].append("Tested Library live search/tabs/subject/sort and captured library.png")

            # Test View PDF Modal in Library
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

            # 2. START CBT TEST on JEE (Advanced) 2025 — Paper 1
            adv_card.get_by_role("button", name="Start CBT Test").click()
            page.get_by_text("Question No. 1").wait_for(state="visible", timeout=15000)
            page.wait_for_timeout(600)

            # Check Instructions Modal & Question Paper Modal
            page.get_by_role("button", name="Instructions").click()
            page.get_by_text("NTA JEE CBT Instructions").wait_for(state="visible")
            page.get_by_role("button", name="Got It").click()

            page.get_by_role("button", name="Question Paper").click()
            page.get_by_text("Full Question Paper").wait_for(state="visible")
            page.wait_for_timeout(300)
            check_images_and_katex(page, "CbtQuestionPaperModal", results)
            page.get_by_role("button", name="Close", exact=True).click()

            # Check mobile visibility of Question Paper / Instructions buttons at 375x812
            page.set_viewport_size({"width": 375, "height": 812})
            page.wait_for_timeout(200)
            if not page.get_by_role("button", name="Question Paper").is_visible() or not page.get_by_role("button", name="Instructions").is_visible():
                results["defects"].append("Question Paper or Instructions button not visible on mobile viewport (375px)")
            page.set_viewport_size({"width": 1440, "height": 900})
            page.wait_for_timeout(200)

            # Q1 (Physics SCQ + Diagram + Original Crop)
            check_images_and_katex(page, "CbtQ1_Light", results)
            orig_btn = page.get_by_role("button", name="Original Crop")
            if orig_btn.is_visible():
                orig_btn.click()
                page.wait_for_timeout(500)
                check_images_and_katex(page, "CbtQ1_OrigCrop", results)
                page.get_by_role("button", name="Hide Crop").click()
                page.wait_for_timeout(200)

            page.locator("label").filter(has_text="(B)").first.click()
            page.get_by_role("button", name="Clear Response").click()
            page.locator("label").filter(has_text="(B)").first.click()
            page.screenshot(path=str(ARTIFACTS_DIR / "cbt_light.png"))
            results["steps"].append("Captured cbt_light.png on Q1")

            # Save & Next -> Q2 (MCQ)
            page.get_by_role("button", name="Save & Next").click()
            page.get_by_text("Question No. 2").wait_for(state="visible")
            page.wait_for_timeout(400)
            page.locator("label").filter(has_text="(A)").first.click()
            page.locator("label").filter(has_text="(B)").first.click()
            page.get_by_role("button", name="Save & Mark for Review").click()
            page.get_by_role("button", name="Next", exact=True).click()

            # Q3 (NUMERICAL)
            page.get_by_text("Question No. 3").wait_for(state="visible")
            page.wait_for_timeout(300)
            keypad = page.locator("div.grid.grid-cols-3")
            for k in ["1", "2", ".", "5", "-"]:
                keypad.get_by_role("button", name=k, exact=True).click()
            num_input = page.get_by_placeholder("Use keypad or keyboard")
            assert num_input.input_value() == "-12.5"
            keypad.get_by_role("button", name="Backspace", exact=True).click()
            assert num_input.input_value() == "-12."
            keypad.get_by_role("button", name="Clear All", exact=True).click()
            assert num_input.input_value() == ""
            keypad.get_by_role("button", name="9", exact=True).click()
            keypad.get_by_role("button", name="0", exact=True).click()
            page.get_by_role("button", name="Save & Next").click()

            # Q4 (unanswered -> Mark for Review & Next -> Q5)
            page.get_by_text("Question No. 4").wait_for(state="visible")
            page.get_by_role("button", name="Mark for Review & Next").click()
            page.get_by_text("Question No. 5").wait_for(state="visible")

            # Previous / Next check
            page.get_by_role("button", name="Previous", exact=True).click()
            page.get_by_text("Question No. 4").wait_for(state="visible")
            page.get_by_role("button", name="Next", exact=True).click()
            page.get_by_text("Question No. 5").wait_for(state="visible")

            # Mathematics tab
            page.locator("button", has_text="Mathematics").first.click()
            page.get_by_text("Question No. 9").wait_for(state="visible")
            page.locator("label").filter(has_text="(C)").first.click()
            page.get_by_role("button", name="Save & Next").click()
            page.get_by_text("Question No. 10").wait_for(state="visible")
            page.locator("label").filter(has_text="(A)").first.click()
            page.locator("label").filter(has_text="(B)").first.click()
            page.locator("label").filter(has_text="(D)").first.click()
            page.get_by_role("button", name="Save & Next").click()
            page.get_by_text("Question No. 11").wait_for(state="visible")
            keypad = page.locator("div.grid.grid-cols-3")
            keypad.get_by_role("button", name="1", exact=True).click()
            keypad.get_by_role("button", name="2", exact=True).click()
            page.get_by_role("button", name="Save & Next").click()
            page.get_by_text("Question No. 12").wait_for(state="visible")

            # Chemistry tab -> Q5 wrong ('A'), Q6 (A, C, D)
            page.locator("button", has_text="Chemistry").first.click()
            page.get_by_text("Question No. 5").wait_for(state="visible")
            page.locator("label").filter(has_text="(A)").first.click()
            page.get_by_role("button", name="Save & Next").click()
            page.get_by_text("Question No. 6").wait_for(state="visible")
            page.locator("label").filter(has_text="(A)").first.click()
            page.locator("label").filter(has_text="(C)").first.click()
            page.locator("label").filter(has_text="(D)").first.click()
            page.get_by_role("button", name="Save & Next").click()
            page.get_by_text("Question No. 7").wait_for(state="visible")

            # Palette jump to Q5
            page.locator("aside div.grid.grid-cols-5").get_by_role("button", name="5", exact=True).click()
            page.get_by_text("Question No. 5").wait_for(state="visible")

            # Verify SINGLE PdfViewerDrawer mount (no duplicate aria-labels!)
            page.get_by_role("button", name="View PDF").click()
            page.wait_for_timeout(600)
            drawer_count = page.get_by_label("Next PDF page").count()
            if drawer_count != 1:
                results["defects"].append(f"Expected 1 Next PDF page control, found {drawer_count}")
            page.get_by_label("Next PDF page").wait_for(state="visible", timeout=10000)
            check_images_and_katex(page, "CbtPdfDrawer", results)
            page.get_by_label("Next PDF page").click()
            page.wait_for_timeout(400)
            page.get_by_label("Previous PDF page").click()
            page.wait_for_timeout(400)
            page.get_by_label("Zoom in PDF").click()
            page.wait_for_timeout(200)
            page.get_by_label("Zoom out PDF").click()
            page.wait_for_timeout(200)
            page.screenshot(path=str(ARTIFACTS_DIR / "cbt_pdf_drawer.png"))
            results["steps"].append(f"Verified single PdfViewerDrawer ({drawer_count} instance) & captured cbt_pdf_drawer.png")

            page.get_by_role("button", name="Hide PDF").click()
            page.wait_for_timeout(200)

            # Dark theme in CBT
            page.get_by_label("Toggle CBT Theme").click()
            page.wait_for_timeout(300)
            assert "dark" in (page.locator("html").get_attribute("class") or "")
            page.screenshot(path=str(ARTIFACTS_DIR / "cbt_dark.png"))
            results["steps"].append("Captured cbt_dark.png")
            page.get_by_label("Toggle CBT Theme").click()
            page.wait_for_timeout(200)

            # Submit Test
            page.get_by_role("button", name="Submit Test").click()
            page.get_by_text("Submit Examination?").wait_for(state="visible")
            page.get_by_role("button", name="Resume Test").click()
            page.get_by_role("button", name="Submit Test").click()
            page.get_by_role("button", name="Confirm & Submit").click()

            # 3. ANALYSIS DASHBOARD
            page.get_by_text("Subject-Wise Marks (Physics, Chemistry, Mathematics)").wait_for(state="visible", timeout=15000)
            page.wait_for_timeout(500)

            # Verify Partial filter button exists!
            partial_btn = page.locator("button", has_text="Partial (")
            if partial_btn.count() == 0:
                results["defects"].append("Partial filter button missing on AnalysisPage")
            else:
                partial_btn.click()
                page.wait_for_timeout(200)
                assert page.locator("span.font-bold.text-sm", has_text="Q.2").first.is_visible()
                page.get_by_role("button", name="All", exact=True).click()
                page.wait_for_timeout(200)

            # Check Q8 bold dsp^2 & Q11 Mistake Analysis KaTeX rendering
            q8_text = page.locator("div.rounded-2xl").filter(has_text="Q.8").first.inner_text()
            if "**" in q8_text:
                results["defects"].append(f"Q.8 still contains literal '**': {q8_text[:200]}")
            q11_text = page.locator("div.rounded-2xl").filter(has_text="Q.11").first.inner_text()
            if "$" in q11_text or "\\frac" in q11_text:
                results["defects"].append(f"Q.11 still contains raw LaTeX delimiters: {q11_text[:250]}")

            check_images_and_katex(page, "AnalysisPage", results)
            page.screenshot(path=str(ARTIFACTS_DIR / "analysis.png"), full_page=True)
            results["steps"].append("Captured analysis.png & verified Partial filter, Q8/Q11 rendering, Recharts")

            # Exercise remaining Analysis filters
            page.locator("button", has_text="Wrong (").click()
            page.locator("button", has_text="Unattempted (").click()
            page.locator("button", has_text="Correct (").click()
            page.get_by_role("button", name="All", exact=True).click()
            subj_select = page.locator("section select").first
            for val in ["Physics", "Chemistry", "Mathematics", "ALL"]:
                subj_select.select_option(val)
            results["steps"].append("Tested all Analysis filters")

        finally:
            browser.close()
            if uploaded_test_id:
                req = urllib.request.Request(f"{BASE_URL}/api/tests/{uploaded_test_id}", method="DELETE")
                try:
                    with urllib.request.urlopen(req) as resp:
                        results["steps"].append(f"Deleted temporary QA test {uploaded_test_id}: HTTP {resp.status}")
                except Exception as del_err:
                    results["defects"].append(f"Failed to delete temp QA test {uploaded_test_id}: {del_err}")

    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
