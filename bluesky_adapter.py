from datetime import datetime

try:
    from atproto import Client
except ImportError:
    Client = None


def get_client(handle, app_password):
    if Client is None:
        raise RuntimeError(
            "The 'atproto' package isn't installed. Run: pip install atproto"
        )
    client = Client()
    client.login(handle, app_password)
    return client


def is_due(dt_str, now=None):
    """Bluesky's API posts immediately - there's no native future-scheduling.
    So 'due' means the target time has already arrived."""
    now = now or datetime.now()
    dt_str = str(dt_str).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            target = datetime.strptime(dt_str, fmt)
            return now >= target
        except ValueError:
            continue
    raise ValueError(f"Could not parse datetime: {dt_str}")


def post(client, text, image_path, dry_run=False):
    """
    Publishes a post to Bluesky right now.
    Supports text-only, image-only (needs at least alt text), or text+image.
    """
    caption = text if (text and str(text).lower() != "nan") else ""

    if dry_run:
        kind = "image+text" if image_path and caption else ("image-only" if image_path else "text-only")
        print(f"    🧪 DRY RUN — would post to Bluesky now ({kind}): {caption[:60]}")
        return True

    if image_path:
        with open(image_path, "rb") as f:
            img_bytes = f.read()
        alt_text = caption[:100] if caption else "Image post"
        client.send_images(text=caption, images=[img_bytes], image_alts=[alt_text])
    else:
        client.send_post(text=caption)

    print(f"    ✅ Posted to Bluesky: {caption[:60]}")
    return True
