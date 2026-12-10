"""
Debug Stage 3: open an inventory page, scroll to load lazy content, then dump
the links and VINs so we can tell whether real per-vehicle links exist.

Usage: python debug_inventory.py <inventory_url> --headed
"""
import argparse

from playwright.sync_api import sync_playwright

from helpers import open_page, find_vins
from inventory import collect_links, same_site


def main():
    parser = argparse.ArgumentParser(description="Inspect an inventory page's vehicle links.")
    parser.add_argument("url", help="The inventory page URL")
    parser.add_argument("--headed", action="store_true", help="Show the browser window")
    args = parser.parse_args()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=not args.headed)
        page = browser.new_page(viewport={"width": 1366, "height": 900})
        open_page(page, args.url)

        # Scroll down in steps to force any lazy-loaded vehicle cards to render
        for _ in range(6):
            page.mouse.wheel(0, 2000)
            page.wait_for_timeout(1000)

        print(f"Page: {page.url}")
        vins = find_vins(page.content())
        print(f"VINs on page: {len(vins)}  {vins[:5]}")

        same = []
        for link in collect_links(page):
            href = link["href"].split("#")[0]
            if href.startswith("http") and same_site(href, args.url):
                same.append(href)
        same = list(dict.fromkeys(same))  # dedupe, keep order
        print(f"Same-site links: {len(same)}")

        with_vin = [h for h in same if find_vins(h)]
        print(f"\nLinks containing a VIN (= real per-car detail links): {len(with_vin)}")
        for h in with_vin[:10]:
            print("  ", h[:130])

        print("\nSample of same-site links:")
        for h in same[:30]:
            print("  ", h[:110])

        browser.close()


if __name__ == "__main__":
    main()
