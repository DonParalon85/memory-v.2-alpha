#!/usr/bin/env python3
"""Build Chrome and Firefox extension packages from one source tree."""

import json
import os
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXT = ROOT / "extension"
DIST = ROOT / "dist"


def copy_tree(src, dst, skip):
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    for item in src.iterdir():
        if item.name in skip:
            continue
        target = dst / item.name
        if item.is_dir():
            shutil.copytree(item, target)
        else:
            shutil.copy2(item, target)


def zip_dir(src, out, prefix=""):
    if out.exists():
        out.unlink()
    count = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for base, dirs, names in os.walk(src):
            dirs.sort()
            names.sort()
            for name in names:
                path = Path(base) / name
                rel = path.relative_to(src).as_posix()
                archive.write(path, (prefix + rel) if prefix else rel)
                count += 1
    return count


DIST.mkdir(exist_ok=True)
chrome_dir = DIST / "chrome" / "memory-v2-extension"
firefox_dir = DIST / "firefox"
copy_tree(EXT, chrome_dir, {"manifest.firefox.json"})
copy_tree(EXT, firefox_dir, {"manifest.json", "manifest.firefox.json"})
shutil.copy2(EXT / "manifest.firefox.json", firefox_dir / "manifest.json")

chrome_zip = DIST / "MemoryV2-extension-chrome.zip"
firefox_zip = DIST / "MemoryV2-extension-firefox.zip"
chrome_count = zip_dir(chrome_dir, chrome_zip, "memory-v2-extension/")
firefox_count = zip_dir(firefox_dir, firefox_zip, "")

print("chrome", chrome_zip, chrome_zip.stat().st_size, "files", chrome_count)
print("firefox", firefox_zip, firefox_zip.stat().st_size, "files", firefox_count)
print("chrome dir", chrome_dir)
print("firefox dir", firefox_dir)
