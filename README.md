# Multi-platform post scheduler

Schedule a batch of posts to **X** and **Bluesky** from a single CSV. Drop captions and images in, run once (X) or on a timer (Bluesky), and the script marks each row as it goes so nothing double-posts.

X is automated through the official web composer (Playwright). Bluesky uses the official API. Facebook / Instagram / Threads rows are detected and skipped until those adapters are filled in.

---

## How scheduling works

| Platform | What the script does | Do you leave it running? |
|----------|----------------------|--------------------------|
| **X** | Opens a browser, types the post, attaches the image, drives X's native date/time picker, and queues the post on X's servers. | No. Run once per batch. X publishes later. |
| **Bluesky** | The API can only post *now*. The script posts rows whose datetime has already arrived and leaves the rest `pending`. | Yes — run every 5–10 minutes (Task Scheduler / cron). |
| Facebook, Instagram, Threads | Not wired up yet. See [Adding other platforms](#adding-other-platforms). | — |

X's native flow is **five steps**, not two. If you stop after Confirm, the post is only a dated draft — it is **not** queued:

1. Open compose, type caption, attach image.
2. Click the toolbar calendar (`scheduleOption`).
3. Set Day / Month / Year / Hour / Minute / AM-PM.
4. Click **Confirm** in the date popup.
5. Back on the compose dialog, a **Will send on…** banner appears. Click the filled **Schedule** button (bottom right) to actually queue it.

`--dry-run` does steps 1–4, checks that Schedule is ready, then **discards** the draft. A live run clicks Schedule in step 5.

---

## Requirements

- Python 3.10+
- Windows, macOS, or Linux
- An X account you can log into in a browser (scheduling is done on [x.com](https://x.com) desktop, which is free)
- Optional: a Bluesky handle + [app password](https://bsky.app/settings/app-passwords)

---

## Setup

```bash
git clone https://github.com/<you>/xpost.git
cd xpost
pip install -r requirements.txt
playwright install chromium
```

Copy the example CSV and put images in `images/`:

```bash
cp posts_example.csv posts.csv          # Windows: copy posts_example.csv posts.csv
mkdir images                            # skip if it already exists
```

Open `main.py` and edit the `CONFIG` block:

```python
CSV_FILE = "posts.csv"
X_PROFILE_DIR = "chrome_profile"        # folder Playwright will create; do not commit it
HEADLESS = False

BLUESKY_HANDLE = "yourname.bsky.social"
BLUESKY_APP_PASSWORD = ""               # app password, never your main password

IMAGE_FOLDER = "images"
IMAGE_PICK_MODE = "sequential"          # or "random"
```

`X_PROFILE_DIR` must be a **dedicated** browser profile for this script. Do not point it at your everyday Chrome profile while Chrome is open — the profiles will fight over the lockfile.

First X run: a Chromium window opens at x.com. Log in, then press Enter in the terminal. The session is saved in `chrome_profile/`, so later runs stay logged in.

---

## CSV format

One row per post. Columns:

| column | meaning |
|--------|---------|
| `platform` | `x` or `bluesky` (`facebook` / `instagram` / `threads` are skipped) |
| `datetime` | `YYYY-MM-DD HH:MM` (24-hour, **local time**). Must be in the **future** for X. |
| `caption` | Post text. Leave blank for image-only. |
| `image_path` | blank = text-only; `auto` = next image from `IMAGE_FOLDER`; or a specific path |
| `status` | Leave `pending`. The script writes `scheduled` / `posted` / `error` / `skipped-empty`. |

Example (`posts_example.csv`):

```csv
platform,datetime,caption,image_path,status
x,2026-09-05 09:00,Good morning! Text-only post on X.,,pending
x,2026-09-05 12:30,Check out this photo,auto,pending
x,2026-09-05 18:00,,auto,pending
x,2026-09-05 20:00,Using a specific image,images/special_photo.jpg,pending
bluesky,2026-09-05 09:15,Good morning from Bluesky,,pending
bluesky,2026-09-05 13:00,With an image this time,auto,pending
```

Only `pending` rows are processed. Re-runs skip anything already `scheduled` or `posted`. To retry a failed row, set its `status` back to `pending`.

If you edit in Excel: **File → Save As → CSV (Comma delimited)**. Don't use Excel's default `.xlsx`. Quotes around captions that contain commas are fine.

---

## Images

Supported extensions: `.jpg` `.jpeg` `.png` `.gif` `.webp`. Bluesky does not accept `.gif` — skip those on Bluesky rows.

`image_path` modes:

- **blank** — text-only
- **`auto`** — picks from `IMAGE_FOLDER`
  - `sequential` — alphabetical, then wraps around
  - `random` — no repeat until every file has been used once
- **a path** — that exact file

Used-image state lives in `images/.image_picker_state.json`. Dry-runs **do** advance this file (a pick is a pick). If sequential mode seems to have skipped ahead after testing, delete that JSON to reset.

---

## Running

Always dry-run first:

```bash
python main.py --dry-run
python main.py --platform x --dry-run
python main.py --platform bluesky --dry-run
```

Then for real:

```bash
python main.py --platform x
python main.py --platform bluesky
python main.py
```

On X runs the terminal waits for:

```
>>> Make sure you are logged in to X, then press Enter to start...
```

If a row fails, the script writes `error_row_<N>.png`, prints the error, and waits for Enter before the next row. Full terminal output is also appended to `run.log` (UTF-8), which is more reliable than PowerShell's console encoding.

### Dry-run vs live (X)

| | `--dry-run` | live |
|---|---|---|
| Types caption, uploads image, sets date/time, clicks Confirm | yes | yes |
| Clicks the final **Schedule** button | no (discards the draft) | yes (queues on X) |
| Updates CSV `status` | no | `scheduled` or `error` |

If dry-run prints `Final Schedule button is enabled`, a live run of that row should queue.

---

## Bluesky on a timer

Bluesky has no native “send later”. Point Task Scheduler (Windows) or cron (macOS/Linux) at:

```bash
python main.py --platform bluesky
```

**Windows Task Scheduler (short version)**

1. Create Basic Task → trigger **Daily**, then enable **Repeat every 10 minutes for 1 day**.
2. Action: start `python.exe` (from `where python`).
3. Arguments: `main.py --platform bluesky`
4. Start in: the project folder (the directory that contains `main.py`).

Each tick only posts rows that are due and flips them to `posted`. Future rows stay `pending`.

---

## Publishing this repo

Do **not** commit:

- `chrome_profile/` — contains your X login cookies
- `posts.csv` — your captions and schedule
- `images/` — unless you intend to ship sample art
- `run.log`, `error_row_*.png`, `__pycache__/`

A `.gitignore` is included for those. Keep `posts_example.csv` as the template.

Change `X_PROFILE_DIR` and Bluesky credentials in `main.py` **before** you push if you ever put real values there. Better: leave them as placeholders and document them here (already the case for Bluesky).

---

## Troubleshooting

When an X row fails, look at **three things in this order**: the terminal error, `run.log`, and `error_row_<N>.png`. The screenshot is what the browser actually showed when it died.

### Dates and the disabled Schedule button

**Symptom:** `Final Schedule button stayed disabled` and/or the compose button is grey **Post**, not black **Schedule**.

**Cause:** X disables Schedule when the chosen time is in the past (or isn't a valid future slot). Confirm can still succeed and the **Will send on…** banner can still appear.

**Fix:** Every X `datetime` in `posts.csv` must be **after right now**. Shift the whole batch forward, then re-run. Rows already marked `error` need `status` set back to `pending`.

### Script clicks Post instead of Schedule / hangs on the second Schedule click

**Symptom:** Date is set, banner says *Will send on Fri, …*, but the script times out clicking `tweetButtonInline`. Screenshot shows an enabled **Schedule** button at the bottom of the composer.

**Cause:** After Confirm, a leftover `tweetButtonInline` stays in the DOM labeled **Post** and `aria-disabled="true"`. That is **not** the submit button. The real control is the filled **Schedule** button on the compose dialog.

**Fix:** Current `x_adapter.py` targets the button whose visible text is `Schedule` (and ignores the toolbar calendar). If X changes the label, update that locator — see [X changed their UI](#x-changed-their-ui).

### Confirm was clicked but the post never showed up in Scheduled

**Cause:** Step 4 only stamps a date on the draft. Step 5 (the filled Schedule button) is what queues it. Dry-run deliberately skips step 5.

**Fix:** Run **without** `--dry-run`. On X, open compose → calendar icon → **Unsent posts** → **Scheduled** to verify the queue.

### `Scheduled time … is in the past`

The adapter refuses the row before opening the picker. Update `posts.csv`. X will not queue past times.

### Date/time picker never opens

**Symptom:** `Clicked the schedule button but the Date/Time picker did not open` or no `[role=group][aria-label=Date]`.

**Causes:**
- Toolbar calendar click didn't register (overlay, React handler).
- You weren't on the compose dialog (leftover modal, home timeline).
- X renamed the calendar control.

**Fix:** Close leftover dialogs (the script hits Escape between posts). Re-run with the window visible (`HEADLESS = False`). If it still fails, use the Inspector (below) and confirm `button[data-testid="scheduleOption"]` still exists.

### Picker opens but values don't stick

**Symptom:** `X did not accept one or more date/time values` and the read-back dump doesn't match what you asked for.

**Cause:** Option labels changed (e.g. minutes not zero-padded, month names localized).

**Fix:** The script selects by **visible label**: day `4`, month `September`, minute `50`, AM/PM `PM`. If your X UI is not English, the month names in `x_adapter.py` (`MONTH_NAMES`) need to match the page language.

### Compose dialog never appears / `wait_for` timeout on `tweetTextarea_0`

**Causes:** Not logged in; overlay blocking the sidebar Post button; previous compose still open; X showing a challenge/captcha.

**Fix:** In the opened Chromium window, confirm you see your home timeline. Dismiss any prompts. Press Enter only after that. If Chrome/Chromium is already using `X_PROFILE_DIR`, close it first (profile lock).

### Image didn't attach

**Symptom:** Warning `Could not confirm image upload`, or Schedule stays disabled with no media preview.

**Fix:** Check the path exists (for `auto`, check `images/` actually has files). GIFs can fail on Bluesky. On X, wait — large files take a few seconds; the script already waits for the **Remove media** control. Look at `error_row_<N>.png` to see whether the preview rendered.

### Leftover overlay / next post can't open compose

**Symptom:** `Normal click failed for 'new post button'` after a previous row.

**Cause:** The last compose/discard sheet is still open.

**Fix:** Current code sends Escape and clicks X's discard confirm between posts. If a run died mid-compose, close the Chromium window, delete any stuck draft on x.com, and start again. Only `pending` rows will be attempted.

### Dry-run queued posts / live run didn't

Dry-run **must not** click the final Schedule button. If you see posts in Unsent → Scheduled after a dry-run, that run was live, or an older script version clicked Schedule during dry-run.

Live run CSV status should become `scheduled`. If it stayed `pending` or `error`, the final click didn't complete.

### `--dry-run` skipped my Bluesky rows

Expected: Bluesky dry-run (and live) only **prints/posts rows that are already due**. Future Bluesky rows stay `pending` until a later timer tick.

### Bluesky `Invalid identifier or password`

You used the account password. Create an **app password** at [bsky.app/settings/app-passwords](https://bsky.app/settings/app-passwords) and put *that* in `BLUESKY_APP_PASSWORD`.

### `CSV file not found`

Run from the project directory (`cd` into the folder that contains `main.py` and `posts.csv`).

### Playwright / Chromium missing

```bash
pip install -r requirements.txt
playwright install chromium
```

If you have more than one Python, use the same one for `pip` and `python` (`where python` / `which python`).

### Profile lock, blank window, or “browser already running”

Another Chromium is using `X_PROFILE_DIR`. Close every window that was started by this script, wait a second, rerun. Don't set `X_PROFILE_DIR` to a profile that your daily Chrome is using.

### PowerShell shows mojibake, missing emojis, or truncated errors

The console is often cp1252. Open `run.log` in the project folder (UTF-8). That's the copy to paste into an issue.

### Sequential images aren't the ones you expect

Dry-runs advance `.image_picker_state.json`. Delete that file to start the folder from the first image again.

### X character limit / long captions

X still enforces the account's character limit. Over-limit captions leave Schedule/Post disabled. Shorten the CSV caption. Premium character limits follow whatever the logged-in account has.

### Captcha, “unusual activity”, or login wall

Slow down (`HEADLESS = False`, don't hammer retries). Log in manually in the Playwright window once. This script is unofficial UI automation; X can challenge it.

---

## X changed their UI

X redesigns the composer. When a selector dies, **don't guess in a loop of try/except** — open Playwright Inspector and pick the node.

```bash
# Windows PowerShell
$env:PWDEBUG=1
python main.py --platform x --dry-run
```

```bash
# macOS / Linux
PWDEBUG=1 python main.py --platform x --dry-run
```

Inspector's **Pick locator** crosshair is the fastest way to get a new `data-testid` or label. Verified pieces of the current flow (as of 2026-09):

| Step | What to click / fill |
|------|----------------------|
| Open scheduler | `button[data-testid="scheduleOption"]` |
| Date/time | `get_by_label("Day"|"Month"|"Year"|"Hour"|"Minute"|"AM/PM", exact=True)` inside the picker |
| Confirm date | `data-testid="scheduledConfirmationPrimaryAction"` |
| Queue the post | Button whose **visible text is `Schedule`** on the compose dialog that shows **Will send on…**. Not `tweetButtonInline` (that can remain a disabled **Post**). |

X dialogs often report `hidden` in Playwright's a11y tree while the contents are usable. Do **not** `wait_for(state="visible")` on the wrapping dialog — check `count() > 0` or click the control directly (JS click / `force=True`).

One-off REPL (same profile as the script):

```python
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch_persistent_context(
        "chrome_profile",
        headless=False,
        slow_mo=500,
    )
    page = browser.pages[0] if browser.pages else browser.new_page()
    page.goto("https://x.com/compose/post")
    page.pause()   # Inspector; drive the flow by hand, then pick locators
```

---

## Adding other platforms

`stub_adapters.py` sketches Facebook Pages (Graph API, real native scheduling), Instagram (Graph API, timer pattern like Bluesky), and Threads. Match either `x_adapter.py` (browser) or `bluesky_adapter.py` (API + due-check), then hook the platform name in `main.py`.

---

## Project layout

```
xpost/
├── main.py                 # CLI, config, orchestration
├── x_adapter.py            # Playwright: X native scheduler
├── bluesky_adapter.py      # atproto: post-when-due
├── csv_utils.py
├── image_picker.py
├── stub_adapters.py
├── posts_example.csv
├── posts.csv               # yours; gitignored
├── images/                 # yours
├── chrome_profile/         # Playwright session; gitignored
├── run.log                 # last-run transcript; gitignored
└── requirements.txt        # pandas, playwright, atproto
```

---

## Disclaimer

This is unofficial. It drives X's public website and Bluesky's public API. X can change markup at any time (that's the usual break), and automated use may trip account checks. Keep scheduled times in the future, review dry-run output before a live batch, and don't commit `chrome_profile/` or real passwords.
