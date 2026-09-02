# -*- coding: utf-8 -*-
import sys
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

import argparse
import os
from playwright.sync_api import sync_playwright

import csv_utils
import x_adapter
import bluesky_adapter
import stub_adapters
from image_picker import ImagePicker

# ========== FILE LOGGER ==========
# PowerShell on Windows can re-encode redirected output as cp1252, which
# mangles emojis and the schedule-button debug dumps. Mirror everything we
# print to a UTF-8 log file so the diagnostic output is always readable.
import builtins as _builtins
_real_print = _builtins.print

def _print(*args, **kwargs):
    sep = kwargs.get("sep", " ")
    end = kwargs.get("end", "\n")
    file = kwargs.get("file", None)
    msg = sep.join(str(a) for a in args) + end
    if file is None:
        try:
            with open("run.log", "a", encoding="utf-8") as f:
                f.write(msg)
        except Exception:
            pass
    _real_print(*args, **kwargs)

_builtins.print = _print

# ========== CONFIG ==========
CSV_FILE = "posts.csv"
X_PROFILE_DIR = "chrome_profile"  # Playwright profile; created on first run. Do not commit.
HEADLESS = False

# Fill these in once you have your Bluesky app password
BLUESKY_HANDLE = "yourhandle.bsky.social"
BLUESKY_APP_PASSWORD = ""  # generate at https://bsky.app/settings/app-passwords

# Set image_path to "auto" in the CSV to have images picked automatically from here
IMAGE_FOLDER = "images"
IMAGE_PICK_MODE = "sequential"  # "sequential" or "random"
# ============================

_image_picker = None


def get_image_picker():
    global _image_picker
    if _image_picker is None:
        _image_picker = ImagePicker(IMAGE_FOLDER, mode=IMAGE_PICK_MODE)
    return _image_picker


def resolve_image_path(raw_value):
    """Turns the CSV's image_path cell into an actual file path.
    '' -> None (text-only), 'auto' -> next picked image, anything else -> used as-is."""
    value = str(raw_value).strip()
    if not value or value.lower() == "nan":
        return None
    if value.lower() == "auto":
        chosen = get_image_picker().next_image()
        print(f"    🖼️  Auto-picked image: {chosen}")
        return chosen
    return value

STUB_PLATFORMS = {
    "facebook": stub_adapters.post_facebook,
    "instagram": stub_adapters.post_instagram,
    "threads": stub_adapters.post_threads,
}


def run_x_rows(df, csv_file, rows, dry_run):
    if not rows:
        return

    print(f"\n=== X: {len(rows)} post(s) to schedule ===\n")

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=X_PROFILE_DIR,
            headless=HEADLESS,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
            viewport={"width": 1280, "height": 900},
            ignore_default_args=["--enable-automation"]
        )
        page = context.new_page()
        page.goto("https://x.com/home")

        print(">>> Make sure you are logged in to X, then press Enter to start...\n")
        input()

        for index, row in rows:
            try:
                year, month, day, hour, minute = x_adapter.parse_datetime(row["datetime"])
                caption = str(row["caption"]).strip()
                image_path = resolve_image_path(row["image_path"])

                if not caption and not image_path:
                    print(f"⚠️ Row {index+1}: no caption and no image, skipping")
                    csv_utils.mark_status(df, csv_file, index, "skipped-empty")
                    continue

                print(f"[X] Row {index+1}: {caption[:50] or '(image only)'}")
                x_adapter.schedule_post(
                    page, caption, image_path,
                    year, month, day, hour, minute, dry_run=dry_run
                )
                if not dry_run:
                    csv_utils.mark_status(df, csv_file, index, "scheduled")

            except Exception as e:
                print(f"[ERROR] Row {index+1}: {e}")
                page.screenshot(path=f"error_row_{index+1}.png")
                if not dry_run:
                    csv_utils.mark_status(df, csv_file, index, "error")
                input("Press Enter to continue to next post...")

        context.close()


def run_bluesky_rows(df, csv_file, rows, dry_run):
    if not rows:
        return

    print(f"\n=== Bluesky: checking {len(rows)} post(s) ===\n")

    if not BLUESKY_APP_PASSWORD and not dry_run:
        print("❌ BLUESKY_APP_PASSWORD is empty in main.py - add your app password first.")
        print("   Generate one at https://bsky.app/settings/app-passwords")
        return

    client = None
    if not dry_run:
        client = bluesky_adapter.get_client(BLUESKY_HANDLE, BLUESKY_APP_PASSWORD)

    due_count = 0
    for index, row in rows:
        try:
            if not bluesky_adapter.is_due(row["datetime"]):
                continue  # not time yet, leave as pending

            due_count += 1
            caption = str(row["caption"]).strip()
            image_path = resolve_image_path(row["image_path"])

            if not caption and not image_path:
                print(f"⚠️ Row {index+1}: no caption and no image, skipping")
                csv_utils.mark_status(df, csv_file, index, "skipped-empty")
                continue

            print(f"[Bluesky] Row {index+1}: {caption[:50] or '(image only)'}")
            bluesky_adapter.post(client, caption, image_path, dry_run=dry_run)
            if not dry_run:
                csv_utils.mark_status(df, csv_file, index, "posted")

        except Exception as e:
            print(f"❌ Error on row {index+1}: {e}")
            if not dry_run:
                csv_utils.mark_status(df, csv_file, index, "error")

    if due_count == 0:
        print("Nothing due yet.")


def run_stub_rows(df, csv_file, rows, platform):
    if not rows:
        return
    print(f"\n=== {platform.title()}: {len(rows)} row(s) found, but this adapter "
          f"isn't built yet ===")
    print("See stub_adapters.py for what's needed to wire it up.\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true",
                         help="Simulate everything without actually posting/scheduling")
    parser.add_argument("--platform", default="all",
                         help="Only process one platform: x, bluesky, facebook, instagram, threads, all")
    args = parser.parse_args()

    df = csv_utils.load_posts(CSV_FILE)

    # Group pending rows by platform
    pending = [(i, row) for i, row in df.iterrows() if row["status"] == "pending"]

    def filt(platform_name):
        if args.platform != "all" and args.platform != platform_name:
            return []
        return [(i, row) for i, row in pending if row["platform"] == platform_name]

    x_rows = filt("x")
    bsky_rows = filt("bluesky")

    if args.dry_run:
        print("🧪 DRY-RUN MODE — nothing will actually be posted/scheduled.\n")

    run_x_rows(df, CSV_FILE, x_rows, args.dry_run)
    run_bluesky_rows(df, CSV_FILE, bsky_rows, args.dry_run)

    for platform, fn in STUB_PLATFORMS.items():
        rows = filt(platform)
        run_stub_rows(df, CSV_FILE, rows, platform)

    print("\n✅ Run complete.")


if __name__ == "__main__":
    main()
