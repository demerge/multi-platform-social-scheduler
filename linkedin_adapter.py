"""LinkedIn native scheduler (Playwright).

Personal-profile composer on linkedin.com:

1. Start a post, type the caption, attach one or many images.
2. Click the clock icon (Schedule post).
3. Set a date and time (10 minutes to 3 months ahead).
4. Click Next. The time shows above the post.
5. Click Schedule. LinkedIn publishes later — the script does not stay running.

Company Pages cannot native-schedule multi-image posts. Use a personal
profile for bulk images, or a single image / text-only post on a Page.

The last click is the footer Schedule button. Closing the composer (the X,
or Escape) opens Discard / Cancel, so the script never does that to finish.
"""

import calendar
import os
import re
import time
from datetime import datetime, timedelta

from image_picker import IMAGE_EXTENSIONS

MAX_CHARS = 3000
MAX_IMAGES = 20
MIN_LEAD = timedelta(minutes=10)
# Company Pages refuse anything sooner than an hour.
PAGE_MIN_LEAD = timedelta(hours=1)


class ScheduleUnconfirmedError(RuntimeError):
    """The schedule may have been submitted; do not retry this row automatically."""

_START_POST = re.compile(r"Start a post", re.I)
_PAGE_POSTS = re.compile(r"^\s*Page posts\s*$", re.I)
_CREATE = re.compile(r"^\s*\+?\s*Create\s*$", re.I)
_CREATE_POST = re.compile(r"^\s*(Start a |Create a )?post\s*$", re.I)

_AUTO_RE = re.compile(r"^auto(?::(\d+))?$", re.I)
_TIME_12H = re.compile(r"(\d{1,2}):(\d{2})\s*([AaPp][Mm])")


def parse_datetime(dt_str):
    dt_str = str(dt_str).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(dt_str, fmt)
        except ValueError:
            continue
    raise ValueError(f"Could not parse datetime: {dt_str}")


def add_months(dt, months):
    month_index = dt.month - 1 + months
    year = dt.year + month_index // 12
    month = month_index % 12 + 1
    day = min(dt.day, calendar.monthrange(year, month)[1])
    return dt.replace(year=year, month=month, day=day)


def check_schedule_window(target, now=None, min_lead=None):
    """Personal profiles: 10 minutes to 3 months. Company Pages: 1 hour to 3 months."""
    now = now or datetime.now()
    min_lead = MIN_LEAD if min_lead is None else min_lead
    latest = add_months(now, 3)
    if target < now + min_lead:
        if min_lead >= PAGE_MIN_LEAD:
            lead = "1 hour (Company Page)"
        else:
            lead = f"{int(min_lead.total_seconds() // 60)} minutes"
        raise ValueError(
            f"LinkedIn needs at least {lead} of lead time. "
            f"{target} is too soon (now is {now:%Y-%m-%d %H:%M})."
        )
    if target > latest:
        raise ValueError(
            f"LinkedIn only schedules up to 3 months ahead "
            f"(through about {latest:%Y-%m-%d %H:%M}). {target} is too far."
        )


def parse_image_field(value):
    """
    CSV image_path cell for a LinkedIn row.

    ''            -> none
    'auto'        -> one image from IMAGE_FOLDER
    'auto:4'      -> four images from IMAGE_FOLDER
    'a.jpg|b.jpg' -> those files, in order
    'some/dir'    -> every image in that folder (caller lists it)
    'a.jpg'       -> that file
    """
    value = str(value).strip()
    if not value or value.lower() == "nan":
        return {"kind": "none"}
    match = _AUTO_RE.match(value.replace(" ", ""))
    if match:
        count = int(match.group(1) or "1")
        return {"kind": "auto", "count": count}
    if "|" in value:
        paths = [part.strip() for part in value.split("|") if part.strip()]
        return {"kind": "paths", "paths": paths}
    return {"kind": "path", "path": value}


def _image_files_in(folder):
    names = sorted(
        name for name in os.listdir(folder)
        if os.path.splitext(name)[1].lower() in IMAGE_EXTENSIONS
    )
    return [os.path.join(folder, name) for name in names]


def resolve_images(raw_value, pick_next):
    """
    Turn one CSV cell into a list of image files.

    pick_next() returns the next path from ImagePicker. Called only for auto.
    """
    spec = parse_image_field(raw_value)
    if spec["kind"] == "none":
        return []

    if spec["kind"] == "auto":
        count = spec["count"]
        if count < 1 or count > MAX_IMAGES:
            raise ValueError(
                f"auto:N must be from 1 to {MAX_IMAGES} (got {count})."
            )
        return [pick_next() for _ in range(count)]

    if spec["kind"] == "paths":
        paths = spec["paths"]
    else:
        path = spec["path"]
        if os.path.isdir(path):
            paths = _image_files_in(path)
            if not paths:
                raise ValueError(f"No images in folder: {path}")
            if len(paths) > MAX_IMAGES:
                print(
                    f"    ⚠️ Folder has {len(paths)} images. "
                    f"LinkedIn allows {MAX_IMAGES}, so using the first {MAX_IMAGES}."
                )
                paths = paths[:MAX_IMAGES]
        else:
            paths = [path]

    if len(paths) > MAX_IMAGES:
        raise ValueError(
            f"LinkedIn allows {MAX_IMAGES} images per post (got {len(paths)})."
        )

    missing = [path for path in paths if not os.path.isfile(path)]
    if missing:
        raise FileNotFoundError("Image file not found: " + ", ".join(missing))
    return paths


def format_date_like(dt, sample):
    """Match the zero-padding and order of the date already in the picker."""
    sample = (sample or "").strip()
    iso = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", sample)
    if iso:
        return dt.strftime("%Y-%m-%d")

    slash = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", sample)
    if slash:
        first, second = slash.group(1), slash.group(2)
        # A first number above 12 means the control is day/month.
        day_first = int(first) > 12
        if day_first:
            left, right = dt.day, dt.month
        else:
            left, right = dt.month, dt.day

        def pad(number, token):
            text = str(number)
            if len(token) == 2:
                return text.zfill(2)
            return text

        return f"{pad(left, first)}/{pad(right, second)}/{dt.year}"

    words = re.findall(r"[A-Za-z]+", sample)
    if words:
        month = dt.strftime("%B" if len(words[0]) > 3 else "%b")
        return f"{month} {dt.day}, {dt.year}"

    return f"{dt.month}/{dt.day}/{dt.year}"


def format_time_like(dt, sample):
    """Match 12-hour vs 24-hour, and the padding of the sample value."""
    sample = (sample or "").strip()
    match = _TIME_12H.search(sample)
    if match or re.search(r"[AaPp][Mm]", sample):
        hour12 = dt.hour % 12 or 12
        ampm = "AM" if dt.hour < 12 else "PM"
        if re.search(r"[ap]m", sample) and not re.search(r"[AP]M", sample):
            ampm = ampm.lower()
        space = "" if re.search(r"\d[AaPp]", sample) else " "
        hour_token = match.group(1) if match else ""
        hour = f"{hour12:02d}" if len(hour_token) == 2 else str(hour12)
        return f"{hour}:{dt.minute:02d}{space}{ampm}"
    if re.search(r"\d{1,2}:\d{2}", sample) or not sample:
        if not sample:
            hour12 = dt.hour % 12 or 12
            ampm = "AM" if dt.hour < 12 else "PM"
            return f"{hour12}:{dt.minute:02d} {ampm}"
        return f"{dt.hour:02d}:{dt.minute:02d}"
    hour12 = dt.hour % 12 or 12
    ampm = "AM" if dt.hour < 12 else "PM"
    return f"{hour12}:{dt.minute:02d} {ampm}"


def _button_state(locator):
    try:
        return locator.evaluate(
            """el => ({
                aria: el.getAttribute('aria-label') || '',
                disabled: el.getAttribute('aria-disabled'),
                nativeDisabled: !!el.disabled,
                text: (el.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 80),
            })"""
        )
    except Exception as exc:
        return {"err": str(exc)}


def _is_disabled(info):
    return info.get("disabled") == "true" or info.get("nativeDisabled") is True


def _composer(page):
    """The create-post dialog. Comment boxes use the same textbox role."""
    dialog = page.locator('[role="dialog"]').filter(
        has=page.locator('[data-placeholder*="talk about" i]')
    )
    if dialog.count() > 0:
        return dialog.last
    dialog = page.locator('[role="dialog"]').filter(
        has=page.locator('div[role="textbox"]')
    )
    if dialog.count() == 0:
        dialog = page.locator('[role="dialog"]')
    return dialog.last


def _company_share_url(page):
    """Page admin composer. Verified on company 105427299."""
    match = re.search(r"linkedin\.com/company/([^/?#]+)/", page.url or "")
    if not match:
        return None
    company = match.group(1)
    return (
        f"https://www.linkedin.com/company/{company}"
        "/admin/page-posts/published/?share=true"
    )


def dismiss_composer(page):
    """Close leftover composer / schedule / discard dialogs."""
    for _ in range(6):
        try:
            dialogs = page.locator('[role="dialog"]')
            if dialogs.count() == 0:
                return

            confirm = page.locator('[role="dialog"]').filter(
                has_text=re.compile(r"discard", re.I)
            )
            discard = confirm.get_by_role(
                "button", name=re.compile(r"^(Discard|Delete)$", re.I)
            )
            if discard.count() > 0 and discard.first.is_visible():
                discard.first.click(timeout=2000)
                page.wait_for_timeout(400)
                continue

            close = page.locator(
                '[role="dialog"] button[aria-label="Dismiss"], '
                '[role="dialog"] button[aria-label="Close"]'
            )
            if close.count() > 0:
                close.first.click(timeout=2000)
                page.wait_for_timeout(400)
                continue

            page.keyboard.press("Escape")
            page.wait_for_timeout(350)
        except Exception:
            return


def _first_visible(locator, limit=8):
    try:
        count = min(locator.count(), limit)
    except Exception:
        return None
    for index in range(count):
        item = locator.nth(index)
        try:
            if item.is_visible():
                return item
        except Exception:
            continue
    return None


def _click_visible(locator):
    item = _first_visible(locator)
    if item is None:
        return False
    try:
        item.click(timeout=6000)
        return True
    except Exception:
        try:
            item.click(timeout=4000, force=True)
            return True
        except Exception:
            return False


def _on_company_page(page):
    """True when the open tab is a Page admin screen, not the personal feed."""
    url = (page.url or "").lower()
    if "/admin" in url:
        return True
    markers = (
        page.get_by_role("button", name=re.compile(r"View as member", re.I)),
        page.get_by_role("link", name=_PAGE_POSTS),
        page.get_by_role("button", name=_PAGE_POSTS),
    )
    for locator in markers:
        if _first_visible(locator) is not None:
            return True
    return False


def _start_post_button(page):
    candidates = (
        page.get_by_role("button", name=_START_POST),
        page.get_by_role("link", name=_START_POST),
        page.locator("button, a, div[role='button']").filter(has_text=_START_POST),
    )
    for locator in candidates:
        found = _first_visible(locator)
        if found is not None:
            return found
    return None


def _wait_for_start_post(page, timeout_s):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        found = _start_post_button(page)
        if found is not None:
            return found
        page.wait_for_timeout(300)
    return None


def _click_page_posts(page):
    candidates = (
        page.get_by_role("link", name=_PAGE_POSTS),
        page.get_by_role("button", name=_PAGE_POSTS),
        page.locator("a, button, div[role='button']").filter(has_text=_PAGE_POSTS),
    )
    for locator in candidates:
        if _click_visible(locator):
            return True
    return False


def _click_start_post_choice(page):
    """
    The Page Create dialog row is titled 'Start a post' and has a subtitle
    under it. Match the title, not the whole row of text.
    """
    dialog = page.locator('[role="dialog"]').filter(has_text=_START_POST)
    scopes = (dialog, page)
    for scope in scopes:
        for role in ("button", "link", "menuitem"):
            if _click_visible(scope.get_by_role(role, name=_START_POST)):
                return True
        label = scope.get_by_text("Start a post", exact=True)
        if _click_visible(label):
            return True
    return False


def _dump_create_dialog(page):
    dialog = page.locator('[role="dialog"]').filter(has_text=_START_POST)
    if _first_visible(dialog) is None:
        print("    📋 Create dialog was not open.")
        return
    print("    📋 Rows in the Create dialog:")
    rows = dialog.locator("button, a, [role='button'], [role='menuitem']")
    try:
        count = min(rows.count(), 12)
    except Exception:
        return
    for index in range(count):
        info = _button_state(rows.nth(index))
        print(f"        [{index}] {info}")


def _open_create_menu_post(page):
    """Page dashboard '+ Create' opens a dialog whose first row is Start a post."""
    if _first_visible(page.get_by_text("Start a post", exact=True)) is None:
        print("    Clicking + Create...")
        # The sidebar control is <button role="link">, so its role is link.
        create = page.get_by_role("link", name=_CREATE)
        if not _click_visible(create):
            create = page.locator('button[role="link"]').filter(has_text=_CREATE)
        if not _click_visible(create):
            return False
        deadline = time.time() + 8
        while time.time() < deadline:
            if _first_visible(page.get_by_text("Start a post", exact=True)) is not None:
                break
            page.wait_for_timeout(200)
    print("    Clicking Start a post...")
    if _click_start_post_choice(page):
        return True
    _dump_create_dialog(page)
    return False


def _recaptcha_blocked(page):
    try:
        text = page.locator("body").inner_text(timeout=2000)
    except Exception:
        return False
    return "recaptcha" in text.lower()


def _wait_for_editor(page):
    """The post box. Placeholder is 'What do you want to talk about?'."""
    editor = page.locator('div[role="textbox"][data-placeholder*="talk about" i]')
    try:
        editor.first.wait_for(state="visible", timeout=20000)
    except Exception as exc:
        raise RuntimeError(
            "The post text box did not appear. "
            f"Still on {page.url}."
        ) from exc
    print("    ✅ Composer open")
    return editor.first


def _composer_missing_message(page):
    where = "Company Page admin" if _on_company_page(page) else "this page"
    extra = ""
    if _recaptcha_blocked(page):
        extra = " LinkedIn is also showing a reCAPTCHA error — reload the window and finish that first."
    return (
        f"Could not open the post composer from {where} ({page.url}). "
        "On a Page, the script clicks + Create, then the Start a post row. "
        "On a personal profile it clicks Start a post on the feed."
        + extra
    )


def _open_composer(page):
    print("    📝 Opening LinkedIn composer...")
    print(f"    Page: {page.url}")
    dismiss_composer(page)

    if _recaptcha_blocked(page):
        print("    ⚠️ reCAPTCHA failed to load. Reloading once...")
        page.reload(wait_until="domcontentloaded")
        page.wait_for_timeout(1500)

    # + Create is a <button role="link">, so get_by_role("button") never
    # sees it. The Page composer has a direct URL instead.
    if _on_company_page(page):
        share = _company_share_url(page)
        if share:
            print("    Opening the Page post composer...")
            page.goto(share, wait_until="domcontentloaded", timeout=60000)
            return _wait_for_editor(page)
        print("    Company Page admin — opening + Create...")
        if _open_create_menu_post(page):
            return _wait_for_editor(page)

    button = _wait_for_start_post(page, timeout_s=8)
    if button is None:
        raise RuntimeError(_composer_missing_message(page))
    try:
        button.click(timeout=8000)
    except Exception:
        button.click(timeout=8000, force=True)
    return _wait_for_editor(page)


def _type_caption(page, editor, caption):
    print(f"    ✍️ Typing caption ({len(caption)} characters)...")
    editor.click()
    page.wait_for_timeout(200)
    page.keyboard.press("Control+A")
    page.keyboard.press("Backspace")
    page.keyboard.insert_text(caption)
    page.wait_for_timeout(400)

    written = ""
    try:
        written = editor.inner_text(timeout=2000)
    except Exception:
        pass
    probe = caption.strip()[:24]
    if probe and probe not in written:
        editor.fill(caption)
    print("    ✅ Text added")


def _dismiss_link_preview(page, caption):
    """Close the caption URL card so LinkedIn's media control is available."""
    match = re.search(
        r"(?:(?:https?://|www\.)?)([a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,})",
        caption,
        re.I,
    )
    if not match:
        return

    host = match.group(1).lower().removeprefix("www.")
    composer = _composer(page)
    preview_cards = composer.locator(
        ".share-creation-state__preview-container"
    ).filter(has_text=re.compile(re.escape(host), re.I))
    deadline = time.time() + 8
    preview = None
    while time.time() < deadline:
        for index in range(preview_cards.count()):
            candidate = preview_cards.nth(index)
            if candidate.is_visible():
                preview = candidate
                break
        if preview is not None:
            break
        page.wait_for_timeout(250)

    if preview is None:
        print("    ℹ️ No generated link preview appeared; leaving the caption unchanged")
        return

    close_button = preview.get_by_role(
        "button", name="Remove media", exact=True
    )
    if close_button.count() == 0 or not close_button.is_visible():
        raise RuntimeError(
            "LinkedIn generated a link preview, but its 'Remove media' "
            "button was not found inside the preview card."
        )
    try:
        close_button.click(timeout=5000)
        try:
            preview.wait_for(state="hidden", timeout=2500)
        except Exception:
            if preview.is_visible():
                close_button.evaluate("(element) => element.click()")
                preview.wait_for(state="hidden", timeout=5000)
    except Exception as exc:
        raise RuntimeError(
            f"Could not close the LinkedIn link preview: {exc}"
        ) from exc

    add_media = composer.locator('button[aria-label="Add media"]')
    try:
        add_media.wait_for(state="visible", timeout=8000)
    except Exception as exc:
        raise RuntimeError(
            "Link preview was closed, but LinkedIn's Add media control "
            "did not become visible."
        ) from exc
    print("    ✅ Link preview removed; URL remains and Add media is available")



def _image_file_input(scope):
    inputs = scope.locator('input[type="file"]')
    try:
        count = inputs.count()
    except Exception:
        return None
    fallback = None
    for index in range(count):
        node = inputs.nth(index)
        accept = (node.get_attribute("accept") or "").lower()
        if any(token in accept for token in ("image", ".jpg", ".jpeg", ".png", ".gif", ".webp")):
            return node
        if fallback is None and "video" not in accept and "pdf" not in accept:
            fallback = node
    return fallback


def _image_editor_next(page):
    """
    Next on the image popup. That popup shows the photo and an add-more
    control. The text box can still be in the same dialog, hidden, so do
    not skip it just because a textbox exists. Ignore Schedule post's Next
    and the page carousel's Next, which sits outside the dialog.
    """
    dialogs = page.locator(
        '[role="dialog"], [role="alertdialog"], [aria-modal="true"]'
    )
    try:
        count = dialogs.count()
    except Exception:
        return None
    for index in range(count - 1, -1, -1):
        dialog = dialogs.nth(index)
        try:
            if not dialog.is_visible():
                continue
            blob = dialog.inner_text(timeout=1000)
        except Exception:
            continue
        if re.search(r"Schedule post", blob, re.I):
            continue
        candidates = (
            dialog.get_by_role("button", name=re.compile(r"^Next$", re.I)),
            dialog.locator('button[aria-label="Next"]'),
            dialog.locator("button").filter(has_text=re.compile(r"^Next$", re.I)),
        )
        for locator in candidates:
            try:
                found = min(locator.count(), 4)
            except Exception:
                continue
            for nth in range(found):
                button = locator.nth(nth)
                try:
                    if button.is_visible():
                        return button
                except Exception:
                    continue
    return None


def _click_media_editor_next(page):
    """Click Next on the image popup so the composer and its clock come back."""
    print("    Waiting for the image editor Next button...")
    deadline = time.time() + 30
    target = None
    while time.time() < deadline:
        alert = _dialog_alert(page)
        if alert:
            raise RuntimeError(alert)
        target = _image_editor_next(page)
        if target is not None and not _is_disabled(_button_state(target)):
            break
        target = None
        page.wait_for_timeout(400)
    if target is None:
        raise RuntimeError(
            "The image popup opened, but its Next button was not clicked. "
            "That Next returns to the composer, where the schedule clock is."
        )
    try:
        target.click(timeout=8000)
    except Exception:
        target.click(timeout=8000, force=True)
    print("    ✅ Image editor Next clicked")

    editor = page.locator('div[role="textbox"][data-placeholder*="talk about" i]')
    editor.first.wait_for(state="visible", timeout=15000)
    clock = page.locator('[role="dialog"] button[aria-label="Schedule post"]')
    clock.first.wait_for(state="visible", timeout=10000)
    print("    ✅ Back on the composer, schedule clock is visible")


def _attach_images(page, paths):
    print(f"    📎 Attaching {len(paths)} image(s)...")
    dialog = _composer(page)
    # The file input is not in the DOM until Add a photo is clicked.
    # Scope to the post dialog so a feed comment's photo button is not used.
    trigger = dialog.locator('button[aria-label="Add a photo"]')
    if trigger.count() == 0:
        trigger = dialog.locator('button[aria-label="Add media"]')
    if trigger.count() == 0:
        raise RuntimeError(
            "No Add a photo button in the post composer."
        )
    try:
        with page.expect_file_chooser(timeout=8000) as chooser:
            trigger.first.click()
        chooser.value.set_files(paths)
    except Exception:
        photo = page.get_by_role("menuitem", name=re.compile(r"^Photo$", re.I))
        if photo.count() == 0:
            photo = page.get_by_role("button", name=re.compile(r"^Photo$", re.I))
        with page.expect_file_chooser(timeout=8000) as chooser:
            photo.first.click()
        chooser.value.set_files(paths)

    # The upload replaces the composer with an image popup. Its Next
    # button is what returns to the composer. There is no Remove button
    # to wait for on that screen.
    _click_media_editor_next(page)


def _clock_button(page):
    composer = _composer(page)
    clock = composer.locator(
        'button[aria-label*="Schedule" i], button[aria-label*="clock" i]'
    )
    if clock.count() > 0:
        return clock.first

    post = composer.get_by_role("button", name=re.compile(r"^Post$", re.I))
    if post.count() > 0:
        sibling = post.first.locator("xpath=preceding-sibling::button[1]")
        if sibling.count() > 0:
            return sibling.first
    raise RuntimeError(
        "Could not find the clock (Schedule post) button. "
        "It sits at the lower right of the composer, left of Post."
    )


def _schedule_dialog(page):
    dialog = page.locator('[role="dialog"]').filter(
        has_text=re.compile(r"Schedule post", re.I)
    )
    deadline = time.time() + 10
    while time.time() < deadline:
        if dialog.count() > 0:
            return dialog.last
        page.wait_for_timeout(200)
    raise RuntimeError("Schedule post dialog did not open.")


def _field_entries(dialog):
    return dialog.evaluate(
        """root => [...root.querySelectorAll('input, [role="combobox"]')].map((el, index) => ({
            index,
            tag: el.tagName,
            type: el.getAttribute('type') || '',
            role: el.getAttribute('role') || '',
            aria: el.getAttribute('aria-label') || '',
            placeholder: el.getAttribute('placeholder') || '',
            value: (el.value || el.innerText || '').trim().slice(0, 80),
        }))"""
    )


def _match_field(entries, kind):
    keys = ("date",) if kind == "date" else ("time", "hour")
    for entry in entries:
        blob = " ".join(
            (entry.get("aria"), entry.get("placeholder"), entry.get("value"))
        ).lower()
        if any(key in blob for key in keys):
            return entry
    return None


def _locator_for_entry(dialog, entry):
    # Same order as _field_entries: input and combobox nodes, document order.
    return dialog.locator('input, [role="combobox"]').nth(entry["index"])


_MONTH_NAMES = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)
_WEEKDAY_NAMES = (
    "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday",
)
# The calendar heading is an alert ("October 2026"). It is not a form error.
_MONTH_HEADING = re.compile(
    r"^(" + "|".join(_MONTH_NAMES) + r")\s+(\d{4})$",
    re.I,
)


def _calendar_day_label(target):
    """English label LinkedIn puts on each day button, including the period."""
    weekday = _WEEKDAY_NAMES[target.weekday()]
    month = _MONTH_NAMES[target.month - 1]
    return f"{weekday}, {month} {target.day}, {target.year}."


def _shown_calendar_month(dialog):
    alerts = dialog.get_by_role("alert")
    try:
        count = min(alerts.count(), 6)
    except Exception:
        return None
    for index in range(count):
        item = alerts.nth(index)
        try:
            if not item.is_visible():
                continue
            text = " ".join(item.inner_text(timeout=500).split())
        except Exception:
            continue
        match = _MONTH_HEADING.match(text)
        if not match:
            continue
        month = _MONTH_NAMES.index(match.group(1).capitalize()) + 1
        return int(match.group(2)), month
    return None


def _select_calendar_date(page, dialog, target):
    """
    Click the day button. Filling the text box updates the input but leaves
    the previously highlighted day selected, so Next would keep that day.
    A regex option name cannot be used here: the '/' in 10/16/2026 ends the
    selector.
    """
    date_input = dialog.locator(
        'input[aria-label="Date" i], input[placeholder*="yyyy" i]'
    )
    if date_input.count() > 0:
        try:
            date_input.first.click(timeout=4000)
        except Exception:
            date_input.first.click(timeout=4000, force=True)
        page.wait_for_timeout(200)

    label = _calendar_day_label(target)
    buttons = dialog.get_by_role(
        "button", name=re.compile("^" + re.escape(label))
    )
    wanted = (target.year, target.month)

    for _ in range(16):
        try:
            count = min(buttons.count(), 4)
        except Exception:
            count = 0
        saw_disabled = False
        for index in range(count):
            button = buttons.nth(index)
            try:
                if not button.is_visible():
                    continue
                if not button.is_enabled():
                    saw_disabled = True
                    continue
                button.click(timeout=4000)
                page.wait_for_timeout(250)
                return
            except Exception:
                continue
        if saw_disabled:
            raise RuntimeError(
                f"{label} is on the calendar, but LinkedIn has that day disabled."
            )

        shown = _shown_calendar_month(dialog)
        if shown is None:
            break
        arrow_name = "Next month" if shown < wanted else "Previous month"
        arrow = dialog.get_by_role("button", name=arrow_name, exact=True)
        try:
            if arrow.count() == 0 or not arrow.first.is_enabled():
                break
            arrow.first.click(timeout=3000)
        except Exception:
            break
        page.wait_for_timeout(250)

    raise RuntimeError(f"Could not select {label} on the schedule calendar.")


def _close_open_calendar(page, dialog):
    """Click the dialog title so a leftover calendar does not cover Next."""
    if _shown_calendar_month(dialog) is None:
        return
    title = dialog.get_by_text("Schedule post", exact=True)
    try:
        if title.count() > 0 and title.first.is_visible():
            title.first.click(timeout=2000)
            page.wait_for_timeout(200)
    except Exception:
        pass


def _select_time(page, dialog, value):
    """Pick the time list row by its exact label. 12:00 PM has no slash."""
    field = dialog.locator('input[aria-label="Time" i]')
    if field.count() == 0:
        field = dialog.locator('input[role="combobox"]')
    field = field.first
    try:
        field.click(timeout=4000)
    except Exception:
        field.click(timeout=4000, force=True)
    page.wait_for_timeout(150)
    try:
        field.fill(value)
    except Exception:
        page.keyboard.press("Control+A")
        page.keyboard.press("Backspace")
        page.keyboard.type(value, delay=20)
    page.wait_for_timeout(300)

    option = page.get_by_role("option", name=value, exact=True)
    picked = False
    try:
        if option.count() > 0 and option.first.is_visible():
            option.first.click(timeout=2000)
            picked = True
            page.wait_for_timeout(200)
    except Exception:
        picked = False

    if not picked:
        expand = dialog.get_by_role(
            "button", name="Expand timepicker", exact=True
        )
        try:
            if expand.count() > 0 and expand.first.is_visible():
                expand.first.click(timeout=2000)
                page.wait_for_timeout(250)
            if option.count() > 0 and option.first.is_visible():
                option.first.click(timeout=2000)
                picked = True
                page.wait_for_timeout(200)
        except Exception:
            picked = False

    if not picked:
        page.keyboard.press("Enter")
        page.wait_for_timeout(200)

    try:
        current = field.input_value(timeout=1000).strip()
    except Exception:
        current = ""
    if value.lower() not in current.lower():
        raise RuntimeError(
            f"Time field is {current!r} after trying to set {value!r}."
        )


def _commit_field(page, locator, value, kind):
    """Native date/time inputs. The Page picker uses the calendar helpers."""
    try:
        locator.click(timeout=4000)
    except Exception:
        locator.click(timeout=4000, force=True)
    page.wait_for_timeout(150)
    try:
        locator.fill(value)
    except Exception:
        page.keyboard.press("Control+A")
        page.keyboard.press("Backspace")
        page.keyboard.type(value, delay=20)
    page.wait_for_timeout(250)
    if kind == "time":
        page.keyboard.press("Enter")
    else:
        page.keyboard.press("Tab")
    page.wait_for_timeout(200)


def _set_schedule(page, target):
    print(f"    🗓️ Setting schedule to {target:%Y-%m-%d %H:%M}...")
    clock = _clock_button(page)
    deadline = time.time() + 15
    while time.time() < deadline and _is_disabled(_button_state(clock)):
        page.wait_for_timeout(300)
    try:
        clock.click(timeout=8000)
    except Exception:
        clock.click(timeout=8000, force=True)

    dialog = _schedule_dialog(page)
    entries = _field_entries(dialog)
    print(f"    📋 Schedule fields: {entries}")

    date_entry = _match_field(entries, "date")
    time_entry = _match_field(entries, "time")
    inputs_only = [entry for entry in entries if entry.get("tag") == "INPUT"]
    if date_entry is None and inputs_only:
        date_entry = inputs_only[0]
    if time_entry is None and len(inputs_only) > 1:
        time_entry = inputs_only[1]
    if date_entry is None or time_entry is None:
        raise RuntimeError(
            "Schedule dialog is open but date/time fields were not found. "
            f"fields={entries}"
        )

    if (date_entry.get("type") or "").lower() == "date":
        date_value = target.strftime("%Y-%m-%d")
    else:
        date_value = format_date_like(target, date_entry.get("value"))
    if (time_entry.get("type") or "").lower() == "time":
        time_value = target.strftime("%H:%M")
    else:
        time_value = format_time_like(target, time_entry.get("value"))
    print(f"    🗓️ Setting date {date_value!r} and time {time_value!r}")

    if (date_entry.get("type") or "").lower() == "date":
        _commit_field(
            page, _locator_for_entry(dialog, date_entry), date_value, "date"
        )
    else:
        _select_calendar_date(page, dialog, target)
    if (time_entry.get("type") or "").lower() == "time":
        _commit_field(
            page, _locator_for_entry(dialog, time_entry), time_value, "time"
        )
    else:
        _select_time(page, dialog, time_value)
    _close_open_calendar(page, dialog)
    try:
        summary = " ".join(dialog.inner_text(timeout=2000).split())
        print(f"    📋 Schedule reads: {summary[:180]}")
    except Exception:
        pass

    alert = _dialog_alert(page)
    if alert:
        raise RuntimeError(alert)

    nxt = dialog.get_by_role("button", name=re.compile(r"^Next$", re.I))
    if nxt.count() == 0:
        raise RuntimeError("Schedule dialog has no Next button.")
    try:
        nxt.first.click(timeout=8000)
    except Exception:
        nxt.first.click(timeout=8000, force=True)

    still_open = page.locator('[role="dialog"]').filter(
        has_text=re.compile(r"Schedule post", re.I)
    )
    deadline = time.time() + 5
    while time.time() < deadline:
        alert = _dialog_alert(page)
        if alert:
            raise RuntimeError(alert)
        try:
            if still_open.count() == 0 or not still_open.last.is_visible():
                break
        except Exception:
            break
        page.wait_for_timeout(200)

    try:
        dialog_visible = still_open.count() > 0 and still_open.last.is_visible()
    except Exception:
        dialog_visible = False

    if dialog_visible:
        retry = still_open.last.get_by_role(
            "button", name=re.compile(r"^Next$", re.I)
        )
        state = _button_state(retry.first) if retry.count() > 0 else {}
        if retry.count() > 0 and not _is_disabled(state):
            print("    ⚠️ Schedule dialog is still open; retrying Next once...")
            try:
                retry.first.evaluate("(el) => el.click()")
            except Exception as exc:
                raise RuntimeError(
                    f"Could not retry the Schedule dialog Next button: {exc}"
                ) from exc

            deadline = time.time() + 5
            while time.time() < deadline:
                alert = _dialog_alert(page)
                if alert:
                    raise RuntimeError(alert)
                try:
                    if not still_open.last.is_visible():
                        dialog_visible = False
                        break
                except Exception:
                    dialog_visible = False
                    break
                page.wait_for_timeout(200)

    if dialog_visible:
        try:
            body = still_open.last.inner_text(timeout=2000)[:400]
        except Exception:
            body = ""
        state = _button_state(
            still_open.last.get_by_role(
                "button", name=re.compile(r"^Next$", re.I)
            ).first
        )
        raise RuntimeError(
            "Schedule dialog stayed open after Next. "
            f"LinkedIn may have rejected the time. "
            f"Next button: {state}. Dialog: {body!r}"
        )
    print("    ✅ Next clicked, schedule applied")


def _dialog_alert(page):
    alerts = page.locator('[role="dialog"] [role="alert"]')
    try:
        count = alerts.count()
    except Exception:
        return ""
    bits = []
    for index in range(min(count, 4)):
        try:
            text = " ".join(alerts.nth(index).inner_text(timeout=1000).split())
        except Exception:
            continue
        if not text or _MONTH_HEADING.match(text):
            continue
        bits.append(text.replace("\n", " "))
    return " | ".join(bits)


def _is_schedule_button(info):
    """Footer label 'Schedule'. Not the clock, and not Dismiss / Close."""
    text = (info.get("text") or "").strip().lower()
    aria = (info.get("aria") or "").strip().lower()
    if text != "schedule":
        return False
    if aria in ("dismiss", "close", "back", "cancel"):
        return False
    return True


def _schedule_submit(page):
    """The filled Schedule button, not the clock and not the composer X."""
    composer = _composer(page)
    # Same control that said Next inside the schedule dialog. After Next,
    # its label becomes Schedule. Prefer it over any other button.
    primary = composer.locator(
        "button.share-box-footer__primary-btn, "
        "button.share-actions__primary-action"
    )
    anywhere = composer.locator("button")
    deadline = time.time() + 12
    fallback = None
    while time.time() < deadline:
        for group in (primary, anywhere):
            try:
                count = group.count()
            except Exception:
                count = 0
            for index in range(count):
                button = group.nth(index)
                info = _button_state(button)
                if not _is_schedule_button(info):
                    continue
                fallback = button
                if not _is_disabled(info):
                    print(f"    ✅ Schedule button is enabled ({info})")
                    return button
        page.wait_for_timeout(250)
    if fallback is not None:
        print("    ⚠️ Schedule button is present but marked disabled. Clicking anyway.")
        return fallback
    raise RuntimeError(
        "Schedule button did not replace Post. The time may not have been accepted. "
        f"alert={_dialog_alert(page)!r}"
    )


def _discard_prompt(page):
    """The 'Discard / Cancel' confirm. It has no post text box."""
    dialogs = page.locator('[role="dialog"]')
    try:
        count = min(dialogs.count(), 6)
    except Exception:
        return ""
    for index in range(count):
        dialog = dialogs.nth(index)
        try:
            if dialog.locator('div[role="textbox"]').count() > 0:
                continue
            text = " ".join(dialog.inner_text(timeout=1000).split())
        except Exception:
            continue
        if re.search(r"\bdiscard\b", text, re.I) and re.search(
            r"\b(cancel|keep|go back)\b", text, re.I
        ):
            return text[:300]
    return ""


def _click_schedule_button(locator):
    """Click that node. A coordinate click can land on the composer X."""
    info = _button_state(locator)
    if not _is_schedule_button(info):
        raise RuntimeError(f"Refusing to click {info}. It is not the Schedule button.")
    try:
        locator.click(timeout=8000)
        return
    except Exception:
        # An overlay would make a normal click miss. Click this node only.
        # Do not use force=True — that can land on the composer X.
        pass
    try:
        locator.evaluate("el => el.click()")
    except Exception as exc:
        raise RuntimeError(f"Could not click the Schedule button: {exc}") from exc


def _preview_has_when(page, target):
    try:
        text = _composer(page).inner_text(timeout=3000)
    except Exception:
        return False
    month_full = target.strftime("%B")
    month_short = target.strftime("%b")
    minute = f"{target.minute:02d}"
    has_month = month_full in text or month_short in text
    has_day = re.search(rf"(?<!\d){target.day}(?!\d)", text) is not None
    return has_month and has_day and minute in text


def _composer_has_caption(page, caption):
    if not caption:
        return False
    editor = _composer(page).locator('div[role="textbox"]')
    try:
        if editor.count() == 0 or not editor.first.is_visible():
            return False
        text = editor.first.inner_text(timeout=3000)
    except Exception:
        return False
    return " ".join(text.split()) == " ".join(caption.split())


def _wait_for_schedule_result(page, timeout=15):
    deadline = time.time() + timeout
    while time.time() < deadline:
        discarded = _discard_prompt(page)
        if discarded:
            raise RuntimeError(
                "Discard / Cancel opened instead of scheduling. "
                "Left it alone so the draft is still there. "
                f"Dialog: {discarded!r}"
            )
        alert = _dialog_alert(page)
        if alert and "scheduled" not in alert.lower():
            return f"LinkedIn reported: {alert}"
        try:
            composer_open = page.locator('[role="dialog"]').filter(
                has=page.locator('div[role="textbox"]')
            ).count() > 0
        except Exception:
            composer_open = False
        if not composer_open:
            return ""
        page.wait_for_timeout(300)
    return "The composer stayed open without a schedule confirmation."


def _reload_and_retry_schedule(page, caption, when):
    print("    ⚠️ Schedule was not confirmed; reloading the restored draft once...")
    try:
        page.reload(wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(1500)
        editor = _composer(page).locator('div[role="textbox"]')
        deadline = time.time() + 15
        while time.time() < deadline:
            if editor.count() > 0 and editor.first.is_visible():
                break
            page.wait_for_timeout(300)
        if not _composer_has_caption(page, caption):
            raise RuntimeError(
                "LinkedIn did not restore the matching caption draft after reload."
            )

        if not _preview_has_when(page, when):
            _set_schedule(page, when)
        submit = _schedule_submit(page)
        print("    🚀 Retrying Schedule once on the restored draft...")
        _click_schedule_button(submit)
        failure = _wait_for_schedule_result(page)
        if failure:
            raise RuntimeError(failure)
        print("    ✅ Composer closed — LinkedIn accepted the schedule.")
    except ScheduleUnconfirmedError:
        raise
    except Exception as exc:
        raise ScheduleUnconfirmedError(
            "LinkedIn did not confirm the schedule after one reload retry. "
            "Check Scheduled posts before retrying this row; it will not be "
            f"retried automatically. Details: {exc}"
        ) from exc


def schedule_post(page, caption, image_paths, when, dry_run=False):
    """
    Queue one LinkedIn post on the native scheduler.

    caption: str (may be empty if images are attached)
    image_paths: list of filesystem paths (may be empty if caption is set)
    when: datetime
    """
    caption = "" if caption is None else str(caption).strip()
    if caption.lower() == "nan":
        caption = ""
    image_paths = list(image_paths or [])

    print("\n" + "=" * 60)
    print("📝 STARTING LINKEDIN POST")
    print("=" * 60)

    if len(caption) > MAX_CHARS:
        raise RuntimeError(
            f"LinkedIn captions must be {MAX_CHARS} characters or fewer "
            f"(this one is {len(caption)})."
        )
    if not caption and not image_paths:
        raise RuntimeError("LinkedIn row has no caption and no image.")
    if len(image_paths) > MAX_IMAGES:
        raise RuntimeError(
            f"LinkedIn allows {MAX_IMAGES} images per post "
            f"(got {len(image_paths)})."
        )
    on_page = _on_company_page(page)
    if on_page and len(image_paths) > 1:
        raise RuntimeError(
            "A Company Page cannot schedule a multi-image post. "
            "Use one image, or switch to your personal profile before pressing Enter."
        )
    check_schedule_window(
        when, min_lead=PAGE_MIN_LEAD if on_page else MIN_LEAD
    )
    if on_page:
        print("    Posting from the Company Page admin view.")

    kind = (
        f"text + {len(image_paths)} image(s)" if caption and image_paths
        else (f"{len(image_paths)} image(s)" if image_paths else "text-only")
    )
    print(f"    {kind} at {when:%Y-%m-%d %H:%M}")

    dismiss_composer(page)
    editor = _open_composer(page)
    if caption:
        _type_caption(page, editor, caption)
        if image_paths:
            _dismiss_link_preview(page, caption)
    if image_paths:
        _attach_images(page, image_paths)

    _set_schedule(page, when)

    if not _preview_has_when(page, when):
        print(
            "    ⚠️ Could not read the scheduled time back from the composer. "
            "The Schedule button is the check that Next was accepted."
        )

    submit = _schedule_submit(page)
    if dry_run:
        print(
            "    🧪 Schedule is the last step. "
            "Clicking it queues the post. The composer X is not clicked."
        )
    print("    🚀 Clicking Schedule...")
    try:
        _click_schedule_button(submit)
    except Exception as exc:
        print(f"    ⚠️ Schedule click did not complete cleanly: {exc}")
    page.wait_for_timeout(500)

    failure = _wait_for_schedule_result(page)
    if not failure:
        print("    ✅ Composer closed — LinkedIn accepted the schedule.")
        return True
    print(f"    ⚠️ {failure}")
    _reload_and_retry_schedule(page, caption, when)
    return True
