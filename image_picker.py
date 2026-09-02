import os
import json
import random

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}


class ImagePicker:
    """
    Hands out images one at a time from a folder.

    mode="sequential" -> alphabetical order, cycles back to the start when exhausted
    mode="random"     -> random order, won't repeat an image until all others are used

    State (which images are already used) is saved to a small JSON file next to
    the image folder, so this keeps working correctly across separate runs -
    important for Bluesky, which gets invoked repeatedly on a timer.
    """

    def __init__(self, folder, mode="sequential", state_file=None):
        if not os.path.isdir(folder):
            raise FileNotFoundError(f"Image folder not found: {folder}")

        self.folder = folder
        self.mode = mode
        self.state_file = state_file or os.path.join(folder, ".image_picker_state.json")

        self.images = sorted(
            f for f in os.listdir(folder)
            if os.path.splitext(f)[1].lower() in IMAGE_EXTENSIONS
        )

        if not self.images:
            raise ValueError(f"No image files found in {folder}")

        self.state = self._load_state()

    def _load_state(self):
        if os.path.exists(self.state_file):
            try:
                with open(self.state_file, "r") as f:
                    return json.load(f)
            except (json.JSONDecodeError, OSError):
                pass
        return {"pointer": 0, "used": []}

    def _save_state(self):
        with open(self.state_file, "w") as f:
            json.dump(self.state, f)

    def next_image(self):
        if self.mode == "sequential":
            idx = self.state["pointer"] % len(self.images)
            chosen = self.images[idx]
            self.state["pointer"] = idx + 1
            self._save_state()
            return os.path.join(self.folder, chosen)

        elif self.mode == "random":
            used = set(self.state.get("used", []))
            available = [f for f in self.images if f not in used]
            if not available:
                # everything has been used once - start a fresh cycle
                used = set()
                available = self.images[:]
            chosen = random.choice(available)
            used.add(chosen)
            self.state["used"] = list(used)
            self._save_state()
            return os.path.join(self.folder, chosen)

        else:
            raise ValueError(f"Unknown mode: {self.mode} (use 'sequential' or 'random')")
