"""Shared Graph API helpers for Facebook Pages and Instagram professional accounts."""

import os
import time

import requests

GRAPH_VERSION = "v21.0"
GRAPH_BASE = f"https://graph.facebook.com/{GRAPH_VERSION}"


class GraphError(RuntimeError):
    pass


def _raise_for_graph(payload, context=""):
    err = (payload or {}).get("error")
    if not err:
        return
    parts = [err.get("message") or "Graph API error"]
    if err.get("code") is not None:
        parts.append(f"code={err['code']}")
    if err.get("error_subcode") is not None:
        parts.append(f"subcode={err['error_subcode']}")
    if err.get("error_user_msg"):
        parts.append(err["error_user_msg"])
    suffix = f" ({context})" if context else ""
    raise GraphError("; ".join(parts) + suffix)


def graph_get(path, token, params=None, timeout=60):
    query = dict(params or {})
    query["access_token"] = token
    url = path if path.startswith("http") else f"{GRAPH_BASE}/{path.lstrip('/')}"
    response = requests.get(url, params=query, timeout=timeout)
    try:
        payload = response.json()
    except ValueError:
        raise GraphError(
            f"Graph GET {url} returned non-JSON ({response.status_code}): "
            f"{response.text[:300]}"
        )
    _raise_for_graph(payload, f"GET {url}")
    if response.status_code >= 400:
        raise GraphError(f"Graph GET {url} HTTP {response.status_code}: {payload}")
    return payload


def graph_post(path, token, data=None, files=None, timeout=120):
    body = dict(data or {})
    body["access_token"] = token
    url = path if path.startswith("http") else f"{GRAPH_BASE}/{path.lstrip('/')}"
    response = requests.post(url, data=body, files=files, timeout=timeout)
    try:
        payload = response.json()
    except ValueError:
        raise GraphError(
            f"Graph POST {url} returned non-JSON ({response.status_code}): "
            f"{response.text[:300]}"
        )
    _raise_for_graph(payload, f"POST {url}")
    if response.status_code >= 400:
        raise GraphError(f"Graph POST {url} HTTP {response.status_code}: {payload}")
    return payload


def lookup_instagram_user_id(page_id, token):
    """Return the IG professional account linked to this Page, or None."""
    payload = graph_get(page_id, token, params={"fields": "instagram_business_account"})
    ig = payload.get("instagram_business_account") or {}
    return ig.get("id")


def upload_unpublished_page_photo(page_id, token, image_path):
    """
    Upload a local image to the Page as an unpublished photo.

    Returns (photo_id, public_cdn_url). The CDN URL is what Instagram's
    crawler can fetch when we create a media container from a local file.
    """
    if not os.path.isfile(image_path):
        raise FileNotFoundError(f"Image not found: {image_path}")

    with open(image_path, "rb") as handle:
        payload = graph_post(
            f"{page_id}/photos",
            token,
            data={"published": "false", "temporary": "true"},
            files={"source": handle},
        )
    photo_id = payload.get("id")
    if not photo_id:
        raise GraphError(f"Photo upload returned no id: {payload}")

    info = graph_get(photo_id, token, params={"fields": "images"})
    sizes = info.get("images") or []
    if not sizes:
        raise GraphError(
            f"Uploaded photo {photo_id} has no public image URL. "
            "The Page token may lack pages_read_engagement."
        )
    best = max(sizes, key=lambda row: row.get("width") or 0)
    url = best.get("source")
    if not url:
        raise GraphError(f"Photo {photo_id} images[] had no source URL")
    return photo_id, url


def public_image_url(image_path, page_id, token):
    """HTTP(S) paths are used as-is; local files are uploaded to the Page first."""
    value = str(image_path).strip()
    if value.lower().startswith("http://") or value.lower().startswith("https://"):
        return value
    _photo_id, url = upload_unpublished_page_photo(page_id, token, value)
    return url


def wait_for_ig_container(container_id, token, timeout_s=120, interval_s=3):
    """Poll an Instagram media container until FINISHED or ERROR."""
    deadline = time.time() + timeout_s
    last = None
    while time.time() < deadline:
        last = graph_get(
            container_id,
            token,
            params={"fields": "status_code,status"},
        )
        code = (last.get("status_code") or "").upper()
        if code == "FINISHED":
            return last
        if code in ("ERROR", "EXPIRED"):
            raise GraphError(
                f"Instagram media container {container_id} ended with "
                f"{code}: {last.get('status') or last}"
            )
        time.sleep(interval_s)
    raise GraphError(
        f"Instagram media container {container_id} did not finish within "
        f"{timeout_s}s. Last status: {last}"
    )
