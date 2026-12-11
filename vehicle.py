"""
Stage 3: on the inventory page, pick one vehicle and open its details page.
"""
import re
from urllib.parse import urlparse

import config
from helpers import find_vins, is_used_url, open_page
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


CLICK_INTO_VEHICLE_JS = """
(vin) => {
    const vinUpper = vin.toUpperCase();

    const isHidden = (el) => {
        if (!el) return true;
        try {
            if (el.closest('[class*=\"acsb\"], [aria-hidden=\"true\"], .sr-only, .acsb-sr-only')) return true;
        } catch (e) {}
        const r = el.getBoundingClientRect();
        if (r.width < 2 || r.height < 2) return true;
        const s = getComputedStyle(el);
        if (s.visibility === 'hidden' || s.display === 'none' || parseFloat(s.opacity || '1') === 0) return true;
        return false;
    };

    // Most specific VISIBLE element whose content holds this VIN
    let target = null;
    for (const el of document.querySelectorAll('*')) {
        if (isHidden(el)) continue;
        if (!(el.outerHTML || '').toUpperCase().includes(vinUpper)) continue;
        let childHas = false;
        for (const c of el.children) {
            if (!isHidden(c) && (c.outerHTML || '').toUpperCase().includes(vinUpper)) { childHas = true; break; }
        }
        if (!childHas) { target = el; break; }
    }
    if (!target) return false;

    const isFilterLink = (el) => {
        if (el.tagName !== 'A') return false;
        const h = el.getAttribute('href') || '';
        if (h.toUpperCase().includes(vinUpper)) return false;
        const low = h.toLowerCase();
        if (low.includes('paymenttype=') || low.includes('years=') ||
            low.includes('instock=') || low.includes('intransit=')) return true;
        if (low.includes('/inventory/')) {
            const after = (low.split('?')[0].split('#')[0].split('/inventory/')[1] || '');
            if (after.split('/').filter(Boolean).length >= 3) return true;
        }
        return false;
    };
    const isClickable = (el) => {
        if (!el || el === document.body) return false;
        if (isHidden(el)) return false;
        if (isFilterLink(el)) return false;
        if (el.tagName === 'A' && el.getAttribute('href')) return true;
        if (el.tagName === 'BUTTON') return true;
        const role = el.getAttribute('role');
        if (role === 'button' || role === 'link') return true;
        if (el.hasAttribute('onclick')) return true;
        try { if (getComputedStyle(el).cursor === 'pointer') return true; } catch (e) {}
        return false;
    };

    // Nearest clickable ancestor (the card is usually clickable)
    let node = target, levels = 0;
    while (node && node !== document.body && levels < 12) {
        if (isClickable(node)) { node.setAttribute('data-leadtool-vehicle', '1'); return true; }
        node = node.parentElement; levels++;
    }

    // A clickable control inside the card (skip filter links)
    let card = target;
    for (let i = 0; i < 5 && card.parentElement && card.parentElement !== document.body; i++) card = card.parentElement;
    for (const c of card.querySelectorAll("a[href], button, [role='button'], [role='link'], [onclick]")) {
        if (isClickable(c)) { c.setAttribute('data-leadtool-vehicle', '1'); return true; }
    }

    // Last resort: mark a card-sized block and let the click fire its JS handler
    let big = target, lvl2 = 0;
    while (big && big !== document.body && lvl2 < 10) {
        const r = big.getBoundingClientRect();
        if (r.height >= 150 && r.width >= 150 && r.width <= window.innerWidth * 0.9) {
            big.setAttribute('data-leadtool-vehicle', '1');
            return true;
        }
        big = big.parentElement; lvl2++;
    }
    return false;
}
"""


def clear_markers(page):
    """Remove vehicle markers left over from a previous attempt."""
    try:
        page.eval_on_selector_all(
            "[data-leadtool-vehicle]",
            "els => els.forEach(e => e.removeAttribute('data-leadtool-vehicle'))",
        )
    except Exception:
        pass


def looks_like_vehicle_page(page, vin, listing_vin_count):
    """True only if we landed on a single-vehicle page, not another listing."""
    if is_used_url(page.url or ""):
        return False
    url = page.url or ""
    low = url.lower()
    if vin in find_vins(url):
        return True
    page_vins = list(dict.fromkeys(find_vins(page.content())))
    if vin not in page_vins:
        return False
    # A details-style URL (viewdetails, vehicle-details, ...) that isn't a listing.
    path = low.split("?")[0]
    if (any(hint in low for hint in config.VEHICLE_PAGE_URL_HINTS)
            and "/inventory/new" not in path and "/inventory/used" not in path):
        return True
    # Otherwise: a details page shows one car; a listing shows many.
    return len(page_vins) <= max(3, listing_vin_count // 4)


def best_vehicle_link(page, base_url):
    """Return a link on the current page that points at ONE car (VIN in the URL)."""
    best, best_points = None, 0
    for link in collect_links(page):
        href = link["href"].split("#")[0]
        if not href.startswith("http") or not same_site(href, base_url):
            continue
        points = score_vehicle_link(href, base_url)
        if points > best_points:
            best_points, best = points, href
    return best if best_points >= 20 else None


TILE_JS = """() => {
    document.querySelectorAll('[data-leadtool-tile]').forEach(e => e.removeAttribute('data-leadtool-tile'));
    const clickable = (el) => {
        if (el.tagName === 'A' || el.tagName === 'BUTTON') return true;
        const role = el.getAttribute('role');
        if (role === 'button' || role === 'link') return true;
        if (el.hasAttribute('onclick')) return true;
        try { return getComputedStyle(el).cursor === 'pointer'; } catch (e) { return false; }
    };
    const cardSized = (el) => {
        const r = el.getBoundingClientRect();
        return r.width >= 150 && r.height >= 150 && r.width <= window.innerWidth * 0.9 && r.height <= 1200;
    };
    const inChrome = (el) => !!el.closest('header, nav, footer');
    const climb = (start) => {
        let n = start, lv = 0;
        while (n && n !== document.body && lv < 8) {
            if (clickable(n)) return n;
            n = n.parentElement; lv++;
        }
        return null;
    };
    const found = new Set();

    // 1. Car photos: <img> tags OR CSS background images
    for (const el of document.querySelectorAll('img, div, a, span, section')) {
        if (inChrome(el)) continue;
        const r = el.getBoundingClientRect();
        if (r.width < 120 || r.height < 60) continue;
        const isPhoto = el.tagName === 'IMG' ||
            (getComputedStyle(el).backgroundImage || 'none') !== 'none';
        if (!isPhoto) continue;
        const card = climb(el);
        if (card && cardSized(card)) found.add(card);
    }

    // 2. Card-sized elements that declare themselves links/buttons but have no address
    for (const el of document.querySelectorAll('[role="link"], [role="button"]')) {
        if (inChrome(el) || el.getAttribute('href')) continue;
        if (cardSized(el)) found.add(el);
    }

    // Keep only the outermost card when one candidate sits inside another
    const all = Array.from(found);
    const list = all.filter(el => !all.some(o => o !== el && o.contains(el)));
    list.sort((a, b) => (a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING) ? -1 : 1);
    list.slice(0, 6).forEach((el, i) => el.setAttribute('data-leadtool-tile', String(i)));
    return Math.min(list.length, 6);
}"""


def open_vehicle_by_tile(page, listing_url):
    """For listings that hide the VIN on their tiles: click photo tiles one at a time
    and accept a landing page only if its address carries a valid VIN."""
    if page.url != listing_url:
        open_page(page, listing_url)
    count = page.evaluate(TILE_JS)
    print(f"    Stage 3: no VINs shown on the tiles; trying {count} photo tiles", flush=True)
    for index in range(count):
        start_url = page.url
        target = page.locator(f"[data-leadtool-tile='{index}']").first
        try:
            target.click(timeout=5000)
        except Exception:
            try:
                target.evaluate("el => el.click()")
            except Exception:
                continue
        try:
            page.wait_for_load_state("domcontentloaded", timeout=15000)
        except Exception:
            pass
        page.wait_for_timeout(config.SHORT_WAIT_MS)
        vins = find_vins(page.url or "")
        if page.url != start_url and vins and not is_used_url(page.url):
            return page.url, vins[0]
        open_page(page, listing_url)   # not a car page: go back and try the next tile
        page.evaluate(TILE_JS)         # markers are lost on reload, so mark again
    return None, None


def open_vehicle_by_click(page, inventory_url):
    """Fallback for click-only tiles. Some sites nest a model grid -> model
    listing -> vehicle page. At each level we first try a real per-car link,
    then fall back to clicking a tile to drill one level deeper."""
    if page.url.rstrip("/") != inventory_url.rstrip("/"):
        open_page(page, inventory_url)
    current_url = inventory_url

    for level in range(3):
        # 1. If this page exposes a real per-car link, just open it.
        link = best_vehicle_link(page, current_url)
        if link:
            print("    Stage 3: opening a vehicle link from the listing", flush=True)
            vin = open_vehicle_page(page, link)
            if vin and looks_like_vehicle_page(page, vin, 1):
                return page.url, vin
            open_page(page, current_url)

        # 2. Otherwise click a tile to navigate into the car or a narrower listing.
        vins = list(dict.fromkeys(find_vins(page.content())))
        count = len(vins)
        if not count:
            break
        print(f"    Stage 3: {count} vehicles on this page; clicking in (pass {level + 1})", flush=True)
        progressed = False
        for vin in vins[:8]:
            clear_markers(page)
            start_url = page.url
            if not page.evaluate(CLICK_INTO_VEHICLE_JS, vin):
                continue
            try:
                page.locator("[data-leadtool-vehicle='1']").first.click(timeout=5000)
            except Exception:
                open_page(page, current_url)
                continue
            page.wait_for_timeout(config.SHORT_WAIT_MS)
            if page.url == start_url:
                continue
            if looks_like_vehicle_page(page, vin, count):
                return page.url, vin
            new_vins = list(dict.fromkeys(find_vins(page.content())))
            if 0 < len(new_vins) < count:
                print(f"    Stage 3: drilled into a narrower listing ({len(new_vins)} vehicles)", flush=True)
                current_url = page.url
                progressed = True
                break
            open_page(page, current_url)
        if not progressed:
            url, vin = open_vehicle_by_tile(page, current_url)
            if url:
                return url, vin
            break
    return None, None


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

    # Fallback: cars are click-only tiles with no real links
    return open_vehicle_by_click(page, inventory_url)
