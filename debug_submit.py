import argparse, json
from playwright.sync_api import sync_playwright
from helpers import open_page
import lead_form

ANCESTORS_JS = """el => {
    const out = []; let n = el, lv = 0;
    while (n && lv < 10) {
        out.push({lv, tag: n.tagName, role: n.getAttribute && n.getAttribute('role'),
                  aria_modal: n.getAttribute && n.getAttribute('aria-modal'),
                  cls: (n.className || '').toString().slice(0, 60)});
        n = n.parentElement; lv++;
    }
    return out;
}"""

BUTTONS_JS = """() => Array.from(document.querySelectorAll(
        "button, input[type=submit], input[type=button], [role=button]"))
    .filter(b => { const r = b.getBoundingClientRect(); return r.width > 2 && r.height > 2; })
    .map(b => ({tag: b.tagName, type: b.getAttribute('type'),
                text: (b.innerText || b.value || b.getAttribute('aria-label') || '').trim().replace(/\\s+/g, ' ').slice(0, 40)}))
    .filter(b => /verif|avail|submit|send|request|check|confirm|get/i.test(b.text))"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("urls", nargs="+", help="vehicle details page URL(s)")
    args = ap.parse_args()
    with sync_playwright() as p:
        b = p.chromium.launch(headless=False)
        for url in args.urls:
            page = b.new_page(viewport={"width": 1366, "height": 900})
            open_page(page, url)
            form, how = lead_form.open_lead_form(page, None)
            print(f"\n##### {url}\nform: {how}")
            if form:
                print("form's parent chain:")
                for row in form.evaluate(ANCESTORS_JS):
                    print("   ", json.dumps(row))
            for f in page.frames:
                try:
                    buttons = f.evaluate(BUTTONS_JS)
                except Exception:
                    continue
                if buttons:
                    print(f"submit-like buttons in frame {(f.url or '')[:70]}:")
                    for btn in buttons:
                        print("   ", json.dumps(btn))
            page.close()
        b.close()


if __name__ == "__main__":
    main()
