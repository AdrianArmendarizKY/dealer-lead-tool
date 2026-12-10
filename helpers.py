"""
Small shared tools used by more than one stage.
"""
import re

import config

VIN_REGEX = re.compile(config.VIN_PATTERN, re.IGNORECASE)

# Each VIN character is converted to a number for the check-digit math
VIN_VALUES = {
    **{str(digit): digit for digit in range(10)},
    "A": 1, "B": 2, "C": 3, "D": 4, "E": 5, "F": 6, "G": 7, "H": 8,
    "J": 1, "K": 2, "L": 3, "M": 4, "N": 5, "P": 7, "R": 9,
    "S": 2, "T": 3, "U": 4, "V": 5, "W": 6, "X": 7, "Y": 8, "Z": 9,
}
VIN_WEIGHTS = [8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2]


def is_valid_vin(vin):
    """True if the 9th character matches the VIN check-digit math."""
    vin = vin.upper()
    if len(vin) != 17 or any(char not in VIN_VALUES for char in vin):
        return False
    total = sum(VIN_VALUES[char] * weight for char, weight in zip(vin, VIN_WEIGHTS))
    remainder = total % 11
    expected = "X" if remainder == 10 else str(remainder)
    return vin[8] == expected


def find_vins(text):
    """Return every real VIN found in a piece of text, in order, without repeats."""
    found = []
    for match in VIN_REGEX.findall(text):
        vin = match.upper()
        if is_valid_vin(vin) and vin not in found:
            found.append(vin)
    return found


def dismiss_popups(page):
    """Close cookie banners and pop-ups that can cover buttons.
    Tries 'deny/reject' choices first (see POPUP_BUTTON_TEXT in config.py)."""
    clicked = 0
    for phrase in config.POPUP_BUTTON_TEXT:
        pattern = re.compile(rf"\b{re.escape(phrase)}\b", re.IGNORECASE)
        buttons = page.get_by_role("button", name=pattern)
        try:
            count = min(buttons.count(), 3)
        except Exception:
            continue
        for index in range(count):
            button = buttons.nth(index)
            try:
                if button.is_visible():
                    button.click(timeout=2000)
                    page.wait_for_timeout(500)
                    clicked += 1
                    break
            except Exception:
                continue
        if clicked >= 2:  # one banner plus one promo pop-up is plenty
            break
    return clicked


def open_page(page, url, attempts=2):
    """Go to a URL, give its JavaScript time to build the page, then clear pop-ups.
    A slow site gets one retry before we give up."""
    for attempt in range(attempts):
        try:
            response = page.goto(url, wait_until="domcontentloaded")
            break
        except Exception:
            if attempt == attempts - 1:
                raise
            page.wait_for_timeout(2000)
    try:
        page.wait_for_load_state("networkidle", timeout=10000)
    except Exception:
        pass  # some sites never go fully quiet; that's okay
    page.wait_for_timeout(config.SHORT_WAIT_MS)
    dismiss_popups(page)
    return response
