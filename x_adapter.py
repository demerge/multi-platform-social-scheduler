import re
import time
from datetime import datetime

MONTH_NAMES = {
1: "January",
2: "February",
3: "March",
4: "April",
5: "May",
6: "June",
7: "July",
8: "August",
9: "September",
10: "October",
11: "November",
12: "December"
}
WEEKDAY_NAMES = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)
COMPOSE_DIALOG_NAME = "Create post"
COMPOSER_NAME = "What's happening?"

def parse_datetime(dt_str):
    """
    Convert CSV datetime into:
    year, month, day, hour, minute
    """

    dt_str = str(dt_str).strip()

    formats = (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M"
    )

    for fmt in formats:

        try:
            dt = datetime.strptime(dt_str, fmt)

            return (
                dt.year,
                dt.month,
                dt.day,
                dt.hour,
                dt.minute
            )

        except ValueError:
            continue

    raise ValueError(
        f"Could not parse datetime: {dt_str}"
    )


def _wait_for_visible_time_input(compose_dialog, page, timeout_ms=20000):
    selector = 'input[type="time"][aria-label="Enter a time"]'
    deadline = time.monotonic() + timeout_ms / 1000

    while True:
        dialog_inputs = compose_dialog.locator(selector)
        visible_dialog_inputs = [
            dialog_inputs.nth(index)
            for index in range(dialog_inputs.count())
            if dialog_inputs.nth(index).is_visible()
        ]
        if len(visible_dialog_inputs) == 1:
            return visible_dialog_inputs[0]
        if len(visible_dialog_inputs) > 1:
            raise RuntimeError(
                "X's compose dialog contains multiple visible scheduler time inputs."
            )

        page_inputs = page.locator(selector)
        visible_page_inputs = [
            page_inputs.nth(index)
            for index in range(page_inputs.count())
            if page_inputs.nth(index).is_visible()
        ]
        if len(visible_page_inputs) == 1:
            print(
                "    ℹ️ Scheduler time input is outside the compose dialog; "
                "using the visible page-level control."
            )
            return visible_page_inputs[0]
        if len(visible_page_inputs) > 1:
            raise RuntimeError(
                "X exposes multiple visible scheduler time inputs on the page."
            )

        if time.monotonic() >= deadline:
            break
        page.wait_for_timeout(250)

    raise RuntimeError(
        "X's scheduler time input did not become visible within "
        f"{timeout_ms // 1000} seconds."
    )


def _visible_matches(locator):
    return [
        locator.nth(index)
        for index in range(locator.count())
        if locator.nth(index).is_visible()
    ]


def _calendar_buttons(
    compose_dialog, page, name, exact=False, log_page_fallback=False
):
    for scope in (compose_dialog, page):
        buttons = scope.get_by_role("button", name=name, exact=exact)
        visible_buttons = _visible_matches(buttons)
        if visible_buttons:
            if scope is page and log_page_fallback:
                print(
                    "    ℹ️ X calendar controls are outside the compose dialog; "
                    "using visible page-level controls."
                )
            return visible_buttons
    return []


def set_schedule_picker_datetime(
    compose_dialog, page, year, month, day, hour, minute
):
    """Set the calendar date and native time input using X's current labels."""

    time_input = _wait_for_visible_time_input(compose_dialog, page)

    month_pattern = "|".join(MONTH_NAMES.values())
    month_headings = _calendar_buttons(
        compose_dialog,
        page,
        re.compile(rf"^(?:{month_pattern})\s+\d{{4}}$"),
        log_page_fallback=True,
    )
    if not month_headings:
        raise RuntimeError("Could not find X calendar's month/year heading.")

    month_heading = month_headings[0]
    heading_text = month_heading.get_attribute("aria-label")
    if not heading_text:
        heading_text = month_heading.inner_text()
    heading_text = re.sub(r"\s+", " ", heading_text or "").strip()
    match = re.fullmatch(r"([A-Za-z]+)\s+(\d{4})", heading_text)
    month_numbers = {name: number for number, name in MONTH_NAMES.items()}
    if not match or match.group(1) not in month_numbers:
        raise RuntimeError(
            f"Could not read X calendar's current month from {heading_text!r}."
        )

    current_month = month_numbers[match.group(1)]
    current_year = int(match.group(2))
    month_delta = (year - current_year) * 12 + month - current_month
    if abs(month_delta) > 24:
        raise RuntimeError(
            f"X calendar target is {abs(month_delta)} months away; "
            "refusing to navigate more than 24 months."
        )

    navigation_name = "Next month" if month_delta > 0 else "Previous month"
    for _ in range(abs(month_delta)):
        navigation_buttons = _calendar_buttons(
            compose_dialog, page, navigation_name, exact=True
        )
        if not navigation_buttons or not navigation_buttons[-1].is_enabled():
            raise RuntimeError(
                f"X calendar cannot navigate to {MONTH_NAMES[month]} {year}."
            )
        navigation_buttons[-1].click(timeout=5000)
        page.wait_for_timeout(150)

    date_label = (
        f"{WEEKDAY_NAMES[datetime(year, month, day).weekday()]}, "
        f"{MONTH_NAMES[month]} {day}, {year}"
    )
    date_buttons = _calendar_buttons(
        compose_dialog, page, date_label, exact=True
    )
    enabled_date_buttons = [
        button for button in date_buttons if button.is_enabled()
    ]
    if not enabled_date_buttons:
        raise RuntimeError(
            f"X calendar does not expose an enabled date button for {date_label}."
        )
    enabled_date_buttons[-1].click(timeout=5000)

    expected_time = f"{hour:02d}:{minute:02d}"
    time_input.fill(expected_time)
    actual_time = time_input.input_value()
    if actual_time != expected_time:
        raise RuntimeError(
            f"X did not accept the requested time: expected {expected_time}, "
            f"got {actual_time!r}."
        )

    print(f"    ✅ Date selected: {date_label}")
    print(f"    ✅ Time accepted: {actual_time}")


def get_compose_dialog(page):
    dialog = page.get_by_role("dialog", name=COMPOSE_DIALOG_NAME).last
    dialog.wait_for(state="visible", timeout=10000)

    return dialog


def compose_dialogs(page):
    return page.get_by_role("dialog", name=COMPOSE_DIALOG_NAME)


def get_compose_textbox(dialog):
    return dialog.get_by_role("textbox", name=COMPOSER_NAME).last


def composer_value(composer):
    return composer.evaluate(
        "(el) => el.value || el.innerText || el.textContent || ''"
    ).strip()


def dismiss_open_composer(page, allow_discard=False):
    """
    Close a composer created by this run, but never discard an existing draft.
    """

    compose = compose_dialogs(page)
    if compose.count() and not allow_discard:
        raise RuntimeError(
            "An X compose dialog is already open. Review or close it manually "
            "before starting another post."
        )

    for _ in range(5):
        discard = page.locator('[data-testid="confirmationSheetConfirm"]')
        if discard.count() > 0:
            if not allow_discard:
                raise RuntimeError(
                    "An X discard confirmation is open. Review it manually."
                )
            discard.first.click(timeout=1500)
            page.wait_for_timeout(300)
            continue

        compose = compose_dialogs(page)
        confirm = page.get_by_test_id("scheduledConfirmationPrimaryAction")
        time_input = page.locator(
            'input[type="time"][aria-label="Enter a time"]'
        )
        if (
            compose.count() == 0
            and confirm.count() == 0
            and time_input.count() == 0
        ):
            return

        if not allow_discard:
            raise RuntimeError(
                "An X scheduling dialog is already open. Review it manually "
                "before starting another post."
            )

        page.keyboard.press("Escape")
        page.wait_for_timeout(350)

    if compose_dialogs(page).count():
        raise RuntimeError("X did not close the compose dialog after discard.")


def picker_schedule_button(page):
    """Return the Schedule action currently shown in X's date/time popup."""

    deadline = time.time() + 10
    schedule_name = re.compile(r"^(?:Update\s+)?Schedule$", re.I)
    while time.time() < deadline:
        scopes = (compose_dialogs(page).last, page)
        for scope_index, scope in enumerate(scopes):
            candidates = scope.get_by_role("button", name=schedule_name)
            visible_candidates = _visible_matches(candidates)
            if not visible_candidates:
                continue
            if scope_index == 1:
                if len(visible_candidates) > 1:
                    raise RuntimeError(
                        "X exposes multiple visible Schedule buttons outside "
                        "the compose dialog; refusing to choose ambiguously."
                    )
                print(
                    "    ℹ️ Picker Schedule button is outside the compose "
                    "dialog; using the visible page-level control."
                )
            return visible_candidates[-1]
        page.wait_for_timeout(200)
    raise RuntimeError(
        "Could not find the Schedule button in X's date/time picker."
    )


def apply_scheduler_datetime(page):
    """Click the picker action and detect whether X queued or staged the post."""

    picker_button = picker_schedule_button(page)
    if not picker_button.is_enabled():
        raise RuntimeError("X's date/time picker Schedule button is disabled.")

    picker_button.click(timeout=5000)
    print("    ✅ Clicked Schedule in X's date/time picker.")

    deadline = time.time() + 12
    while time.time() < deadline:
        compose = compose_dialogs(page)
        if compose.filter(has_text="Will send").count() > 0:
            print("    ✅ X returned to the scheduled composer.")
            return "composer"
        if compose.count() == 0:
            print("    ✅ X closed the composer after the picker action.")
            return "closed"
        page.wait_for_timeout(250)

    raise RuntimeError(
        "X did not close the picker or show the scheduled-composer banner "
        "after its Schedule action. Check X's Scheduled posts before retrying."
    )


def _banner_snippet(page):
    """Pull a short slice of any 'Will send on...' / error copy for logs."""

    try:
        body = page.locator("body").inner_text(timeout=2000)
    except Exception:
        return "<could not read page text>"

    bits = []
    for needle in (
        "Will send",
        "Scheduled",
        "in the past",
        "can't schedule",
        "cannot schedule",
    ):
        idx = body.lower().find(needle.lower())
        if idx != -1:
            bits.append(
                body[max(0, idx - 20): idx + 90].replace("\n", " ").strip()
            )
    return " | ".join(bits) if bits else "<no schedule banner found>"


def scheduled_compose(page):
    """
    The compose dialog that already has a 'Will send on...' banner.

    Prefer that over `.last`, which can land on a leftover hidden
    composer whose submit button is still a disabled 'Post'.
    """

    dialogs = compose_dialogs(page)
    with_banner = dialogs.filter(has_text="Will send")
    if with_banner.count() > 0:
        return with_banner.last
    return dialogs.last


def _button_info(btn):
    try:
        return btn.evaluate(
            """el => ({
                testid: el.getAttribute('data-testid'),
                aria: el.getAttribute('aria-label'),
                disabled: el.getAttribute('aria-disabled'),
                nativeDisabled: !!el.disabled,
                text: (el.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 80),
            })"""
        )
    except Exception as e:
        return {"err": str(e)}


def _dump_compose_buttons(page):
    """Print every button in the scheduled composer — used on failure."""

    print("    📋 Buttons in scheduled compose dialog:")
    try:
        compose = scheduled_compose(page)
        buttons = compose.locator("button")
        n = buttons.count()
        print(f"        (count={n})")
        for i in range(min(n, 40)):
            print(f"        [{i}] {_button_info(buttons.nth(i))}")
    except Exception as e:
        print(f"        could not inspect compose buttons: {e}")


def _final_schedule_locator(page):
    """
    The filled 'Schedule' submit on the compose dialog.

    This is NOT tweetButtonInline — that one can stay in the DOM as a
    disabled 'Post' after the date is confirmed. The real control is
    the button whose visible text is 'Schedule', excluding the toolbar
    button named 'Schedule post'.
    """

    compose = scheduled_compose(page)
    return compose.get_by_role(
        "button", name=re.compile(r"^\s*Schedule\s*$", re.I)
    )


def wait_for_enabled_final_schedule(page, timeout_ms=15000):
    """Wait until the compose-dialog Schedule submit is present and usable."""

    deadline = time.time() + timeout_ms / 1000.0
    last_infos = []

    while time.time() < deadline:
        loc = _final_schedule_locator(page)
        infos = []
        try:
            count = loc.count()
        except Exception:
            count = 0

        for i in range(count):
            btn = loc.nth(i)
            info = _button_info(btn)
            infos.append(info)
            text = (info.get("text") or info.get("aria") or "").strip().lower()
            if text != "schedule" and not text.startswith("schedule"):
                continue
            disabled = (
                info.get("disabled") == "true"
                or info.get("nativeDisabled") is True
            )
            if not disabled:
                print(f"    ✅ Final Schedule button is enabled ({info})")
                return btn

        last_infos = infos
        page.wait_for_timeout(250)

    if last_infos:
        # Button exists with text Schedule — click it even if aria-disabled
        # looks true, matching what the error screenshot showed.
        loc = _final_schedule_locator(page)
        if loc.count() > 0:
            print(
                "    ⚠️ Schedule submit present but marked disabled in the "
                f"a11y tree ({last_infos}). Clicking it anyway."
            )
            return loc.last

    _dump_compose_buttons(page)
    raise RuntimeError(
        "Could not find the compose-dialog Schedule submit button. "
        "tweetButtonInline is the leftover Post button and is the wrong "
        f"target. candidates={last_infos}. "
        f"banner={_banner_snippet(page)!r}"
    )


def _js_click(page, locator, description):
    """Click via the DOM, skipping Playwright visibility/enabled checks."""

    try:
        locator.evaluate(
            "el => { el.focus(); el.click(); }"
        )
        print(f"    ✅ {description} clicked via element.click()")
        return True
    except Exception as e:
        print(f"    ⚠️ element.click() failed for {description}: {e}")

    try:
        locator.click(timeout=3000, force=True)
        print(f"    ✅ {description} force-clicked")
        return True
    except Exception as e:
        print(f"    ⚠️ force click failed for {description}: {e}")

    try:
        locator.dispatch_event("click")
        print(f"    ✅ {description} dispatch_event(click)")
        return True
    except Exception as e:
        print(f"    ⚠️ dispatch_event failed for {description}: {e}")
        return False


def click_final_schedule(page):
    """Click the compose-dialog Schedule button to actually queue the post."""

    print("    🚀 Waiting for the final Schedule button...")

    # Don't wait_for(state="visible") — X dialogs often report hidden
    # in the a11y tree even when the banner text is in the DOM.
    banner_deadline = time.time() + 8
    saw_banner = False
    while time.time() < banner_deadline:
        try:
            compose = scheduled_compose(page)
            if compose.get_by_text("Will send", exact=False).count() > 0:
                saw_banner = True
                break
        except Exception:
            pass
        page.wait_for_timeout(250)
    if saw_banner:
        print("    ✅ 'Will send on...' banner appeared")
    else:
        print(
            "    ⚠️ No 'Will send on...' banner yet; "
            "waiting on the button itself"
        )

    # Nudge React in case the submit control hasn't refreshed after the picker.
    try:
        get_compose_textbox(scheduled_compose(page)).click(
            timeout=2000, force=True
        )
        page.wait_for_timeout(300)
    except Exception:
        pass

    final_button = wait_for_enabled_final_schedule(page)

    print("    🚀 Clicking the Schedule button to finalize...")

    if not _js_click(page, final_button, "final Schedule"):
        raise RuntimeError("Could not click the final Schedule button")

    page.wait_for_timeout(800)

    compose = compose_dialogs(page)
    closed = False
    close_deadline = time.time() + 12
    while time.time() < close_deadline:
        try:
            if compose.count() == 0:
                closed = True
                break
            # Success also clears the 'Will send on' banner. If that's
            # gone, the dialog is a leftover empty composer.
            if compose.filter(has_text="Will send").count() == 0:
                closed = True
                break
        except Exception:
            closed = True
            break
        page.wait_for_timeout(250)

    if not closed:
        raise RuntimeError(
            "Clicked final Schedule but the compose dialog did not "
            "close. The post may not have been queued. "
            f"banner={_banner_snippet(page)!r}"
        )

    return True


def schedule_post(
    page,
    text,
    image_path,
    year,
    month,
    day,
    hour,
    minute,
    dry_run=False
):
    """
    Compose and schedule a post on X.

    Supports:
    - Text only
    - Image only
    - Text + image

    Returns:
    True if successful.
    """

    print("\n" + "=" * 60)
    print("📝 STARTING NEW POST")
    print("=" * 60)

    # Sanity check: X won't let you schedule a post for a time in the
    # past. If the requested datetime is already behind us, bail out
    # early with a clear message instead of clicking a permanently
    # disabled button and timing out.
    from datetime import datetime as _dt
    try:
        target_dt = _dt(year, month, day, hour, minute)
        if target_dt <= _dt.now():
            raise RuntimeError(
                f"Scheduled time {target_dt} is in the past "
                f"(now is {_dt.now()}). X will disable the final "
                f"Schedule button — update posts.csv and re-run."
            )
    except ValueError as ve:
        raise RuntimeError(f"Invalid date components: {ve}")

    # -----------------------------------------
    # CLOSE LEFTOVER OVERLAYS
    # -----------------------------------------

    dismiss_open_composer(page)

    # -----------------------------------------
    # OPEN NEW POST COMPOSER
    # -----------------------------------------

    print("    📝 Opening post composer...")

    page.goto("https://x.com/compose/post", wait_until="domcontentloaded")

    # -----------------------------------------
    # FIND ACTUAL COMPOSE POPUP
    # -----------------------------------------

    compose_dialog = get_compose_dialog(page)

    print("    ✅ Compose dialog found")

    # -----------------------------------------
    # TYPE TEXT
    # -----------------------------------------

    if text and str(text).lower() != "nan":

        print("    ✍️ Typing post text...")

        composer = get_compose_textbox(compose_dialog)
        composer.wait_for(state="visible", timeout=10000)
        if composer_value(composer):
            raise RuntimeError(
                "The X composer already contains text; refusing to overwrite "
                "an existing draft."
            )
        composer.fill(str(text))

        page.wait_for_timeout(800)

        print("    ✅ Text added")

    # -----------------------------------------
    # UPLOAD IMAGE
    # -----------------------------------------

    if image_path:

        print(
            f"    📎 Uploading image: {image_path}"
        )

        file_input = compose_dialog.locator(
            'input[data-testid="fileInput"]'
        ).first

        file_input.set_input_files(
            image_path
        )

        # Give X time to attach the media preview and enable the schedule controls.
        page.wait_for_timeout(1500)

        # Wait for upload if possible
        try:

            remove_media = compose_dialog.locator(
                'button[aria-label="Remove media"]'
            ).first

            remove_media.wait_for(
                state="visible",
                timeout=20000
            )

            print("    ✅ Image uploaded")

        except Exception:

            print(
                "    ⚠️ Could not confirm image upload. "
                "Continuing..."
            )

        page.wait_for_timeout(1000)

    # -----------------------------------------
    # OPEN DATE/TIME SCHEDULER
    # -----------------------------------------

    print("    🗓️ Opening scheduler...")

    # The "Schedule" toolbar button in the compose dialog. X wraps it in a
    # layered element with a tooltip overlay, so we scroll it into view and
    # use force=True to bypass the overlay, then dispatch a native click as a
    # belt-and-suspenders fallback.
    schedule_button = compose_dialog.get_by_role(
        "button", name="Schedule post", exact=True
    ).last

    schedule_button.wait_for(
        state="visible",
        timeout=10000
    )

    if not schedule_button.is_enabled():
        # Button can be briefly disabled right after image upload finishes
        # processing. Give it a moment and re-check.
        page.wait_for_timeout(1500)
        schedule_button.wait_for(state="visible", timeout=10000)

    print("    ℹ️ Schedule button found and visible")

    # X's React handler responds to mousedown rather than click on this
    # toolbar button — a plain click() or even dispatch_event("click") does
    # not toggle the schedule state. We try several strategies in order:
    #   1) Native element.click() after a real focus (synthesises a trusted
    #      React-compatible event in some browsers).
    #   2) Mouse down + mouse up at the button center with no waits.
    #   3) Find the React fiber attached to the button and invoke its
    #      onClick prop directly. This bypasses all DOM event delivery and
    #      runs whatever logic X has wired up.
    clicked = False
    last_err = None

    # Strategy 1: native element.click() via the element handle. Some
    # browsers treat this as a trusted click and React picks it up.
    try:
        handle = schedule_button.element_handle()
        page.evaluate(
            "(el) => { el.focus(); el.click(); }", handle
        )
        clicked = True
        print("    ✅ Schedule button clicked via element.click()")
    except Exception as e:
        last_err = e
        print(f"    ⚠️ element.click() failed: {e}")

    # Strategy 2: real mouse down + up at the current bounding box. We
    # re-fetch the bounding box right before clicking because the toolbar
    # can shift between scroll_into_view and the click itself.
    if not clicked:
        try:
            schedule_button.scroll_into_view_if_needed(timeout=5000)
            bb = schedule_button.bounding_box()
            if bb is None:
                raise RuntimeError("Schedule button has no bounding box")
            cx = bb["x"] + bb["width"] / 2
            cy = bb["y"] + bb["height"] / 2
            page.mouse.move(cx, cy)
            page.mouse.down()
            page.mouse.up()
            clicked = True
            print("    ✅ Schedule button clicked via mouse.down/up")
        except Exception as e:
            last_err = e
            print(f"    ⚠️ mouse sequence failed: {e}")

    # Strategy 3: invoke React's onClick prop directly via the fiber. React
    # stores handlers on the DOM element under a key like
    # `__reactProps$xxx`. We find the key that contains an onClick and
    # call it. This is the nuclear option that ignores all event-delivery
    # quirks (overlays, pointer-events: none, etc.).
    if not clicked:
        try:
            handle = schedule_button.element_handle()
            invoked = page.evaluate(
                """(el) => {
                    const key = Object.keys(el).find(
                        k => k.startsWith('__reactProps$')
                    );
                    if (!key) return { ok: false, reason: 'no react props' };
                    const props = el[key];
                    if (typeof props.onClick !== 'function') {
                        return { ok: false, reason: 'no onClick prop' };
                    }
                    props.onClick({ preventDefault(){}, stopPropagation(){} });
                    return { ok: true };
                }""",
                handle,
            )
            if invoked and invoked.get("ok"):
                clicked = True
                print("    ✅ Schedule button onClick invoked via React fiber")
            else:
                print(
                    f"    ⚠️ React fiber invocation failed: {invoked}"
                )
        except Exception as e:
            last_err = e
            print(f"    ⚠️ React fiber path failed: {e}")

    if not clicked:
        raise RuntimeError(
            f"Could not click schedule button after all strategies: {last_err}"
        )

    # (The previous version of this code ran a `page.evaluate` on the
    # button's element_handle here, as a debug dump. It raced with React's
    # re-render after the click — `element_handle()` blocks for up to 30s
    # waiting for the locator to become actionable, and during that wait
    # the dialog is mid-transition, so the whole script died silently
    # before ever reaching the date picker. The diagnostic is now deferred
    # to the picker-not-opened branch below, where it's actually useful.)

    page.wait_for_timeout(1500)
    if page.get_by_text("View Scheduled Posts", exact=True).count() > 0:
        print("    ✅ X schedule picker is open")

    # -----------------------------------------
    # FIND SCHEDULER POPUP
    # -----------------------------------------

    print("    🔍 Waiting for X scheduler controls to appear...")

    try:
        set_schedule_picker_datetime(
            compose_dialog, page, year, month, day, hour, minute
        )
    except Exception as e:
        raise RuntimeError(f"Could not set date/time: {e}") from e

    # -----------------------------------------
    # CONVERT TIME TO 12-HOUR FORMAT
    # -----------------------------------------

    hour_12 = hour % 12 or 12

    ampm = (
        "AM"
        if hour < 12
        else "PM"
    )

    print(
        f"    ⏰ Requested schedule: "
        f"{year}-{month:02d}-{day:02d} "
        f"{hour_12}:{minute:02d} {ampm}"
    )

    # -----------------------------------------
    # CONFIRM DATE/TIME, THEN FINAL SCHEDULE
    # -----------------------------------------

    if dry_run:
        picker_button = picker_schedule_button(page)
        if not picker_button.is_enabled():
            raise RuntimeError(
                "X's date/time picker Schedule button is disabled."
            )
        print(
            "    🧪 DRY RUN — date/time controls are ready. "
            "Not clicking the picker Schedule button because X may queue "
            "directly from this UI."
        )
        dismiss_open_composer(page, allow_discard=True)
        print(
            f"    🧪 DRY RUN — would queue for "
            f"{year}-{month:02d}-{day:02d} {hour_12}:{minute:02d} {ampm}"
        )
        print("=" * 60)
        return True

    print("    ✅ Applying the selected date and time...")
    picker_result = apply_scheduler_datetime(page)
    if picker_result == "composer":
        page.wait_for_timeout(500)
        click_final_schedule(page)
    elif picker_result != "closed":
        raise RuntimeError(
            f"Unexpected result from X's date/time picker: {picker_result!r}"
        )

    print("    ✅ SUCCESSFULLY SCHEDULED")
    print(f"    📅 {year}-{month:02d}-{day:02d}")
    print(f"    ⏰ {hour_12}:{minute:02d} {ampm}")
    print("=" * 60)

    return True
