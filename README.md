# Multi-Platform Social Scheduler

Schedule a batch of posts to **X**, **LinkedIn**, **Bluesky**, a **Facebook Page**, and **Instagram** (professional account) from a single CSV. Meta posts can target Facebook, Instagram, or both from the same Business Suite composer. The script marks each row as it goes so nothing double-posts.

X, LinkedIn, Facebook Pages, and Instagram are automated through their web composers (Playwright). Bluesky uses its official API; Meta Graph API methods remain available only when explicitly selected. Threads rows are detected and skipped until that adapter is filled in. LinkedIn rows can be text, one image, or many images on a single post.

---

## How scheduling works

| Platform | What the script does | Do you leave it running? |
|----------|----------------------|--------------------------|
| **X** | Opens a browser, types the post, attaches the image, drives X's native date/time picker, and queues the post on X's servers. | No. Run once per batch. X publishes later. |
| **LinkedIn** | Opens a browser, types the post, attaches up to 20 images, drives LinkedIn's clock scheduler, and queues the post. Personal profiles: 10 minutes to 3 months ahead. | No. Run once per batch. LinkedIn publishes later. |
| **Facebook / Instagram** | Opens one Meta Business Suite composer and selects Facebook, Instagram, or both according to the row's `platform` value. Story sharing is disabled for Facebook posts. The UI accepts posts about 10 minutes to 29 days ahead; farther rows stay `pending`. Graph API methods are opt-in. | Run once per batch, then again when farther rows enter the window. Meta publishes later. |
| **Bluesky** | The API can only post *now*. The script posts rows whose datetime has already arrived and leaves the rest `pending`. | Yes — run every 5–10 minutes (Task Scheduler / cron). |
| **Instagram** | By default, schedules through the Business Suite browser composer. Optional Graph API mode posts due rows *now*. | No for browser scheduling; API mode needs the same timer as Bluesky. |
| Threads | Not wired up yet. See [Adding other platforms](#adding-other-platforms). | — |

X's current picker has a button named **Schedule**, but the UI does not make clear whether it only applies the date/time or queues immediately. The script handles that uncertainty safely:

1. Open compose, type caption, attach image.
2. Click the toolbar button named **Schedule post**.
3. Choose a day in the calendar and enter the time in **Enter a time**.
4. A dry-run verifies the date/time and that the picker **Schedule** action is enabled, but does not click it. It then discards the draft.
5. A live run clicks that picker action once. If X returns to the composer with a **Will send on…** banner, the script clicks the separate compose-dialog **Schedule** button. If X closes the composer, the script treats that as the completed schedule action.

`--dry-run` never clicks a button labeled **Schedule** and never queues a post.

---

## Requirements

- Python 3.10+
- Windows, macOS, or Linux
- An X account you can log into in a browser (scheduling is done on [x.com](https://x.com) desktop, which is free)
- Optional: a LinkedIn account. Scheduling uses the desktop composer on [linkedin.com](https://www.linkedin.com/feed/). Personal profiles can queue text and multi-image posts. Company Pages cannot native-schedule multi-image posts.
- Optional: a Bluesky handle + [app password](https://bsky.app/settings/app-passwords)
- Optional: a **Facebook Page** you admin and an **Instagram professional** (Business/Creator) account linked to that Page. A Meta Developer app is needed only for Graph API fallback (see [Meta setup](#meta-setup-facebook-browser--api-fallback-instagram)).

---

## Setup

```bash
git clone https://github.com/<your-username>/multi-platform-social-scheduler.git
cd multi-platform-social-scheduler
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
X_PROFILE_DIR = "chrome_profile"        # folder Playwright will create; do not commit it
LINKEDIN_PROFILE_DIR = "linkedin_profile"  # separate login from X; do not commit
LINKEDIN_START_URL = "https://www.linkedin.com/feed/"
HEADLESS = False

BLUESKY_HANDLE = "yourname.bsky.social"
BLUESKY_APP_PASSWORD = ""               # app password, never your main password

FACEBOOK_PROFILE_DIR = "facebook_profile" # Business Suite login; do not commit
FB_PAGE_ASSET_ID = ""                    # Business Suite Page asset id
FB_PAGE_NAME = ""                        # exact Page name shown in the composer
IG_ACCOUNT_NAME = ""                     # exact Instagram name shown in the composer
FB_PAGE_ID = ""                          # numeric Page id, for API fallback
FB_PAGE_ACCESS_TOKEN = ""                # only needed for --facebook-method api
IG_USER_ID = ""                         # optional; looked up from the Page if blank

IMAGE_FOLDER = "images"
IMAGE_PICK_MODE = "sequential"          # or "random"
```

`X_PROFILE_DIR` and `LINKEDIN_PROFILE_DIR` must be **dedicated** browser profiles for this script. Do not point either at your everyday Chrome profile while Chrome is open — the profiles will fight over the lockfile. Keep them separate from each other too.

First X run: a Chromium window opens at x.com. Log in, then press Enter in the terminal. The session is saved in `chrome_profile/`, so later runs stay logged in.

First LinkedIn run: a second Chromium window opens on the feed. Log into the **personal profile** you want to post as, then press Enter. The session is saved in `linkedin_profile/`.

Facebook uses the installed Chrome browser and the dedicated `facebook_profile/` session. Log into Meta Business Suite in that profile once. Browser scheduling is the default and does not require an access token. The configured Page asset ID and exact Page name must match the Page shown in the composer.

---

## CSV format

One row per post. Columns:

| column | meaning |
|--------|---------|
| `platform` | `x`, `linkedin`, `bluesky`, `facebook`, `instagram`, or `both` (`threads` is skipped). `both` schedules one post to Facebook and Instagram together in Business Suite. |
| `datetime` | `YYYY-MM-DD HH:MM` (24-hour, **local time**). Must be in the **future** for X. LinkedIn: 10 minutes to 3 months ahead. Facebook browser mode: 10 minutes to about 29 days ahead. |
| `caption` | Post text. Leave blank for image-only (not valid on Instagram). LinkedIn allows 3,000 characters. |
| `image_path` | blank = text-only; `auto` = next image from `IMAGE_FOLDER`; or a specific path. **Instagram requires an image.** On LinkedIn, `auto:4` attaches four images to one post, `a.jpg\|b.jpg` attaches those files, and a folder path attaches every image in it (max 20). |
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
facebook,2026-09-05 12:30,Facebook Page only,auto,pending
instagram,2026-09-05 12:30,Instagram only (image required),auto,pending
both,2026-09-05 12:30,Facebook and Instagram together,auto,pending
linkedin,2026-11-02 09:00,Text-only LinkedIn post.,,pending
linkedin,2026-11-02 12:30,One image plus the caption.,auto,pending
linkedin,2026-11-02 17:00,Several images in one post,auto:3,pending
linkedin,2026-11-03 09:00,Named photos in order,images/one.jpg|images/two.jpg,pending
```

Pending rows are processed first. On a live LinkedIn run, rows already marked `error` are retried once at the end; other platforms' failed rows must be reset to `pending` manually. Re-runs skip anything already `scheduled` or `posted`.

When a LinkedIn caption includes a URL and the row has an image, the script removes the generated link-preview card before attaching the image. The URL stays in the caption; text-only link posts keep their preview.

If you edit in Excel: **File → Save As → CSV (Comma delimited)**. Don't use Excel's default `.xlsx`. Quotes around captions that contain commas are fine.

---

## Images

Supported extensions: `.jpg` `.jpeg` `.png` `.gif` `.webp`. Bluesky and Instagram do not accept `.gif` for feed posts. Instagram also cares about aspect ratio (roughly 4:5 to 1.91:1 for feed).

`image_path` modes:

- **blank** — text-only
- **`auto`** — picks from `IMAGE_FOLDER`
  - `sequential` — alphabetical, then wraps around
  - `random` — no repeat until every file has been used once
- **a path** — that exact file

LinkedIn is the only platform that puts more than one image on a single row:

- **`auto:N`** — the next N images from `IMAGE_FOLDER` (1–20), one post
- **`a.jpg|b.jpg|c.jpg`** — those files, in that order
- **a folder path** — every image in the folder, alphabetical, capped at 20

Other platforms take a single path. `auto:N` on an X row is treated as a filename, not a count.

Used-image state lives in `images/.image_picker_state.json`. Dry-runs **do** advance this file (a pick is a pick). If sequential mode seems to have skipped ahead after testing, delete that JSON to reset.

---

## Running

Each run lists the `.csv` files in the current project directory and asks you
to choose one. Only the selected file is processed and updated; run the command
from the folder containing `main.py` and your CSV files.

Dry-run behavior is platform-specific; do not treat `--dry-run` as a universal safety switch. In the current LinkedIn flow, the final **Schedule** button is clicked and the row is marked `scheduled` even with `--dry-run`. Do not use LinkedIn `--dry-run` with a real account or real posts unless you intend to queue them. X's dry-run does not click any Schedule button. Check the current adapter before relying on dry-run behavior for another platform. Image picks can also advance `images/.image_picker_state.json`.

```bash
python main.py --dry-run
python main.py --platform x --dry-run
python main.py --platform facebook --facebook-method browser --dry-run
python main.py --platform facebook --facebook-method api --dry-run
python main.py --platform instagram --instagram-method browser --dry-run
python main.py --platform both --dry-run
```

Then for real:

```bash
python main.py --platform x
python main.py --platform linkedin
python main.py --platform facebook                 # Business Suite browser (default)
python main.py --platform facebook --facebook-method api  # explicit Graph API fallback
python main.py --platform instagram                # Business Suite browser (default)
python main.py --platform both                     # Facebook + Instagram together
python main.py --platform bluesky
python main.py
```

On X runs the terminal waits for:

```
>>> Make sure you are logged in to X, then press Enter to start...
```

If an X row fails, the script writes `error_row_<N>.png`, stops the X batch after that first failure, and leaves the browser open for inspection until you press Enter. Fix the issue and reset that row to `pending` before retrying a live run. Full terminal output is also appended to `run.log` (UTF-8), which is more reliable than PowerShell's console encoding.

### Dry-run vs live (X)

| | `--dry-run` | live |
|---|---|---|
| Types caption, uploads image, sets date/time | yes | yes |
| Clicks the picker **Schedule** action | no | yes |
| If X returns with a **Will send on…** banner, clicks the separate composer **Schedule** button | no | yes |
| Updates CSV `status` | no | `scheduled` or `error` |

Dry-run verifies the picker action is enabled, then discards the draft. It does not determine which live scheduling flow X uses.

### Dry-run vs live (LinkedIn)

| | `--dry-run` | live |
|---|---|---|
| Types the caption, uploads every image, sets the clock, clicks Next | yes | yes |
| Clicks the final **Schedule** button | yes (queues on LinkedIn) | yes (queues on LinkedIn) |
| Updates CSV `status` | `scheduled` when Schedule is clicked | `scheduled` or `error` |

Closing the composer opens Discard / Cancel, so LinkedIn does not do that at the end. Open the composer later, click the clock, and choose **View all scheduled posts** to confirm.

LinkedIn will not accept a time less than 10 minutes ahead or more than 3 months ahead. Multi-image posts are for a **personal profile**. A Company Page rejects a scheduled multi-photo post; use one image, or post as yourself.

---

## Timer (Bluesky, Instagram, optional far-future API rows)

Bluesky and Instagram have no API “send later”. Run them every 5–10 minutes with Task Scheduler (Windows) or cron (macOS/Linux). Facebook browser mode queues posts within its roughly 29-day window; rerun it later for farther rows. The optional Graph API fallback has a similar limit.

```bash
python main.py --platform bluesky
python main.py --platform instagram
```

Or one tick that covers these plus other pending platforms:

```bash
python main.py
```

The all-platform command also queues any pending Facebook browser rows. Use it only when that is intended. (`--platform x` and `--platform linkedin` are not needed on a timer; both are queued in a single interactive run.)

**Windows Task Scheduler (short version)**

1. Create Basic Task → trigger **Daily**, then enable **Repeat every 10 minutes for 1 day**.
2. Action: start `python.exe` (from `where python`).
3. Arguments: `main.py`
4. Start in: the project folder (the directory that contains `main.py`).

Each tick only posts due Bluesky rows and Instagram rows using the API fallback, then flips them to `posted`. Business Suite browser scheduling handles future Instagram posts directly. Run Facebook/Instagram browser scheduling again when pending rows enter Meta's 29-day window.

---

## Meta setup (Facebook browser + API fallback, Instagram)

Facebook and Instagram browser scheduling use the destinations selected in Meta Business Suite and do not need a Meta developer app or access token. Set `platform` to `facebook`, `instagram`, or `both` on each CSV row. The first run uses Chrome's `facebook_profile/` directory; sign in there and verify `FB_PAGE_ASSET_ID`, `FB_PAGE_NAME`, and `IG_ACCOUNT_NAME` in `main.py`.

The optional Graph API publishing methods require a **Facebook Page** and an **Instagram professional** account (Business or Creator) linked to that Page.

1. Convert Instagram to Professional if it isn’t already (app: Settings → Account type).
2. In [Meta Business Suite](https://business.facebook.com), make sure the Instagram account is connected to the Page you admin.
3. Create an app at [developers.facebook.com/apps](https://developers.facebook.com/apps) → type **Business**.
4. Add the **Facebook Login** product (or Facebook Login for Business).
5. For *your own* Page while the app is in **Dev Mode**, add your Facebook user as an app Admin/Tester. App Review is only required if other people will connect Pages.
6. Graph API Explorer: generate a user token with
   `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`,
   `instagram_basic`, `instagram_content_publish`.
7. Call `GET /me/accounts` — copy the Page **id** into `FB_PAGE_ID` and that Page’s **access_token** into `FB_PAGE_ACCESS_TOKEN`.
8. Exchange the short-lived token for a long-lived one (or, better, a Business Manager **system user** token that does not expire):

   ```text
   GET https://graph.facebook.com/v21.0/oauth/access_token
     ?grant_type=fb_exchange_token
     &client_id=APP_ID
     &client_secret=APP_SECRET
     &fb_exchange_token=SHORT_LIVED_TOKEN
   ```

9. Leave `IG_USER_ID` blank to have the script read `instagram_business_account` from the Page, or set it from `GET /{page-id}?fields=instagram_business_account`.

Never commit `FB_PAGE_ACCESS_TOKEN`. A Graph Explorer token dies in ~60 days; when posts suddenly fail with code 190, refresh it.

For the API fallback, select it explicitly:

```bash
python main.py --platform facebook --facebook-method api --dry-run
python main.py --platform instagram --instagram-method api --dry-run
```

---

## Publishing this repo

Do **not** commit:

- `chrome_profile/` — contains your X login cookies
- `linkedin_profile/` — contains your LinkedIn login cookies
- `posts.csv` — your captions and schedule
- `images/` — unless you intend to ship sample art
- `run.log`, `error_row_*.png`, `__pycache__/`

A `.gitignore` is included for those. Keep `posts_example.csv` as the template.

Change `X_PROFILE_DIR`, Bluesky credentials, and Meta tokens in `main.py` **before** you push if you ever put real values there. Better: leave them as placeholders.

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

### Date/time picker controls are not detected

**Symptom:** The scheduler popup is visible, but the script cannot find its date/time controls.

**Causes:**
- X changed the scheduler popup to a calendar and native time input.
- The toolbar calendar click didn't register.

**Fix:** Confirm the popup is open before changing click logic. The current controls are date buttons named like `Sunday, December 13, 2026`, a month/year button, and `input[type="time"][aria-label="Enter a time"]`.

### Picker opens but values don't stick

**Symptom:** The selected day or time differs from the CSV value.

**Cause:** X changed the calendar or time-input accessibility labels.

**Fix:** The script selects the date by its full English accessible name and reads the native time input back after filling it. If your X UI uses another language, the month/day names in `x_adapter.py` must match the page language.

### Compose dialog never appears / textbox lookup times out

**Causes:** Not logged in; previous compose still open; X showing a challenge/captcha; or X changed the dialog/textbox accessibility labels.

**Fix:** In the opened Chromium window, confirm you see your home timeline and dismiss any prompts. The current composer is identified by dialog name **Create post** and textbox name **What's happening?**. If Chrome/Chromium is already using `X_PROFILE_DIR`, close it first (profile lock).

### Image didn't attach

**Symptom:** Warning `Could not confirm image upload`, or Schedule stays disabled with no media preview.

**Fix:** Check the path exists (for `auto`, check `images/` actually has files). GIFs can fail on Bluesky. On X, wait — large files take a few seconds; the script already waits for the **Remove media** control. Look at `error_row_<N>.png` to see whether the preview rendered.

### Leftover overlay / next post can't open compose

**Symptom:** `Normal click failed for 'new post button'` after a previous row.

**Cause:** The last compose/discard sheet is still open.

**Fix:** Current code sends Escape and clicks X's discard confirm between posts. If a run died mid-compose, close the Chromium window, delete any stuck draft on x.com, and start again. Only `pending` rows will be attempted.

### Dry-run behavior differs by platform

X dry-run must not click any Schedule button. The current LinkedIn flow does click its final Schedule button under `--dry-run`, so queued LinkedIn posts are expected; do not use that mode unless queueing is intended. Check the platform adapter when diagnosing dry-run behavior.

Live run CSV status should become `scheduled`. If it stayed `pending` or `error`, the final click didn't complete.

### LinkedIn `at least 10 minutes` / `3 months`

The row is outside LinkedIn's native window. Move `datetime` into range. Live LinkedIn runs retry rows marked `error` at the end; other platforms' rows need `status` set back to `pending`.

### LinkedIn clock button or Schedule button not found

The composer changed, or you were not on the feed while logged in. Finish any checkpoint in the window, then re-run with `HEADLESS = False`. The schedule control is the clock at the lower right of the composer, left of **Post**. After **Next**, the primary button must read **Schedule**.

### LinkedIn rejected multiple images

Company Page scheduling does not allow multi-photo posts. Post as your personal profile (`LINKEDIN_START_URL` stays on `/feed/`), or use one image. More than 20 images in one cell is rejected before the browser opens.

### LinkedIn image preview never appeared

The path is wrong, or LinkedIn refused the file. Use `.jpg`, `.jpeg`, `.png`, `.gif`, or `.webp`. Look at `error_row_<N>.png`.

### `--dry-run` skipped my Bluesky / Instagram rows

Expected: those adapters only **print/post rows that are already due**. Future rows stay `pending` until a later timer tick.

### Facebook row left pending (“more than 29 days out”)

Business Suite and the Graph API both have a roughly 29-day scheduling window. The row stays `pending`; run Facebook scheduling again once its datetime is inside the window.

### Facebook browser run stops after clicking Schedule

The script stops if Business Suite does not show a recognizable scheduling confirmation. Check the post in Planner before resetting an `error` row, because the click may have reached Facebook even if its confirmation was not detected.

### Facebook / Instagram `code=190` (Invalid OAuth access token)

The Page token expired or was never a **Page** token (user tokens cannot publish). Generate a new long-lived Page token, or use a Business Manager system user.

### Facebook `code=200` / permissions error

The app is in Dev Mode and your user isn’t an Admin/Tester, or `pages_manage_posts` was not granted, or you are posting to a **profile** instead of a Page. Confirm `FB_PAGE_ID` is the Page id from `/me/accounts`.

### Instagram `This Facebook Page has no linked instagram_business_account`

The IG professional account is not connected to that Page in Business Suite. Connect it, or set `IG_USER_ID` explicitly.

### Instagram `requires an image` / text-only skipped

Instagram feed posts cannot be caption-only. Set `image_path` to `auto` or a file.

### Instagram container `ERROR` after upload

Usually a rejected asset: GIF, extreme aspect ratio, filesize, or the CDN URL was not fetchable. Export a JPG/PNG around 4:5 or 1:1. The script hops local files through an unpublished Page photo so Instagram can download them — that needs `pages_manage_posts` **and** `pages_read_engagement`.

### Instagram caption too long

Limit is 2,200 characters. Shorten the CSV cell.

### Meta `code=4` / `17` / rate limit

You hit Graph or the IG rolling 24-hour publish cap. Leave remaining rows `pending` and wait; the next timer tick will retry. Don’t hammer `--platform instagram` in a loop.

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
| Open scheduler | Button named `Schedule post` inside the `Create post` dialog |
| Date | Calendar button named like `Sunday, December 13, 2026`; navigate with `Next month` / `Previous month` |
| Time | `input[type="time"][aria-label="Enter a time"]`, value in `HH:MM` format |
| Picker action | **Schedule** button in the date/time popup; dry-run verifies but does not click it |
| Queue the post | Live run clicks the picker action once. If the composer returns with **Will send on…**, it clicks the separate compose-dialog **Schedule** button. Not `tweetButtonInline` (that can remain a disabled **Post**). |

The composer is found through its accessible dialog and textbox names. If a selector fails, inspect the current accessibility tree rather than adding more click fallbacks.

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

Facebook and Instagram browser scheduling, their optional Graph API adapters, and LinkedIn are implemented (`facebook_browser_adapter.py`, `facebook_adapter.py`, `instagram_adapter.py`, `linkedin_adapter.py`). `stub_adapters.py` still sketches **Threads**. Match either `x_adapter.py` (browser) or the API + due-check pattern, then hook the platform name in `main.py`.

---

## Project layout

```
xpost/
├── main.py                 # CLI, config, orchestration
├── x_adapter.py            # Playwright: X native scheduler
├── linkedin_adapter.py     # Playwright: LinkedIn native scheduler (text + multi-image)
├── bluesky_adapter.py      # atproto: post-when-due
├── facebook_browser_adapter.py # Playwright: Business Suite Page scheduler
├── facebook_adapter.py     # optional Graph API: Page native schedule
├── instagram_adapter.py    # Graph API: publish-when-due
├── meta_graph.py           # shared Graph HTTP helpers
├── csv_utils.py
├── image_picker.py
├── stub_adapters.py        # Threads (not wired)
├── posts_example.csv
├── posts.csv               # yours; gitignored
├── images/                 # yours
├── chrome_profile/         # X Playwright session; gitignored
├── linkedin_profile/       # LinkedIn Playwright session; gitignored
├── facebook_profile/       # Business Suite Chrome session; gitignored
├── run.log                 # last-run transcript; gitignored
└── requirements.txt        # pandas, playwright, atproto, requests
```

---

## Disclaimer

This is unofficial. It drives the X, LinkedIn, and Meta Business Suite websites and the Bluesky / Meta Graph APIs. Either site can change markup at any time (that's the usual break), and automated use may trip account checks. Review dry-run output before a live batch, and don't commit browser profiles or access tokens.
