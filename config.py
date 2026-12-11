"""
Settings for the dealer lead tool.

TEST_CONTACT is the fake customer typed into each lead form.
Personal details (email, phone) are loaded from a private .env file.
Everything below it is the list of "clues" the tool uses to recognize
pages, links, and buttons on dealership websites.
"""
import os

from dotenv import load_dotenv

load_dotenv()  # reads TEST_EMAIL and TEST_PHONE from .env

# ---------------------------------------------------------------
# Test customer details typed into the lead form
# ---------------------------------------------------------------
TEST_CONTACT = {
    "first_name": "Test",
    "last_name": "Lead",
    "full_name": "Test Lead",
    "email": os.getenv("TEST_EMAIL", "test@example.com").strip(),
    "phone": os.getenv("TEST_PHONE", "").strip(),
    "zip": "60018",
    "message": "Automated test submission - please disregard.",
}

# ---------------------------------------------------------------
# Stage 2: clues that a link leads to NEW vehicle inventory
# ---------------------------------------------------------------
NEW_INVENTORY_LINK_TEXT = [
    "new inventory", "new vehicles", "shop new", "new cars", "search new",
    "view new", "all new", "new vehicle inventory",
]

NEW_INVENTORY_URL_HINTS = [
    "new-inventory", "new-vehicles", "searchnew", "inventory/new",
    "new-cars", "/new/", "type=new", "condition=new",
]

# Common inventory addresses to try directly if no link is found
NEW_INVENTORY_FALLBACK_PATHS = [
    "/new-inventory/index.htm",  # Dealer.com sites
    "/new-vehicles/",            # Dealer Inspire sites
    "/searchnew.aspx",           # DealerOn sites
    "/inventory/new",
    "/new-inventory/",
]

# Words that mean a link is NOT new inventory
EXCLUDE_WORDS = [
    "used", "pre-owned", "preowned", "certified", "cpo",
    "service", "parts", "finance", "trade",
]

# Whole words in a page ADDRESS that mean it is used inventory, not new
# ("pre-owned" is joined to "preowned" before checking)
USED_WORDS = ["used", "preowned", "certified", "cpo"]

# ---------------------------------------------------------------
# Stage 3: clues that a link leads to a single vehicle's page
# ---------------------------------------------------------------
# A VIN is 17 letters/numbers and never uses I, O, or Q
VIN_PATTERN = r"\b[A-HJ-NPR-Z0-9]{17}\b"

VEHICLE_PAGE_URL_HINTS = ["vehicle-details", "/vdp", "/new/", "detail", "/inventory/"]

# ---------------------------------------------------------------
# Stage 4: lead form buttons and confirmation messages
# ---------------------------------------------------------------
# Buttons that open a lead form on a vehicle page
LEAD_BUTTON_WORDS = [
    ["avail"],              # Check Availability, Is This Available?
    ["request", "info"],    # Request Info, Request More Information
    ["question"],           # Ask a Question
    ["quote"],              # Get a Quote
    ["message"],            # Send Us a Message
    ["inquir"],             # Inquire, Inquiry
    ["interest"],           # I'm Interested
    ["unlock"],             # Unlock Price, Unlock Discount
    ["price"],              # Get e-Price, Get Today's Price, Out the Door Price
    ["ask"],               # Ask About This Vehicle, Ask a Question
    ["detail"],            # Get More Details (opens an inquiry form)
    ["enquir"],            # Make an Enquiry, Enquire Now (British spelling)
    ["contact"],            # Contact Us (last: often a general page)
]

# Tried only after everything else (including links to a form page) fails:
# a lead about this car, but not a plain inquiry
LAST_RESORT_BUTTON_WORDS = [
    ["test", "drive"],      # Request a Test Drive
]

# Submit-button words that mark a PROMO or TOOL form, not a vehicle inquiry
# (reward/gift offers, payment calculators, shipping quotes, credit/trade tools).
# A form whose submit button says one of these is skipped.
PROMO_BUTTON_WORDS = ["claim", "reward", "gift", "bonus", "payment", "shipp",
                      "qualif", "approv", "credit", "started", "calculat",
                      "trade", "apprais"]

# Phrases in a form's own text or heading that mark a promo or tool form
# (kept narrow on purpose: plain words like "shipping" or "trade" also appear
# in normal inquiry forms and fine print)
PROMO_FORM_WORDS = ["get it shipped", "shipping quote", "shipping cost",
                    "reward card", "gift card", "bonus offer", "sweepstakes",
                    "friend's", "claim", "coupon"]

# Text that means the dealership received the inquiry
CONFIRMATION_TEXT = [
    "thank you", "thanks for", "we have received", "we've received",
    "received your", "submission was successful", "successfully submitted",
    "will be in touch", "will contact you", "someone will",
]

# ---------------------------------------------------------------
# Bot protection: signs that a site showed a block screen.
# The tool only DETECTS these and reports them. It never tries to get past them.
# ---------------------------------------------------------------
BLOCK_TITLES = ["just a moment", "attention required", "access denied",
                "are you a robot", "security check"]
BLOCK_TEXT = ["verify you are human", "checking your browser",
              "checking if the site connection is secure", "you have been blocked",
              "request unsuccessful", "access denied"]
BLOCK_FRAME_HINTS = ["challenges.cloudflare.com", "captcha-delivery.com",
                     "hcaptcha.com", "px-captcha"]

# ---------------------------------------------------------------
# Timing (in milliseconds)
# ---------------------------------------------------------------
PAGE_TIMEOUT_MS = 30000  # longest we wait for a page to load
SHORT_WAIT_MS = 3000     # pause for pop-ups and forms to appear

# ---------------------------------------------------------------
# Pop-ups: buttons that close cookie banners, tried in this order
# ---------------------------------------------------------------
# "Deny/reject" choices come first so the tool shares as little data as possible
POPUP_BUTTON_TEXT = [
    "deny", "reject", "decline", "no thanks", "close", "dismiss",
    "accept", "allow all", "agree", "got it", "ok",
]
