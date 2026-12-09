"""
Stage 3: on the inventory page, pick one vehicle and open its details page.
"""
import re
from urllib.parse import urlparse

import config
from helpers import find_vins, open_page
from inventory import collect_links, same_site

YEAR_REGEX = re.compile(r"20[2-3]\d")  # model years 2020-2039


def score_vehicle_link(href, inventory_url):
    """Give a link points for looking like one vehicle's page. 6 or more counts."""
    href_lower = href.lower()
    if href_lower.rstrip("/") == inventory_url.lower().rstrip("/"):
        return 0
    if any(word in href_lower for word in ("used", "pre-owned", "certified")):
        return 0
    score = 0
    if find_vins(href):
        score += 20  # a real VIN in the address is the strongest clue
    if any(hint in href_lower for hint in config.VEHICLE_PAGE_URL_HINTS):
        score += 3
    if YEAR_REGEX.search(urlparse(href).path):
        score += 3
    return score


def open_vehicle_page(page, url):
    """Open a candidate page. Return the VIN shown on it, or None if it isn't a vehicle page."""
    try:
        response = open_page(page, url)
    except Exception:
        return None
    if response is not None and response.status >= 400:
        return None
    vins_in_url = find_vins(url)
    vins_on_page = find_vins(page.content())
    if vins_in_url and vins_in_url[0] in vins_on_page:
        return vins_in_url[0]
    return vins_on_page[0] if vins_on_page else None


def find_vehicle_page(page, inventory_url):
    """Open the first vehicle from the listing. Return (url, vin), or (None, None)."""
    scores = {}
    for link in collect_links(page):
        href = link["href"].split("#")[0]
        if not href.startswith("http") or not same_site(href, inventory_url):
            continue
        points = score_vehicle_link(href, inventory_url)
        if points > scores.get(href, 0):
            scores[href] = points

    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    candidates = [href for href, points in ranked if points >= 6]

    for url in candidates[:3]:
        vin = open_vehicle_page(page, url)
        if vin:
            return page.url, vin
    return None, None
