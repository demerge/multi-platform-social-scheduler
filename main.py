# -*- coding: utf-8 -*-
import sys
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

import argparse
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

import csv_utils
import x_adapter
import bluesky_adapter
import facebook_adapter
import facebook_browser_adapter
import instagram_adapter
import linkedin_adapter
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
X_PROFILE_DIR = "chrome_profile"  # Playwright profile; created on first run. Do not commit.
# Separate from the X profile so the two logins do not share a lock or cookies.
LINKEDIN_PROFILE_DIR = "linkedin_profile"
LINKEDIN_START_URL = "https://www.linkedin.com/feed/"
HEADLESS = False

# Fill these in once you have your Bluesky app password
BLUESKY_HANDLE = ""  # your Bluesky handle, for example: "yourhandle.bsky.social"
BLUESKY_APP_PASSWORD = ""  # generate at https://bsky.app/settings/app-passwords

# Meta Business Suite Page asset used by browser scheduling.
FACEBOOK_PROFILE_DIR = "facebook_profile"
FB_PAGE_ASSET_ID = ""  # Page asset ID shown by Meta Business Suite
FB_PAGE_NAME = ""  # exact Facebook Page name shown in the composer
IG_ACCOUNT_NAME = ""  # exact Instagram account name shown in the composer

# Optional Graph API fallback. Leave IG_USER_ID blank to look it up from the Page.
FB_PAGE_ID = ""  # Facebook Page ID
FB_PAGE_ACCESS_TOKEN = ""
IG_USER_ID = ""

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


def resolve_linkedin_images(raw_value):
    """One LinkedIn cell can be text-only, one image, or many images.

    auto / auto:N pull from IMAGE_FOLDER. a|b attaches those files.
    A folder path attaches every image in it, up to LinkedIn's cap.
    """
    paths = linkedin_adapter.resolve_images(
        raw_value, lambda: get_image_picker().next_image()
    )
    if paths and str(raw_value).strip().lower().startswith("auto"):
        print(f"    🖼️  Auto-picked {len(paths)} image(s): {', '.join(paths)}")
    return paths

STUB_PLATFORMS = {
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
                try:
                    page.screenshot(path=f"error_row_{index+1}.png")
                except Exception as screenshot_error:
                    print(f"Could not save error screenshot: {screenshot_error}")
                if not dry_run:
                    csv_utils.mark_status(df, csv_file, index, "error")
                print("Stopping the X batch after the first failed row.")
                input("Review the X browser, then press Enter to close it...")
                break

        context.close()


def run_linkedin_rows(df, csv_file, rows, dry_run):
    previous_errors = []
    if not dry_run:
        previous_errors = [
            (index, row)
            for index, row in df.iterrows()
            if row["platform"] == "linkedin" and row["status"] == "error"
        ]
    if not rows and not previous_errors:
        return

    retry_note = (
        f" + {len(previous_errors)} previous error(s) to retry"
        if previous_errors else ""
    )
    print(
        f"\n=== LinkedIn: {len(rows)} pending post(s) to schedule"
        f"{retry_note} ===\n"
    )
    if dry_run:
        print(
            "The last step clicks Schedule, which queues each post. "
            "The composer is not closed, so Discard / Cancel will not open."
        )
        print("Press Ctrl+C before Enter if you do not want these posts queued.\n")

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=LINKEDIN_PROFILE_DIR,
            headless=HEADLESS,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
            viewport={"width": 1280, "height": 900},
            ignore_default_args=["--enable-automation"],
        )
        page = context.new_page()
        page.goto(LINKEDIN_START_URL)

        print(">>> Log in, then stay on the screen you want to post from.")
        print(">>> Personal profile: Home feed. Company Page: that Page's admin view.")
        print(">>> Then press Enter to start...\n")
        input()

        def process_row(index, row, retry=False):
            try:
                when = linkedin_adapter.parse_datetime(row["datetime"])
                caption = str(row["caption"]).strip()
                image_paths = resolve_linkedin_images(row["image_path"])

                if (not caption or caption.lower() == "nan") and not image_paths:
                    print(f"⚠️ Row {index+1}: no caption and no image, skipping")
                    csv_utils.mark_status(df, csv_file, index, "skipped-empty")
                    return

                action = "Retrying failed" if retry else "LinkedIn"
                print(
                    f"[{action}] Row {index+1}: "
                    f"{caption[:50] or '(image only)'}"
                )
                linkedin_adapter.schedule_post(
                    page, caption, image_paths, when, dry_run=dry_run
                )
                # Schedule was clicked, including under --dry-run.
                csv_utils.mark_status(df, csv_file, index, "scheduled")

            except Exception as e:
                print(f"[ERROR] Row {index+1}: {e}")
                page.screenshot(path=f"error_row_{index+1}.png")
                if not dry_run:
                    status = (
                        "error-unconfirmed"
                        if isinstance(e, linkedin_adapter.ScheduleUnconfirmedError)
                        else "error"
                    )
                    csv_utils.mark_status(df, csv_file, index, status)
                input("Press Enter to continue to next post...")

        for index, row in rows:
            process_row(index, row)

        retry_rows = []
        if not dry_run:
            retry_rows = [
                (index, row)
                for index, row in df.iterrows()
                if row["platform"] == "linkedin" and row["status"] == "error"
            ]
        if retry_rows:
            print("\n=== Retrying failed LinkedIn posts ===\n")
            for index, row in retry_rows:
                process_row(index, row, retry=True)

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


def run_meta_browser_rows(df, csv_file, rows, dry_run):
    eligible_rows = []
    waiting = 0
    for index, row in rows:
        try:
            action = facebook_browser_adapter.plan_action(row["datetime"])
            if action == "wait":
                waiting += 1
                print(
                    f"[Facebook] Row {index+1}: {row['datetime']} is more than "
                    f"{facebook_browser_adapter.MAX_LEAD.days} days out — "
                    "leaving pending until it enters the scheduling window."
                )
                continue
            eligible_rows.append((index, row))
        except Exception as e:
            print(f"❌ Error on row {index+1}: {e}")
            if not dry_run:
                csv_utils.mark_status(df, csv_file, index, "error")

    if waiting:
        print(
            f"{waiting} Facebook row(s) remain pending until they enter the "
            f"{facebook_browser_adapter.MAX_LEAD.days}-day scheduling window."
        )
    if not eligible_rows:
        print("Nothing to schedule right now.")
        return

    print("Using Meta Business Suite browser scheduling.")
    try:
        with sync_playwright() as p:
            context = p.chromium.launch_persistent_context(
                user_data_dir=FACEBOOK_PROFILE_DIR,
                channel="chrome",
                headless=HEADLESS,
                args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
                viewport={"width": 1365, "height": 1000},
                ignore_default_args=["--enable-automation"],
            )
            try:
                check_page = context.new_page()
                facebook_browser_adapter.ensure_composer(
                    check_page, FB_PAGE_ASSET_ID
                )
                check_page.close()

                for index, row in eligible_rows:
                    page = context.new_page()
                    try:
                        caption = str(row["caption"]).strip()
                        image_path = resolve_image_path(row["image_path"])
                        if not caption and not image_path:
                            print(
                                f"⚠️ Row {index+1}: no caption and no image, skipping"
                            )
                            if not dry_run:
                                csv_utils.mark_status(
                                    df, csv_file, index, "skipped-empty"
                                )
                            continue

                        print(
                            f"[Meta Business Suite] Row {index+1}: "
                            f"{caption[:50] or '(image only)'}"
                        )
                        platform = str(row["platform"]).strip().lower()
                        destinations = {
                            "facebook": ("facebook",),
                            "instagram": ("instagram",),
                            "both": ("facebook", "instagram"),
                        }.get(platform)
                        if destinations is None:
                            raise ValueError(
                                f"Unsupported Meta destination {platform!r}; "
                                "use facebook, instagram, or both."
                            )
                        facebook_browser_adapter.schedule_post(
                            page,
                            FB_PAGE_ASSET_ID,
                            FB_PAGE_NAME,
                            IG_ACCOUNT_NAME,
                            destinations,
                            caption,
                            image_path,
                            row["datetime"],
                            dry_run=dry_run,
                        )
                        if not dry_run:
                            csv_utils.mark_status(
                                df, csv_file, index, "scheduled"
                            )

                    except facebook_browser_adapter.ScheduleWindowNotOpenError as e:
                        print(
                            f"[Facebook] Row {index+1}: {e} "
                            "It remains pending."
                        )
                    except facebook_browser_adapter.ScheduleUnconfirmedError as e:
                        print(f"❌ Row {index+1}: {e}")
                        try:
                            page.screenshot(
                                path=f"facebook_error_row_{index+1}.png"
                            )
                        except Exception as screenshot_error:
                            print(
                                "Could not save Facebook error screenshot: "
                                f"{screenshot_error}"
                            )
                        if not dry_run:
                            csv_utils.mark_status(df, csv_file, index, "error")
                        print(
                            "Stopping to avoid duplicate schedules. Check "
                            "Business Suite Planner before retrying this row."
                        )
                        break
                    except Exception as e:
                        print(f"❌ Error on row {index+1}: {e}")
                        try:
                            page.screenshot(
                                path=f"facebook_error_row_{index+1}.png"
                            )
                        except Exception as screenshot_error:
                            print(
                                "Could not save Facebook error screenshot: "
                                f"{screenshot_error}"
                            )
                        if not dry_run:
                            csv_utils.mark_status(df, csv_file, index, "error")
                    finally:
                        if not page.is_closed():
                            page.close()
            finally:
                context.close()
    except Exception as e:
        print(f"❌ Could not start Facebook Business Suite: {e}")
        print("   Rows not yet processed were left unchanged.")


def run_facebook_rows(df, csv_file, rows, dry_run, method):
    if not rows:
        return

    print(f"\n=== Facebook Page: {len(rows)} post(s) ===\n")

    if method == "browser":
        run_meta_browser_rows(df, csv_file, rows, dry_run)
        return

    if not FB_PAGE_ID or not FB_PAGE_ACCESS_TOKEN:
        print("❌ FB_PAGE_ID / FB_PAGE_ACCESS_TOKEN are empty in main.py.")
        print("   Create a Meta app, grant pages_manage_posts, and paste a")
        print("   long-lived Page access token. See the README.")
        if not dry_run:
            return
        print("   Continuing dry-run without calling the API.\n")

    handled = 0
    waiting = 0
    for index, row in rows:
        try:
            action = facebook_adapter.plan_action(row["datetime"])
            if action == "wait":
                waiting += 1
                print(
                    f"[Facebook] Row {index+1}: {row['datetime']} is more than "
                    f"{facebook_adapter.MAX_LEAD.days} days out — leaving pending "
                    "until it enters the native-schedule window."
                )
                continue

            caption = str(row["caption"]).strip()
            image_path = resolve_image_path(row["image_path"])
            if not caption and not image_path:
                print(f"⚠️ Row {index+1}: no caption and no image, skipping")
                csv_utils.mark_status(df, csv_file, index, "skipped-empty")
                continue

            handled += 1
            print(f"[Facebook] Row {index+1}: {caption[:50] or '(image only)'}")
            facebook_adapter.schedule_or_post(
                FB_PAGE_ID,
                FB_PAGE_ACCESS_TOKEN,
                caption,
                image_path,
                row["datetime"],
                dry_run=dry_run,
            )
            if not dry_run:
                status = "posted" if action == "publish_now" else "scheduled"
                csv_utils.mark_status(df, csv_file, index, status)

        except Exception as e:
            print(f"❌ Error on row {index+1}: {e}")
            if not dry_run:
                csv_utils.mark_status(df, csv_file, index, "error")

    if handled == 0 and waiting == 0:
        print("Nothing to send right now.")
    elif handled == 0 and waiting:
        print(
            f"Nothing inside the {facebook_adapter.MAX_LEAD.days}-day "
            "schedule window yet."
        )


def run_instagram_rows(df, csv_file, rows, dry_run, method):
    if not rows:
        return

    print(f"\n=== Instagram: checking {len(rows)} post(s) ===\n")

    if method == "browser":
        run_meta_browser_rows(df, csv_file, rows, dry_run)
        return

    if not FB_PAGE_ACCESS_TOKEN and not dry_run:
        print("❌ FB_PAGE_ACCESS_TOKEN is empty in main.py.")
        print("   Instagram publishing uses the same Page token as Facebook")
        print("   (the IG professional account must be linked to that Page).")
        return

    due_count = 0
    for index, row in rows:
        try:
            if not instagram_adapter.is_due(row["datetime"]):
                continue

            due_count += 1
            caption = str(row["caption"]).strip()
            image_path = resolve_image_path(row["image_path"])

            if not image_path:
                print(
                    f"⚠️ Row {index+1}: Instagram requires an image, skipping"
                )
                csv_utils.mark_status(df, csv_file, index, "skipped-empty")
                continue

            print(f"[Instagram] Row {index+1}: {caption[:50] or '(image only)'}")
            instagram_adapter.post(
                IG_USER_ID,
                FB_PAGE_ACCESS_TOKEN,
                caption,
                image_path,
                page_id=FB_PAGE_ID,
                dry_run=dry_run,
            )
            if not dry_run:
                csv_utils.mark_status(df, csv_file, index, "posted")

        except Exception as e:
            print(f"❌ Error on row {index+1}: {e}")
            if not dry_run:
                csv_utils.mark_status(df, csv_file, index, "error")

    if due_count == 0:
        print("Nothing due yet.")


def choose_csv_file():
    csv_files = sorted(
        Path.cwd().glob("*.csv"),
        key=lambda path: path.name.casefold(),
    )
    if not csv_files:
        raise FileNotFoundError(f"No CSV files found in {Path.cwd()}")

    print(f"\nCSV files in {Path.cwd()}:")
    for number, path in enumerate(csv_files, start=1):
        print(f"  {number}. {path.name}")

    while True:
        choice = input("Choose a CSV file by number: ").strip()
        try:
            index = int(choice) - 1
        except ValueError:
            print("Enter the number next to the CSV file.")
            continue
        if 0 <= index < len(csv_files):
            selected = csv_files[index]
            print(f"\nSelected CSV: {selected}\n")
            return str(selected)
        print(f"Choose a number from 1 to {len(csv_files)}.")


def explain_no_rows(df, platform_name, csv_file):
    """`--platform linkedin` with nothing pending used to exit before Chromium opened."""
    matched = df[df["platform"] == platform_name]
    print(f"\nNo pending {platform_name} rows in {csv_file}.")
    print("Chromium opens only when a row has that platform and status pending.")
    if matched.empty:
        print(f"{csv_file} has no {platform_name} rows at all.")
        if platform_name == "linkedin":
            print("Add a row, save the CSV, then run the command again. Example:")
            print("linkedin,2026-11-02 09:00,Your caption here,auto,pending")
            print("image_path can be blank, auto, auto:3, or a.jpg|b.jpg")
            print("The datetime must be 10 minutes to 3 months ahead.")
        return

    counts = matched["status"].value_counts().to_dict()
    print(
        f"Found {len(matched)} {platform_name} row(s), "
        f"but none are pending: {counts}"
    )
    print("Set status back to pending to run them again.")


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
                         help="Only process one platform: x, linkedin, bluesky, facebook, instagram, both, threads, all")
    parser.add_argument(
        "--facebook-method",
        choices=("browser", "api"),
        default="browser",
        help="Facebook scheduling method (browser by default; API is opt-in)",
    )
    parser.add_argument(
        "--instagram-method",
        choices=("browser", "api"),
        default="browser",
        help="Instagram scheduling method (Business Suite browser by default; API is opt-in)",
    )
    args = parser.parse_args()

    try:
        csv_file = choose_csv_file()
    except FileNotFoundError as exc:
        parser.error(str(exc))
    except EOFError:
        parser.error("CSV selection requires interactive input.")

    df = csv_utils.load_posts(csv_file)

    # Group pending rows by platform
    pending = [(i, row) for i, row in df.iterrows() if row["status"] == "pending"]

    def filt(platform_name):
        if args.platform != "all" and args.platform != platform_name:
            return []
        return [(i, row) for i, row in pending if row["platform"] == platform_name]

    x_rows = filt("x")
    linkedin_rows = filt("linkedin")
    bsky_rows = filt("bluesky")
    fb_rows = filt("facebook")
    both_rows = filt("both")
    if args.facebook_method == "browser":
        fb_rows += both_rows
    elif both_rows:
        print(
            "❌ Rows with platform=both require --facebook-method browser; "
            "the Graph API fallback does not schedule both destinations."
        )
    ig_rows = filt("instagram")

    if args.dry_run:
        print("🧪 DRY-RUN MODE — nothing will actually be posted/scheduled.\n")

    if args.platform not in ("all", "x", "linkedin", "bluesky", "facebook", "instagram", "both", "threads"):
        print(
            f"Unknown platform {args.platform!r}. "
            "Use x, linkedin, bluesky, facebook, instagram, both, threads, or all."
        )
        return

    if args.platform != "all":
        chosen = {
            "x": x_rows,
            "linkedin": linkedin_rows,
            "bluesky": bsky_rows,
            "facebook": fb_rows,
            "instagram": ig_rows,
            "both": both_rows,
            "threads": filt("threads"),
        }[args.platform]
        if not chosen:
            retryable_linkedin = (
                args.platform == "linkedin"
                and not args.dry_run
                and (
                    (df["platform"] == "linkedin")
                    & (df["status"] == "error")
                ).any()
            )
            if retryable_linkedin:
                print(
                    "\nNo pending LinkedIn rows. Previously failed LinkedIn "
                    "rows will be retried after any pending rows."
                )
            else:
                explain_no_rows(df, args.platform, csv_file)

    run_x_rows(df, csv_file, x_rows, args.dry_run)
    run_linkedin_rows(df, csv_file, linkedin_rows, args.dry_run)
    run_bluesky_rows(df, csv_file, bsky_rows, args.dry_run)
    run_facebook_rows(
        df, csv_file, fb_rows, args.dry_run, args.facebook_method
    )
    run_instagram_rows(
        df, csv_file, ig_rows, args.dry_run, args.instagram_method
    )

    for platform, fn in STUB_PLATFORMS.items():
        rows = filt(platform)
        run_stub_rows(df, csv_file, rows, platform)

    print("\n✅ Run complete.")


if __name__ == "__main__":
    main()
