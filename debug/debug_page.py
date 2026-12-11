"""
Debug helper: open any page and print what the lead tool can "see" there.

Usage:
    python debug_page.py <url>
    python debug_page.py <url> --click "check availability"
"""
import argparse
import re

from playwright.sync_api import sync_playwright

from helpers import open_page
from lead_form import EMAIL_FIELDS, click_phrase

INTERESTING = re.compile(
    r"avail|price|contact|info|quote|question|inquir|message|offer|interest|test drive|lock",
    re.IGNORECASE)

VISIBLE_CLICKABLES_JS = """() => Array.from(document.querySelectorAll(
    'button, a, [role="button"], input[type="button"], input[type="submit"]'))
  .filter(el => el.getClientRects().length > 0)
  .map(el => ({
      text: (el.innerText || el.value || el.getAttribute('aria-label') || '')
              .trim().replace(/\\s+/g, ' ').slice(0, 60),
      tag: el.tagName.toLowerCase()
  }))
  .filter(item => item.text)"""


def report(page):
    print("\n--- Frames on the page ---")
    for frame in page.frames:
        print("  ", frame.url[:120] or "(blank)")

    print("\n--- Email-type boxes (frame number, visible?, name / id / placeholder) ---")
    found_any = False
    for number, frame in enumerate(page.frames):
        boxes = frame.locator(EMAIL_FIELDS)
        try:
            count = boxes.count()
        except Exception:
            continue
        for index in range(count):
            box = boxes.nth(index)
            try:
                details = box.evaluate(
                    "el => [el.name, el.id, el.placeholder].join(' / ')")
                print(f"   frame {number}  visible={box.is_visible()}  {details}")
                found_any = True
            except Exception:
                continue
    if not found_any:
        print("   (none found)")

    print("\n--- Visible buttons/links that sound like a lead form ---")
    seen = set()
    for frame in page.frames:
        try:
            items = frame.evaluate(VISIBLE_CLICKABLES_JS)
        except Exception:
            continue
        for item in items:
            label = f"{item['text']}  <{item['tag']}>"
            if INTERESTING.search(item["text"]) and label not in seen:
                seen.add(label)
                print("  ", label)
    if not seen:
        print("   (none found)")


def main():
    parser = argparse.ArgumentParser(description="Show what the lead tool sees on a page.")
    parser.add_argument("url")
    parser.add_argument("--click", help="Button text to click before the second report")
    args = parser.parse_args()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1366, "height": 900})
        open_page(page, args.url)
        print(f"Page: {page.url}")
        report(page)
        page.screenshot(path="debug_before.png")

        if args.click:
            print(f'\n=== Clicking "{args.click}" ===')
            print("clicked" if click_phrase(page, args.click) else "could not click it")
            print(f"Page now: {page.url}")
            report(page)
            page.screenshot(path="debug_after_click.png")
        browser.close()


if __name__ == "__main__":
    main()
