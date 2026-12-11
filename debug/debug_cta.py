import argparse, json
from playwright.sync_api import sync_playwright
from helpers import open_page

PROBE_JS = """() => {
    const out = [];
    const want = /interest|detail/i;
    for (const img of document.querySelectorAll('img')) {
        const r = img.getBoundingClientRect();
        if (r.width < 150) continue;  // only big banner-sized images
        const c = img.closest('a, button, [role=button], [onclick]');
        out.push({kind: 'big image', alt: (img.alt || '').slice(0, 60),
                  file: (img.src || '').split('/').pop().slice(0, 50),
                  wrapped_in: c ? c.tagName + ' ' + (c.getAttribute('href') || '').slice(0, 70) : null});
    }
    for (const el of document.querySelectorAll('*')) {
        if (el.children.length) continue;
        const t = (el.textContent || '').trim();
        if (t && t.length < 80 && want.test(t)) out.push({kind: 'text', tag: el.tagName, text: t.slice(0, 60)});
    }
    let shadows = 0;
    for (const el of document.querySelectorAll('*')) if (el.shadowRoot) shadows++;
    out.push({kind: 'shadow roots', count: shadows});
    return out;
}"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--headed", action="store_true")
    args = ap.parse_args()
    with sync_playwright() as p:
        b = p.chromium.launch(headless=not args.headed)
        page = b.new_page(viewport={"width": 1366, "height": 900})
        open_page(page, args.url)
        for f in page.frames:
            try:
                rows = f.evaluate(PROBE_JS)
            except Exception:
                continue
            if len(rows) <= 1 and rows and rows[0].get("count", 0) == 0:
                continue  # frame with nothing interesting
            print(f"\n=== frame: {(f.url or '')[:90]}")
            for r in rows:
                print("  ", json.dumps(r))
        b.close()


if __name__ == "__main__":
    main()
