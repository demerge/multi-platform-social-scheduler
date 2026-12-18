"""Facebook Page scheduling through the Meta Business Suite composer."""

import os
import re
import time
from datetime import datetime, timedelta

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from facebook_adapter import parse_datetime

MIN_LEAD = timedelta(minutes=10)
MAX_LEAD = timedelta(days=29)


class ScheduleUnconfirmedError(RuntimeError):
    """The Schedule click was made, but Business Suite did not confirm it."""


class ScheduleWindowNotOpenError(RuntimeError):
    """The post is still outside Business Suite's scheduling window."""


def _normalize_text(value):
    return " ".join(str(value).replace("\u200b", "").split())


def plan_action(dt_str, now=None):
    now = now or datetime.now()
    target = parse_datetime(dt_str)
    if target <= now + MIN_LEAD:
        raise ValueError(
            "Facebook browser scheduling requires a time at least 10 minutes "
            f"in the future; refusing to publish immediately ({target})."
        )
    if target > now + MAX_LEAD:
        return "wait"
    return "schedule"


def composer_url(page_asset_id):
    return (
        "https://business.facebook.com/latest/composer"
        f"?asset_id={page_asset_id}"
    )


def ensure_composer(page, page_asset_id):
    page.goto(composer_url(page_asset_id), wait_until="commit", timeout=60000)
    body = page.locator("body")
    try:
        page.get_by_text("Create post", exact=True).first.wait_for(
            state="visible", timeout=30000
        )
    except PlaywrightTimeoutError as exc:
        content = _normalize_text(body.inner_text())[:400]
        raise RuntimeError(
            "Meta Business Suite did not open the Facebook Page composer "
            f"for asset {page_asset_id}. Check Page access and the asset ID. "
            f"Current page: {page.url}; content: {content}"
        ) from exc

    if page.get_by_role("button", name="Add photo/video", exact=True).count() != 1:
        raise RuntimeError(
            "The Facebook composer is open, but its media controls were not found."
        )


def _dismiss_onboarding_tip(page):
    done = page.get_by_role("button", name="Done", exact=True)
    if done.count() and done.first.is_visible():
        done.first.click(timeout=5000)


def _select_destinations(page, facebook_name, instagram_name, destinations):
    expected_names = []
    if "facebook" in destinations:
        expected_names.append(facebook_name)
    if "instagram" in destinations:
        expected_names.append(instagram_name)

    destination = page.get_by_role("combobox").first
    destination.click(timeout=10000)

    options = page.get_by_role("option").all()
    labels = [_normalize_text(option.inner_text()) for option in options]
    if any(labels.count(name) != 1 for name in expected_names):
        raise RuntimeError(
            "Could not uniquely identify the requested Meta destinations. "
            f"Expected {expected_names}; found {labels}."
        )

    for option in options:
        label = _normalize_text(option.inner_text())
        selected = option.get_attribute("aria-selected") == "true"
        should_select = label in expected_names
        if should_select and not selected:
            option.click(timeout=5000)
        elif not should_select and selected:
            option.click(timeout=5000)

    page.keyboard.press("Escape")
    selected_destination = _normalize_text(destination.inner_text())
    expected_text = " and ".join(expected_names)
    if selected_destination != expected_text:
        raise RuntimeError(
            "Could not select the requested Meta destinations. "
            f"Expected {expected_text!r}; selected {selected_destination!r}."
        )


def _disable_story_for_this_post(page):
    story = page.get_by_role("switch", name="Share to Facebook Story", exact=True)
    if story.count() == 0:
        return
    if story.count() != 1:
        raise RuntimeError("Expected one Facebook Story sharing control.")
    if not story.is_checked():
        return

    story.focus()
    page.keyboard.press("Space")
    dialog = page.get_by_role("dialog")
    dialog.wait_for(state="visible", timeout=5000)

    dont_share = dialog.get_by_role(
        "radio", name="Don't share this post", exact=True
    )
    stop_all = dialog.get_by_role(
        "radio", name="Stop sharing all posts", exact=True
    )
    if (
        dont_share.count() != 1
        or stop_all.count() != 1
        or not dont_share.is_checked()
        or stop_all.is_checked()
    ):
        raise RuntimeError(
            "Facebook Story confirmation did not default to "
            "'Don't share this post'; refusing to change account-wide settings."
        )

    dialog.get_by_role("button", name="Confirm", exact=True).click(timeout=5000)
    page.wait_for_timeout(300)
    if story.is_checked():
        raise RuntimeError("Facebook Story sharing is still enabled for this post.")


def _select_date(page, target, destination_count):
    fields = page.locator('input[placeholder="mm/dd/yyyy"]')
    if fields.count() != destination_count:
        raise RuntimeError(
            f"Expected {destination_count} date field(s) for the selected Meta "
            f"destination(s); found {fields.count()}."
        )

    date_label = (
        f"{target.strftime('%A')}, {target.day} "
        f"{target.strftime('%B %Y')}"
    )
    for index in range(destination_count):
        fields.nth(index).click(timeout=5000)
        date_button = page.get_by_role("button", name=date_label, exact=True)

        for _ in range(13):
            if date_button.count():
                if not date_button.is_enabled():
                    raise ScheduleWindowNotOpenError(
                        f"{target:%Y-%m-%d} is outside Meta Business Suite's "
                        f"{MAX_LEAD.days}-day scheduling window."
                    )
                date_button.click(timeout=5000)
                break

            next_month = page.get_by_role(
                "button", name=re.compile("Next month")
            )
            if next_month.count() != 1 or not next_month.is_enabled():
                raise RuntimeError(
                    f"Meta's calendar cannot reach {target:%Y-%m-%d}."
                )
            next_month.click(timeout=5000)
        else:
            raise RuntimeError(
                f"Meta's calendar did not show {target:%Y-%m-%d}."
            )

        value = fields.nth(index).input_value().strip()
        parsed = None
        for fmt in ("%m/%d/%Y", "%b %d, %Y", "%B %d, %Y"):
            try:
                parsed = datetime.strptime(value, fmt).date()
                break
            except ValueError:
                continue
        if parsed != target.date():
            raise RuntimeError(
                f"Meta date field shows {value!r}, not {target:%Y-%m-%d}."
            )


def _set_time(page, target, destination_count):
    segments = (
        ("hours", target.strftime("%I")),
        ("minutes", target.strftime("%M")),
        ("meridiem", target.strftime("%p")),
    )
    for name, value in segments:
        fields = page.get_by_role("spinbutton", name=name, exact=True)
        if fields.count() != destination_count:
            raise RuntimeError(
                f"Expected {destination_count} Meta {name} field(s); "
                f"found {fields.count()}."
            )
        for field in fields.all():
            field.click(timeout=5000)
            page.keyboard.press("Control+A")
            page.keyboard.type(value)

    expected = target.strftime("%I:%M %p")
    body_text = _normalize_text(page.locator("body").inner_text())
    body_text = re.sub(r"\s*:\s*", ":", body_text)
    if body_text.count(expected) < destination_count:
        raise RuntimeError(
            f"Meta time fields did not all accept {expected}; "
            "page text did not confirm each selected destination's time."
        )


def _confirm_story_off(page):
    story = page.get_by_role("switch", name="Share to Facebook Story", exact=True)
    if story.count() and story.is_checked():
        raise RuntimeError("Facebook Story must be off before scheduling a Page post.")


def _schedule_confirmed(page):
    for role in ("alert", "status"):
        messages = page.get_by_role(role).all_inner_texts()
        if any("scheduled" in _normalize_text(message).lower()
               for message in messages):
            return True

    body = _normalize_text(page.locator("body").inner_text()).lower()
    if "save time by scheduling another post now" in body:
        return True
    return bool(re.search(
        r"\b(?:your )?(?:post|content)\s+(?:is|was|has been)\s+scheduled\b"
        r"|\bpost\s+(?:(?:is|was|has been)\s+|successfully\s+)?scheduled\b"
        r"|\bscheduled\s+(?:post|content)\b",
        body,
    ))


def _dismiss_schedule_confirmation(page):
    maybe_later = page.get_by_role("button", name="Maybe later", exact=True)
    if maybe_later.count() == 1:
        maybe_later.click(timeout=5000)


def _discard_draft(page):
    cancel = page.get_by_role("button", name="Cancel", exact=True)
    if cancel.count() != 1:
        raise RuntimeError(
            f"Expected one Cancel button to discard the draft; found {cancel.count()}."
        )
    cancel.first.click(timeout=5000)

    discard = page.get_by_role("button", name="Discard changes", exact=True)
    try:
        discard.wait_for(state="visible", timeout=2000)
    except PlaywrightTimeoutError:
        pass
    if discard.count() == 1:
        discard.click(timeout=5000)

    try:
        page.wait_for_url("**/latest/home**", timeout=5000)
    except PlaywrightTimeoutError as exc:
        raise RuntimeError("Facebook did not discard the dry-run draft.") from exc


def schedule_post(
    page,
    page_asset_id,
    facebook_name,
    instagram_name,
    destinations,
    caption,
    image_path,
    dt_str,
    dry_run=False,
):
    if (
        not destinations
        or len(set(destinations)) != len(destinations)
        or not set(destinations).issubset({"facebook", "instagram"})
    ):
        raise ValueError(
            "Meta destinations must be Facebook, Instagram, or both."
        )

    target = parse_datetime(dt_str)
    if plan_action(dt_str) == "wait":
        raise ScheduleWindowNotOpenError(
            f"{target:%Y-%m-%d %H:%M} is more than "
            f"{MAX_LEAD.days} days away; leaving the row pending."
        )

    ensure_composer(page, page_asset_id)
    _dismiss_onboarding_tip(page)
    _select_destinations(
        page, facebook_name, instagram_name, destinations
    )

    text = str(caption or "").strip()
    if text.lower() == "nan":
        text = ""
    image_path = str(image_path or "").strip()
    if image_path.lower() == "nan":
        image_path = ""
    if not text and not image_path:
        raise ValueError("Facebook row has no caption and no image.")
    if "instagram" in destinations and not image_path:
        raise ValueError("Instagram requires an image for a feed post.")

    if text:
        page.get_by_role(
            "combobox",
            name="Write into the dialogue box to include text with your post.",
            exact=True,
        ).fill(text)

    if image_path:
        if image_path.lower().startswith(("http://", "https://")):
            raise ValueError(
                "Facebook browser mode requires a local image file, not an image URL."
            )
        absolute_path = os.path.abspath(image_path)
        if not os.path.isfile(absolute_path):
            raise FileNotFoundError(f"Facebook image not found: {absolute_path}")
        with page.expect_file_chooser(timeout=10000) as chooser:
            page.get_by_role("button", name="Add photo/video", exact=True).click(
                timeout=5000
            )
        chooser.value.set_files(absolute_path)
        page.get_by_role(
            "button", name=re.compile("Remove photo", re.IGNORECASE)
        ).wait_for(state="visible", timeout=30000)

    _disable_story_for_this_post(page)
    _confirm_story_off(page)

    schedule_switch = page.get_by_role(
        "switch", name="Set date and time", exact=True
    )
    if not schedule_switch.is_checked():
        schedule_switch.focus()
        page.keyboard.press("Space")
    if not schedule_switch.is_checked():
        raise RuntimeError("Facebook scheduling could not be enabled.")

    page.locator('input[placeholder="mm/dd/yyyy"]').first.wait_for(
        state="visible", timeout=10000
    )
    destination_count = len(destinations)
    _select_date(page, target, destination_count)
    _set_time(page, target, destination_count)
    _confirm_story_off(page)

    schedule_button = page.get_by_role("button", name="Schedule", exact=True)
    if schedule_button.count() != 1 or not schedule_button.is_enabled():
        if target > datetime.now() + MAX_LEAD:
            raise ScheduleWindowNotOpenError(
                f"{target:%Y-%m-%d %H:%M} moved outside Facebook's "
                f"{MAX_LEAD.days}-day scheduling window during preparation."
            )
        raise RuntimeError(
            "Facebook did not enable Schedule after the post was prepared."
        )

    print(
        f"    🗓️ Facebook Business Suite schedule {target} "
        f"({'image+text' if image_path and text else 'image-only' if image_path else 'text-only'})"
    )
    if dry_run:
        print("    🧪 Dry run — discarding the prepared post without scheduling.")
        _discard_draft(page)
        return None

    try:
        schedule_button.click(timeout=10000)
    except Exception as exc:
        raise ScheduleUnconfirmedError(
            "The Schedule click did not complete cleanly. Check Planner before "
            "retrying this row because Facebook may have received it."
        ) from exc

    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if _schedule_confirmed(page):
            _dismiss_schedule_confirmation(page)
            print("    ✅ Facebook confirmed the post was scheduled.")
            return True
        page.wait_for_timeout(500)

    raise ScheduleUnconfirmedError(
        "Schedule was clicked, but Business Suite did not show a recognized "
        "success confirmation. Check Planner before retrying this row."
    )
