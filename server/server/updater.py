"""Update a release package in place from the latest GitHub release. Used by
launcher.py before the server starts, and when the panel asks for it (admin_panel
writes REQUEST and stops the server). Standard library only: it runs before the venv.

Only files the release ships are written, so the save (data/*.sqlite3 and the rest of
the player's files) is never touched. Every replaced file goes to .update/previous-*
first and comes back if anything fails; moving it away also works on Windows for an
.exe or .dll in use, which can't be overwritten there."""

from __future__ import annotations

import filecmp
import hashlib
import json
import os
import re
import shutil
import ssl
import tarfile
import time
import urllib.request
import zipfile
from pathlib import Path

SERVER = Path(__file__).resolve().parent
ROOT = SERVER.parent
WORK = ROOT / ".update"
REQUEST = WORK / "request"
CONFIG = SERVER / "client_config.json"
API = os.environ.get("UMA_UPDATE_API", "https://api.github.com/repos/maplehugs/umamusume_apworld/releases/latest")
ASSET = "umaps-archipelago-server-" + ("windows-x86_64.zip" if os.name == "nt" else "linux-x86_64.tar.gz")
# Settings that belong to the release; the player's value of any other one stays.
RELEASE_KEYS = ("resource_version", "scenario_ids")


def version() -> str:
    try:
        return (ROOT / "VERSION").read_text().strip()
    except OSError:
        return "dev"


def _number(v: str):
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", v or "")
    return m and tuple(map(int, m.groups()))


def packaged() -> bool:
    """A downloaded package for this system, not a git checkout (nor macOS, which has no package)."""
    here = "nt" if os.name == "nt" else os.uname().sysname
    return bool(_number(version())) and here in ("nt", "Linux") and not (ROOT.parent / ".git").exists()


def _open(url: str, timeout: float):
    # As app/archipelago/client.py: some Windows machines lack a root certificate, certifi (in the venv) has it.
    ctx = ssl.create_default_context()
    for pem in (*SERVER.glob(".venv/[Ll]ib/site-packages/certifi/cacert.pem"),
                *SERVER.glob(".venv/lib/python3*/site-packages/certifi/cacert.pem")):
        ctx.load_verify_locations(pem)
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "umaps-server"}), timeout=timeout, context=ctx)


def latest(timeout: float = 5) -> dict | None:
    """{tag, url, size, sha256} of a release newer than this one, or None. OSError when GitHub can't be asked."""
    with _open(API, timeout) as r:
        d = json.load(r)
    mine, theirs = _number(version()), _number(d.get("tag_name", ""))
    asset = next((a for a in d.get("assets") or () if a["name"] == ASSET), None)
    if not (mine and theirs and theirs > mine and asset):
        return None
    return {"tag": d["tag_name"], "url": asset["browser_download_url"], "size": asset["size"],
            "sha256": (asset.get("digest") or "").removeprefix("sha256:")}


def merge_config(old: dict, new: dict) -> dict:
    return {**new, **{k: v for k, v in old.items() if k not in RELEASE_KEYS and not k.startswith("_")}}


def install(rel: dict, say=print) -> None:
    """Download, check and put in place. Raises with everything as it was when any step fails."""
    WORK.mkdir(exist_ok=True)
    stage, archive = WORK / "new", WORK / ASSET
    shutil.rmtree(stage, ignore_errors=True)
    try:
        say(f"  downloading {rel['tag']} ({rel['size'] // 1_000_000} MB) ...")
        sha = hashlib.sha256()
        with _open(rel["url"], 60) as r, open(archive, "wb") as f:
            while chunk := r.read(1 << 20):
                sha.update(chunk)
                f.write(chunk)
        if sha.hexdigest() != rel["sha256"]:
            raise OSError("the download doesn't match the release's checksum")
        say("  unpacking ...")
        if ASSET.endswith(".zip"):
            with zipfile.ZipFile(archive) as z:
                z.extractall(stage)
        else:
            with tarfile.open(archive) as t:
                t.extractall(stage, filter="data")
        new = next(stage.iterdir())
        if (new / "VERSION").read_text().strip() != rel["tag"]:
            raise OSError("the package isn't the version the release says")
        try:
            merged = merge_config(json.loads(CONFIG.read_text(encoding="utf-8")),
                                  json.loads((new / "server/client_config.json").read_text(encoding="utf-8")))
            (new / "server/client_config.json").write_text(json.dumps(merged, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        except (OSError, ValueError):
            say("  (could not read client_config.json: check the Archipelago room in the panel)")
        _swap(new)
    finally:
        shutil.rmtree(stage, ignore_errors=True)
        archive.unlink(missing_ok=True)


def _same(a: Path, b: Path) -> bool:
    if a.is_symlink() or b.is_symlink():
        return a.is_symlink() and b.is_symlink() and os.readlink(a) == os.readlink(b)
    return b.is_file() and filecmp.cmp(a, b, shallow=False)


def _swap(new: Path) -> None:
    # ponytail: files a release no longer ships stay behind; needs a list of them if one ever gets in the way
    for old in WORK.glob("previous-*"):
        shutil.rmtree(old, ignore_errors=True)  # an .exe still running stays until the next update
    backup = WORK / f"previous-{version()}-{int(time.time())}"
    done, python = [], False
    try:
        for d, dirs, files in os.walk(new):
            for name in [*files, *(x for x in dirs if (Path(d) / x).is_symlink())]:
                src = Path(d) / name
                rel = src.relative_to(new)
                dst, kept = ROOT / rel, None
                if _same(src, dst):
                    continue
                dst.parent.mkdir(parents=True, exist_ok=True)
                if dst.is_symlink() or dst.exists():
                    kept = backup / rel
                    kept.parent.mkdir(parents=True, exist_ok=True)
                    os.replace(dst, kept)
                done.append((dst, kept))
                os.replace(src, dst)
                python |= rel.parts[0] == "python"
    except OSError:
        for dst, kept in reversed(done):
            dst.unlink(missing_ok=True)
            if kept:
                os.replace(kept, dst)
        raise
    for exe in SERVER.glob("race_*_rs/target/release/race_*_rs*"):
        os.utime(exe)  # newer than any source just written: the launcher's "up to date" test
    if python:  # the venv belongs to the Python that was replaced
        shutil.rmtree(SERVER / ".venv", ignore_errors=True)
