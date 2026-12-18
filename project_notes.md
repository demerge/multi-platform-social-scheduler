# Project notes for xpost

## X scheduler flow (latest live accessibility-tree inspection)

1. Open the **Create post** dialog and fill the **What's happening?** textbox.
2. Click the toolbar button named **Schedule post**.
3. In the scheduler popup, select a calendar date and fill
   `input[type="time"][aria-label="Enter a time"]` with `HH:MM`. X may render
   this input outside the compose dialog DOM or reveal it after a delay, so
   the adapter waits up to 20 seconds and checks the visible page-level input
   if the dialog-scoped lookup finds none. The calendar popup can also be
   outside the compose dialog, so its visible month/year, navigation, and date
   buttons are resolved from the page when they are not visible in the dialog.
   The picker’s final **Schedule** button can also be outside the named
   compose dialog; the adapter resolves a unique visible page-level button
   when the dialog-scoped lookup finds none. Its accessible name may include
   a fading, visually hidden `Update` prefix, so the button can be exposed as
   either `Schedule` or `Update Schedule`.
   The month/year heading is a button (for example, `December 2026`); dates
   are buttons named like `Sunday, December 13, 2026`.
4. The popup exposes a **Schedule** button. Its effect is not safe to infer
   from the label alone: it may apply the date/time or queue directly.
5. `--dry-run` verifies the date/time and that this button is enabled, then
   discards the draft without clicking it. A live run clicks it once and
   inspects the result; if X returns to a composer with a **Will send on…**
   banner, the separate composer **Schedule** button is clicked.

The old labeled Day/Month/Year/Hour/Minute/AM-PM selects and
`scheduledConfirmationPrimaryAction` selector are no longer present in the
observed X picker. The final compose button is located by its visible
**Schedule** text, not `tweetButtonInline` (which can remain a disabled
**Post** button).

## Verified selectors

```python
# Step 2: open the scheduler
compose.get_by_role("button", name="Schedule post", exact=True).click()

# Step 3: select the calendar date and set the native time input
compose.get_by_role(
    "button", name="Sunday, December 13, 2026", exact=True
).click()
compose.locator(
    'input[type="time"][aria-label="Enter a time"]'
).fill("08:12")

# Do not click the picker Schedule button in dry-run mode.
# A live run clicks it once and checks whether X returns to a scheduled composer.
```

The wrapping dialog sometimes reports `state="hidden"` in Playwright
even when the contents are usable. Do **not** `wait_for(state="visible")`
on the dialog itself — use `count() > 0` or just `click()` directly.

## Debugging tool preference

**Use the Playwright Inspector first** when a selector stops working.
Run with `PWDEBUG=1 python main.py --dry-run` to open it. The "Pick
locator" crosshair in the Inspector shows the exact selector for any
element on the page. Much faster than iterating with `try/except` +
DOM dumps.

In a one-off exploration session, the Inspector can be opened
manually with:

```python
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    browser = p.chromium.launch_persistent_context(
        '<your-project-path>/chrome_profile',
        headless=False, slow_mo=500,
    )
    page = browser.pages[0] if browser.pages else browser.new_page()
    page.goto('https://x.com/compose/post')
    # ... drive the flow manually, then use page.pause() in the
    # Python REPL to freeze the browser and inspect the DOM.
```

## Schedule button click

`button.click()` via `page.locator(...).element_handle()` then
`page.evaluate("(el) => el.click()", handle)` works on the toolbar
`scheduleOption` button. React onClick fires correctly.

## LinkedIn scheduler flow

Same idea as X: drive the site's own scheduler, then exit. Personal
profile, desktop feed.

1. On the example Facebook Page admin, **+ Create** is a `<button role="link">`.
   `get_by_role("button", name="Create")` does not match it, which is why
   the click returned immediately. Open the composer with
   `/company/<id>/admin/page-posts/published/?share=true` instead.
   The text box placeholder is "What do you want to talk about?".
   The clock is `button[aria-label="Schedule post"]`. Date is chosen by
   clicking the day button (`Friday, October 16, 2026.`), using Next month
   when needed. Do not look up an option by the `10/16/2026` text: the `/`
   breaks the selector, and typing the box leaves the old day selected.
   The month heading (`October 2026`) is an alert and is not an error.
   Time is a combobox labeled Time (`2:15 AM`); pick `12:00 PM` by exact name.
   Photos use `button[aria-label="Add a photo"]`, which opens a file chooser.
   The upload then shows an image-only popup with an add-more control and
   **Next**. Click that Next. It returns to the composer, where the clock
   is. Do not wait for a Remove button on that popup; there isn't one.
2. Type the caption into the text box. Attach images with the composer's
   file input (one post can take up to 20). A photo editor dialog, if it
   opens, has its own **Next** — click that before scheduling.
3. **Clock icon** at the lower right of the composer (`Schedule post`).
4. Type the date and time in the **Schedule post** dialog. Window is
   10 minutes to 3 months. Exact times are allowed; the dropdown is only
   30-minute steps.
5. **Next**. The time shows above the post and the button label becomes
   **Schedule**.
6. Click the footer **Schedule** button (`share-box-footer__primary-btn`).
   Do not click the composer X or press Escape. That opens Discard / Cancel.
   If LinkedIn leaves the composer open or reports an error, the adapter reloads
   once and retries only when the restored draft caption matches. If it cannot
   confirm the retry, the row is marked `error-unconfirmed`; check LinkedIn's
   Scheduled posts before manually retrying it.

Company Pages cannot native-schedule multi-image posts. Text-only and
single-image Page posts still use this flow.

`image_path` for LinkedIn rows:

- blank — text only
- `auto` — one image from `images/`
- `auto:4` — four images, one post
- `a.jpg|b.jpg` — those files, in that order
- a folder path — every image in the folder, capped at 20

Profile directory is `linkedin_profile/`, not `chrome_profile/`.
