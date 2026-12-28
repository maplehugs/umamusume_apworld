"""updater.py self-check against a pretend GitHub: python test_updater.py"""

import hashlib
import http.server
import io
import json
import os
import tarfile
import tempfile
import threading
import zipfile
from pathlib import Path

import updater as U

tmp = Path(tempfile.mkdtemp())
U.ROOT, U.SERVER = tmp / "pkg", tmp / "pkg/server"
U.WORK, U.CONFIG = U.ROOT / ".update", U.SERVER / "client_config.json"
OLD = {"VERSION": "v0.18.6\n", "server/app.py": "old", "server/same.py": "same", "server/data/state.sqlite3": "my save",
       "server/data/banners.json": "old", "server/race_exact_rs/target/release/race_exact_rs": "bin", "python/bin/python3.12": "py",
       "server/.venv/pyvenv.cfg": "x",
       "server/client_config.json": json.dumps({"resource_version": "1", "_note": "old", "energy_cost_multiplier": 0.5, "archipelago_slot": "Me"})}
NEW = {"VERSION": "v0.18.7\n", "server/app.py": "new", "server/same.py": "same", "server/data/banners.json": "new", "server/added/x.py": "x",
       "server/race_exact_rs/target/release/race_exact_rs": "bin", "python/bin/python3.12": "py",
       "server/client_config.json": json.dumps({"resource_version": "2", "_note": "new", "energy_cost_multiplier": 1, "brand_new": 7})}


def pack(files: dict) -> bytes:
    buf = io.BytesIO()
    if U.ASSET.endswith(".zip"):
        with zipfile.ZipFile(buf, "w") as z:
            for name, text in files.items():
                z.writestr("top/" + name, text)
    else:
        with tarfile.open(fileobj=buf, mode="w:gz") as t:
            for name, text in files.items():
                info = tarfile.TarInfo("top/" + name)
                info.size = len(text)
                t.addfile(info, io.BytesIO(text.encode()))
    return buf.getvalue()


def tree() -> dict:
    return {p.relative_to(U.ROOT).as_posix(): p.read_text() for p in U.ROOT.rglob("*") if p.is_file() and ".update" not in p.parts}


body, tag = pack(NEW), "v0.18.7"


class GitHub(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        out = body if self.path == "/file" else json.dumps({"tag_name": tag, "assets": [{
            "name": U.ASSET, "size": len(body), "browser_download_url": base + "file",
            "digest": "sha256:" + hashlib.sha256(body).hexdigest()}]}).encode()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass


web = http.server.HTTPServer(("127.0.0.1", 0), GitHub)
base = U.API = f"http://127.0.0.1:{web.server_port}/"
threading.Thread(target=web.serve_forever, daemon=True).start()
for name, text in OLD.items():
    (U.ROOT / name).parent.mkdir(parents=True, exist_ok=True)
    (U.ROOT / name).write_text(text)
quiet = lambda *a: None  # noqa: E731

before = tree()
rel = U.latest()
assert rel["tag"] == "v0.18.7", rel


def fails(what, r):
    try:
        U.install(r, quiet)
    except Exception:  # noqa: BLE001
        assert tree() == before, what
    else:
        raise AssertionError(f"{what}: went through")


fails("a download that isn't the release's", {**rel, "sha256": "0" * 64})
fails("a release without a checksum", {**rel, "sha256": ""})
fails("another version inside", {**rel, "tag": "v9.9.9"})
real, calls = os.replace, []


def breaks(a, b):  # the 4th move fails: disk full, a file held by an antivirus...
    calls.append(b)
    if len(calls) == 4:
        raise PermissionError("held")
    real(a, b)


os.replace = breaks
fails("a file that can't be replaced", rel)
os.replace = real

U.install(rel, quiet)
now = tree()
cfg = json.loads(now.pop("server/client_config.json"))
assert cfg == {"resource_version": "2", "_note": "new", "energy_cost_multiplier": 0.5, "brand_new": 7, "archipelago_slot": "Me"}, cfg
assert now == {**{k: v for k, v in before.items() if k != "server/client_config.json"}, **{k: v for k, v in NEW.items() if k != "server/client_config.json"}}
assert now["server/data/state.sqlite3"] == "my save" and now["server/.venv/pyvenv.cfg"]  # same Python: the venv stays
assert [p.read_text() for p in U.WORK.glob("previous-*/server/app.py")] == ["old"] and not (U.WORK / U.ASSET).exists()
assert U.latest() is None  # nothing newer now
tag = "v0.18.5"
assert U.latest() is None
print("updater self-check: ok")
