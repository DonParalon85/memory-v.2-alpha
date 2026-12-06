#!/usr/bin/env python3
"""Build the offline Windows/Linux installer archives for a release.

The installers keep the binary payload (wheelhouse + bundled Python) from a
known-good base archive and only replace the application tree, the browser
extension and the version stamps. That is deliberate: wheels and the embedded
Python rarely change, while the app changes every alpha.

Usage:

    python scripts/build_installers.py \
        --tag v2.1.0-alpha.4 \
        --version 2.1.0-alpha.4 \
        --base-linux /path/MemoryV2-v2.1.0-alpha.2-Linux-x64.zip \
        --base-windows /path/MemoryV2-v2.1.0-alpha.2-Windows-x64.zip \
        --out dist/installers

The script does not sign anything and does not modify the base archives.
Everything is written to --out.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def run(cmd: list[str], cwd: Path | None = None) -> None:
    print("$", " ".join(cmd))
    subprocess.run(cmd, cwd=cwd or REPO_ROOT, check=True)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_snapshot(tag: str, dest: Path) -> None:
    """Export the repository tree at `tag` into `dest`."""
    dest.mkdir(parents=True, exist_ok=True)
    archive = subprocess.run(
        ["git", "archive", tag], cwd=REPO_ROOT, check=True, capture_output=True
    ).stdout
    import tarfile

    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(dest)


def replace_tree(source: Path, target: Path) -> None:
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(source, target)


def write_zip(root: Path, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames.sort()
            filenames.sort()
            for name in filenames:
                full = Path(dirpath) / name
                rel = full.relative_to(root).as_posix()
                info = zipfile.ZipInfo.from_file(full, rel)
                info.compress_type = zipfile.ZIP_DEFLATED
                mode = 0o755 if name.endswith((".sh", ".bat")) else 0o644
                info.external_attr = (stat.S_IFREG | mode) << 16
                with open(full, "rb") as handle:
                    archive.writestr(info, handle.read())


def prepare_platform(
    base_zip: Path,
    workdir: Path,
    app_tree: Path,
    extension_tree: Path,
    version: str,
    build_date: str,
) -> None:
    with zipfile.ZipFile(base_zip) as archive:
        archive.extractall(workdir)

    replace_tree(app_tree, workdir / "payload" / "app")

    (workdir / "VERSION.txt").write_text(f"{version}\n{build_date}\n", encoding="utf-8")

    readme = workdir / "README.txt"
    if readme.exists():
        text = readme.read_text(encoding="utf-8")
        text = text.replace("2.1.0-alpha.2", version)
        readme.write_text(text, encoding="utf-8")

    extension_out = workdir / "extension"
    extension_out.mkdir(exist_ok=True)
    for item in extension_tree.iterdir():
        target = extension_out / item.name
        if item.is_dir():
            shutil.rmtree(target, ignore_errors=True)
            shutil.copytree(item, target)
        else:
            shutil.copy2(item, target)


def write_tree_sums(root: Path) -> int:
    """Write SHA256SUMS.txt covering the unpacked installer tree."""
    lines: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        filenames.sort()
        for name in filenames:
            path = Path(dirpath) / name
            if path == root / "SHA256SUMS.txt":
                continue
            lines.append(f"{sha256_file(path)}  {path.relative_to(root).as_posix()}")
    (root / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", required=True, help="git tag to package, e.g. v2.1.0-alpha.4")
    parser.add_argument("--version", required=True, help="version string, e.g. 2.1.0-alpha.4")
    parser.add_argument("--base-linux", required=True, type=Path, help="base Linux installer zip")
    parser.add_argument("--base-windows", required=True, type=Path, help="base Windows installer zip")
    parser.add_argument("--out", default="dist/installers", type=Path, help="output directory")
    parser.add_argument("--build-date", default=None, help="date stamp, defaults to today (YYYY-MM-DD)")
    args = parser.parse_args()

    build_date = args.build_date or subprocess.run(
        ["date", "-u", "+%Y-%m-%d"], check=True, capture_output=True, text=True
    ).stdout.strip()

    out = (REPO_ROOT / args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="memory-v2-build-") as tmp:
        tmp_path = Path(tmp)
        app_tree = tmp_path / "app"
        git_snapshot(args.tag, app_tree)

        print("building extension packages")
        run([sys.executable, "scripts/build_extension.py"])
        extension_tree = app_tree / "extension"

        results: list[tuple[str, Path]] = []
        for platform, base in (("Linux", args.base_linux), ("Windows", args.base_windows)):
            workdir = tmp_path / platform.lower()
            prepare_platform(base, workdir, app_tree, extension_tree, args.version, build_date)
            count = write_tree_sums(workdir)
            target = out / f"MemoryV2-v{args.version}-{platform}-x64.zip"
            write_zip(workdir, target)
            print(f"{platform}: {count} файлов в дереве, архив {target.name}")
            results.append((platform, target))

    sums_path = out / "SHA256SUMS.txt"
    lines = [f"{sha256_file(path)}  {path.name}" for _, path in results]
    sums_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("\nготово:")
    for _, path in results:
        print(f"  {path.name}  {path.stat().st_size} Б")
    print(f"  {sums_path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
