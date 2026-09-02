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

def safe_click(page, locator, timeout=10000, description=""):
    """
    Safely click a locator.

    If an overlay temporarily intercepts the click, wait and retry.
    """

    try:
        locator.click(timeout=timeout)

    except Exception as e:

        if "strict mode violation" in str(e):
            raise RuntimeError(
                f"Locator for '{description}' matches multiple elements. "
                f"Original error: {e}"
            )

        print(
            f"    ⚠️ Normal click failed for "
            f"'{description or 'unknown element'}'."
        )

        print("    🔄 Waiting and retrying with force...")

        page.wait_for_timeout(700)

        try:
            locator.click(timeout=timeout, force=True)

        except Exception:

            print(
                f"    ⚠️ Force click failed for '{description}'. "
                f"Trying JavaScript click..."
            )

            locator.dispatch_event("click")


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


def get_compose_dialog(page):
    """
    Find the real X compose popup.

    X also has an inline 'What's happening?' box on the home page,
    so we specifically look for a dialog containing the tweet textarea.
    """

    dialog = page.locator(
        '[role="dialog"]:has(div[data-testid="tweetTextarea_0"])'
    ).last

    dialog.wait_for(
        state="visible",
        timeout=10000
    )

    return dialog

def dismiss_open_composer(page):
    """
    Close leftover compose / scheduler / discard dialogs so the next
    post starts from a clean home timeline.
    """

    for _ in range(5):
        try:
            discard = page.locator(
                '[data-testid="confirmationSheetConfirm"]'
            )
            if discard.count() > 0:
                try:
                    discard.first.click(timeout=1500)
                    page.wait_for_timeout(300)
                    continue
                except Exception:
                    pass

            compose = page.locator(
                '[role="dialog"]:has(div[data-testid="tweetTextarea_0"])'
            )
            confirm = page.get_by_test_id(
                "scheduledConfirmationPrimaryAction"
            )
            if compose.count() == 0 and confirm.count() == 0:
                return

            page.keyboard.press("Escape")
            page.wait_for_timeout(350)
        except Exception:
            return


def click_scheduler_confirm(page):
    """Click Confirm in the date/time popup (step 4 of the X flow)."""

    confirm_button = page.get_by_test_id(
        "scheduledConfirmationPrimaryAction"
    )

    deadline = time.time() + 10
    while time.time() < deadline:
        if confirm_button.count() > 0:
            break
        page.wait_for_timeout(200)
    else:
        raise RuntimeError(
            "Confirm button (scheduledConfirmationPrimaryAction) not found"
        )

    # The wrapping dialog sometimes reports hidden; click anyway.
    try:
        confirm_button.click(timeout=5000)
    except Exception:
        try:
            confirm_button.click(timeout=5000, force=True)
        except Exception:
            handle = confirm_button.element_handle()
            if handle is None:
                raise RuntimeError("Confirm button handle missing")
            page.evaluate("(el) => el.click()", handle)

    print("    ✅ Confirm clicked, draft is in scheduled state.")

    # Wait for the date popup to get out of the way so the compose
    # dialog's Schedule button is the one we hit next.
    deadline = time.time() + 8
    while time.time() < deadline:
        try:
            if confirm_button.count() == 0:
                break
            if not confirm_button.first.is_visible(timeout=400):
                break
        except Exception:
            break
        page.wait_for_timeout(200)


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

    with_banner = page.locator('[role="dialog"]').filter(
        has=page.locator('[data-testid="tweetTextarea_0"]')
    ).filter(has_text="Will send")
    if with_banner.count() > 0:
        return with_banner.last
    return page.locator(
        '[role="dialog"]:has(div[data-testid="tweetTextarea_0"])'
    ).last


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
    calendar icon (scheduleOption).
    """

    compose = scheduled_compose(page)
    loc = compose.locator(
        'button:not([data-testid="scheduleOption"])'
    ).filter(has_text=re.compile(r"^\s*Schedule\s*$", re.I))
    if loc.count() > 0:
        return loc
    return page.locator(
        '[role="dialog"] button:not([data-testid="scheduleOption"])'
    ).filter(has_text=re.compile(r"^\s*Schedule\s*$", re.I))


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
            text = (info.get("text") or "").strip().lower()
            testid = info.get("testid") or ""
            if testid == "scheduleOption":
                continue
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


def click_final_schedule(page, dry_run=False):
    """
    Step 5: click the compose-dialog Schedule button to actually queue
    the post. Dry-run verifies the button is there, then discards.
    """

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

    # Nudge React in case the submit control hasn't refreshed after Confirm.
    try:
        scheduled_compose(page).locator(
            'div[data-testid="tweetTextarea_0"]'
        ).first.click(timeout=2000, force=True)
        page.wait_for_timeout(300)
    except Exception:
        pass

    final_button = wait_for_enabled_final_schedule(page)

    if dry_run:
        print(
            "    🧪 DRY RUN — Schedule button is ready. "
            "Not clicking, so the post is not queued."
        )
        dismiss_open_composer(page)
        return True

    print("    🚀 Clicking the Schedule button to finalize...")

    if not _js_click(page, final_button, "final Schedule"):
        raise RuntimeError("Could not click the final Schedule button")

    page.wait_for_timeout(800)

    compose = page.locator(
        '[role="dialog"]:has(div[data-testid="tweetTextarea_0"])'
    )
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

    safe_click(
        page,
        page.locator(
            'a[data-testid="SideNav_NewTweet_Button"]'
        ),
        timeout=15000,
        description="new post button"
    )

    page.wait_for_timeout(1500)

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

        composer = compose_dialog.locator(
            'div[data-testid="tweetTextarea_0"]'
        ).first

        composer.wait_for(
            state="visible",
            timeout=10000
        )

        composer.click()

        page.wait_for_timeout(300)

        composer.fill("")

        composer.type(
            str(text),
            delay=15
        )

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
    schedule_button = compose_dialog.locator(
        'button[data-testid="scheduleOption"]'
    ).first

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

    # Verify the date/time popup actually opened. The Date group might be
    # in the DOM but reported as hidden (Playwright vs X's a11y tree
    # disagreement — see previous run log). So we DON'T wait for
    # `state="visible"`. Just check if the locator resolves at all. If it
    # does, the picker is open even if the visibility flag lies.
    page.wait_for_timeout(1500)
    if page.locator('[role="group"][aria-label="Date"]').count() == 0:
        print("    🔎 DEBUG — no [role=group][aria-label=Date] in DOM.")
        print("    🔎 DEBUG — buttons inside the compose dialog:")
        try:
            for i, handle in enumerate(
                compose_dialog.locator("button").element_handles()
            ):
                attrs = page.evaluate(
                    """(el) => ({
                        testid: el.getAttribute('data-testid'),
                        aria:  el.getAttribute('aria-label'),
                        text:  (el.innerText || '').slice(0, 40),
                        role:  el.getAttribute('role'),
                    })""",
                    handle,
                )
                print(f"        [{i}] {attrs}")
                if i >= 25:
                    print("        ... (truncated)")
                    break
        except Exception as e:
            print(f"        could not inspect: {e}")

        raise RuntimeError(
            "Clicked the schedule button but the Date/Time picker did not "
            "open. The click likely landed on a non-compose scheduleOption. "
            "Check that the compose dialog is the active element."
        )

    # -----------------------------------------
    # FIND SCHEDULER POPUP
    # -----------------------------------------

    print("    🔍 Waiting for X scheduler controls to appear...")

    # X has used at least three different selector shapes for the date/time
    # picker over the past year. Try them in order from most-specific to
    # most-generic; the first one that resolves wins. We don't gate on
    # visibility because the wrapping dialog sometimes reports as hidden
    # even when the inputs are usable.
    picker_candidates = [
        ('[role="group"][aria-label="Date"]',
         '[role="group"][aria-label="Time"]'),
        ('[data-testid="scheduleDateInput"]',
         '[data-testid="scheduleTimeInput"]'),
        ('select[aria-label*="Month" i]',
         'select[aria-label*="Hour" i]'),
    ]

    date_group = None
    time_group = None
    picker_kind = None
    for d_sel, t_sel in picker_candidates:
        d = page.locator(d_sel).first
        t = page.locator(t_sel).first
        if d.count() > 0 and t.count() > 0:
            date_group = d
            time_group = t
            picker_kind = d_sel
            break

    if date_group is None:
        # Diagnostic dump: tell us what X is *actually* rendering right now.
        # Look for anything that smells like a date/time control.
        print("    🔎 DEBUG — no known picker shape found. Dumping all selects/inputs:")
        try:
            for i, handle in enumerate(
                page.locator("select, input").element_handles()
            ):
                attrs = page.evaluate(
                    """(el) => ({
                        tag: el.tagName,
                        testid: el.getAttribute('data-testid'),
                        aria:  el.getAttribute('aria-label'),
                        name:  el.name,
                        id:    el.id,
                        type:  el.getAttribute('type'),
                        placeholder: el.getAttribute('placeholder'),
                    })""",
                    handle,
                )
                print(f"        [{i}] {attrs}")
                if i >= 40:
                    print("        ... (truncated)")
                    break
        except Exception as e:
            print(f"        could not inspect: {e}")
        raise RuntimeError(
            "Could not find X's date/time picker. "
            "Share the dump above to update the selectors."
        )

    print(f"    ✅ Found picker via: {picker_kind}")

    # Find the wrapping dialog but don't wait for it to be visible — X
    # sometimes leaves it as 'hidden' in the a11y tree while the contents
    # are usable. We'll just use whichever dialog contains the date group.
    scheduler_element = page.locator('div[role="dialog"]').filter(
        has=date_group
    ).first

    if scheduler_element.count() == 0:
        scheduler_element = page.get_by_role("dialog").last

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
        f"    ⏰ Setting schedule: "
        f"{year}-{month:02d}-{day:02d} "
        f"{hour_12}:{minute:02d} {ampm}"
    )

    # -----------------------------------------
    # SET DATE/TIME USING CURRENT X SELECTORS
    # -----------------------------------------

    try:
        print("    🔧 Attempting to set date/time...")

        # Verified selectors from a Playwright Inspector recording:
        #   get_by_label("Day")              — day select
        #   get_by_label("Month", exact=True)
        #   get_by_label("Year")
        #   get_by_label("Hour", exact=True)
        #   get_by_label("Minute", exact=True)
        #   get_by_label("AM/PM")
        # All six accept a visible-text label and live inside the
        # scheduler dialog (which is `scheduler_element` here).

        scheduler_element.get_by_label("Day", exact=True).select_option(
            label=str(day)
        )
        page.wait_for_timeout(300)

        scheduler_element.get_by_label("Month", exact=True).select_option(
            label=MONTH_NAMES[month]
        )
        page.wait_for_timeout(300)

        scheduler_element.get_by_label("Year", exact=True).select_option(
            label=str(year)
        )
        page.wait_for_timeout(300)

        scheduler_element.get_by_label("Hour", exact=True).select_option(
            label=str(hour_12)
        )
        page.wait_for_timeout(300)

        scheduler_element.get_by_label("Minute", exact=True).select_option(
            label=f"{minute:02d}"
        )
        page.wait_for_timeout(300)

        scheduler_element.get_by_label("AM/PM", exact=True).select_option(
            label=ampm
        )
        page.wait_for_timeout(500)

        # Read the values back from the DOM. This is the only way to
        # verify that X actually accepted our select_option calls.
        # If any value mismatches what we asked for, we know the picker
        # silently dropped our selection and that's why the final
        # Schedule button stays disabled.
        actual = {}
        for label in ("Day", "Month", "Year", "Hour", "Minute", "AM/PM"):
            try:
                sel = scheduler_element.get_by_label(label, exact=True)
                actual[label] = sel.evaluate(
                    "(el) => el.options[el.selectedIndex]?.textContent?.trim()"
                )
            except Exception as e:
                actual[label] = f"<read failed: {e}>"

        print(
            f"    🔎 Selects read back: "
            f"Day={actual.get('Day')}, "
            f"Month={actual.get('Month')}, "
            f"Year={actual.get('Year')}, "
            f"Hour={actual.get('Hour')}, "
            f"Minute={actual.get('Minute')}, "
            f"AM/PM={actual.get('AM/PM')}"
        )

        # Sanity: did the values stick? Bail out cleanly if any are wrong.
        expected = {
            "Day":    str(day),
            "Month":  MONTH_NAMES[month],
            "Year":   str(year),
            "Hour":   str(hour_12),
            "Minute": f"{minute:02d}",
            "AM/PM":  ampm,
        }
        mismatches = {
            k: (expected[k], actual.get(k))
            for k in expected
            if actual.get(k) != expected[k]
        }
        if mismatches:
            for k, (want, got) in mismatches.items():
                print(f"    ⚠️ {k}: expected {want!r}, got {got!r}")
            raise RuntimeError(
                "X did not accept one or more date/time values. "
                "The picker may have a stale option label that doesn't "
                "match what we sent. See the read-back above."
            )

        print("    ✅ Date/time set successfully")

    except Exception as e:
        raise RuntimeError(f"Could not set date/time: {e}")

    # -----------------------------------------
    # CONFIRM DATE/TIME, THEN FINAL SCHEDULE
    # -----------------------------------------

    print("    ✅ Confirming date and time...")
    click_scheduler_confirm(page)
    page.wait_for_timeout(800)

    click_final_schedule(page, dry_run=dry_run)

    if dry_run:
        print(
            f"    🧪 DRY RUN — would queue for "
            f"{year}-{month:02d}-{day:02d} {hour_12}:{minute:02d} {ampm}"
        )
        print("=" * 60)
        return True

    print("    ✅ SUCCESSFULLY SCHEDULED")
    print(f"    📅 {year}-{month:02d}-{day:02d}")
    print(f"    ⏰ {hour_12}:{minute:02d} {ampm}")
    print("=" * 60)

    return True
