"""Facebook Page publishing via Graph API.

Native schedule (like X): published=false + scheduled_publish_time.
The API only accepts a future window of about 10 minutes to 29 days, so
rows farther out stay pending until a later run.
"""

from datetime import datetime, timedelta

from meta_graph import graph_post

# Graph rejects scheduled_publish_time closer than ~10 minutes
# and farther than ~30 days. Stay inside that window.
MIN_LEAD = timedelta(minutes=10)
MAX_LEAD = timedelta(days=29)


def parse_datetime(dt_str):
    dt_str = str(dt_str).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(dt_str, fmt)
        except ValueError:
            continue
    raise ValueError(f"Could not parse datetime: {dt_str}")


def plan_action(dt_str, now=None):
    """
    'publish_now' — already due, or too close for native schedule
    'schedule'    — inside the Graph schedule window
    'wait'        — farther than MAX_LEAD; leave pending
    """
    now = now or datetime.now()
    target = parse_datetime(dt_str)
    if target <= now + MIN_LEAD:
        return "publish_now"
    if target > now + MAX_LEAD:
        return "wait"
    return "schedule"


def schedule_or_post(
    page_id,
    token,
    caption,
    image_path,
    dt_str,
    dry_run=False,
):
    """
    Publish immediately or native-schedule a Page post.

    Returns the Graph post id, or None on dry-run.
    """
    target = parse_datetime(dt_str)
    action = plan_action(dt_str)
    caption = caption if (caption and str(caption).lower() != "nan") else ""

    if action == "wait":
        raise RuntimeError(
            f"Facebook can only native-schedule up to {MAX_LEAD.days} days out. "
            f"{target} is farther than that — leave this row pending and the "
            "timer will submit it once it enters the window."
        )

    unix = int(target.timestamp())
    kind = "image+text" if image_path and caption else (
        "image-only" if image_path else "text-only"
    )

    if action == "schedule":
        print(
            f"    🗓️ Facebook native schedule {target} "
            f"({kind}, unix={unix})"
        )
    else:
        print(f"    📤 Facebook publish now ({kind})")

    if dry_run:
        print(
            f"    🧪 DRY RUN — would "
            f"{'schedule' if action == 'schedule' else 'publish'} "
            f"to the Page: {(caption or '')[:60]}"
        )
        return None

    if not page_id or not token:
        raise RuntimeError(
            "FB_PAGE_ID / FB_PAGE_ACCESS_TOKEN are empty in main.py"
        )

    data = {}
    if caption:
        data["message"] = caption

    if action == "schedule":
        data["published"] = "false"
        data["scheduled_publish_time"] = str(unix)

    if image_path:
        if str(image_path).lower().startswith(("http://", "https://")):
            data["url"] = image_path
            payload = graph_post(f"{page_id}/photos", token, data=data)
        else:
            with open(image_path, "rb") as handle:
                payload = graph_post(
                    f"{page_id}/photos",
                    token,
                    data=data,
                    files={"source": handle},
                )
    else:
        if not caption:
            raise RuntimeError("Facebook row has no caption and no image")
        payload = graph_post(f"{page_id}/feed", token, data=data)

    post_id = payload.get("id") or payload.get("post_id")
    if action == "schedule":
        print(f"    ✅ Scheduled on Page (id={post_id})")
    else:
        print(f"    ✅ Posted to Page (id={post_id})")
    return post_id
