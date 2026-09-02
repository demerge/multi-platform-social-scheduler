"""
Scaffolding for platforms not wired up yet.

FACEBOOK PAGE (Graph API - recommended, supports native scheduling):
    - Create a Meta Developer app: https://developers.facebook.com/apps
    - Get a long-lived Page Access Token with pages_manage_posts permission
    - POST to https://graph.facebook.com/{page-id}/feed with:
        message=<caption>, scheduled_publish_time=<unix timestamp>, published=false
    - For an image post, first upload via /{page-id}/photos with published=false
      to get a media_fbid, then attach it to the /feed post.

INSTAGRAM (Business/Creator account linked to a FB Page, via Graph API):
    - Same Meta Developer app as Facebook
    - Two-step publish: POST /{ig-user-id}/media (image_url + caption) to create
      a container, then POST /{ig-user-id}/media_publish with the container id.
    - Native scheduling support is limited - most workflows run this script on a
      timer (like the Bluesky adapter) rather than relying on scheduled_publish_time.

THREADS (Meta):
    - Threads API exists but is newer and more limited than the Graph API above.
    - No reliable native scheduling yet - would follow the same
      "run periodically, post when due" pattern as the Bluesky adapter, or the
      browser-automation pattern used for X if you'd rather avoid the API review process.

Each function below should be filled in to match the adapter pattern already used
in x_adapter.py (browser-based) or bluesky_adapter.py (API-based, due-check).
"""


def post_facebook(*args, **kwargs):
    raise NotImplementedError(
        "Facebook adapter not set up yet - needs a Meta Developer app + Page access token."
    )


def post_instagram(*args, **kwargs):
    raise NotImplementedError(
        "Instagram adapter not set up yet - needs a Meta Developer app + linked FB Page."
    )


def post_threads(*args, **kwargs):
    raise NotImplementedError(
        "Threads adapter not set up yet - Meta's Threads API access needed first."
    )
