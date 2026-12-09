"""
Stage 4: on the vehicle details page, find the lead form, fill it with the
test contact, submit it, and check whether the site confirmed the submission.
"""
import re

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
SUBMIT_WORDS = re.compile(r"submit|send|request|get|check|confirm|contact|inquire|unlock", re.IGNORECASE)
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
                if form and looks_like_lead_form(form):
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
                if candidate.is_visible():
                    candidate.click(timeout=3000)
                    page.wait_for_timeout(config.SHORT_WAIT_MS)
                    return True
            except Exception:
                continue
    return False


def open_lead_form(page, vin):
    """Return (form, how_it_was_found), or (None, reason)."""
    form = find_lead_form(page)
    if form:
        return form, "form already on page"

    vehicle_url = page.url
    for words in config.LEAD_BUTTON_WORDS:
        if not click_phrase(page, words):
            continue
        # If the button left this car's page for a general page, go back and try another
        if page.url != vehicle_url and vin and vin.lower() not in page.url.lower():
            open_page(page, vehicle_url)
            continue
        form = find_lead_form(page)
        if form:
            return form, f'opened with a button matching "{' '.join(words)}"'
        page.keyboard.press("Escape")  # close a pop-up that had no usable form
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
                if info["required"] or CONSENT_WORDS.search(info["hint"]):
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
def find_submit_button(form):
    """Find the form's submit button."""
    for locator in (form.locator("button[type='submit'], input[type='submit']"),
                    form.get_by_role("button", name=SUBMIT_WORDS)):
        try:
            for index in range(min(locator.count(), 5)):
                button = locator.nth(index)
                if button.is_visible():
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


def explain_no_confirmation(page, post_statuses):
    """Give the most useful clue about why no confirmation appeared."""
    reasons = []
    text = page_text(page)
    error = ERROR_WORDS.search(text)
    if error:
        reasons.append(f'possible form error: "{snippet(text, error.group(0))}"')
    if any(word in frame.url for frame in page.frames
           for word in ("recaptcha", "hcaptcha", "turnstile")):
        reasons.append("a CAPTCHA is on the page")
    if post_statuses:
        reasons.append(f"server answered {post_statuses[-1]} but nothing appeared on screen")
    return "; ".join(reasons) or "no confirmation message appeared"


def submit_lead(page, vin, dry_run, snap):
    """Run Stage 4. `snap` is a function that saves a screenshot by file name."""
    outcome = {"form_found": False, "submitted": False, "confirmed": False,
               "confirmation": None, "note": None}

    form, how = open_lead_form(page, vin)
    if not form:
        outcome["note"] = how
        return outcome
    outcome["form_found"] = True

    filled = fill_form(form)
    outcome["note"] = f"{how}; filled: {', '.join(filled) or 'nothing'}"
    snap("4_form_filled.png")

    if dry_run:
        outcome["confirmation"] = "dry run: form filled but not submitted"
        return outcome

    button = find_submit_button(form)
    if not button:
        outcome["confirmation"] = "no submit button found"
        return outcome

    before_counts = count_phrases(page_text(page))
    before_url = page.url
    post_statuses = []

    def record(response):
        if response.request.method == "POST":
            post_statuses.append(response.status)

    page.on("response", record)
    try:
        button.click(timeout=5000)
        outcome["submitted"] = True
        confirmation = wait_for_confirmation(page, before_counts, before_url)
    finally:
        page.remove_listener("response", record)

    snap("5_after_submit.png")
    if confirmation:
        outcome["confirmed"] = True
        outcome["confirmation"] = confirmation
    else:
        outcome["confirmation"] = explain_no_confirmation(page, post_statuses)
    return outcome
