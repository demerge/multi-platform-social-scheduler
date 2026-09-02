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
CSV_FILE = "posts.csv"
X_PROFILE_DIR = "<your-project-path>/chrome_profile"
HEADLESS = False

BLUESKY_HANDLE = "yourname.bsky.social"       # ← your actual handle
BLUESKY_APP_PASSWORD = "xxxx-xxxx-xxxx-xxxx"  # ← paste the app password here

IMAGE_FOLDER = "images"
IMAGE_PICK_MODE = "sequential"   # or "random"
```

Save the file.

---

## Step 7 — Fill in `posts.csv`

Open `posts.csv` (Excel, Google Sheets, or Notepad all work fine since it's
plain text). Each row is one post:

| platform | datetime         | caption                  | image_path | status  |
|----------|------------------|---------------------------|------------|---------|
| x        | 2026-09-05 09:00 | Good morning!             |            | pending |
| x        | 2026-09-05 12:30 | Check this out            | auto       | pending |
| bluesky  | 2026-09-05 09:15 | Morning post on Bluesky   |            | pending |
| bluesky  | 2026-09-05 13:00 | With a photo              | auto       | pending |

- `platform`: `x` or `bluesky` for now.
- `datetime`: 24-hour format, `YYYY-MM-DD HH:MM`.
- `caption`: leave blank for image-only.
- `image_path`: blank = text-only, `auto` = pull the next image from your
  `images` folder, or a specific path to force one exact file.
- `status`: leave as `pending` — the script updates this automatically as it
  processes rows, so don't touch it while the script is running.

Save as CSV (if using Excel: **File → Save As → CSV (Comma delimited)**).

---

## Step 8 — Dry-run test (do this before anything real)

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

Press **Enter**. The script then, for each X row: opens the compose box,
types your caption, uploads the image (if `auto`/a path is set — you'll see
the photo preview appear in the compose box), opens the schedule dialog, and
fills in the month/day/year/hour/minute/AM-PM dropdowns automatically. It
pauses with:

```
🧪 DRY RUN — would confirm & schedule for 2026-09-05 12:30 PM
>>> Press Enter to discard this draft and continue to next row...
```

Check the dropdowns show the correct date/time in the browser window, then
press Enter — it discards the draft (nothing gets posted) and moves to the
next row.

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

For X: same flow as the dry-run, but this time it actually clicks **Confirm**
and **Schedule** — X will post it at the time you set, no further action
needed from you.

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
