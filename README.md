# Dealer Lead Tool

A command-line tool that takes a car dealership's homepage URL as input and:

1. finds the dealership's **new-vehicle inventory** page,
2. picks a vehicle and opens its **vehicle details page**,
3. fills that vehicle's **inquiry form** with test contact details, submits it, and reports whether the dealership **confirmed** it.

This tool is built with **Python** and **Playwright**, and makes no LLM calls. Decisions that the tool makes are based on hard-coded rules, such as link wording, page addresses, VINs, button wording, and form fields. Rules live in `config.py` and are tunable without touching tool logic.

## Quick start

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt && playwright install chromium
cp .env.example .env   # add a test email and a real phone number

python main.py https://www.exampledealer.com --headed       # run a single dealer website
python main.py https://www.exampledealer.com --headed --dry-run   # fill the form but don't submit
python main.py --file test_urls.txt --headed                # run a batch of websites
```

`--headed` is used because many dealer sites block hidden browsers. This tool saves screenshots of each step and a JSON report in `output/`.

In `.env`, set `TEST_EMAIL` and `TEST_PHONE`. **The phone number should be real and working.** Many dealership forms reject NANP 555 numbers. This project used a free **Google Voice** number set up only for testing, so no personal number is ever submitted.

## How it works

This tool operates in 4 stages: load homepage, find new car inventory, find specific car page, and submit inquiry form. Screenshots and JSON files are saved to assist troubleshooting and rule tuning.

| File | Stage | What it does |
|---|---|---|
| `main.py` | All | Command line, runs each dealership in a fresh browser profile, prints the summary, saves screenshots and the JSON report |
| `inventory.py` | 1–2 | Scores the homepage's links by wording ("New Vehicles") and address ("/new-inventory/"), and confirms a candidate page lists vehicles. Falls back to common platform addresses. |
| `vehicle.py` | 3 | Opens a single vehicle's page, confirmed by a valid **VIN** (checked with its built-in check digit) |
| `lead_form.py` | 4 | Finds the vehicle's inquiry form, fills it, submits it, and watches for a confirmation |
| `helpers.py` | shared | VIN checking, page loading with one retry, cookie-banner handling, bot-protection and used-inventory checks |
| `config.py` | shared | All the "clue" word lists and settings |

Some webpage structural differences that this tool can navigate:
- If new inventory starts with a grid of models, the tool clicks a model and then clicks a car
- If a listing hides VINs on the car tiles, the tool clicks a car photo instead
- This tool was able to handle inventory linked to a manufacturer-hosted page in some test cases
- This tool can identify and click buttons that are styled `<div>`s or pictures with the text baked in
- This tool can find, fill and submit forms inside pop-ups, with the submit button in the pop-up's footer
- This tool can navigate pages covered by promo pop-ups or sticky bars

**Output:**
- The tool prints a live progress line for each stage, then a summary table. Each site gets one status: `CONFIRMED`, `NO CONFIRM` (submitted, with the best clue why no thank-you appeared), `DRY RUN OK`, `BLOCKED` (bot protection), or `FAILED` (with the stage reached).
- Screenshots for every site in `output/<site>/`: `1_homepage`, `2_inventory`, `3_vehicle`, `4_form_filled`, `5_after_submit` (or `error`).
- A full JSON report in `output/results_<date_time>.json`.

## Testing

A core sample of 25 dealerships was selected: 15 dealerships in the Greater Chicago Area and 2 dealerships per geographic region of the U.S. (NE, SE, NW, SW, and South Central). These test websites live in `test_urls.txt`.

Additionally, 8 edge cases were tested and live in `edge_urls.txt`.

| Site | Why it was included |
|---|---|
| **Kia demo store** (Dealer Inspire) | The website vendor's own reference site: a clean baseline for a major platform |
| **Ferrari Lake Forest** | Exotic brand with little or no new inventory listed online |
| **McLaren Chicago** | Custom-built site, British wording ("Make an Enquiry"), no VINs on its listing |
| **Porsche Downtown Chicago** | Starts on a Porsche-hosted page; the real inventory lives on the dealer's own domain |
| **Genesis of Downtown Chicago** | Newer luxury brand on a standard platform |
| **Bill Kay Auto Group** | One site covering five brands, which complicates "find new inventory" |
| **Bob Ridings Ford** | Small-town dealer (Taylorville, IL) with a simpler, smaller site |
| **CarMax** | Sells used cars only, so the correct answer is to refuse |

`priority_urls.txt` includes two Paramount affiliates for end-to-end testing. The tool tested all URLs several times up until the point of clicking the submit form button. In order to eliminate noise for dealerships, only the two Paramount affiliates were actually submitted. Every other site was tested with `--dry-run`, which performs every step up to, but not including, clicking Submit, and reports the exact button it *would* click.

Lastly, `smoke_urls.txt` holds one or two sites per platform, for quick checks after a change.

## Safety rules

- **New vehicles only.** Pages whose address marks them as used, pre-owned or certified are refused, including when a "new" link quietly redirects to used inventory.
- **Inquiry forms only.** The tool skips forms that aren't an inquiry about the chosen car. Incorrect forms would include gift card or reward promos, coupons, payment calculators, shipping quotes, "email to a friend," and site-wide "Contact Us" pages. It also skips any page it navigates to that isn't about that car (the page address must carry the VIN or the car page's own ID).
- **No marketing opt-ins.** It only ticks checkboxes the form *requires*, or simple privacy acknowledgements. Optional texting or marketing opt-ins stay unticked.
- **Bot protection is reported but never bypassed.** The tool waits once since some checks clear on their own, then reports `BLOCKED`. It never clicks, solves or works around a check.
- **Cookies declined when possible.** Cookie banners are answered with "Deny/Reject" first, and each dealership gets a fresh browser profile.

---

## Results (December 10, 2026)

| Test set | Sites | Ready to submit | Notes |
|---|---|---|---|
| Core sample: 25 dealers, Chicago area plus 2 per U.S. region | 25 | **21** | 4 failures, explained under *Known limitations* |
| Edge cases: exotic/luxury, vendor demo, multi-brand, used-only | 8 | **5** | Ferrari and CarMax **correctly refused** (no new inventory online); Bill Kay blocked by bot protection |
| Paramount affiliates | 2 | **2** | Full submissions |
| **Total** | **35** | **28** | **28 of 33** when the two stores with no new inventory are excluded |

**"Ready to submit"** means the tool reached a *new* vehicle's details page, filled *that vehicle's* inquiry form, and found the form's real submit button. Each result was checked by reviewing the tool's screenshots.

### Real submissions

| Dealership | Vehicle | Result |
|---|---|---|
| Ken Garff Honda Downtown (Salt Lake City, UT) | 2026 Honda Ridgeline | **CONFIRMED**: redirected to the dealer's thank-you page, lead ID **9056** |
| Bettenhausen CDJR (Tinley Park, IL) | 2027 Chrysler Pacifica | **Not accepted**: the site's reCAPTCHA rejected the automated submission (reported, not bypassed) |

---

## Known limitations

| Site | What happens | Why |
|---|---|---|
| AutoNation | Inventory page not found | AutoNation runs one shared national inventory for all its stores, with new/used as a filter. Supporting it would need a dedicated adapter. |
| Karl Knauz BMW | No vehicle inquiry form | "Request a Test Drive" opened no form in testing. The only other option is the site-wide contact page, which the tool deliberately refuses. |
| Hendrick (Lexus) | No vehicle inquiry form | The car page offers price tracking, a payment-calculator form and a $500 coupon pop-up, all of which are correctly skipped. "Click for Price" was not investigated further. |
| American Toyota | No vehicle inquiry form | "Ask a Question" did not produce a usable form. The remaining options (share-with-a-friend, site-wide Contact Us) are refused. |
| Bill Kay Auto Group | Blocked | Cloudflare bot protection |
| Bettenhausen CDJR (real submit) | Not accepted | reCAPTCHA on the form |

General limits:
- **Rule-based.** A site that uses wording not yet in `config.py` (a new button label, for example) may need a word added. The `debug/` scripts show exactly where a site fails.
- **Needs a visible browser.** Headless mode is blocked by most dealership sites.
- **End-to-end submission is proven on one platform so far** (Dealer Inspire, one confirmed lead). Every other site was validated by dry run.

## Debugging a site

The `debug/` folder holds inspection scripts. Run them from the project folder as modules:

```bash
python -m debug.debug_lead "<vehicle page URL>" --headed     # which lead button opens what
python -m debug.debug_submit "<vehicle page URL>"            # where the submit button lives
python -m debug.debug_inventory "<inventory URL>" --headed   # VINs and vehicle links on a listing
python -m debug.debug_tiles "<listing URL>" --headed         # car-tile structure on a listing
```
