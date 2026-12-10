"""
Stage 2: starting from the homepage, find and open the NEW vehicle inventory page.
"""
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


def is_inventory_page(page, url):
    """Open a candidate page and confirm it lists vehicles (at least 2 real VINs)."""
    try:
        response = open_page(page, url)
    except Exception:
        return False
    if response is not None and response.status >= 400:
        return False
    if is_used_url(page.url):
        return False  # the address redirected us to used inventory
    return len(find_vins(page.content())) >= 2


def find_inventory_page(page, home_url):
    """Leave the browser on the new-inventory page and return its URL, or None."""
    tried = set()

    # First choice: the best-looking links from the homepage
    for url in rank_links(page, home_url)[:4]:
        tried.add(url)
        if is_inventory_page(page, url):
            return page.url

    # Backup plan: common inventory addresses used by big dealer website platforms
    for path in config.NEW_INVENTORY_FALLBACK_PATHS:
        url = urljoin(home_url, path)
        if url in tried:
            continue
        tried.add(url)
        if is_inventory_page(page, url):
            return page.url

    return None
