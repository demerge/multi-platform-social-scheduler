# Setup & usage guide — multi-platform post scheduler

This walks through everything from a blank folder to your first scheduled post.
Wherever I can't literally show you a screenshot (private/local screens), I
describe exactly what you'll see so you can follow along on your own machine.

---

## Step 1 — Check Python is installed

Open **Command Prompt** (search "cmd" in the Start menu) and run:

```
python --version
```

You should see something like `Python 3.11.x`. If you get an error instead,
install Python from python.org first (check "Add Python to PATH" during
install), then reopen Command Prompt and try again.

---

## Step 2 — Create your project folder

Pick a location — reuse your existing one if you already have it:

```
<your-project-path>\
```

Inside it, you should end up with this structure:

```
xpost/
├── chrome_profile/          ← already exists from your first script
├── main.py
├── x_adapter.py
├── linkedin_adapter.py
├── bluesky_adapter.py
├── csv_utils.py
├── stub_adapters.py
├── image_picker.py
├── requirements.txt
├── posts.csv                ← your real data (copy posts_example.csv to start)
└── images/                  ← put all your photos here
```

Save all the `.py` files and `requirements.txt` I gave you directly into this
folder. Copy `posts_example.csv` in too, then rename your working copy to
`posts.csv`.

---

## Step 3 — Install the dependencies

In Command Prompt, navigate into the folder and install everything:

```
cd <your-project-path>
pip install -r requirements.txt
playwright install chromium
```

The first command installs `pandas`, `playwright`, and `atproto`. The second
downloads the actual Chromium browser Playwright drives — it's a one-time
~150MB download, and you'll see a progress bar in the terminal.

---

## Step 4 — Set up your images folder

Create an `images` folder inside `xpost/` and drop all the photos you want to
post in there. Any mix of `.jpg`, `.jpeg`, `.png`, `.gif`, `.webp` works
(Bluesky doesn't support `.gif`, so avoid those for Bluesky rows).

You don't need to rename or number them — the script picks them up
automatically, alphabetically or randomly depending on how you configure it.

---

## Step 5 — Get your Bluesky app password

1. Log into **bsky.app** in your browser.
2. Click your profile picture → **Settings**.
3. Go to **Privacy and Security** → **App Passwords**.
4. Click **Add App Password**, give it a name like "scheduler", and click **Create**.
5. Bluesky shows you a password *once* — looks like `xxxx-xxxx-xxxx-xxxx`.
   Copy it immediately; you can't view it again later (you'd have to make a
   new one).

Do **not** use your normal Bluesky login password in the script — always use
this generated app password instead.

---

## Step 6 — Configure `main.py`

Open `main.py` in any text editor (Notepad, VS Code, etc.) and edit the
`CONFIG` section near the top:

```python
X_PROFILE_DIR = "<your-project-path>/chrome_profile"
LINKEDIN_PROFILE_DIR = "<your-project-path>/linkedin_profile"
HEADLESS = False

BLUESKY_HANDLE = "yourhandle.bsky.social"    # replace with your handle
BLUESKY_APP_PASSWORD = ""                     # paste the app password locally

FACEBOOK_PROFILE_DIR = "facebook_profile"     # Business Suite Chrome profile
FB_PAGE_ASSET_ID = ""                         # Page asset id in Meta Business Suite
FB_PAGE_NAME = ""                             # exact Page name shown in the composer
IG_ACCOUNT_NAME = ""                          # exact IG account name shown in the composer

IMAGE_FOLDER = "images"
IMAGE_PICK_MODE = "sequential"   # or "random"
```

These Business Suite values are used by the EB Business Suite adapter for
Facebook, Instagram, and combined `platform=both` posts.

Save the file.

---

## Step 7 — Fill in `posts.csv`

Open `posts.csv` (Excel, Google Sheets, or Notepad all work fine since it's
plain text). Each row is one post:

| platform | datetime         | caption                  | image_path | status  |
|----------|------------------|---------------------------|------------|---------|
| x        | 2026-09-05 09:00 | Good morning!             |            | pending |
| x        | 2026-09-05 12:30 | Check this out            | auto       | pending |
| linkedin | 2026-09-05 09:15 | Morning post on LinkedIn |            | pending |
| facebook | 2026-09-05 13:00 | Business Suite post      | auto       | pending |
| instagram| 2026-09-05 14:00 | IG only feed post        | auto       | pending |
| both     | 2026-09-05 15:00 | Facebook + Instagram     | auto       | pending |
| bluesky  | 2026-09-05 16:00 | Morning post on Bluesky |            | pending |

- `platform`: `x`, `linkedin`, `facebook`, `instagram`, `both`, or `bluesky`.
- `datetime`: 24-hour format, `YYYY-MM-DD HH:MM`.
- `caption`: leave blank for image-only.
- `image_path`: blank = text-only, `auto` = pull the next image from your
  `images` folder, or a specific path to force one exact file.
- `status`: leave as `pending` — the script updates this automatically as it
  processes rows, so don't touch it while the script is running.

Save as CSV (if using Excel: **File → Save As → CSV (Comma delimited)**).

---

## Step 8 — Dry-run test (do this before anything real)

Each run lists the CSV files in the project folder and prompts you to choose
which one to use. Only the selected CSV is processed.

Back in Command Prompt:

```
cd <your-project-path>
python main.py --dry-run
```

**What you'll see for X rows:** a Chrome window opens using your saved
profile. If you're already logged in, X's home feed loads. The terminal
prints:

```
>>> Make sure you are logged in to X, then press Enter to start...
```

Press **Enter**. For each X row, the script opens the compose box, types your
caption, uploads the image if configured, and fills in the schedule controls.
In dry-run mode, it verifies the date/time and picker action, does not click
any **Schedule** button, and discards the draft. If an X row fails, the run
stops at that first failure, saves an `error_row_<N>.png` screenshot, and
leaves the browser open for inspection until you press Enter.

**What you'll see for Bluesky rows:** no browser opens at all — it just
prints in the terminal what it *would* post, e.g.:

```
🧪 DRY RUN — would post to Bluesky now (image+text): With a photo
```

If a Bluesky row's scheduled time hasn't arrived yet, it's silently skipped
(left as `pending`) — that's expected, not an error.

---

## Step 9 — Run it for real

Once the dry-run looks correct:

```
python main.py
```

For X: the dry-run sets and verifies the date/time but never clicks a
**Schedule** button. A live run clicks the picker action and follows the
resulting X UI; if the compose dialog returns with a **Will send on…** banner,
it clicks the separate compose-dialog **Schedule** button.

For Bluesky: any row whose time has already passed gets posted immediately
via the API — no browser, no waiting.

---

## Step 10 — Automate Bluesky's "scheduling"

Bluesky's API can only post *right now* — there's no way to hand it a future
timestamp. So to actually get scheduled-feeling behavior, you need Windows to
re-run the script periodically so it catches posts as they become due:

1. Open **Task Scheduler** (search in Start menu).
2. Click **Create Basic Task** (right panel).
3. Name it "Bluesky Scheduler", click Next.
4. Trigger: choose **Daily**, then on the next screen set **Repeat task
   every: 10 minutes, for a duration of: 1 day** (there's a "repeat task"
   checkbox/link on that screen — check it).
5. Action: **Start a program**.
6. Program/script: the path to `python.exe` (find it by running `where
   python` in Command Prompt).
7. Add arguments:
   ```
   main.py --platform bluesky
   ```
8. Start in:
   ```
   <your-project-path>
   ```
9. Finish. Windows now runs `python main.py --platform bluesky` every 10
   minutes in the background, posting anything that's due and leaving
   everything else alone.

You don't need Task Scheduler for X — running `python main.py --platform x`
once per batch is enough, since X handles the actual future posting for you.

## Meta Business Suite modes: Facebook, Instagram, and both

The EB Business Suite adapter is the browser-based scheduler used for Meta
posts. It handles three destination modes:

1. `facebook` — one post to Facebook only
2. `instagram` — one post to Instagram only
3. `both` — one single post to Facebook and Instagram together in the same
   Business Suite composer

Run them like this:

```bash
python main.py --platform facebook --dry-run
python main.py --platform facebook

python main.py --platform instagram --dry-run
python main.py --platform instagram

python main.py --platform both --dry-run
python main.py --platform both
```

The default browser flow is the standard one for Meta Business Suite. If you
want to be explicit, these are the same defaults:

```bash
python main.py --platform facebook --facebook-method browser
python main.py --platform instagram --instagram-method browser
python main.py --platform both --facebook-method browser
```

The script opens the Business Suite composer in your dedicated Chrome profile
(`facebook_profile/`) and selects the destination(s) for the row. For a
`platform=both` row, it targets both Facebook and Instagram in the same post.
The row stays `pending` until it enters the ~29-day scheduling window, and it
is re-run when the date is near enough to schedule.

LinkedIn works the same way. Add rows with `platform` set to `linkedin`,
then:

```
python main.py --platform linkedin --dry-run
python main.py --platform linkedin
```

A separate Chromium window opens on the LinkedIn feed (profile folder
`linkedin_profile`). Log in, press Enter. The script types the caption,
attaches every image on that row, sets the clock, and clicks **Schedule**.

`image_path` on a LinkedIn row can be blank, `auto`, `auto:4` (four images,
one post), `images/a.jpg|images/b.jpg`, or a folder of images. The time
must be 10 minutes to 3 months ahead. Use your personal profile for
multi-image posts — a Company Page will not schedule those.

---

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| `❌ CSV file not found` | Wrong working directory — `cd` into the project folder first |
| Playwright error about missing browser | Run `playwright install chromium` again |
| X dropdown selection fails | X changed their page layout — see the earlier debugging steps with `page.pause()` |
| `atproto` import error | Run `pip install atproto` again, check you're using the right Python if you have multiple installed |
| Bluesky "Invalid identifier or password" | You used your real password instead of the app password from Step 5 |
| Image never uploads on X | Check the file path is correct and the file actually exists — a screenshot gets saved as `error_row_N.png` when this happens |
