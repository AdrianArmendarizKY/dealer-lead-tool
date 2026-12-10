import argparse, json
from playwright.sync_api import sync_playwright
from helpers import open_page

PROBE_JS = """() => {
    const out = {};
    const imgs = Array.from(document.querySelectorAll('img'));
    const sized = imgs.map(i => { const r = i.getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; });
    out.img_total = imgs.length;
    out.img_120px_plus = sized.filter(([w, h]) => w >= 120 && h >= 60).length;
    out.img_zero_size = sized.filter(([w, h]) => w === 0 || h === 0).length;
    out.img_sizes_sample = sized.slice(0, 12);
    let bg = 0;
    for (const el of document.querySelectorAll('div, a, span, section')) {
        const b = getComputedStyle(el).backgroundImage;
        if (b && b !== 'none' && el.getBoundingClientRect().width >= 120) bg++;
    }
    out.large_background_images = bg;
    out.picture_tags = document.querySelectorAll('picture').length;
    out.canvas_tags = document.querySelectorAll('canvas').length;
    let shadows = 0;
    for (const el of document.querySelectorAll('*')) if (el.shadowRoot) shadows++;
    out.shadow_roots = shadows;
    out.iframes = document.querySelectorAll('iframe').length;

    const chains = [];
    for (const el of document.querySelectorAll('*')) {
        if (el.children.length) continue;
        const t = (el.textContent || '').trim();
        if (!/stock/i.test(t) || t.length > 40) continue;
        const chain = [];
        let n = el, lv = 0;
        while (n && n !== document.body && lv < 10) {
            const r = n.getBoundingClientRect();
            chain.push({lv, tag: n.tagName, cursor: getComputedStyle(n).cursor,
                        role: n.getAttribute('role'), onclick: n.hasAttribute('onclick'),
                        href: n.getAttribute('href'), size: [Math.round(r.width), Math.round(r.height)],
                        cls: (n.className || '').toString().slice(0, 50)});
            n = n.parentElement; lv++;
        }
        chains.push({text: t, chain});
        if (chains.length >= 2) break;
    }
    out.stock_label_chains = chains;
    return out;
}"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url", help="listing page URL")
    ap.add_argument("--headed", action="store_true")
    args = ap.parse_args()
    with sync_playwright() as p:
        b = p.chromium.launch(headless=not args.headed)
        page = b.new_page(viewport={"width": 1366, "height": 900})
        open_page(page, args.url)
        for _ in range(4):
            page.mouse.wheel(0, 1500)
            page.wait_for_timeout(1000)
        print(json.dumps(page.evaluate(PROBE_JS), indent=2))
        b.close()


if __name__ == "__main__":
    main()
