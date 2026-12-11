import argparse
from playwright.sync_api import sync_playwright
from helpers import open_page


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url", help="vehicle details page URL")
    ap.add_argument("--headed", action="store_true")
    args = ap.parse_args()

    with sync_playwright() as p:
        b = p.chromium.launch(headless=not args.headed)
        page = b.new_page(viewport={"width": 1366, "height": 900})
        open_page(page, args.url)
        for _ in range(4):
            page.mouse.wheel(0, 2000)
            page.wait_for_timeout(800)

        print("URL:", page.url)

        print(f"\nFrames: {len(page.frames)}")
        for f in page.frames:
            print("  ", (f.url or "")[:120])

        inputs = page.evaluate("""() => {
            const out = [];
            for (const el of document.querySelectorAll('input, textarea, select')) {
                const r = el.getBoundingClientRect();
                if (r.width < 2 || r.height < 2) continue;
                out.push({tag: el.tagName, type: el.getAttribute('type'),
                          name: el.getAttribute('name'), ph: el.getAttribute('placeholder')});
            }
            return out.slice(0, 25);
        }""")
        print(f"\nVisible form fields already on the page: {len(inputs)}")
        for i in inputs:
            print("  ", i)

        btns = page.evaluate("""() => {
            const out = [], seen = new Set();
            for (const el of document.querySelectorAll(
                    "button, a[href], [role='button'], [onclick], input[type='button'], input[type='submit']")) {
                const r = el.getBoundingClientRect();
                if (r.width < 2 || r.height < 2) continue;
                let t = (el.innerText || el.value || '').trim().replace(/\\s+/g, ' ');
                if (!t || t.length > 40 || seen.has(t)) continue;
                seen.add(t);
                out.push(t);
            }
            return out.slice(0, 60);
        }""")
        print(f"\nVisible clickable labels ({len(btns)}):")
        for t in btns:
            print("   -", t)

        b.close()


if __name__ == "__main__":
    main()
