---
name: multi-platform-post-scheduler
description: "Use when modifying, debugging, or extending this multi-platform post scheduler, its CSV workflow, Playwright adapters, or publishing behavior."
---

# Multi-platform post scheduler

Use this skill for code changes and troubleshooting in this Python application, which schedules posts to X, LinkedIn, Bluesky, Facebook, and Instagram from a CSV.

## Understand the project

- `main.py` owns CLI options, configuration, platform routing, browser sessions, and CSV row processing.
- `csv_utils.py` loads and updates post rows; `image_picker.py` selects images and persists image-selection state.
- Platform behavior lives in `x_adapter.py`, `linkedin_adapter.py`, `bluesky_adapter.py`, `facebook_adapter.py`, `facebook_browser_adapter.py`, and `instagram_adapter.py`. `meta_graph.py` contains Meta Graph API helpers.
- `stub_adapters.py` contains platforms that are not implemented yet, including Threads.
- `README.md` documents CSV fields, setup, platform limits, and CLI usage. `project_notes.md` records verified browser flows and selectors, especially for X and LinkedIn.

## Procedure

1. Read the relevant platform adapter and its caller in `main.py`. Check `csv_utils.py` or `image_picker.py` if the change affects row status or images.
2. Verify behavior against the implementation, then update the related README or project notes when behavior or setup changes. Browser selectors and platform limits can change; do not assume old notes still match the site.
3. Preserve the CSV contract: `platform`, `datetime`, `caption`, `image_path`, and `status`. Pending rows are processed; status changes prevent already queued or posted rows from being repeated. Keep existing error and retry behavior unless the task calls for changing it.
4. Keep platform-specific behavior explicit. Examples: LinkedIn supports multiple images per row; most other platforms take one image. `both` is a Meta Business Suite destination, not two independent CSV rows. Threads is a stub.
5. Validate changed Python files with `python -m py_compile <file>`. There is no dedicated test suite in the project; use isolated fixtures or stubs for additional checks.

## Protect real accounts and post data

Scheduling and publishing affect real external accounts. Inspect the selected rows, platform, and adapter before running the application; do not trigger a live run unless the user explicitly intends to queue or publish those posts.

`--dry-run` is not a universal safety switch. In the current LinkedIn flow, the final Schedule button is clicked even when `--dry-run` is set, and the row is marked `scheduled`. Do not use LinkedIn `--dry-run` with a real account or real posts unless queueing them is intended. X's dry-run stops before its final Schedule click. Check the current implementation for other platforms before relying on dry-run behavior. Image selection can also advance `images/.image_picker_state.json` during a dry-run.

Never add or commit credentials, access tokens, browser profiles, `posts.csv`, personal images, logs, or error screenshots. Keep credentials out of examples and test fixtures.
