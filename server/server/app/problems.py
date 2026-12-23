"""Problems the game ran into on this run, for the panel to point at a bug report.

A crash in a handler, or a refusal (result_code other than OK) on a career or
race request, lands here; the panel's Archipelago window shows the newest ones
with Report a bug / Download logs. Refusals outside careers (a shop refusing an
exchange, say) are normal game flow and stay out.

With "Send error reports" ticked in that window (client_config.json auto_report,
off unless the player turns it on), each new one is also sent to the site's
report inbox, with the end of server.log and what the game logged when it froze.

Kept in a file next to archipelago_status.json: the panel's ops run in a worker
process, so they can't see this process's memory."""

from __future__ import annotations

import json
import logging
import os
import re
import sys
import threading
import time
import traceback
import urllib.request
from pathlib import Path

from . import config, region

log = logging.getLogger("uma-server")

REPORT_URL = "https://uma.5maple.com/report"
_WATCHED = ("single_mode", "team_race", "legend_race", "race_entry", "race_start", "race_end", "race_out")
_KEEP = 20

_API = os.environ.get("UMA_REPORT_API", "https://uma.5maple.com/api/auto-report")
_LOGS = Path(__file__).resolve().parents[1] / "logs"
_LOG_TAIL = 200_000  # bytes of server.log a report carries
_MAX_SENT = 5  # reports per server run
_sent: set = set()

# What a log line may hold that a report must not. Newer logs leave most of it
# out already (dispatch._boilerplate, config.load); older files still have it.
_PRIVATE_LINE = re.compile(r"client_config\.json reloaded|\| archipelago: |\bChat\b")
_PRIVATE_FIELD = re.compile(
    r"""(['"](?:\w*(?:name|password|token|credential|birth\w*|comment|serial_code|adid|udid|sid|steam_id)|attestation_type)['"]: )"""
    r"""('(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*"|[^,}\]]+)""")
_ACCOUNT_ID = re.compile(r"(?<!\d)\d{11,17}(?!\d)")  # viewer ids have 12 digits, Steam ids 17
_USER_PATH = re.compile(r"(?i)([A-Z]:[\\/]+Users[\\/]+|/(?:home|Users)/)[^\\/\s\"']+")


def _path():
    return region.data_dir() / "problems.json"


def watched(endpoint: str) -> bool:
    return any(w in endpoint for w in _WATCHED)


def recent() -> list:
    try:
        return json.loads(_path().read_text())[-5:]
    except (OSError, ValueError):
        return []


def record(endpoint: str, kind: str, detail: str, player_log: str = "") -> None:
    log.warning("PROBLEM %s on %s: %s -- if the game froze or showed an error, report it at %s "
                "(attach server/logs/server.log)", kind, endpoint, detail[:300], REPORT_URL)
    try:
        items = json.loads(_path().read_text())
    except (OSError, ValueError):
        items = []
    items.append({"time": time.time(), "endpoint": endpoint, "kind": kind, "detail": detail[:300]})
    try:
        _path().write_text(json.dumps(items[-_KEEP:]))
    except OSError:
        log.exception("could not save problems.json")
    if config.get("auto_report") is True:
        _send(endpoint, kind, detail, player_log)


def scrub(text: str) -> str:
    """A log without who wrote it: no names, account ids, passwords, tokens,
    room lines or the user name in paths."""
    text = "".join(line for line in text.splitlines(True) if not _PRIVATE_LINE.search(line))
    text = _PRIVATE_FIELD.sub(r"\1<hidden>", text)
    text = _ACCOUNT_ID.sub("<id>", text)
    return _USER_PATH.sub(r"\1<user>", text)


def version() -> str:
    """The release (server/package.py writes it), "dev" in a checkout."""
    try:
        return (Path(__file__).resolve().parents[2] / "VERSION").read_text().strip()[:30]
    except OSError:
        return "dev"


def _send(endpoint: str, kind: str, detail: str, player_log: str) -> None:
    """Post one report in the background; the game never waits for it."""
    title = scrub(f"{kind} on {endpoint}: {detail}")[:200]
    key = re.sub(r"\d+", "N", title)
    if key in _sent or len(_sent) >= _MAX_SENT:
        return
    _sent.add(key)
    trace = traceback.format_exc() if sys.exc_info()[0] else ""

    def run():
        try:
            with open(_LOGS / ("server_jp.log" if region.PROCESS_REGION == "jp" else "server.log"), "rb") as f:
                f.seek(max(0, f.seek(0, 2) - _LOG_TAIL))
                tail = f.read().decode("utf-8", "replace").partition("\n")[2]
        except OSError:
            tail = ""
        body = json.dumps({"title": title, "body": scrub(trace), "version": version(),
                           "server_log": scrub(tail), "player_log": scrub(player_log)}, indent=1)
        try:
            (_LOGS / "last-report.json").write_text(body, encoding="utf-8")  # so the player can see what left
            req = urllib.request.Request(_API, body.encode(), {
                "Content-Type": "application/json", "User-Agent": "umaps-server"})
            urllib.request.urlopen(req, timeout=20).close()
            log.info("error report sent: %s (what it said: logs/last-report.json)", title)
        except OSError as e:
            log.info("error report not sent: %s", e)
    threading.Thread(target=run, daemon=True).start()


def check_freeze() -> None:
    """On login: did the game freeze before it? The umapd_archipelago plugin then
    leaves the end of Player.log in <hachimi dir>/umapd_froze.log."""
    from . import archipelago
    path = archipelago.hachimi_dir() / "umapd_froze.log"
    try:
        text = path.read_bytes()[-100_000:].decode("utf-8", "replace")
        path.unlink()
    except OSError:
        return
    errors = re.findall(r"^[\w.]*(?:Exception|Error)\b.*", text, re.M)
    where = re.findall(r"^Gallop\.[^\s(]*", text[text.rfind(errors[-1]):], re.M) if errors else []
    record("game", "froze", " at ".join([errors[-1].strip() if errors else "unknown error", *where[:1]]), text)
