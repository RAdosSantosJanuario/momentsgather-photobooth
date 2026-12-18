#!/usr/bin/env python3
"""Upload a photo booth's pictures into a MomentsGather gallery as they appear.

The booth saves every picture into a folder on its computer. This watches that
folder and sends each new picture to the couple's gallery through the upload
API (see /api-docs), so guests see it the same evening. Plain Python 3.8 or
newer, nothing to install. Venues use the window around it
(`photobooth_app.py`, built into "MomentsGather Fotobox.exe"); this file is
also its command line.

Before the wedding
  1. Sign in on momentsgather.com with the account the booth uploads as,
     open the couple's gallery link and join the gallery (the gallery's
     creator works too). A key can only upload where its account belongs.
  2. Create an API key in that account's profile settings (it starts mg_).
  3. Optional: make a folder such as "Fotobox" in the gallery, open it and
     copy that link instead: the pictures then land in that folder.

On the day
    python photobooth_upload.py --folder "C:\\Fotobox\\Bilder" --gallery "https://momentsgather.com/g/..."

  It asks for the API key, or reads it from MOMENTSGATHER_API_KEY. It first
  checks key, link and folder with the server (GET .../images/api/check), so
  a mistake shows now and not at the party's first picture. Leave it running
  during the party; Ctrl+C stops it.

What goes up
  - Only pictures that arrive after the first start for this gallery.
    Whatever is in the folder already (an earlier wedding's pictures) stays
    on the computer, unless --include-existing says otherwise.
  - Only the folder itself, not its subfolders: booth software often keeps
    originals, prints and strips side by side, so point --folder at one.
  - A picture goes up once it has stopped changing, never half-written.
  - No internet for a while? Pictures wait and go up once it is back.

It remembers what it uploaded in a small file under your home folder (never
in the booth's folder), per booth folder and gallery, so a restart never
uploads a picture twice and picks up whatever arrived in the meantime.

The gallery link opens the gallery, and the API key uploads as its account:
treat both as passwords. Nothing here ever prints or logs either.
"""

from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import locale
import mimetypes
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Callable, Optional

VERSION = "2.2"

# What a gallery accepts (backend/app/utils/media_types.py). The server checks
# every file again; this only skips what could never go up.
EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic", ".heif",
    ".mp4", ".mov", ".avi", ".webm", ".mkv",
}
SETTLE_SECONDS = 2.0    # unchanged this long, and across two looks: finished
RETRY_MIN, RETRY_MAX = 5.0, 120.0
FULL_RETRY = 300.0      # a full gallery: look again every five minutes
TIMEOUT = 300           # seconds for one upload; a booth video can be large
CHECK_TIMEOUT = 30
USER_AGENT = f"MomentsGather-Photobooth/{VERSION}"
STATE_DIR = Path.home() / ".momentsgather-photobooth"


# --- words ------------------------------------------------------------------
# Everything a venue reads, in both languages. The server's own refusal texts
# are English and written for developers, so every refusal is named by a code
# here and only an unknown one passes the server's words through.

TEXTS = {
    "en": {
        "connected": "Connected: {place}, as {account}.",
        "gallery_full": "The gallery is full. Pictures wait on this computer until the couple gets more space.",
        "baseline": "{n} pictures that were already in the folder stay on this computer.",
        "baseline_one": "1 picture that was already in the folder stays on this computer.",
        "include_existing": "{n} pictures already in the folder go up too.",
        "include_existing_one": "1 picture already in the folder goes up too.",
        "uploaded": "Uploaded {name}",
        "skipped": "Skipped {name}: {reason}",
        "waiting": "Waiting: {reason}. Trying again in {seconds} s.",
        "checking": "Checking key and gallery…",
        # Skips: this one file can never go up.
        "not_a_picture": "not a real picture (the file is damaged or wrongly named)",
        "too_large": "too large for a gallery",
        "videos_off": "videos are switched off in this gallery",
        "type_not_allowed": "this kind of file can't go into a gallery",
        "refused": "refused ({detail})",
        # Waits: it goes up later by itself.
        "offline": "no internet connection",
        "busy": "too many uploads at once",
        "server": "the server is not answering ({status})",
        "full": "the gallery is full; the couple can get more space",
        # Stops: someone has to change something.
        "key_refused": "The API key was refused. Check it, or create a new one in your profile settings on momentsgather.com.",
        "not_member": "The key's account is not a member of this gallery. Open the gallery link once in a browser, signed in with that account, and join.",
        "gallery_denied": "The key's account may not add photos to this gallery. Ask the couple to allow it.",
        "folder_denied": "The key's account may not add photos to this folder. Ask the couple, or use the gallery's link without the folder.",
        "create_denied": "In this gallery only the couple may create folders. Ask them for a \"Fotobox\" folder, or pick another place.",
        "not_found": "Gallery not found. The link is wrong, or the couple replaced it with a new one.",
        "folder_not_found": "Folder not found. It was deleted, or the link belongs to another gallery.",
        "bad_link": "That is not a gallery link. Use the one that looks like https://momentsgather.com/g/…",
        "bad_key": "An API key starts with mg_. Create one in your profile settings on momentsgather.com.",
        "no_folder": "This folder does not exist: {folder}",
    },
    "de": {
        "connected": "Verbunden: {place}, als {account}.",
        "gallery_full": "Die Galerie ist voll. Die Bilder warten auf diesem Computer, bis das Paar mehr Speicher holt.",
        "baseline": "{n} Bilder, die schon im Ordner waren, bleiben auf diesem Computer.",
        "baseline_one": "1 Bild, das schon im Ordner war, bleibt auf diesem Computer.",
        "include_existing": "{n} Bilder, die schon im Ordner sind, werden auch hochgeladen.",
        "include_existing_one": "1 Bild, das schon im Ordner ist, wird auch hochgeladen.",
        "uploaded": "Hochgeladen: {name}",
        "skipped": "Übersprungen: {name}: {reason}",
        "waiting": "Warte: {reason}. Neuer Versuch in {seconds} s.",
        "checking": "Prüfe Schlüssel und Galerie …",
        "not_a_picture": "kein echtes Bild (die Datei ist beschädigt oder falsch benannt)",
        "too_large": "zu groß für eine Galerie",
        "videos_off": "Videos sind in dieser Galerie ausgeschaltet",
        "type_not_allowed": "diese Dateiart passt nicht in eine Galerie",
        "refused": "abgelehnt ({detail})",
        "offline": "keine Internetverbindung",
        "busy": "zu viele Uploads auf einmal",
        "server": "der Server antwortet nicht ({status})",
        "full": "die Galerie ist voll; das Paar kann mehr Speicher holen",
        "key_refused": "Der API-Schlüssel wurde abgelehnt. Prüfe ihn oder erstelle in deinen Profileinstellungen auf momentsgather.com einen neuen.",
        "not_member": "Das Konto des Schlüssels ist kein Mitglied dieser Galerie. Öffne den Galerie-Link einmal im Browser, angemeldet mit diesem Konto, und tritt bei.",
        "gallery_denied": "Das Konto des Schlüssels darf in dieser Galerie keine Fotos hinzufügen. Bitte das Paar, es zu erlauben.",
        "folder_denied": "Das Konto des Schlüssels darf in diesem Ordner keine Fotos hinzufügen. Frag das Paar, oder nimm den Link der Galerie ohne Ordner.",
        "create_denied": "In dieser Galerie darf nur das Paar Ordner anlegen. Bitte es um einen Ordner „Fotobox“, oder wähle einen anderen Ort.",
        "not_found": "Galerie nicht gefunden. Der Link ist falsch, oder das Paar hat ihn durch einen neuen ersetzt.",
        "folder_not_found": "Ordner nicht gefunden. Er wurde gelöscht, oder der Link gehört zu einer anderen Galerie.",
        "bad_link": "Das ist kein Galerie-Link. Nimm den, der so aussieht: https://momentsgather.com/g/…",
        "bad_key": "Ein API-Schlüssel beginnt mit mg_. Du erstellst ihn in deinen Profileinstellungen auf momentsgather.com.",
        "no_folder": "Diesen Ordner gibt es nicht: {folder}",
    },
}


def system_language() -> str:
    """'de' on a German computer, else 'en'."""
    try:
        if sys.platform == "win32":
            import ctypes
            # LANGID: the low 10 bits are the primary language, 0x07 German.
            return "de" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x07 else "en"
        name = locale.getlocale()[0] or os.environ.get("LANG", "")
    except Exception:
        return "en"
    return "de" if name.lower().startswith("de") else "en"


def say_text(lang: str, key: str, **values) -> str:
    table = TEXTS.get(lang, TEXTS["en"])
    return table.get(key, TEXTS["en"][key]).format(**values)


def baseline_text(lang: str, n: int, included: bool) -> str:
    key = ("include_existing" if included else "baseline") + ("_one" if n == 1 else "")
    return say_text(lang, key, n=n)


class Problem(Exception):
    """A refusal or failure named by a TEXTS key, worded only when shown."""

    def __init__(self, code: str, **values):
        super().__init__(code)
        self.code = code
        self.values = values

    def text(self, lang: str) -> str:
        return say_text(lang, self.code, **self.values)


class Stop(Problem):
    """No retry can fix it: wrong key, no access, gallery gone."""


class Retry(Problem):
    """Try again later: no connection, server busy, gallery full."""

    def __init__(self, code: str, wait: Optional[float] = None, **values):
        super().__init__(code, **values)
        self.wait = wait


class Reject(Problem):
    """This one file can never go up: wrong type, too large, not a picture."""


# --- the server ---------------------------------------------------------------

def parse_gallery(link: str) -> tuple[str, str, Optional[int]]:
    """The gallery link as copied from the browser -> (server, token, folder id).
    A link typed or pasted without https:// is taken as https."""
    link = link.strip()
    if "://" not in link:
        link = "https://" + link
    parsed = urllib.parse.urlparse(link)
    match = re.fullmatch(r"/g/([A-Za-z0-9_-]+)/?", parsed.path)
    if parsed.scheme not in ("http", "https") or not parsed.netloc or not match:
        raise Stop("bad_link")
    folder = urllib.parse.parse_qs(parsed.query).get("folder", [""])[0]
    folder_id = int(folder) if folder.isdigit() else None
    return f"{parsed.scheme}://{parsed.netloc}", match.group(1), folder_id


def _detail(error: urllib.error.HTTPError) -> str:
    try:
        detail = json.loads(error.read() or b"{}").get("detail")
    except (ValueError, AttributeError):
        return ""
    return detail if isinstance(detail, str) else ""


def _refusal(status: int, detail: str, headers) -> Problem:
    """What a refused request means, for the check and the upload alike."""
    if status == 401:
        return Stop("key_refused")
    if status == 403:
        if detail == "Only owners can create folders in this gathering":
            return Stop("create_denied")
        if detail == "folder_contribution_denied":
            return Stop("folder_denied")
        if detail == "gallery_contribution_denied":
            return Stop("gallery_denied")
        return Stop("not_member")
    if status == 404:
        return Stop("folder_not_found" if detail == "Folder not found" else "not_found")
    if status == 413 and detail == "storage_full":
        return Retry("full", FULL_RETRY)
    if status == 429:
        wait = headers.get("Retry-After", "") if headers else ""
        return Retry("busy", float(wait) if wait.isdigit() else None)
    if status == 413 or detail.startswith("File too large"):
        return Reject("too_large")
    if detail.startswith(("File content mismatch", "Could not verify file type")):
        return Reject("not_a_picture")
    if detail == "Video uploads are not allowed for this gathering":
        return Reject("videos_off")
    if detail.startswith("File type") or detail == "voice_messages_off":
        return Reject("type_not_allowed")
    if status in (400, 415, 422):
        return Reject("refused", detail=detail or status)
    return Retry("server", status=status)


def _send(request: urllib.request.Request, timeout: float) -> bytes:
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        raise _refusal(error.code, _detail(error), error.headers)
    except (urllib.error.URLError, OSError):  # no network, DNS, timeout
        raise Retry("offline")


def check(server: str, token: str, folder_id: Optional[int], api_key: str) -> dict:
    """Ask the server whether this key may upload here, without uploading.

    -> {"gathering", "folder", "account", "storage_full"}. Refuses with the
    upload's own Stop/Retry, so what passes here uploads.
    """
    url = f"{server}/api/gatherings/{token}/images/api/check"
    if folder_id is not None:
        url += f"?collection_id={folder_id}"
    request = urllib.request.Request(url, method="GET", headers={
        "X-API-Key": api_key, "User-Agent": USER_AGENT, "Accept": "application/json",
    })
    return json.loads(_send(request, CHECK_TIMEOUT) or b"{}")


def list_folders(server: str, token: str, api_key: str) -> dict:
    """Where this key may put pictures, for the folder picker:
    {"gathering", "account", "root", "folders": [{"id", "name", "path"}],
    "can_create_folder"}."""
    request = urllib.request.Request(f"{server}/api/gatherings/{token}/images/api/folders", headers={
        "X-API-Key": api_key, "User-Agent": USER_AGENT, "Accept": "application/json",
    })
    return json.loads(_send(request, CHECK_TIMEOUT) or b"{}")


def create_folder(server: str, token: str, api_key: str, name: str,
                  parent_id: Optional[int] = None) -> dict:
    """Create a folder at the gallery's top level (or under parent_id)
    -> {"id", "name", "path"}."""
    body = {"name": name} if parent_id is None else {"name": name, "parent_id": parent_id}
    request = urllib.request.Request(
        f"{server}/api/gatherings/{token}/images/api/folders",
        data=json.dumps(body).encode("utf-8"), method="POST",
        headers={"X-API-Key": api_key, "User-Agent": USER_AGENT,
                 "Content-Type": "application/json", "Accept": "application/json"},
    )
    return json.loads(_send(request, CHECK_TIMEOUT) or b"{}")


def upload(server: str, token: str, folder_id: Optional[int], api_key: str,
           name: str, content: bytes) -> None:
    url = f"{server}/api/gatherings/{token}/images/api"
    if folder_id is not None:
        url += f"?collection_id={folder_id}"
    boundary = uuid.uuid4().hex
    filename = re.sub(r'["\r\n]', "", name)
    ctype = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    body = b"".join([
        f"--{boundary}\r\n".encode(),
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'.encode("utf-8"),
        f"Content-Type: {ctype}\r\n\r\n".encode(),
        content,
        f"\r\n--{boundary}--\r\n".encode(),
    ])
    request = urllib.request.Request(url, data=body, method="POST", headers={
        "X-API-Key": api_key,
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "User-Agent": USER_AGENT,
    })
    _send(request, TIMEOUT)


# --- the folder ---------------------------------------------------------------

def file_key(name: str, size: int) -> str:
    return f"{name}|{size}"


class State:
    """What went up, what stays, what was refused: one JSON file per folder
    and gallery. Named by a hash, so the file name never shows the link."""

    def __init__(self, folder: Path, token: str):
        digest = hashlib.sha256(f"{folder.resolve()}|{token}".encode("utf-8")).hexdigest()[:16]
        self.path = STATE_DIR / f"{digest}.json"
        self.fresh = not self.path.exists()
        data = {} if self.fresh else json.loads(self.path.read_text("utf-8"))
        self.baseline = set(data.get("baseline", []))
        self.uploaded = set(data.get("uploaded", []))
        self.rejected = dict(data.get("rejected", {}))

    def done(self, key: str) -> bool:
        return key in self.baseline or key in self.uploaded or key in self.rejected

    def save(self) -> None:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({
            "baseline": sorted(self.baseline),
            "uploaded": sorted(self.uploaded),
            "rejected": self.rejected,
        }, indent=1), "utf-8")
        os.replace(tmp, self.path)


def pictures(folder: Path) -> list[tuple[str, int, float]]:
    """(name, size, mtime) of every uploadable file in the folder, oldest first."""
    found = []
    with os.scandir(folder) as entries:
        for entry in entries:
            name = entry.name
            if name.startswith((".", "~")) or Path(name).suffix.lower() not in EXTENSIONS:
                continue
            try:
                if not entry.is_file():
                    continue
                stat = entry.stat()
            except OSError:
                continue  # vanished or locked while we looked
            found.append((name, stat.st_size, stat.st_mtime))
    found.sort(key=lambda f: (f[2], f[0]))
    return found


def keep_awake(on: bool) -> None:
    """Keep Windows from sleeping while pictures are being watched for.
    A booth laptop that dozes off mid-party uploads nothing until someone
    touches it. Screens may still go dark."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        flags = ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if on else 0)
        ctypes.windll.kernel32.SetThreadExecutionState(flags)
    except Exception:
        pass


# --- the loop -----------------------------------------------------------------

Event = Callable[..., None]
FROM_LINK = object()  # Uploader(gallery_folder=...): use the link's ?folder=


class Uploader:
    """Check, then watch the folder and upload, reporting through `on_event`:

      checking            ()
      connected           (gathering, folder, account, storage_full)
      baseline            (n, included)
      watching            (total)        pictures this booth put in this gallery so far
      uploaded            (name, sent, total)
      skipped             (name, problem)
      waiting             (name, problem, seconds)   name may be None
      stopped             (problem)                  problem None = by request
      done                (sent)                     after `once`

    It runs on the caller's thread until `stop` is set (or, with `once`, until
    the folder holds nothing new), so a window can run it on a worker thread.
    """

    def __init__(self, folder: Path, link: str, api_key: str, on_event: Event,
                 include_existing: bool = False, interval: float = 2.0,
                 gallery_folder=FROM_LINK):
        """gallery_folder: a folder id picked in the window, or None for the
        gallery's top level; by default the link's own ?folder=."""
        self.folder = folder
        self.server, self.token, self.folder_id = parse_gallery(link)
        if gallery_folder is not FROM_LINK:
            self.folder_id = gallery_folder
        self.api_key = api_key.strip()
        if not self.api_key.startswith("mg_"):
            raise Stop("bad_key")
        if not folder.is_dir():
            raise Stop("no_folder", folder=str(folder))
        self.on_event = on_event
        self.include_existing = include_existing
        self.interval = max(interval, 0.5)
        self._state: Optional[State] = None

    def is_first_start(self) -> bool:
        """No start yet for this booth folder and gallery: what lies in the
        folder now has not been decided about (see first_start)."""
        return self._state is None and State(self.folder, self.token).fresh

    def first_start(self) -> State:
        """Decide what was in the folder, once, at the moment of Start.

        Call it before anything that may wait on the network (the check,
        creating a folder): with no internet at setup, pictures the booth
        takes while that waits are the party's, not an earlier wedding's.
        Later starts read the decision back from the state file."""
        if self._state is None:
            self._state = self._first_start()
        return self._state

    def _connect(self, stop: threading.Event, once: bool) -> bool:
        """The startup check, retried while there is no connection (once:
        given up after the first try)."""
        backoff = RETRY_MIN
        self.on_event("checking")
        while not stop.is_set():
            try:
                found = check(self.server, self.token, self.folder_id, self.api_key)
            except Retry as delay:
                wait = delay.wait if delay.wait is not None else backoff
                backoff = min(backoff * 2, RETRY_MAX)
                self.on_event("waiting", name=None, problem=delay, seconds=int(wait))
                if once:
                    return False
                stop.wait(wait)
                continue
            self.on_event(
                "connected",
                gathering=found.get("gathering") or "",
                folder=found.get("folder"),
                account=found.get("account") or "",
                storage_full=bool(found.get("storage_full")),
            )
            return True
        return False

    def run(self, stop: Optional[threading.Event] = None, once: bool = False) -> int:
        stop = stop or threading.Event()
        state = self.first_start()  # before the check: see first_start
        try:
            if not self._connect(stop, once):
                if stop.is_set():
                    self.on_event("stopped", problem=None)
                    return 0
                return 1  # once, and no connection
            return self._watch(state, stop, once)
        except Stop as problem:
            self.on_event("stopped", problem=problem)
            return 2

    def _first_start(self) -> State:
        state = State(self.folder, self.token)
        if state.fresh:
            existing = pictures(self.folder)
            if not self.include_existing:
                state.baseline = {file_key(name, size) for name, size, _ in existing}
            if existing:
                self.on_event("baseline", n=len(existing), included=self.include_existing)
            state.save()
        return state

    def _watch(self, state: State, stop: threading.Event, once: bool) -> int:
        self.on_event("watching", total=len(state.uploaded))

        sizes: dict[str, int] = {}
        retry_at, backoff, sent = 0.0, RETRY_MIN, 0
        while not stop.is_set():
            waiting = 0
            for name, size, mtime in pictures(self.folder):
                if stop.is_set():
                    break
                key = file_key(name, size)
                if state.done(key):
                    continue
                now = time.time()
                settled = size > 0 and sizes.get(name) == size and now - mtime >= SETTLE_SECONDS
                sizes[name] = size
                if not settled or now < retry_at:
                    waiting += 1
                    continue
                try:
                    content = (self.folder / name).read_bytes()
                except OSError:
                    waiting += 1  # still locked by the booth: next look
                    continue
                try:
                    upload(self.server, self.token, self.folder_id, self.api_key, name, content)
                except Reject as refusal:
                    state.rejected[key] = refusal.code
                    state.save()
                    self.on_event("skipped", name=name, problem=refusal)
                    continue
                except Retry as delay:
                    wait = delay.wait if delay.wait is not None else backoff
                    if delay.wait is None:
                        backoff = min(backoff * 2, RETRY_MAX)
                    retry_at = time.time() + wait
                    self.on_event("waiting", name=name, problem=delay, seconds=int(wait))
                    if once:
                        return 1
                    waiting += 1
                    break  # the rest would meet the same wall
                state.uploaded.add(key)
                state.save()
                sent += 1
                backoff = RETRY_MIN
                self.on_event("uploaded", name=name, sent=sent, total=len(state.uploaded))
            if once and waiting == 0:
                self.on_event("done", sent=sent)
                return 0
            stop.wait(self.interval)
        self.on_event("stopped", problem=None)
        return 0


# --- the command line -----------------------------------------------------------

def _printer(lang: str) -> Event:
    def say(message: str) -> None:
        print(time.strftime("%H:%M:%S"), message, flush=True)

    def on_event(kind: str, **e) -> None:
        if kind == "checking":
            say(say_text(lang, "checking"))
        elif kind == "connected":
            place = e["gathering"] + (f" › {e['folder']}" if e["folder"] else "")
            say(say_text(lang, "connected", place=place, account=e["account"]))
            if e["storage_full"]:
                say(say_text(lang, "gallery_full"))
            say("Ctrl+C stops." if lang == "en" else "Strg+C beendet.")
        elif kind == "baseline":
            say(baseline_text(lang, e["n"], e["included"]))
        elif kind == "uploaded":
            say(say_text(lang, "uploaded", name=e["name"]) + f" ({e['sent']})")
        elif kind == "skipped":
            say(say_text(lang, "skipped", name=e["name"], reason=e["problem"].text(lang)))
        elif kind == "waiting":
            reason = e["problem"].text(lang)
            say((f"{e['name']}: " if e["name"] else "")
                + say_text(lang, "waiting", reason=reason, seconds=e["seconds"]))
        elif kind == "stopped" and e["problem"] is not None:
            say("STOP  " + e["problem"].text(lang))
        elif kind == "done":
            say(("Done: {n} uploaded." if lang == "en" else "Fertig: {n} hochgeladen.").format(n=e["sent"]))
    return on_event


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Upload a photo booth's pictures into a MomentsGather gallery as they appear.",
    )
    parser.add_argument("--folder", required=True, help="the folder the booth saves its pictures in")
    parser.add_argument("--gallery", required=True,
                        help="the couple's gallery link (https://momentsgather.com/g/...); "
                             "a link to one of its folders puts the pictures there")
    parser.add_argument("--include-existing", action="store_true",
                        help="on the first start, also upload what is already in the folder")
    parser.add_argument("--interval", type=float, default=2.0,
                        help="seconds between looks at the folder (default 2)")
    parser.add_argument("--once", action="store_true",
                        help="upload what is there now and stop, instead of watching")
    parser.add_argument("--lang", choices=("de", "en"), default=None,
                        help="language of the messages (default: the computer's)")
    args = parser.parse_args(argv)
    lang = args.lang or system_language()

    api_key = os.environ.get("MOMENTSGATHER_API_KEY") or getpass.getpass("API key (mg_...): ")
    try:
        uploader = Uploader(Path(args.folder).expanduser(), args.gallery, api_key,
                            _printer(lang), args.include_existing, args.interval)
    except Stop as problem:
        raise SystemExit(problem.text(lang))

    keep_awake(True)
    stop = threading.Event()
    try:
        return uploader.run(stop, once=args.once)
    except KeyboardInterrupt:
        stop.set()
        print(time.strftime("%H:%M:%S"),
              "Stopped. Start it again to carry on." if lang == "en"
              else "Angehalten. Starte es wieder, um weiterzumachen.", flush=True)
        return 0
    finally:
        keep_awake(False)


if __name__ == "__main__":
    sys.exit(main())
