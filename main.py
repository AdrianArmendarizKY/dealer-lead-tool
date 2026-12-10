"""
Dealer lead tool - command line entry point.

Usage:
    python main.py https://www.exampledealer.com
    python main.py --file test_urls.txt
    python main.py https://www.exampledealer.com --dry-run --headed
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

import config
from inventory import find_inventory_page
from vehicle import find_vehicle_page
from lead_form import submit_lead
from helpers import blocked_reason

OUTPUT_DIR = Path("output")


def check_settings():
    """Stop early with clear instructions if the test phone number is missing."""
    if not config.TEST_CONTACT["phone"]:
        sys.exit(
            "TEST_PHONE is not set.\n"
            "  1. Run:  cp .env.example .env\n"
            "  2. Open .env and add a real, working phone number (see README)."
        )


def read_urls(args):
    """Collect URLs from the command line and/or a text file."""
    urls = list(args.urls)
    if args.file:
        lines = Path(args.file).read_text().splitlines()
        # Ignore blank lines and anything after a "#" (used for notes)
        urls += [line.split("#")[0].strip() for line in lines if line.split("#")[0].strip()]
    if not urls:
        sys.exit("Give at least one dealership homepage URL, or --file with a list of URLs.")
    # Add https:// if someone typed just the domain
    return [url if url.startswith("http") else "https://" + url for url in urls]


def site_name(url):
    """Turn https://www.exampledealer.com into exampledealer.com (used for folder names)."""
    return urlparse(url).netloc.replace("www.", "")


def save_screenshot(page, folder, name):
    """Take a screenshot, but never let a failed screenshot crash the run."""
    try:
        page.screenshot(path=str(folder / name))
    except Exception:
        pass


def run_one(browser, url, dry_run):
    """Run every stage for one dealership and return a result dictionary."""
    result = {
        "homepage": url,
        "inventory_page": None,
        "vehicle_page": None,
        "vin": None,
        "submitted": False,
        "confirmed": False,
        "stage_reached": "start",
        "error": None,
        "blocked": None,
    }
    folder = OUTPUT_DIR / site_name(url)
    folder.mkdir(parents=True, exist_ok=True)

    # A "context" is a fresh browser profile: no cookies carried between dealerships
    context = browser.new_context(viewport={"width": 1366, "height": 900})
    page = context.new_page()
    page.set_default_timeout(config.PAGE_TIMEOUT_MS)

    try:
        # Stage 1: load the homepage
        page.goto(url, wait_until="domcontentloaded")
        page.wait_for_timeout(config.SHORT_WAIT_MS)
        save_screenshot(page, folder, "1_homepage.png")
        result["stage_reached"] = "homepage"
        print(f"  Homepage loaded: {page.title()}")

        # Bot protection: some checks clear on their own after a few seconds, so we
        # wait once, like a person would. We never click, solve or work around them.
        if blocked_reason(page):
            page.wait_for_timeout(10000)
            if blocked_reason(page):
                raise RuntimeError("blocked")

        # Stage 2: find the new-inventory page
        inventory_url = find_inventory_page(page, url)
        if not inventory_url:
            raise RuntimeError("Could not find a new-inventory page")
        result["inventory_page"] = inventory_url
        result["stage_reached"] = "inventory"
        save_screenshot(page, folder, "2_inventory.png")
        print(f"  Inventory page: {inventory_url}")

        # Stage 3: pick a vehicle and open its details page
        vehicle_url, vin = find_vehicle_page(page, inventory_url)
        if not vehicle_url:
            raise RuntimeError("Could not open a vehicle details page")
        result["vehicle_page"] = vehicle_url
        result["vin"] = vin
        result["stage_reached"] = "vehicle"
        save_screenshot(page, folder, "3_vehicle.png")
        print(f"  Vehicle page: {vehicle_url} (VIN {vin})")

        # Stage 4: fill the lead form, submit it, and check for confirmation
        outcome = submit_lead(page, vin, dry_run,
                              lambda name: save_screenshot(page, folder, name))
        result.update(outcome)
        if outcome["confirmed"]:
            result["stage_reached"] = "confirmed"
        elif outcome["submitted"]:
            result["stage_reached"] = "submitted"
        elif outcome["form_found"]:
            result["stage_reached"] = "form_filled"
        print(f"  Form: {outcome['note']}")
        print(f"  Result: {outcome['confirmation']}")

    except Exception as error:
        reason = blocked_reason(page)
        if reason:
            result["blocked"] = reason
            result["error"] = f"blocked by bot protection ({reason})"
        else:
            result["error"] = str(error).splitlines()[0]
        save_screenshot(page, folder, "error.png")
        print(f"  Stopped with error: {result['error']}")
    finally:
        context.close()

    return result


def main():
    parser = argparse.ArgumentParser(description="Submit a test lead on a dealership website.")
    parser.add_argument("urls", nargs="*", help="Dealership homepage URL(s)")
    parser.add_argument("--file", help="Text file with one homepage URL per line")
    parser.add_argument("--dry-run", action="store_true", help="Fill the form but do not submit it")
    parser.add_argument("--headed", action="store_true", help="Show the browser window while it runs")
    args = parser.parse_args()

    check_settings()
    urls = read_urls(args)

    results = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=not args.headed)
        for number, url in enumerate(urls, start=1):
            print(f"\n[{number}/{len(urls)}] {url}")
            results.append(run_one(browser, url, args.dry_run))
        browser.close()

    # Summary table
    print("\n" + "=" * 70)
    for item in results:
        if item["confirmed"]:
            status = "CONFIRMED"
        elif item["submitted"]:
            status = "NO CONFIRM"
        elif args.dry_run and item["stage_reached"] == "form_filled" and item.get("submit_button"):
            status = "DRY RUN OK"
        elif item.get("blocked"):
            status = "BLOCKED"
        else:
            status = "FAILED"
        print(f"{status:<11} {site_name(item['homepage']):<35} reached: {item['stage_reached']}")
    confirmed = sum(1 for item in results if item["confirmed"])
    if args.dry_run:
        ready = sum(1 for item in results
                    if item["stage_reached"] == "form_filled" and item.get("submit_button"))
        print(f"\nDry run: {ready}/{len(results)} forms filled with a submit button ready "
              f"(nothing submitted)")
    else:
        print(f"\n{confirmed}/{len(results)} submissions confirmed by the site")
    blocked = sum(1 for item in results if item.get("blocked"))
    if blocked:
        print(f"{blocked} site(s) showed bot protection: reported, not bypassed")

    OUTPUT_DIR.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = OUTPUT_DIR / f"results_{stamp}.json"
    report_path.write_text(json.dumps(results, indent=2))
    print(f"\nSaved results to {report_path}")


if __name__ == "__main__":
    main()
