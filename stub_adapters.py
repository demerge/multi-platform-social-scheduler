"""
Scaffolding for platforms not wired up yet.

Facebook Page and Instagram professional accounts are implemented in
facebook_adapter.py / instagram_adapter.py (Graph API).
LinkedIn is implemented in linkedin_adapter.py (browser, native scheduler,
text and up to 20 images per post).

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
