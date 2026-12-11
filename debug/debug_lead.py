import argparse
from playwright.sync_api import sync_playwright
from helpers import open_page
import config, lead_form


def describe_candidate(page, words):
    """Report what click_phrase WOULD click for these words, and how it found it."""
    pattern = lead_form.words_pattern(words)
    searches = [
        ("button-role", page.get_by_role("button", name=pattern)),
        ("link-role", page.get_by_role("link", name=pattern)),
        ("clickable-text", page.locator(lead_form.CLICKABLE).filter(has_text=pattern)),
    ]
    for label, cands in searches:
        try:
            for i in range(min(cands.count(), 5)):
                el = cands.nth(i)
                if el.is_visible():
                    txt = (el.inner_text(timeout=1000) or "").strip().replace("\n", " ")
                    return label, txt[:60]
        except Exception:
            pass
    try:
        if page.evaluate(lead_form.CLICK_TEXT_JS, words):
            txt = page.locator("[data-leadtool-lead='1']").first.inner_text(timeout=1000)
            return "text-fallback", txt.strip().replace("\n", " ")[:60]
    except Exception:
        pass
    return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url", help="vehicle details page URL")
    ap.add_argument("--headed", action="store_true")
    args = ap.parse_args()

    with sync_playwright() as p:
        b = p.chromium.launch(headless=not args.headed)
        page = b.new_page(viewport={"width": 1366, "height": 900})
        open_page(page, args.url)
        vehicle_url = page.url
        page.screenshot(path="debug_lead_0_loaded.png")
        print("URL:", vehicle_url)
        print("form already present:", bool(lead_form.find_lead_form(page)))
        print("saved debug_lead_0_loaded.png (page right after load, before any clicks)\n")

        for n, words in enumerate(config.LEAD_BUTTON_WORDS, start=1):
            open_page(page, vehicle_url)  # clean page, like the real loop
            how, text = describe_candidate(page, words)
            if not how:
                print(f"  {str(words):22} -> nothing to click")
                continue
            clicked = lead_form.click_phrase(page, words)
            found = bool(lead_form.find_lead_form(page)) if clicked else False
            shot = f"debug_lead_{n}_{words[0]}.png"
            page.screenshot(path=shot)
            print(f"  {str(words):22} -> via {how}: \"{text}\"  clicked={clicked} form_found={found}  [{shot}]")
            if found:
                print("  --> FOUND a fillable form here")
                break

        b.close()


if __name__ == "__main__":
    main()
