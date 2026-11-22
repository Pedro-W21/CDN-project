
import json
import os
import subprocess
import time
from pathlib import Path
import shutil

from config import CACHE_VIEW_FILE, CACHE_VIEW_REFRESH_TIME


def display():
    subprocess.run(["clear" if os.name == "posix" else "cls"], check=False)

    try:
        with CACHE_VIEW_FILE.open() as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        print("Waiting for cache data...")
        return

    images = sorted(data["images"], key=lambda x: x["size"], reverse=True)

    used = data["cache_size"]
    maximum = data["max_bytes"]
    percentage = used / maximum * 100 if maximum else 0

    print("=" * 65)
    print("                  CACHE MONITOR")
    print("=" * 65)
    print(f" Cache usage : {used / 1024**2:.2f} MB / {maximum / 1024**2:.2f} MB")
    print(f" Utilization : {percentage:.1f}%")
    print(f" Entries     : {len(images)}")
    print("-" * 65)

    print(f"{'IMAGE':<48} {'SIZE':>12}")
    print("-" * 65)

    terminal_height = shutil.get_terminal_size().lines
    max_images = max(1, terminal_height - 13)

    for image in images[:max_images]:
        name = image["key"]
        size = image["size"]
        if len(name) > 45:
            name = "..." + name[-42:]

        print(f"{name:<48} {size / 1024:.2f} KB")

    print("-" * 65)
    print(f" Last refresh: {time.strftime('%H:%M:%S')}")
    print(" Press Ctrl+C to exit")
    print("=" * 65)


if __name__ == "__main__":
    try:
        while True:
            display()
            time.sleep(CACHE_VIEW_REFRESH_TIME)
    except KeyboardInterrupt:
        print("\nCache monitor stopped.")
