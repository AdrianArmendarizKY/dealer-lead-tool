import argparse, json
from playwright.sync_api import sync_playwright
from helpers import open_page, find_vins
import vehicle, config


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url", help="inventory page URL")
    ap.add_argument("--headed", action="store_true")
    args = ap.parse_args()

    with sync_playwright() as p:
        b = p.chromium.launch(headless=not args.headed)
        page = b.new_page(viewport={"width": 1366, "height": 900})
        open_page(page, args.url)
        for _ in range(6):
            page.mouse.wheel(0, 2000)
            page.wait_for_timeout(1000)

        vins = list(dict.fromkeys(find_vins(page.content())))
        print("VINs on page:", len(vins), vins[:3])
        if not vins:
            b.close()
            return
        vin = vins[0]
        print("Target VIN:", vin)

        vehicle.clear_markers(page)
        marked = page.evaluate(vehicle.CLICK_INTO_VEHICLE_JS, vin)
        print("JS marked a clickable element:", marked)

        if marked:
            info = page.evaluate("""() => {
                const el = document.querySelector("[data-leadtool-vehicle='1']");
                if (!el) return null;
                return {tag: el.tagName, href: el.getAttribute('href'),
                        role: el.getAttribute('role'), onclick: el.hasAttribute('onclick'),
                        cursor: getComputedStyle(el).cursor,
                        cls: (el.className || '').toString().slice(0, 120),
                        html: (el.outerHTML || '').slice(0, 300)};
            }""")
            print("Marked element:", json.dumps(info, indent=2))
            before = page.url
            try:
                page.locator("[data-leadtool-vehicle='1']").first.click(timeout=4000)
                print("Clicked OK")
            except Exception as e:
                print("Click failed:", e)
            page.wait_for_timeout(3000)
            print("URL before:", before)
            print("URL after: ", page.url)
            after = list(dict.fromkeys(find_vins(page.content())))
            print("VIN count after:", len(after),
                  "| target in url:", vin in find_vins(page.url),
                  "| target in page:", vin in after)
        else:
            diag = page.evaluate("""(vin) => {
                let t = null;
                for (const el of document.querySelectorAll('*')) {
                    if ((el.outerHTML || '').includes(vin)) {
                        let ch = false;
                        for (const c of el.children) {
                            if ((c.outerHTML || '').includes(vin)) { ch = true; break; }
                        }
                        if (!ch) { t = el; break; }
                    }
                }
                if (!t) return 'VIN element not found at all';
                const out = []; let n = t, lvl = 0;
                while (n && n !== document.body && lvl < 10) {
                    out.push({lvl, tag: n.tagName,
                              href: n.getAttribute ? n.getAttribute('href') : null,
                              role: n.getAttribute ? n.getAttribute('role') : null,
                              onclick: n.hasAttribute ? n.hasAttribute('onclick') : false,
                              cursor: getComputedStyle(n).cursor,
                              cls: (n.className || '').toString().slice(0, 80)});
                    n = n.parentElement; lvl++;
                }
                return out;
            }""", vin)
            print("Ancestors of the VIN element:")
            print(json.dumps(diag, indent=2))

        b.close()


if __name__ == "__main__":
    main()
