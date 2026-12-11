"""
Stage 4: on the vehicle details page, find the lead form, fill it with the
test contact, submit it, and check whether the site confirmed the submission.
"""
import re
from urllib.parse import urlparse

import config
from helpers import open_page

# Collects what we need to know about one form field, in a single browser call
FIELD_INFO_JS = """el => ({
    tag: el.tagName.toLowerCase(),
    type: (el.type || '').toLowerCase(),
    required: el.required || el.getAttribute('aria-required') === 'true',
    hint: [el.name, el.id, el.placeholder, el.getAttribute('aria-label'),
           el.getAttribute('autocomplete'), el.title,
           el.labels ? Array.from(el.labels).map(l => l.innerText).join(' ') : '']
          .join(' ').toLowerCase()
})"""

EMAIL_FIELDS = ("input[type='email'], input[name*='email' i], "
                "input[id*='email' i], input[placeholder*='email' i]")
SKIP_FORM_WORDS = ["social security", "ssn", "date of birth", "monthly income", "password"]
CONSENT_WORDS = re.compile(r"agree|consent|terms|privacy|acknowledge", re.IGNORECASE)
# Optional opt-ins the test contact must NOT be signed up for
MARKETING_WORDS = re.compile(r"marketing|promotional|newsletter|text message|sms|subscribe|special offers",
                             re.IGNORECASE)
SUBMIT_WORDS = re.compile(r"submit|send|request|get|check|confirm|contact|inquire|enquir|unlock|verify|avail"
                          r"|ask|question",
                          re.IGNORECASE)
SKIP_BUTTON_WORDS = re.compile(r"close|cancel|back|reset|clear", re.IGNORECASE)
PROMO_BUTTON = re.compile("|".join(config.PROMO_BUTTON_WORDS), re.IGNORECASE)
# Page tools that look like buttons but never open an inquiry form
OPENER_SKIP = re.compile(r"track price|share|print|compare", re.IGNORECASE)
# Form addresses the form-link fallback must never follow
FORM_LINK_EXCLUDE = config.EXCLUDE_WORDS + ["friend", "share", "print"]
CONFIRM_URL = re.compile(r"thank|confirm|success", re.IGNORECASE)
ERROR_WORDS = re.compile(r"required|invalid|please enter|please provide|not valid", re.IGNORECASE)


# ---------------------------------------------------------------
# Finding the form
# ---------------------------------------------------------------
def container_for(field):
    """Find the form around a field. Some sites skip the <form> tag, so fall back
    to the nearest box that holds at least 3 visible inputs."""
    form = field.locator("xpath=ancestor::form[1]")
    if form.count():
        return form
    box = field.locator("xpath=ancestor::*[count(.//input[not(@type='hidden')]) >= 3][1]")
    return box if box.count() else None


def looks_like_lead_form(form):
    """A lead form asks for a name or phone (a newsletter box only asks for email)."""
    try:
        text = form.inner_text(timeout=2000).lower()
        hints = form.evaluate(
            "f => Array.from(f.querySelectorAll('input, textarea')).map(e => "
            "(e.name||'') + ' ' + (e.id||'') + ' ' + (e.placeholder||'') + ' ' + (e.type||''))"
            ".join(' ').toLowerCase()"
        )
    except Exception:
        return False
    if any(word in text + " " + hints for word in SKIP_FORM_WORDS):
        return False
    # Promo/tool forms often put their giveaway in a heading just above the <form>,
    # so also read the surrounding panel, but only if it is form-sized, not the whole page
    try:
        panel = form.locator("xpath=..").inner_text(timeout=2000).lower()
    except Exception:
        panel = ""
    if len(panel) > 3000:
        panel = ""
    if any(phrase in text + " " + panel for phrase in config.PROMO_FORM_WORDS):
        return False
    return "name" in hints or "name" in text or "phone" in hints or "tel" in hints


def find_lead_form(page):
    """Search the page and any embedded frames for a visible lead form."""
    for frame in page.frames:
        emails = frame.locator(EMAIL_FIELDS)
        try:
            count = min(emails.count(), 10)
        except Exception:
            continue
        for index in range(count):
            email = emails.nth(index)
            try:
                if not email.is_visible():
                    continue
                form = container_for(email)
                # A usable lead form asks for a name/phone AND has a real submit button.
                # Promo and tool forms (rewards, payment calculators...) are skipped.
                if form and looks_like_lead_form(form) and find_submit_button(form):
                    return form
            except Exception:
                continue
    return None


def words_pattern(words):
    """Build a pattern that matches text containing every word start, in any order.
    ["send", "message"] matches "Send Message" and "Send Us a Message"."""
    lookaheads = "".join(rf"(?=.*\b{re.escape(word)})" for word in words)
    return re.compile(lookaheads, re.IGNORECASE | re.DOTALL)


CLICKABLE = "button, a, [role='button'], input[type='button'], input[type='submit']"


def click_element(element):
    """Click like a user. If something covers the element (a sticky bar or a chat
    bubble) and blocks the click, run the element's own click action directly."""
    try:
        element.click(timeout=3000)
        return True
    except Exception:
        pass
    try:
        element.evaluate("el => el.click()")
        return True
    except Exception:
        return False


CLICK_TEXT_JS = """
(words) => {
    document.querySelectorAll('[data-leadtool-lead]').forEach(e => e.removeAttribute('data-leadtool-lead'));
    const lc = words.map(w => w.toLowerCase());
    const isWordChar = (c) => /[a-z0-9]/.test(c);
    const hasWord = (t, w) => {
        let i = t.indexOf(w);
        while (i !== -1) {
            if (i === 0 || !isWordChar(t[i - 1])) return true;
            i = t.indexOf(w, i + 1);
        }
        return false;
    };
    const matches = (t) => {
        t = (t || '').toLowerCase();
        return lc.every(w => hasWord(t, w));
    };
    const visible = (el) => {
        const r = el.getBoundingClientRect();
        if (r.width < 2 || r.height < 2) return false;
        const s = getComputedStyle(el);
        return s.visibility !== 'hidden' && s.display !== 'none' && parseFloat(s.opacity || '1') > 0;
    };
    const clickableish = (el) => {
        if (!el) return false;
        if (el.tagName === 'BUTTON' || el.tagName === 'A') return true;
        const role = el.getAttribute('role');
        if (role === 'button' || role === 'link') return true;
        if (el.hasAttribute('onclick')) return true;
        try { if (getComputedStyle(el).cursor === 'pointer') return true; } catch (e) {}
        return false;
    };
    let best = null, bestLen = 1e9;
    for (const el of document.querySelectorAll("button, a, [role], [onclick], div, span, li, p")) {
        if (!visible(el)) continue;
        const t = (el.innerText || '').trim();
        if (!t || t.length > 60 || !matches(t)) continue;
        if (/track price|share|print|compare/i.test(t)) continue;  // page tools, not lead buttons
        let target = el;
        if (!clickableish(target)) {
            let n = el, lv = 0;
            while (n && n !== document.body && lv < 4) {
                if (clickableish(n)) { target = n; break; }
                n = n.parentElement; lv++;
            }
        }
        if (!clickableish(target)) continue;
        if (t.length < bestLen) { best = target; bestLen = t.length; }
    }
    if (best) { best.setAttribute('data-leadtool-lead', '1'); return true; }
    return false;
}
"""


def click_phrase(page, phrase):
    """Click the first visible button or link whose name or text contains the phrase.
    Tries the browser's button/link roles first, then falls back to matching visible
    text, because many sites use <a> tags with no address as buttons, and the
    browser doesn't count those as buttons or links."""
    words = phrase.split() if isinstance(phrase, str) else phrase
    pattern = words_pattern(words)
    searches = [
        page.get_by_role("button", name=pattern),
        page.get_by_role("link", name=pattern),
        page.locator(CLICKABLE).filter(has_text=pattern),
    ]
    for candidates in searches:
        try:
            count = min(candidates.count(), 5)
        except Exception:
            continue
        for index in range(count):
            candidate = candidates.nth(index)
            try:
                if not candidate.is_visible():
                    continue
                # Real buttons have short labels. Long sentences are usually AI-chat
                # suggestions ("Can I get a quote on...?") that open a chat, not a form.
                if len(candidate.inner_text(timeout=1000).strip()) > 40:
                    continue
                if OPENER_SKIP.search(candidate.inner_text(timeout=1000)):
                    continue
                if click_element(candidate):
                    page.wait_for_timeout(config.SHORT_WAIT_MS)
                    return True
            except Exception:
                continue
    # Fallback: many sites style <div>/<span> as buttons (no button role), which the
    # role/CLICKABLE searches above can't see. Match by visible text and click it.
    try:
        if page.evaluate(CLICK_TEXT_JS, words):
            if not click_element(page.locator("[data-leadtool-lead='1']").first):
                return False
            page.wait_for_timeout(config.SHORT_WAIT_MS)
            page.eval_on_selector_all(
                "[data-leadtool-lead]",
                "els => els.forEach(e => e.removeAttribute('data-leadtool-lead'))")
            return True
    except Exception:
        pass
    return False


FORM_LINK_JS = """(exclude) => {
    document.querySelectorAll('[data-leadtool-formlink]').forEach(e => e.removeAttribute('data-leadtool-formlink'));
    let n = 0;
    for (const el of document.querySelectorAll('a[href], button[href], [data-href]')) {
        const h = (el.getAttribute('href') || el.getAttribute('data-href') || '').toLowerCase();
        if (!h.includes('form')) continue;
        if (exclude.some(w => h.includes(w))) continue;  // skip finance, trade-in, service...
        const r = el.getBoundingClientRect();
        if (r.width < 2 || r.height < 2) continue;
        el.setAttribute('data-leadtool-formlink', String(n++));
        if (n >= 3) break;
    }
    return n;
}"""


def try_form_links(page, vehicle_url, vin=None):
    """Last resort for buttons whose label is a picture: click links/buttons whose
    address points at a form (e.g. Dealer.com's /e-price-form.htm) and look for a form."""
    if page.url != vehicle_url:
        open_page(page, vehicle_url)
    count = page.evaluate(FORM_LINK_JS, FORM_LINK_EXCLUDE)
    for index in range(count):
        if page.url != vehicle_url:
            open_page(page, vehicle_url)
            page.evaluate(FORM_LINK_JS, FORM_LINK_EXCLUDE)
        target = page.locator(f"[data-leadtool-formlink='{index}']").first
        if not click_element(target):
            continue
        page.wait_for_timeout(config.SHORT_WAIT_MS)
        # A form link may open a new page. Keep it only if that page is about THIS car
        # (a site-wide "Contact Us" page is not an inquiry about the vehicle).
        if (page.url.split("#")[0] != vehicle_url.split("#")[0]
                and not tied_to_vehicle(page.url, vehicle_url, vin)):
            continue
        form = find_lead_form(page)
        if form:
            return form
    return None


def reset_page(page, url):
    """Reload the vehicle page. Returns False if the site stopped responding."""
    try:
        open_page(page, url)
        return True
    except Exception:
        return False


def tied_to_vehicle(url, vehicle_url, vin):
    """True if a page we navigated to is still about this car: its address carries the
    VIN, or a long ID (with digits) from the vehicle page's own address, like the
    item ID that Dealer.com puts in its form links."""
    low = (url or "").lower()
    if vin and vin.lower() in low:
        return True
    ids = [token for token in re.findall(r"[a-z0-9]{12,}", urlparse(vehicle_url).path.lower())
           if any(ch.isdigit() for ch in token)]
    return any(token in low for token in ids)


def open_lead_form(page, vin):
    """Return (form, how_it_was_found), or (None, reason).

    Order: a form already on the page; buttons matching LEAD_BUTTON_WORDS; links whose
    address points at a form for this car; and only then the last-resort buttons
    (LAST_RESORT_BUTTON_WORDS, e.g. Request a Test Drive)."""
    form = find_lead_form(page)
    if form:
        return form, "form already on page"

    vehicle_url = page.url
    steps = list(config.LEAD_BUTTON_WORDS) + [None] + list(config.LAST_RESORT_BUTTON_WORDS)
    for words in steps:
        # Start each attempt from a clean page: a previous click may have opened a
        # modal/overlay (a concierge menu or chat) that Escape won't reliably close.
        if page.url != vehicle_url and not reset_page(page, vehicle_url):
            return None, "vehicle page stopped responding while trying buttons"

        if words is None:  # between the normal words and the last resorts
            try:
                form = try_form_links(page, vehicle_url, vin)
            except Exception:
                form = None
            if form:
                return form, "opened with a button that links to a form"
            continue

        if not click_phrase(page, words):
            continue
        # If the button left this car's page for a general page, reset and try another
        if page.url != vehicle_url and not tied_to_vehicle(page.url, vehicle_url, vin):
            continue
        form = find_lead_form(page)
        if form:
            return form, 'opened with a button matching "' + " ".join(words) + '"'
        if not reset_page(page, vehicle_url):  # reload to clear any modal before the next try
            return None, "vehicle page stopped responding while trying buttons"
    return None, "no lead form found"


# ---------------------------------------------------------------
# Filling the form
# ---------------------------------------------------------------
def classify_field(info):
    """Decide which test contact value belongs in a text field."""
    hint, kind, tag = info["hint"], info["type"], info["tag"]
    if tag == "textarea" or any(word in hint for word in ("comment", "message", "question")):
        return "message"
    if kind == "email" or "email" in hint or "e-mail" in hint:
        return "email"
    if kind == "tel" or any(word in hint for word in ("phone", "mobile", "tel")):
        return "phone"
    if "zip" in hint or "postal" in hint:
        return "zip"
    if "first" in hint or "fname" in hint or "given-name" in hint:
        return "first_name"
    if "last" in hint or "lname" in hint or "family-name" in hint:
        return "last_name"
    if "name" in hint:
        return "full_name"
    return None


def digits(text):
    return re.sub(r"\D", "", text)


def type_into(field, value):
    """Fill a field. Phone boxes with auto-formatting sometimes need real keystrokes."""
    field.fill(value)
    current = field.input_value()
    if digits(value) and digits(value) not in digits(current):
        field.fill("")
        field.press_sequentially(value, delay=40)
    elif not current.strip():
        field.press_sequentially(value, delay=40)


def fill_form(form):
    """Fill every field we recognize. Returns a list of what was filled."""
    filled = []
    fields = form.locator("input, textarea, select")
    for index in range(fields.count()):
        field = fields.nth(index)
        try:
            info = field.evaluate(FIELD_INFO_JS)
            kind = info["type"]
            if kind in ("hidden", "submit", "button", "image", "reset", "file", "search"):
                continue

            # Checkboxes are often styled to look custom, so the real box may be invisible
            if kind == "checkbox":
                # Tick a box only if the form requires it, or it is a plain terms/privacy
                # acknowledgement. Never opt the test contact into marketing texts or emails.
                plain_consent = (CONSENT_WORDS.search(info["hint"])
                                 and not MARKETING_WORDS.search(info["hint"]))
                if info["required"] or plain_consent:
                    try:
                        field.check(timeout=2000)
                    except Exception:
                        field.check(force=True, timeout=2000)
                    filled.append("checkbox")
                continue

            if not field.is_visible() or not field.is_enabled():
                continue

            if kind == "radio":
                if info["required"]:
                    field.check(timeout=2000)
                    filled.append("radio")
            elif info["tag"] == "select":
                if not field.input_value():
                    options = field.evaluate(
                        "el => Array.from(el.options).map(o => o.value).filter(v => v)")
                    if options:
                        field.select_option(options[0])
                        filled.append("dropdown")
            else:
                key = classify_field(info)
                if key:
                    type_into(field, config.TEST_CONTACT[key])
                    filled.append(key)
                elif info["required"]:
                    type_into(field, "Test")
                    filled.append("other required field")
        except Exception:
            continue
    return filled


# ---------------------------------------------------------------
# Submitting and checking for confirmation
# ---------------------------------------------------------------
def button_label(button):
    """The words on a button (its text, value or accessible name)."""
    try:
        text = (button.inner_text(timeout=1000) or button.get_attribute("value")
                or button.get_attribute("aria-label") or "")
        return " ".join(text.split())
    except Exception:
        return ""


def find_submit_button(form):
    """Find the form's submit button. Look inside the form first. Many pop-up forms put the
    button in the pop-up's footer, just outside the form, so then look inside the pop-up.
    Without a pop-up, look only two levels up, so we never re-click the page's own opener."""
    scopes = [form]
    try:
        # Prefer a real dialog (role/aria-modal). A class with "modal" in it is often an
        # inner wrapper like "modal-body" that leaves out the footer holding the button.
        dialog = form.locator("xpath=ancestor::*[@role='dialog' or @aria-modal='true'][1]")
        if not dialog.count():
            dialog = form.locator("xpath=ancestor::*[contains(@class,'modal-content') "
                                  "or contains(@class,'modal-dialog')][1]")
        if dialog.count():
            scopes.append(dialog)
        else:
            scopes += [form.locator("xpath=.."), form.locator("xpath=../..")]
    except Exception:
        pass
    for scope in scopes:
        locators = [scope.locator("button[type='submit'], input[type='submit']"),
                    scope.get_by_role("button", name=SUBMIT_WORDS)]
        if scope is form:  # inside the form itself, also accept <a>/<div> buttons by wording
            locators.append(scope.locator(CLICKABLE).filter(has_text=SUBMIT_WORDS))
        for locator in locators:
            try:
                for index in range(min(locator.count(), 5)):
                    button = locator.nth(index)
                    if not button.is_visible():
                        continue
                    label = button_label(button)
                    # Skip close/cancel buttons, and promo or tool buttons ("Claim",
                    # "Get Your Reward", "Show My Payments") that belong to other forms
                    if SKIP_BUTTON_WORDS.search(label) or PROMO_BUTTON.search(label):
                        continue
                    return button
            except Exception:
                continue
    return None


def page_text(page):
    """All visible text on the page, including embedded frames, in lowercase."""
    texts = []
    for frame in page.frames:
        try:
            texts.append(frame.locator("body").inner_text(timeout=2000))
        except Exception:
            pass
    return " ".join(texts).lower()


def count_phrases(text):
    return {phrase: text.count(phrase) for phrase in config.CONFIRMATION_TEXT}


def snippet(text, phrase):
    """A short piece of text around a phrase, for the report."""
    start = max(text.find(phrase) - 40, 0)
    return " ".join(text[start:start + 140].split())


def wait_for_confirmation(page, before_counts, before_url):
    """Watch for up to ~10 seconds for NEW thank-you text or a thank-you page."""
    for _ in range(10):
        page.wait_for_timeout(1000)
        if page.url != before_url and CONFIRM_URL.search(page.url):
            return f"redirected to {page.url}"
        text = page_text(page)
        for phrase, count in count_phrases(text).items():
            if count > before_counts[phrase]:
                return f'"{snippet(text, phrase)}"'
    return None


def safe_text(locator):
    """Visible text of an element, or "" if it has disappeared."""
    try:
        return locator.inner_text(timeout=2000)
    except Exception:
        return ""


def explain_no_confirmation(page, form, before_form_text, post_statuses):
    """Give the most useful clue about why no confirmation appeared.
    Error words are looked for only INSIDE the lead form, and only if they appeared
    after Submit, so unrelated page text (e.g. a directions widget) can't mislead."""
    reasons = []
    if any(word in frame.url for frame in page.frames
           for word in ("recaptcha", "hcaptcha", "turnstile")):
        reasons.append("a CAPTCHA is on the page and may have rejected the automated submission")
    form_text = safe_text(form).lower()
    before = before_form_text.lower()
    for match in ERROR_WORDS.finditer(form_text):
        if match.group(0).lower() not in before:
            reasons.append(f'possible form error: "{snippet(form_text, match.group(0).lower())}"')
            break
    if post_statuses:
        reasons.append(f"server answered {post_statuses[-1]} but nothing appeared on screen")
    return "; ".join(reasons) or "no confirmation message appeared"


def submit_lead(page, vin, dry_run, snap):
    """Run Stage 4. `snap` is a function that saves a screenshot by file name."""
    outcome = {"form_found": False, "submitted": False, "confirmed": False,
               "confirmation": None, "note": None, "submit_button": None}

    form, how = open_lead_form(page, vin)
    if not form:
        outcome["note"] = how
        return outcome
    outcome["form_found"] = True

    filled = fill_form(form)
    outcome["note"] = f"{how}; filled: {', '.join(filled) or 'nothing'}"
    snap("4_form_filled.png")

    button = find_submit_button(form)
    if button:
        outcome["submit_button"] = button_label(button) or "(unlabeled button)"
    if dry_run:
        if button:
            outcome["confirmation"] = (f'dry run: form filled; would click '
                                       f'"{outcome["submit_button"]}" (not clicked)')
        else:
            outcome["confirmation"] = "dry run: form filled, but no submit button found"
        return outcome

    if not button:
        outcome["confirmation"] = "no submit button found"
        return outcome

    before_counts = count_phrases(page_text(page))
    before_form_text = safe_text(form)
    before_url = page.url
    post_statuses = []

    def record(response):
        if response.request.method == "POST":
            post_statuses.append(response.status)

    page.on("response", record)
    try:
        # click_element runs the button's own click if a pop-up (e.g. a promo) covers it.
        # It acts on THIS button only, so it can never land on the pop-up instead.
        if not click_element(button):
            raise RuntimeError("could not click the submit button")
        outcome["submitted"] = True
        confirmation = wait_for_confirmation(page, before_counts, before_url)
    finally:
        page.remove_listener("response", record)

    snap("5_after_submit.png")
    if confirmation:
        outcome["confirmed"] = True
        outcome["confirmation"] = confirmation
    else:
        outcome["confirmation"] = explain_no_confirmation(page, form, before_form_text, post_statuses)
    return outcome
