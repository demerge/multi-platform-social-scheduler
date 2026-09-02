# Project notes for xpost

## X scheduler flow (verified via Playwright Inspector, 2026-08-30)

The schedule-post flow on X is **three pages**, not two:

1. **Compose dialog**: type text, attach image.
2. **Click the toolbar Schedule button** (`data-testid="scheduleOption"`).
3. **Date/time popup**: set Day / Month / Year / Hour / Minute / AM/PM
   via `get_by_label(...)` selectors, scoped to the popup dialog.
4. **Click Confirm** in the popup
   (`data-testid="scheduledConfirmationPrimaryAction"`).
5. **Compose dialog reopens** with a "Will send on..." banner. Click the
   final **Schedule** button to actually queue the post
   (`data-testid="tweetButtonInline"`). This is the difference between
   the dry-run and a real post.

If you only do steps 2–4, the post is *not* queued — it's just a draft
with a date set.

## Verified selectors

```python
# Step 2: open the scheduler
page.locator('button[data-testid="scheduleOption"]').click()

# Step 3: set the date/time (scoped to the scheduler dialog)
scheduler.get_by_label("Day",     exact=True).select_option(label="31")
scheduler.get_by_label("Month",   exact=True).select_option(label="August")
scheduler.get_by_label("Year",    exact=True).select_option(label="2026")
scheduler.get_by_label("Hour",    exact=True).select_option(label="9")
scheduler.get_by_label("Minute",  exact=True).select_option(label="00")
scheduler.get_by_label("AM/PM",   exact=True).select_option(label="PM")

# Step 4: confirm the date/time
page.get_by_test_id("scheduledConfirmationPrimaryAction").click()

# Step 5: queue the post
page.get_by_test_id("tweetButtonInline").click()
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
