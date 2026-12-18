"""Instagram professional-account publishing via the Content Publishing API.

The API publishes immediately — there is no scheduled_publish_time.
Call this only for rows whose datetime has already arrived (same pattern
as Bluesky). Local images are uploaded to the linked Facebook Page first
so Instagram can fetch a public CDN URL.
"""

from datetime import datetime

from meta_graph import (
    GraphError,
    graph_get,
    graph_post,
    lookup_instagram_user_id,
    public_image_url,
    wait_for_ig_container,
)

IG_CAPTION_LIMIT = 2200


def parse_datetime(dt_str):
    dt_str = str(dt_str).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(dt_str, fmt)
        except ValueError:
            continue
    raise ValueError(f"Could not parse datetime: {dt_str}")


def is_due(dt_str, now=None):
    now = now or datetime.now()
    return now >= parse_datetime(dt_str)


def resolve_ig_user_id(ig_user_id, page_id, token):
    if ig_user_id:
        return ig_user_id
    if not page_id:
        raise RuntimeError(
            "IG_USER_ID is empty and FB_PAGE_ID is empty — cannot look up "
            "the Instagram professional account."
        )
    found = lookup_instagram_user_id(page_id, token)
    if not found:
        raise RuntimeError(
            "This Facebook Page has no linked instagram_business_account. "
            "In Meta Business Suite, connect the Instagram professional "
            "account to the Page, or set IG_USER_ID in main.py."
        )
    print(f"    ℹ️ Linked Instagram id: {found}")
    return found


def post(
    ig_user_id,
    token,
    caption,
    image_path,
    page_id=None,
    dry_run=False,
):
    """Publish one feed image (required) + caption to Instagram now."""

    caption = caption if (caption and str(caption).lower() != "nan") else ""
    if len(caption) > IG_CAPTION_LIMIT:
        raise RuntimeError(
            f"Instagram caption is {len(caption)} characters "
            f"(limit {IG_CAPTION_LIMIT}). Shorten the CSV cell."
        )

    if not image_path:
        raise RuntimeError(
            "Instagram cannot publish text-only posts. Set image_path to "
            "auto or a file path."
        )

    if dry_run:
        print(
            f"    🧪 DRY RUN — would publish to Instagram (image+text): "
            f"{(caption or '(no caption)')[:60]}"
        )
        return None

    if not token:
        raise RuntimeError(
            "FB_PAGE_ACCESS_TOKEN is empty in main.py "
            "(the Page token is also used for Instagram)."
        )

    ig_user_id = resolve_ig_user_id(ig_user_id, page_id, token)

    print("    📎 Preparing Instagram media container...")
    image_url = public_image_url(image_path, page_id, token)
    container = graph_post(
        f"{ig_user_id}/media",
        token,
        data={"image_url": image_url, "caption": caption},
    )
    container_id = container.get("id")
    if not container_id:
        raise GraphError(f"IG /media returned no container id: {container}")

    print(f"    ⏳ Waiting for container {container_id} to finish...")
    wait_for_ig_container(container_id, token)

    published = graph_post(
        f"{ig_user_id}/media_publish",
        token,
        data={"creation_id": container_id},
    )
    media_id = published.get("id")
    print(f"    ✅ Posted to Instagram (id={media_id})")
    return media_id


def publishing_usage(ig_user_id, token):
    """Best-effort look at the rolling 24h publish cap. None if it fails."""
    try:
        return graph_get(
            f"{ig_user_id}/content_publishing_limit",
            token,
            params={"fields": "quota_usage,config"},
        )
    except Exception:
        return None
