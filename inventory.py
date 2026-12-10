"""
Stage 2: starting from the homepage, find and open the NEW vehicle inventory page.
"""
import re
from urllib.parse import urljoin, urlparse

import config
from helpers import find_vins, is_used_url, open_page


LINKS_JS = """links => links.map(a => ({
    text: (a.textContent || '') + ' ' + (a.getAttribute('aria-label') || '') + ' ' + (a.title || ''),
    href: a.href
}))"""


def collect_links(page):
    """Get the text and address of every link, including hidden menu links.
    If the page navigates while we're reading (a late redirect), wait and read once more."""
    for attempt in range(2):
        try:
            return page.eval_on_selector_all("a[href]", LINKS_JS)
        except Exception:
            if attempt == 1:
                return []
            try:
                page.wait_for_load_state("domcontentloaded", timeout=10000)
            except Exception:
                pass
    return []


def same_site(url, home_url):
    """True if the link stays on the dealership's own website."""
    home = urlparse(home_url).netloc.replace("www.", "")
    host = urlparse(url).netloc.replace("www.", "")
    return host == home or host.endswith("." + home)


def score_link(text, href):
    """Give a link points for looking like new inventory. Higher is better, 0 means no."""
    text = " ".join(text.lower().split())
    href = href.lower()
    if any(word in text + " " + href for word in config.EXCLUDE_WORDS):
        return 0
    score = 0
    if any(phrase in text for phrase in config.NEW_INVENTORY_LINK_TEXT):
        score += 10
    if any(hint in href for hint in config.NEW_INVENTORY_URL_HINTS):
        score += 5
    if text in ("new", "new vehicles", "new inventory"):  # short, exact menu labels
        score += 3
    return score


def rank_links(page, home_url):
    """Return candidate inventory URLs, best first."""
    scores = {}
    for link in collect_links(page):
        href = link["href"].split("#")[0]
        if not href.startswith("http") or not same_site(href, home_url):
            continue
        points = score_link(link["text"], href)
        if points > scores.get(href, 0):
            scores[href] = points
    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    return [href for href, points in ranked if points > 0]


YEAR_IN_PATH = re.compile(r"20[2-3]\d")  # model years 2020-2039


def count_vehicle_links(page, page_url):
    """How many distinct links on this page look like individual NEW vehicle pages:
    a details-style address (see VEHICLE_PAGE_URL_HINTS) with a model year in it."""
    found = set()
    for link in collect_links(page):
        href = link["href"].split("#")[0]
        if not href.startswith("http") or not same_site(href, page_url) or is_used_url(href):
            continue
        if href.rstrip("/") == page_url.rstrip("/"):
            continue
        if (any(hint in href.lower() for hint in config.VEHICLE_PAGE_URL_HINTS)
                and YEAR_IN_PATH.search(urlparse(href).path)):
            found.add(href)
    return len(found)


def is_inventory_page(page, url, strict=True):
    """Open a candidate page and confirm it lists vehicles.
    strict: needs at least 2 real VINs on the page (the normal test).
    not strict: ALSO accepts 2+ links to individual vehicle pages, for sites whose
    listing doesn't print VINs (they appear only on each car's own page)."""
    try:
        response = open_page(page, url)
    except Exception:
        return False
    if response is not None and response.status >= 400:
        return False
    if is_used_url(page.url):
        return False  # the address redirected us to used inventory
    if len(find_vins(page.content())) >= 2:
        return True
    return not strict and count_vehicle_links(page, page.url) >= 2


def related_site(url, home_url):
    """True if a different domain clearly belongs to the same dealer: it contains the most
    distinctive part of the homepage's domain
    (e.g. downtownchicago.porsche.com -> porschedowntownchicago.com)."""
    home_host = urlparse(home_url).netloc.lower()
    host = urlparse(url).netloc.lower()
    labels = [part for part in home_host.split(".")[:-1] if part != "www"]
    if not labels or host == home_host:
        return False
    return max(labels, key=len) in host


def rank_offsite_links(page, home_url):
    """Links to the dealer's OTHER domain whose wording AND address both say new inventory."""
    scores = {}
    for link in collect_links(page):
        href = link["href"].split("#")[0]
        if not href.startswith("http") or same_site(href, home_url):
            continue
        if not related_site(href, home_url):
            continue
        points = score_link(link["text"], href)
        if points >= 15:  # needs the wording (10) AND the address pattern (5)
            scores[href] = max(points, scores.get(href, 0))
    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    return [href for href, points in ranked]


def find_inventory_page(page, home_url):
    """Leave the browser on the new-inventory page and return its URL, or None.

    Candidates, in order: the best homepage links, common platform addresses, then
    (last resort) a link to the dealer's own other domain.
    Pass 1 accepts a page only if it shows real VINs: the normal test.
    Pass 2 runs ONLY if pass 1 finds nothing, and also accepts a listing whose cars
    link to their own pages (for sites that don't print VINs on the listing)."""
    ranked = rank_links(page, home_url)[:4]
    offsite = rank_offsite_links(page, home_url)[:2]  # read now, before we navigate away
    fallback = [urljoin(home_url, path) for path in config.NEW_INVENTORY_FALLBACK_PATHS]

    candidates = []
    for url in ranked + fallback + offsite:
        if url not in candidates:
            candidates.append(url)

    for strict in (True, False):
        for url in candidates:
            if is_inventory_page(page, url, strict):
                return page.url
    return None
