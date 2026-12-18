"""MomentsGather Fotobox: the small window venues run beside their photo booth.

It wraps photobooth_upload.py (the uploader and its command line) in three
fields, one button and a status a person can read from a step away. Built
into one "MomentsGather Fotobox.exe" by build_exe.ps1; runs as plain Python
too (`python photobooth_app.py`, Tk is part of Python on Windows).

What it keeps on the computer, all under ~/.momentsgather-photobooth:
  settings.json  folder and language; the gallery link and the API key only
                 when "remember" is ticked, and then only encrypted for this
                 Windows user (DPAPI). Elsewhere they are never stored.
  fotobox.log    what happened, by file name. Never a link or a key.
  <hash>.json    the uploader's own record of what went up (see there).
"""

from __future__ import annotations

import base64
import hashlib
import json
import math
import queue
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Optional

import photobooth_upload as engine

APP_NAME = "MomentsGather Fotobox"
HERE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
ASSETS = HERE / "assets"
SETTINGS = engine.STATE_DIR / "settings.json"
LOG = engine.STATE_DIR / "fotobox.log"
PROFILE_URL = "https://momentsgather.com/profile"
HELP_MAIL = "info@momentsgather.com"

# The site's warm palette (frontend/src/styles/warm-theme.css), nothing else.
PAGE, CARD, LINE = "#FBF8F3", "#FFFCF9", "#EBE2D8"
SAND = "#F5EFE7"
INK, MEDIUM, LIGHT, MUTED = "#3A2E28", "#6B5A4F", "#8D7A6E", "#B89F91"
PRIMARY, ACCENT, DARK, SECONDARY = "#D4896B", "#C17854", "#A96549", "#E8A87C"
PRESSED = "#8F543C"
ERROR = "#B5452F"

UI = {
    "de": {
        "link": "Galerie-Link",
        "link_hint": "Den Link zur Galerie schickt euch das Paar.",
        "key": "API-Schlüssel",
        "key_hint": "Beginnt mit mg_. Ihr erstellt ihn einmal in euren Profileinstellungen.",
        "show": "Zeigen", "hide": "Verbergen",
        "place": "Wohin in der Galerie?",
        "place_idle": "Erst Link und Schlüssel eintragen, dann erscheinen hier die Ordner der Galerie.",
        "place_loading": "Lade die Ordner der Galerie …",
        "place_found": "„{gallery}“ gefunden.",
        "place_tip": "Tipp: Ein eigener Ordner „{name}“ hält die Bilder der Fotobox zusammen.",
        "place_root": "Ganze Galerie (ohne Ordner)",
        "place_link": "Wie im Link",
        "place_create": "+ Neuer Ordner „{name}“",
        "place_none": "—",
        "new_folder_name": "Fotobox",
        "log_created": "Ordner „{name}“ in der Galerie angelegt",
        "existing_title": "Fotos schon im Ordner",
        "existing_head": "Im Ordner liegen schon {n} Bilder",
        "existing_head_one": "Im Ordner liegt schon 1 Bild",
        "existing_body": "Sind sie von dieser Feier, oder noch von einer früheren? Fotos einer früheren "
                         "Feier gehören nicht in diese Galerie.",
        "existing_only_new": "Nur neue Fotos hochladen",
        "existing_only_new_sub": "Die Bilder bleiben auf dem Laptop. Richtig für eine frühere Feier.",
        "existing_all": "Die {n} Bilder auch hochladen",
        "existing_all_one": "Das Bild auch hochladen",
        "existing_cancel": "Abbrechen",
        "folder": "Ordner der Fotobox auf diesem Laptop",
        "folder_hint": "Der Ordner, in den eure Fotobox-Software die Fotos speichert.",
        "choose": "Wählen …",
        "start": "Start", "stop": "Anhalten",
        "remember": "Link und Schlüssel auf diesem Computer merken",
        "activity": "Verlauf",
        "paste": "Einfügen",
        "ready": "BEREIT", "checking": "PRÜFE …", "running": "LÄUFT",
        "waiting": "WARTET", "stopped": "ANGEHALTEN", "problem": "PROBLEM",
        "not_started": "Noch nicht gestartet",
        "connecting": "Verbinde …",
        "not_connected": "Nicht verbunden",
        "as_account": "als {account}",
        "count_label": "Fotos hochgeladen",
        "count_label_one": "Foto hochgeladen",
        "first_photo": "Warte auf das erste Foto",
        "since": "läuft seit {time}",
        "last": "zuletzt {time}",
        "note_running": "Einfach offen lassen. Der Laptop geht dabei nicht in den Ruhezustand.",
        "note_stopped": "Angehalten. Neue Fotos warten im Ordner und gehen nach dem nächsten Start hoch.",
        "missing_link": "Füge zuerst den Galerie-Link ein.",
        "missing_key": "Füge zuerst den API-Schlüssel ein.",
        "missing_folder": "Wähle zuerst den Ordner der Fotobox.",
        "crashed": "Unerwarteter Fehler: {error}. Starte noch einmal; hilft das nicht, schreib uns an {mail}.",
        "quit_title": "Fotobox beenden?",
        "quit_body": "Der Upload läuft noch. Neue Fotos gehen erst wieder hoch, wenn du das Programm wieder startest.",
        "already_running": "Die Fotobox läuft schon in einem anderen Fenster.",
        "log_started": "Gestartet",
        "log_resumed": "Lief vor dem Schließen noch: macht von selbst weiter",
        "log_stopped": "Angehalten",
        "help": "Hilfe",
        "help_title": "So richtet ihr die Fotobox ein",
        "help_steps": [
            ("Ein Konto für die Fotobox",
             "Meldet euch auf momentsgather.com mit dem Konto an, mit dem die Fotobox hochlädt, "
             "zum Beispiel dem Konto eurer Location."),
            ("Einmal: den API-Schlüssel erstellen",
             "Profileinstellungen → API-Schlüssel → „API-Schlüssel generieren“. Er beginnt mit mg_ "
             "und wird nur einmal angezeigt: kopiert ihn hierher. Das Programm merkt ihn sich."),
            ("Vor jeder Hochzeit: der Galerie beitreten",
             "Das Paar schickt euch seinen Galerie-Link. Öffnet ihn einmal im Browser, angemeldet mit "
             "eurem Konto, und tretet der Galerie bei."),
            ("Link einfügen und Ort wählen",
             "Fügt Link und Schlüssel ein. Das Programm zeigt dann die Ordner der Galerie: Wählt einen "
             "aus, oder legt mit einem Klick den Ordner „Fotobox“ an. Dann den Ordner auf dem Laptop "
             "wählen, in den eure Fotobox-Software speichert (nur dieser, Unterordner bleiben hier)."),
            ("Start drücken",
             "Das Programm prüft zuerst Schlüssel, Link und Ordner und sagt sofort, wenn etwas nicht "
             "stimmt. Steht da „Läuft“, einfach offen lassen."),
        ],
        "help_good_to_know": "Gut zu wissen",
        "help_notes": [
            "Liegen beim ersten Start schon Fotos im Ordner, fragt das Programm, ob sie mit hochgehen. "
            "„Nein“, wenn sie von einer früheren Feier sind. Unterordner bleiben immer hier.",
            "Kein Internet? Die Fotos warten und gehen hoch, sobald es wieder da ist.",
            "Neustart oder Absturz: einfach das Programm wieder öffnen. Lief es vorher, macht es von "
            "selbst weiter. Nichts geht doppelt hoch.",
            "„Schlüssel erneuern“ macht den alten Schlüssel sofort ungültig: Tragt dann hier den neuen ein.",
            "Link und Schlüssel sind wie Passwörter: nicht weitergeben.",
        ],
        "open_profile": "Profileinstellungen öffnen",
        "write_us": "Frage? Schreib uns",
        "close": "Schließen",
    },
    "en": {
        "link": "Gallery link",
        "link_hint": "The couple sends you the link to their gallery.",
        "key": "API key",
        "key_hint": "Starts with mg_. You create it once in your profile settings.",
        "show": "Show", "hide": "Hide",
        "place": "Where in the gallery?",
        "place_idle": "Put in link and key first; the gallery's folders then show up here.",
        "place_loading": "Loading the gallery's folders…",
        "place_found": "Found \"{gallery}\".",
        "place_tip": "Tip: a folder of its own, \"{name}\", keeps the booth's photos together.",
        "place_root": "Whole gallery (no folder)",
        "place_link": "As in the link",
        "place_create": "+ New folder \"{name}\"",
        "place_none": "—",
        "new_folder_name": "Fotobox",
        "log_created": "Created the folder \"{name}\" in the gallery",
        "existing_title": "Photos already in the folder",
        "existing_head": "There are already {n} pictures in the folder",
        "existing_head_one": "There is already 1 picture in the folder",
        "existing_body": "Are they from this party, or from an earlier one? Photos of an earlier party "
                         "don't belong in this gallery.",
        "existing_only_new": "Only upload new photos",
        "existing_only_new_sub": "These pictures stay on the laptop. Right for an earlier party.",
        "existing_all": "Upload the {n} pictures too",
        "existing_all_one": "Upload the picture too",
        "existing_cancel": "Cancel",
        "folder": "Booth folder on this laptop",
        "folder_hint": "The folder your booth software saves its photos in.",
        "choose": "Choose…",
        "start": "Start", "stop": "Stop",
        "remember": "Remember link and key on this computer",
        "activity": "Activity",
        "paste": "Paste",
        "ready": "READY", "checking": "CHECKING…", "running": "RUNNING",
        "waiting": "WAITING", "stopped": "STOPPED", "problem": "PROBLEM",
        "not_started": "Not started yet",
        "connecting": "Connecting…",
        "not_connected": "Not connected",
        "as_account": "as {account}",
        "count_label": "photos uploaded",
        "count_label_one": "photo uploaded",
        "first_photo": "Waiting for the first photo",
        "since": "running since {time}",
        "last": "last at {time}",
        "note_running": "Just leave it open. The laptop won't go to sleep meanwhile.",
        "note_stopped": "Stopped. New photos wait in the folder and go up after the next start.",
        "missing_link": "Paste the gallery link first.",
        "missing_key": "Paste the API key first.",
        "missing_folder": "Choose the booth's folder first.",
        "crashed": "Unexpected error: {error}. Start again; if that doesn't help, write to {mail}.",
        "quit_title": "Quit Fotobox?",
        "quit_body": "Uploading is still running. New photos only go up once you start the program again.",
        "already_running": "Fotobox is already running in another window.",
        "log_started": "Started",
        "log_resumed": "Was still running when it closed: carrying on by itself",
        "log_stopped": "Stopped",
        "help": "Help",
        "help_title": "Setting up the photo booth",
        "help_steps": [
            ("An account for the booth",
             "Sign in on momentsgather.com with the account the booth uploads as, for example "
             "your venue's account."),
            ("Once: create the API key",
             "Profile Settings → API Key → \"Generate API Key\". It starts with mg_ and is shown "
             "only once: copy it here. The program remembers it."),
            ("Before each wedding: join the gallery",
             "The couple sends you their gallery link. Open it once in a browser, signed in with "
             "your account, and join the gallery."),
            ("Paste the link, pick the place",
             "Paste link and key. The program then shows the gallery's folders: pick one, or create "
             "a \"Fotobox\" folder with one click. Then choose the folder on the laptop your booth "
             "software saves into (only that one; subfolders stay here)."),
            ("Press Start",
             "It first checks key, link and folder, and tells you right away if something is "
             "wrong. Once it says \"Running\", just leave it open."),
        ],
        "help_good_to_know": "Good to know",
        "help_notes": [
            "If the folder holds photos at the first Start, the program asks whether they go up "
            "too. \"No\" if they are from an earlier party. Subfolders always stay here.",
            "No internet? Photos wait and go up as soon as it is back.",
            "Restart or crash: just open the program again. If it was running, it carries on by "
            "itself. Nothing goes up twice.",
            "\"Regenerate Key\" ends the old key at once: then put the new one in here.",
            "Link and key are like passwords: don't pass them on.",
        ],
        "open_profile": "Open profile settings",
        "write_us": "Question? Write to us",
        "close": "Close",
    },
}


# --- this Windows user's secrets -------------------------------------------------

def _dpapi(data: bytes, protect: bool) -> Optional[bytes]:
    """Encrypt/decrypt for this Windows user (CryptProtectData). None elsewhere."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buffer = ctypes.create_string_buffer(data, len(data))
    blob_in = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    blob_out = Blob()
    crypt32 = ctypes.windll.crypt32
    call = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    description = ctypes.c_wchar_p(APP_NAME) if protect else None
    if not call(ctypes.byref(blob_in), description, None, None, None, 0x1, ctypes.byref(blob_out)):
        return None
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.cast(blob_out.pbData, ctypes.c_void_p))


def _seal(text: str) -> Optional[str]:
    sealed = _dpapi(text.encode("utf-8"), True) if text else None
    return base64.b64encode(sealed).decode("ascii") if sealed else None


def _open(value) -> str:
    try:
        opened = _dpapi(base64.b64decode(value), False) if value else None
    except (ValueError, TypeError):
        return ""
    return opened.decode("utf-8") if opened else ""


def load_settings() -> dict:
    try:
        data = json.loads(SETTINGS.read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    return {
        "folder": data.get("folder") or "",
        "lang": data.get("lang") if data.get("lang") in UI else None,
        "remember": data.get("remember", True),
        "link": _open(data.get("link")),
        "key": _open(data.get("key")),
        "resume": bool(data.get("resume")),
        "place": data.get("place") if isinstance(data.get("place"), dict) else None,
    }


def link_id(link: str) -> str:
    """Names a gallery link in settings.json without storing it."""
    return hashlib.sha256(link.strip().encode("utf-8")).hexdigest()[:16]


def save_settings(folder: str, lang: str, remember: bool, link: str, key: str,
                  resume: bool = False, place: Optional[dict] = None) -> None:
    """`resume`: it was running and nobody stopped it, so the next open
    carries on by itself (a reboot or crash mid-party). Needs the link and
    key, so only when they are remembered."""
    data = {"folder": folder, "lang": lang, "remember": remember}
    if remember:
        data["link"], data["key"] = _seal(link), _seal(key)
        data["resume"] = resume and bool(data["link"] and data["key"])
        if place and place.get("kind") in ("root", "folder"):
            data["place"] = {"for": link_id(link), "kind": place["kind"],
                             "id": place.get("id"), "label": place.get("label", "")}
    try:
        engine.STATE_DIR.mkdir(parents=True, exist_ok=True)
        SETTINGS.write_text(json.dumps(data, indent=1), "utf-8")
    except OSError:
        pass


def write_log(line: str) -> None:
    try:
        engine.STATE_DIR.mkdir(parents=True, exist_ok=True)
        if LOG.exists() and LOG.stat().st_size > 1_000_000:
            LOG.replace(LOG.with_suffix(".old.log"))
        with LOG.open("a", encoding="utf-8") as log:
            log.write(time.strftime("%Y-%m-%d %H:%M:%S ") + line + "\n")
    except OSError:
        pass


# --- Windows niceties -----------------------------------------------------------

def prepare_windows() -> bool:
    """Sharp text on scaled screens, the brand fonts for this process only,
    and one window at a time (two would upload every photo twice).
    False when another window already runs."""
    if sys.platform != "win32":
        return True
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    for ttf in ASSETS.glob("*.ttf"):
        ctypes.windll.gdi32.AddFontResourceExW(str(ttf), 0x10, 0)  # FR_PRIVATE
    ctypes.windll.kernel32.SetLastError(0)
    prepare_windows.mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "MomentsGatherFotobox")
    return ctypes.windll.kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


def mix(a: str, b: str, t: float) -> str:
    """The colour t of the way from a to b."""
    pa = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    pb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(pa, pb))


# --- the window -------------------------------------------------------------------

class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        saved = load_settings()
        self.lang = saved.get("lang") or engine.system_language()
        self.scale = root.winfo_fpixels("1i") / 96.0
        self.events: queue.Queue = queue.Queue()
        self.stop_flag: Optional[threading.Event] = None
        self.worker: Optional[threading.Thread] = None
        self.state = "ready"
        self.place, self.account = "", ""
        self.total: Optional[int] = None
        self.started_at = self.last_at = ""
        self.note_key: Optional[str] = None
        self.note_text, self.note_kind = "", "info"
        self.help_window: Optional[tk.Toplevel] = None
        self._question: Optional[tk.Toplevel] = None
        self.phase = 0.0
        # Where in the gallery: {"kind": "link"|"root"|"folder"|"create", "id", "label"}.
        # "link" means the link's own ?folder= (or the top level), used until
        # the gallery's folders have loaded, so starting offline still works.
        self.choice: dict = {"kind": "link"}
        self.places: Optional[dict] = None   # the server's answer, once loaded
        self.places_for: Optional[tuple] = None
        self.places_status, self.places_problem = "idle", None
        self.places_gen = 0
        self._places_after = None

        families = set(tkfont.families(root))
        display = "MG Outfit" if "MG Outfit" in families else "Segoe UI Semibold"
        body = "MG DM Sans" if "MG DM Sans" in families else "Segoe UI"
        strong = "MG DM Sans SemiBold" if "MG DM Sans SemiBold" in families else "Segoe UI Semibold"
        self.f_brand = (display, 15)
        self.f_place = (display, 15)
        self.f_count = (display, 34)
        self.f_body = (body, 10)
        self.f_small = (body, 9)
        self.f_label = (strong, 9)
        self.f_state = (strong, 8)
        self.f_button = (strong, 11)
        self.f_strong = (strong, 10)

        root.title(APP_NAME)
        root.configure(bg=PAGE)
        root.minsize(self.px(400), self.px(560))
        try:
            root.iconbitmap(default=str(ASSETS / "app.ico"))
        except tk.TclError:
            pass
        self.logo = self._logo()
        self._build()
        self.link_var.set(saved.get("link", ""))
        self.key_var.set(saved.get("key", ""))
        self.folder_var.set(saved.get("folder", ""))
        self.remember_var.set(bool(saved.get("remember", True)) and sys.platform == "win32")
        place = saved.get("place")
        if place and place.get("for") == link_id(self.link_var.get()):
            self.choice = {"kind": place["kind"], "id": place.get("id"), "label": place.get("label", "")}
        self.apply_language()
        for var in (self.link_var, self.key_var):
            var.trace_add("write", self._places_changed)
        root.protocol("WM_DELETE_WINDOW", self.quit)
        root.after(100, self.pump)
        root.after(40, self.breathe)
        root.after(300, self._load_places)
        if saved.get("resume"):
            # It was running when the computer restarted or the program
            # died, and nobody stopped it: carry on without waiting for a
            # click someone at the party may never make.
            root.after(600, lambda: (self.log("ok", self.t("log_resumed")), self.toggle(ask=False)))

    def save(self, resume: bool = False) -> None:
        save_settings(self.folder_var.get().strip(), self.lang, self.remember_var.get(),
                      self.link_var.get().strip(), self.key_var.get().strip(), resume, self.choice)

    def px(self, n: float) -> int:
        return int(round(n * self.scale))

    def t(self, key: str, **values) -> str:
        text = UI[self.lang][key]
        return text.format(**values) if values else text

    def _logo(self) -> Optional[tk.PhotoImage]:
        size = min((32, 48, 64), key=lambda s: abs(s - 30 * self.scale))
        try:
            return tk.PhotoImage(file=str(ASSETS / f"logo-{size}.png"))
        except tk.TclError:
            return None

    # building ---------------------------------------------------------------

    def _build(self) -> None:
        pad = self.px(20)
        outer = tk.Frame(self.root, bg=PAGE)
        outer.pack(fill="both", expand=True, padx=pad, pady=(self.px(16), pad))

        head = tk.Frame(outer, bg=PAGE)
        head.pack(fill="x")
        if self.logo:
            tk.Label(head, image=self.logo, bg=PAGE).pack(side="left", padx=(0, self.px(8)))
        tk.Label(head, text="MomentsGather", font=self.f_brand, fg=INK, bg=PAGE).pack(side="left")
        tk.Label(head, text=" Fotobox", font=self.f_brand, fg=ACCENT, bg=PAGE).pack(side="left")
        self.help_link = self._link(head, "", self.open_help, self.f_strong, ACCENT)
        self.help_link.pack(side="right")
        langs = tk.Frame(head, bg=PAGE)
        langs.pack(side="right", padx=(0, self.px(14)))
        self.lang_links = {}
        for code in ("de", "en"):
            link = self._link(langs, code.upper(), lambda c=code: self.set_language(c), self.f_strong, LIGHT)
            link.pack(side="left", padx=self.px(2))
            self.lang_links[code] = link

        self.ticket = tk.Canvas(outer, height=self.px(178), bg=PAGE, highlightthickness=0, bd=0)
        self.ticket.pack(fill="x", pady=(self.px(14), self.px(10)))
        self.ticket.bind("<Configure>", lambda _e: self.draw_ticket())

        self.note = tk.Label(outer, text="", font=self.f_small, fg=MEDIUM, bg=PAGE,
                             justify="left", anchor="w")
        self.note.pack(fill="x")
        self.note.bind("<Configure>", lambda e: self.note.configure(wraplength=max(e.width - 4, 100)))

        form = tk.Frame(outer, bg=PAGE)
        form.pack(fill="x", pady=(self.px(12), 0))
        self.link_var, self.key_var, self.folder_var = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.link_label, self.link_hint, self.link_box, self.link_entry = self._field(form, self.link_var)
        self.key_label, self.key_hint, self.key_box, self.key_entry = self._field(form, self.key_var, secret=True)
        self.key_toggle = self._link(self.key_box, "", self.toggle_key, self.f_small, ACCENT, bg=CARD)
        self.key_toggle.pack(side="right", padx=(0, self.px(10)))
        self._picker(form)
        self.folder_label, self.folder_hint, self.folder_box, self.folder_entry = self._field(form, self.folder_var)
        self.choose_link = self._link(self.folder_box, "", self.choose_folder, self.f_small, ACCENT, bg=CARD)
        self.choose_link.pack(side="right", padx=(0, self.px(10)))

        self.button = tk.Label(outer, text="", font=self.f_button, fg="#FFFFFF", bg=DARK,
                               cursor="hand2", pady=self.px(10))
        self.button.pack(fill="x", pady=(self.px(14), self.px(6)))
        self.button.bind("<Button-1>", lambda _e: self.toggle())
        self.button.bind("<Enter>", lambda _e: self._button_look(hover=True))
        self.button.bind("<Leave>", lambda _e: self._button_look(hover=False))

        self.remember_var = tk.BooleanVar(value=True)
        self.remember = tk.Checkbutton(outer, variable=self.remember_var, font=self.f_small, fg=MEDIUM,
                                       bg=PAGE, activebackground=PAGE, selectcolor=CARD, bd=0,
                                       highlightthickness=0, anchor="w")
        if sys.platform == "win32":
            self.remember.pack(fill="x")

        self.activity_label = tk.Label(outer, text="", font=self.f_label, fg=MEDIUM, bg=PAGE, anchor="w")
        self.activity_label.pack(fill="x", pady=(self.px(12), self.px(4)))
        self.activity = tk.Text(outer, height=5, font=self.f_small, fg=MEDIUM, bg=SAND, bd=0,
                                highlightthickness=0, wrap="word", padx=self.px(10), pady=self.px(8),
                                cursor="arrow")
        self.activity.pack(fill="both", expand=True)
        self.activity.tag_configure("time", foreground=MUTED)
        self.activity.tag_configure("ok", foreground=INK)
        self.activity.tag_configure("skip", foreground=DARK)
        self.activity.tag_configure("wait", foreground=ACCENT)
        self.activity.tag_configure("error", foreground=ERROR)
        self.activity.configure(state="disabled")

    # where in the gallery ---------------------------------------------------------

    def _picker(self, parent) -> None:
        """'Where in the gallery?': a box like the fields that opens a menu of
        the gallery's top level, the folders this key may add to, and
        '+ New folder "Fotobox"'. Filled once link and key are in."""
        self.place_label = tk.Label(parent, text="", font=self.f_label, fg=INK, bg=PAGE, anchor="w")
        self.place_label.pack(fill="x", pady=(self.px(8), self.px(3)))
        self.place_box = tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground=LINE,
                                  highlightcolor=LINE)
        self.place_box.pack(fill="x")
        self.place_value = tk.Label(self.place_box, text="", font=self.f_body, fg=INK, bg=CARD, anchor="w")
        self.place_value.pack(side="left", fill="x", expand=True, padx=self.px(10), ipady=self.px(6))
        size = self.px(10)
        self.place_arrow = tk.Canvas(self.place_box, width=size, height=size, bg=CARD, highlightthickness=0)
        self.place_arrow.create_line(1, size * 0.3, size / 2, size * 0.75, size - 1, size * 0.3,
                                     fill=ACCENT, width=max(1, self.px(1.6)), tags="chevron")
        self.place_arrow.pack(side="right", padx=(0, self.px(12)))
        for widget in (self.place_box, self.place_value, self.place_arrow):
            widget.bind("<Button-1>", lambda _e: self.open_places())
        self.place_hint = tk.Label(parent, text="", font=self.f_small, fg=LIGHT, bg=PAGE, anchor="w",
                                   justify="left")
        self.place_hint.pack(fill="x", pady=(self.px(3), 0))
        self.place_hint.bind("<Configure>", lambda e: self.place_hint.configure(wraplength=max(e.width - 4, 100)))

    def _places_changed(self, *_args) -> None:
        if self.running():
            return
        if self._places_after is not None:
            self.root.after_cancel(self._places_after)
        self._places_after = self.root.after(700, self._load_places)

    def _load_places(self) -> None:
        """Ask the gallery where this key may put pictures, in the background."""
        self._places_after = None
        link, key = self.link_var.get().strip(), self.key_var.get().strip()
        if (link, key) == self.places_for and self.places_status in ("loading", "loaded"):
            return
        self.places, self.places_for, self.places_problem = None, None, None
        if self.choice.get("kind") == "create":
            self.choice = {"kind": "link"}
        self.places_gen += 1
        if not link or not key.startswith("mg_") or len(key) < 12:
            self.places_status = "idle"
            self._show_places()
            return
        try:
            server, token, _ = engine.parse_gallery(link)
        except engine.Stop as problem:
            self.places_status, self.places_problem = "failed", problem
            self._show_places()
            return
        self.places_status, self.places_for = "loading", (link, key)
        self._show_places()
        gen = self.places_gen
        threading.Thread(target=self._fetch_places, args=(gen, server, token, key), daemon=True).start()

    def _fetch_places(self, gen: int, server: str, token: str, key: str) -> None:
        try:
            self.post("places", gen=gen, data=engine.list_folders(server, token, key))
        except engine.Problem as problem:
            self.post("places_failed", gen=gen, problem=problem)
        except Exception as error:  # an odd answer must not kill the window
            self.post("places_failed", gen=gen, problem=engine.Retry("server", status=type(error).__name__))

    def _new_folder_name(self) -> str:
        return self.t("new_folder_name")

    def _has_booth_folder(self) -> bool:
        """A folder for the booth exists already, in either language."""
        wanted = {"fotobox", "photo booth", self._new_folder_name().casefold()}
        return any(f["name"].casefold() in wanted for f in (self.places or {}).get("folders", []))

    def _place_options(self) -> list[dict]:
        if not self.places:
            return []
        options = []
        if self.places.get("root"):
            options.append({"kind": "root", "id": None, "label": self.t("place_root")})
        for folder in self.places.get("folders", []):
            options.append({"kind": "folder", "id": folder["id"], "label": folder["path"]})
        name = self._new_folder_name()
        if self.places.get("can_create_folder") and not self._has_booth_folder():
            options.append({"kind": "create", "id": None, "label": self.t("place_create", name=name)})
        return options

    def _default_choice(self) -> dict:
        """The link's own folder, else what was picked for this gallery
        before, else a folder called Fotobox, else the top level."""
        options = [o for o in self._place_options() if o["kind"] != "create"]
        if not options:
            return {"kind": "link"}
        try:
            _, _, link_folder = engine.parse_gallery(self.link_var.get())
        except engine.Stop:
            link_folder = None
        by_id = {o["id"]: o for o in options if o["kind"] == "folder"}
        if link_folder in by_id:
            return dict(by_id[link_folder])
        if self.choice.get("kind") == "folder" and self.choice.get("id") in by_id:
            return dict(by_id[self.choice["id"]])
        if self.choice.get("kind") == "root" and options[0]["kind"] == "root":
            return dict(options[0])
        for wanted in {"fotobox", "photo booth", self._new_folder_name().casefold()}:
            for option in by_id.values():
                if option["label"].casefold() == wanted:
                    return dict(option)
        return dict(options[0])

    def _show_places(self) -> None:
        status, enabled = self.places_status, not self.running()
        tip = ""
        if status == "loaded":
            text = self.choice.get("label") or self.t("place_none")
            hint, color = self.t("place_found", gallery=self.places.get("gathering", "")), LIGHT
            if self.places.get("can_create_folder") and self.choice.get("kind") == "root" \
                    and not self._has_booth_folder():
                tip = " " + self.t("place_tip", name=self._new_folder_name())
        elif status == "loading":
            text, hint, color = self.t("place_none"), self.t("place_loading"), LIGHT
        elif status == "failed":
            text, hint = self.t("place_none"), self.places_problem.text(self.lang)
            color = ERROR if isinstance(self.places_problem, engine.Stop) else DARK
        else:
            text = self.choice.get("label") if self.choice.get("kind") != "link" else self.t("place_none")
            hint, color = self.t("place_idle"), LIGHT
        clickable = enabled and status == "loaded"
        surface = CARD if enabled else SAND
        self.place_box.configure(bg=surface, cursor="hand2" if clickable else "arrow")
        self.place_value.configure(text=text, bg=surface, fg=INK if enabled and status == "loaded" else LIGHT,
                                   cursor="hand2" if clickable else "arrow")
        self.place_arrow.configure(bg=surface, cursor="hand2" if clickable else "arrow")
        self.place_arrow.itemconfigure("chevron", fill=ACCENT if clickable else MUTED)
        self.place_hint.configure(text=hint + tip, fg=color)

    def open_places(self) -> None:
        if self.running() or self.places_status != "loaded":
            return
        menu = tk.Menu(self.root, tearoff=0, font=self.f_body)
        self._picked = tk.StringVar(value=f"{self.choice.get('kind')}:{self.choice.get('id')}")
        for option in self._place_options():
            if option["kind"] == "create":
                menu.add_separator()
                menu.add_command(label=option["label"], command=lambda o=option: self.pick(o))
            else:
                menu.add_radiobutton(label=option["label"], variable=self._picked,
                                     value=f"{option['kind']}:{option['id']}",
                                     command=lambda o=option: self.pick(o))
        x, y = self.place_box.winfo_rootx(), self.place_box.winfo_rooty() + self.place_box.winfo_height()
        menu.tk_popup(x, y)

    def pick(self, option: dict) -> None:
        self.choice = dict(option)
        self.save(resume=False)
        self._show_places()

    def _link(self, parent, text, command, font, color, bg=PAGE) -> tk.Label:
        link = tk.Label(parent, text=text, font=font, fg=color, bg=bg, cursor="hand2")
        link.bind("<Button-1>", lambda _e: command())
        return link

    def _field(self, parent, var, secret=False):
        label = tk.Label(parent, text="", font=self.f_label, fg=INK, bg=PAGE, anchor="w")
        label.pack(fill="x", pady=(self.px(8), self.px(3)))
        box = tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground=LINE,
                       highlightcolor=LINE)
        box.pack(fill="x")
        entry = tk.Entry(box, textvariable=var, font=self.f_body, fg=INK, bg=CARD, bd=0,
                         relief="flat", insertbackground=INK, disabledbackground=SAND,
                         disabledforeground=LIGHT, show="•" if secret else "")
        entry.pack(side="left", fill="x", expand=True, padx=self.px(10), ipady=self.px(6))
        entry.bind("<FocusIn>", lambda _e: box.configure(highlightbackground=ACCENT))
        entry.bind("<FocusOut>", lambda _e: box.configure(highlightbackground=LINE))
        entry.bind("<Button-3>", lambda e: self._paste_menu(e, entry))
        hint = tk.Label(parent, text="", font=self.f_small, fg=LIGHT, bg=PAGE, anchor="w", justify="left")
        hint.pack(fill="x", pady=(self.px(3), 0))
        hint.bind("<Configure>", lambda e: hint.configure(wraplength=max(e.width - 4, 100)))
        return label, hint, box, entry

    def _paste_menu(self, event, entry: tk.Entry) -> None:
        if str(entry["state"]) == "disabled":
            return
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label=self.t("paste"), command=lambda: entry.event_generate("<<Paste>>"))
        menu.tk_popup(event.x_root, event.y_root)

    # words -------------------------------------------------------------------

    def set_language(self, lang: str) -> None:
        self.lang = lang
        self.apply_language()
        self.save(resume=self.running())
        if self.help_window is not None:
            self._close_help()
            self.open_help()

    def apply_language(self) -> None:
        for code, link in self.lang_links.items():
            link.configure(fg=INK if code == self.lang else MUTED)
        self.help_link.configure(text=self.t("help"))
        self.link_label.configure(text=self.t("link"))
        self.link_hint.configure(text=self.t("link_hint"))
        self.key_label.configure(text=self.t("key"))
        self.key_hint.configure(text=self.t("key_hint"))
        self.key_toggle.configure(text=self.t("show") if self.key_entry["show"] else self.t("hide"))
        self.folder_label.configure(text=self.t("folder"))
        self.folder_hint.configure(text=self.t("folder_hint"))
        self.place_label.configure(text=self.t("place"))
        self._show_places()
        self.choose_link.configure(text=self.t("choose"))
        self.remember.configure(text=" " + self.t("remember"))
        self.activity_label.configure(text=self.t("activity"))
        self._button_look()
        self._show_note()
        self.draw_ticket()

    def _show_note(self) -> None:
        text = self.t(self.note_key) if self.note_key else self.note_text
        color = {"info": MEDIUM, "warn": DARK, "error": ERROR}[self.note_kind]
        self.note.configure(text=text, fg=color)

    def set_note(self, kind: str = "info", key: Optional[str] = None, text: str = "") -> None:
        self.note_kind, self.note_key, self.note_text = kind, key, text
        self._show_note()

    # the ticket ---------------------------------------------------------------

    def _rounded(self, x1, y1, x2, y2, r, **kw):
        points = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
                  x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        return self.ticket.create_polygon(points, smooth=True, **kw)

    def draw_ticket(self) -> None:
        c, p = self.ticket, self.px
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        if w < 50:
            return
        perforation = p(108)
        self._rounded(1, 1, w - 1, h - 1, p(16), fill=LINE, outline="")
        self._rounded(2, 2, w - 2, h - 2, p(15), fill=CARD, outline="")
        for x in (0, w):  # the notches a torn-off stub leaves
            c.create_oval(x - p(10), perforation - p(10), x + p(10), perforation + p(10),
                          fill=PAGE, outline=LINE)
        c.create_line(p(18), perforation, w - p(18), perforation, fill=LINE, dash=(p(4), p(4)))

        self.dot_at = (p(26), p(30))
        c.create_oval(0, 0, 0, 0, fill="", outline="", tags="halo")
        c.create_oval(0, 0, 0, 0, fill="", outline="", tags="dot")
        c.create_text(p(42), p(30), text=self.t(self.state), anchor="w", font=self.f_state,
                      fill=MEDIUM)

        if self.place:
            place, place_color = self.place, INK
        else:
            placeholder = {"checking": "connecting", "waiting": "connecting",
                           "problem": "not_connected"}.get(self.state, "not_started")
            place, place_color = self.t(placeholder), MUTED
        c.create_text(p(22), p(62), text=self._fit(place, self.f_place, w - p(44)),
                      anchor="w", font=self.f_place, fill=place_color)
        if self.account:
            c.create_text(p(22), p(87), text=self._fit(self.t("as_account", account=self.account),
                                                       self.f_small, w - p(44)),
                          anchor="w", font=self.f_small, fill=LIGHT)

        number = "–" if self.total is None else str(self.total)
        count_color = ACCENT if self.state in ("running", "waiting", "checking") else MUTED
        c.create_text(p(22), p(144), text=number, anchor="w", font=self.f_count, fill=count_color)
        right = p(22) + tkfont.Font(font=self.f_count).measure(number) + p(14)
        c.create_text(right, p(133), text=self.t("count_label_one" if self.total == 1 else "count_label"),
                      anchor="w",
                      font=self.f_strong, fill=INK)
        if self.last_at:
            detail = self.t("last", time=self.last_at)
        elif self.total == 0 and self.state in ("running", "waiting"):
            detail = self.t("first_photo")
        elif self.started_at and self.state in ("running", "waiting"):
            detail = self.t("since", time=self.started_at)
        else:
            detail = ""
        c.create_text(right, p(155), text=detail, anchor="w", font=self.f_small, fill=LIGHT)
        self._dot()

    def _fit(self, text: str, font, width: int) -> str:
        measure = tkfont.Font(font=font).measure
        if measure(text) <= width:
            return text
        while text and measure(text + "…") > width:
            text = text[:-1]
        return text + "…"

    def _dot(self) -> None:
        """The breathing dot: alive at a glance from across the room."""
        base = {"running": PRIMARY, "checking": ACCENT, "waiting": SECONDARY,
                "problem": ERROR}.get(self.state, MUTED)
        x, y = getattr(self, "dot_at", (0, 0))
        r = self.px(5)
        if self.state in ("running", "checking", "waiting"):
            speed = {"running": 1.0, "checking": 2.4, "waiting": 0.55}[self.state]
            wave = (math.sin(self.phase * speed) + 1) / 2
            halo = r + self.px(3) + wave * self.px(4)
            self.ticket.coords("halo", x - halo, y - halo, x + halo, y + halo)
            self.ticket.itemconfigure("halo", fill=mix(base, CARD, 0.55 + 0.35 * wave))
        else:
            self.ticket.coords("halo", 0, 0, 0, 0)
        self.ticket.coords("dot", x - r, y - r, x + r, y + r)
        self.ticket.itemconfigure("dot", fill=base)

    def breathe(self) -> None:
        self.phase += 0.12
        self._dot()
        self.root.after(40, self.breathe)

    # the button and the fields ---------------------------------------------------

    def running(self) -> bool:
        return self.worker is not None and self.worker.is_alive()

    def _button_look(self, hover: bool = False) -> None:
        if self.running():
            self.button.configure(text=self.t("stop"), fg=DARK, bg=mix(SAND, LINE, 0.6 if hover else 0))
        else:
            self.button.configure(text=self.t("start"), fg="#FFFFFF", bg=PRESSED if hover else DARK)

    def _fields(self, enabled: bool) -> None:
        state = "normal" if enabled else "disabled"
        surface = CARD if enabled else SAND
        for entry in (self.link_entry, self.key_entry, self.folder_entry):
            entry.configure(state=state)
        for box in (self.link_box, self.key_box, self.folder_box):
            box.configure(bg=surface)
        for link in (self.choose_link, self.key_toggle):
            link.configure(fg=ACCENT if enabled else MUTED, bg=surface,
                           cursor="hand2" if enabled else "arrow")
        self.remember.configure(state=state)
        self._show_places()

    def toggle_key(self) -> None:
        if str(self.key_entry["state"]) == "disabled":
            return
        self.key_entry.configure(show="" if self.key_entry["show"] else "•")
        self.apply_language()

    def choose_folder(self) -> None:
        if self.running():
            return
        chosen = filedialog.askdirectory(parent=self.root, initialdir=self.folder_var.get() or None,
                                         title=self.t("folder"))
        if chosen:
            self.folder_var.set(str(Path(chosen)))

    # starting and stopping ---------------------------------------------------------

    def toggle(self, ask: bool = True) -> None:
        """Start or stop. `ask`: a person pressed Start, so the question about
        pictures already in the folder may be put; an automatic resume never
        asks (and a resume is never a first start anyway)."""
        if self.running():
            self.stop_flag.set()
            self.button.configure(text="…")
            self.save(resume=False)  # stopped on purpose: stays stopped
            return
        link, key, folder = self.link_var.get().strip(), self.key_var.get().strip(), self.folder_var.get().strip()
        for value, missing in ((link, "missing_link"), (key, "missing_key"), (folder, "missing_folder")):
            if not value:
                self.set_note("error", missing)
                return
        kind, create_name = self.choice.get("kind"), None
        if kind == "folder":
            gallery_folder = self.choice.get("id")
        elif kind in ("root", "create"):
            gallery_folder = None
            create_name = self._new_folder_name() if kind == "create" else None
        else:
            gallery_folder = engine.FROM_LINK  # the list never loaded: trust the link
        try:
            uploader = engine.Uploader(Path(folder), link, key, self.post, gallery_folder=gallery_folder)
        except engine.Stop as problem:
            self.set_state("problem")
            self.set_note("error", text=problem.text(self.lang))
            return
        if ask and uploader.is_first_start():
            existing = len(engine.pictures(uploader.folder))
            if existing:
                answer = self._ask_existing(existing)
                if answer is None:
                    return  # cancelled: nothing decided, nothing started
                uploader.include_existing = answer
        self.save(resume=True)
        self.place, self.account, self.total, self.last_at = "", "", None, ""
        self.started_at = time.strftime("%H:%M")
        self.stop_flag = threading.Event()
        # What lies in the folder is decided now, at Start, before creating a
        # gallery folder or the check can wait on the network.
        uploader.first_start()
        self.worker = threading.Thread(target=self._work, args=(uploader, self.stop_flag, create_name),
                                       daemon=True)
        self.worker.start()
        engine.keep_awake(True)
        self._fields(False)
        self.log("ok", self.t("log_started"))
        write_log(f"started, folder {folder}")
        self.set_note("info", None, "")
        self.set_state("checking")
        self._button_look()

    def _ask_existing(self, n: int) -> Optional[bool]:
        """The first Start for this gallery found pictures in the folder:
        this party's, or an earlier one's? True = upload them too, False =
        only new ones (the default: Enter), None = cancel (Escape, closing).

        A window of our own, not messagebox: Windows labels a message box's
        buttons in its own language, so a German question on an English
        Windows read "Ja: ... / Nein: ..." above Yes/No buttons."""
        answer: dict = {"value": None}
        win = tk.Toplevel(self.root, bg=PAGE)
        win.title(self.t("existing_title"))
        win.transient(self.root)
        win.resizable(False, False)
        self._question = win

        def close(value):
            answer["value"] = value
            win.destroy()
        self._answer_question = close
        body = tk.Frame(win, bg=PAGE)
        body.pack(fill="both", expand=True, padx=self.px(24), pady=self.px(20))
        head = self.t("existing_head_one" if n == 1 else "existing_head", n=n)
        tk.Label(body, text=head, font=self.f_place, fg=INK, bg=PAGE, anchor="w",
                 justify="left").pack(fill="x")
        tk.Label(body, text=self.t("existing_body"), font=self.f_small, fg=MEDIUM, bg=PAGE, anchor="w",
                 justify="left", wraplength=self.px(360)).pack(fill="x", pady=(self.px(6), self.px(16)))

        def button(text, sub, primary, value):
            frame = tk.Frame(body, bg=DARK if primary else CARD, highlightthickness=0 if primary else 1,
                             highlightbackground=LINE, cursor="hand2")
            frame.pack(fill="x", pady=(0, self.px(8)))
            title = tk.Label(frame, text=text, font=self.f_button, fg="#FFFFFF" if primary else DARK,
                             bg=frame["bg"], anchor="w", cursor="hand2")
            title.pack(fill="x", padx=self.px(14), pady=(self.px(9), self.px(0 if sub else 9)))
            parts = [frame, title]
            if sub:
                line = tk.Label(frame, text=sub, font=self.f_small, fg=mix("#FFFFFF", DARK, 0.25) if primary
                                else LIGHT, bg=frame["bg"], anchor="w", cursor="hand2")
                line.pack(fill="x", padx=self.px(14), pady=(0, self.px(9)))
                parts.append(line)
            for part in parts:
                part.bind("<Button-1>", lambda _e: close(value))

        button(self.t("existing_only_new"), self.t("existing_only_new_sub"), True, False)
        button(self.t("existing_all_one" if n == 1 else "existing_all", n=n), "", False, True)
        self._link(body, self.t("existing_cancel"), lambda: close(None), self.f_small, LIGHT).pack(
            anchor="e", pady=(self.px(4), 0))
        win.bind("<Return>", lambda _e: close(False))
        win.bind("<Escape>", lambda _e: close(None))
        win.protocol("WM_DELETE_WINDOW", lambda: close(None))
        win.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - win.winfo_width()) // 2
        y = self.root.winfo_rooty() + self.px(120)
        win.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        win.grab_set()
        win.focus_set()
        self.root.wait_window(win)
        self._question = None
        return answer["value"]

    def _work(self, uploader: engine.Uploader, stop: threading.Event,
              create_name: Optional[str] = None) -> None:
        try:
            if create_name:
                created = self._create_folder(uploader, stop, create_name)
                if created is None:
                    return
                uploader.folder_id = created["id"]
            uploader.run(stop)
        except Exception as error:  # never die silently mid-party
            self.post("crashed", error=f"{type(error).__name__}: {error}")
        finally:
            self.post("finished")

    def _create_folder(self, uploader: engine.Uploader, stop: threading.Event,
                       name: str) -> Optional[dict]:
        """'+ New folder "Fotobox"', made on Start (worker thread), retried
        while there is no connection. Once made, the window keeps its id, so
        a restart never makes a second one."""
        backoff = engine.RETRY_MIN
        while not stop.is_set():
            try:
                created = engine.create_folder(uploader.server, uploader.token, uploader.api_key, name)
            except engine.Retry as delay:
                wait = delay.wait if delay.wait is not None else backoff
                backoff = min(backoff * 2, engine.RETRY_MAX)
                self.post("waiting", name=None, problem=delay, seconds=int(wait))
                stop.wait(wait)
                continue
            except engine.Stop as problem:
                self.post("stopped", problem=problem)
                return None
            self.post("folder_created", folder=created)
            return created
        self.post("stopped", problem=None)
        return None

    def post(self, kind: str, **data) -> None:
        """Called on the worker thread; the window reads it in pump()."""
        self.events.put((kind, data))

    def pump(self) -> None:
        try:
            while True:
                kind, data = self.events.get_nowait()
                self.handle(kind, data)
        except queue.Empty:
            pass
        self.root.after(100, self.pump)

    def set_state(self, state: str) -> None:
        self.state = state
        self.draw_ticket()

    def handle(self, kind: str, e: dict) -> None:
        if kind == "checking":
            self.set_state("checking")
        elif kind == "connected":
            self.place = e["gathering"] + (f" › {e['folder']}" if e["folder"] else "")
            self.account = e["account"]
            self.log("ok", engine.say_text(self.lang, "connected", place=self.place, account=self.account))
            write_log("connected")
            if e["storage_full"]:
                self.set_note("warn", text=engine.say_text(self.lang, "gallery_full"))
            else:
                self.set_note("info", "note_running")
            self.set_state("running")
        elif kind == "baseline":
            self.log("ok", engine.baseline_text(self.lang, e["n"], e["included"]))
        elif kind == "watching":
            self.total = e["total"]
            self.draw_ticket()
        elif kind == "uploaded":
            self.total, self.last_at = e["total"], time.strftime("%H:%M")
            self.log("ok", engine.say_text(self.lang, "uploaded", name=e["name"]))
            write_log(f"uploaded {e['name']}")
            if self.state != "running" or self.note_kind != "info":
                self.set_note("info", "note_running")
            self.set_state("running")
        elif kind == "skipped":
            text = engine.say_text(self.lang, "skipped", name=e["name"], reason=e["problem"].text(self.lang))
            self.log("skip", text)
            write_log(f"skipped {e['name']}: {e['problem'].code}")
        elif kind == "waiting":
            reason = e["problem"].text(self.lang)
            text = engine.say_text(self.lang, "waiting", reason=reason, seconds=e["seconds"])
            self.log("wait", (f"{e['name']}: " if e["name"] else "") + text)
            write_log(f"waiting: {e['problem'].code}")
            self.set_note("warn", text=text)
            self.set_state("waiting")
        elif kind == "stopped":
            if e["problem"] is not None:
                text = e["problem"].text(self.lang)
                self.log("error", text)
                write_log(f"stopped: {e['problem'].code}")
                self.set_note("error", text=text)
                self.set_state("problem")
                self.save(resume=False)  # needs a person: never retried on open
            else:
                self.log("ok", self.t("log_stopped"))
                write_log("stopped")
                self.set_note("info", "note_stopped")
                self.set_state("stopped")
        elif kind == "places":
            if e["gen"] != self.places_gen:
                return  # an answer for a link or key that has changed since
            self.places, self.places_status = e["data"], "loaded"
            if not self.running() or self.choice.get("kind") == "link":
                self.choice = self._default_choice()
            self._show_places()
        elif kind == "places_failed":
            if e["gen"] != self.places_gen:
                return
            self.places_status, self.places_problem = "failed", e["problem"]
            self._show_places()
        elif kind == "folder_created":
            folder = e["folder"]
            if self.places is not None:
                self.places.setdefault("folders", []).append(folder)
            self.choice = {"kind": "folder", "id": folder["id"], "label": folder.get("path") or folder["name"]}
            self.log("ok", self.t("log_created", name=folder["name"]))
            write_log("created a gallery folder")
            self.save(resume=True)
            self._show_places()
        elif kind == "crashed":
            text = self.t("crashed", error=e["error"], mail=HELP_MAIL)
            self.log("error", text)
            write_log(f"crashed: {e['error']}")
            self.set_note("error", text=text)
            self.set_state("problem")
        elif kind == "finished":
            engine.keep_awake(False)
            self.worker = None
            self._fields(True)
            self._button_look()
            if self.state in ("running", "checking", "waiting"):
                self.set_state("stopped")

    def log(self, tag: str, text: str) -> None:
        self.activity.configure(state="normal")
        self.activity.insert("1.0", f"{text}\n", tag)
        self.activity.insert("1.0", time.strftime("%H:%M  "), "time")
        lines = int(self.activity.index("end-1c").split(".")[0])
        if lines > 200:
            self.activity.delete("200.0", "end")
        self.activity.configure(state="disabled")

    def quit(self) -> None:
        if self.running():
            if not messagebox.askyesno(self.t("quit_title"), self.t("quit_body"), parent=self.root,
                                       icon="warning", default="no"):
                return
            self.stop_flag.set()
            self.worker.join(timeout=3)
            engine.keep_awake(False)
        self.save(resume=False)  # closed on purpose
        self.root.destroy()

    # help ------------------------------------------------------------------------

    def open_help(self) -> None:
        if self.help_window is not None:
            self.help_window.lift()
            return
        win = tk.Toplevel(self.root, bg=PAGE)
        win.title(f"{APP_NAME} · {self.t('help')}")
        win.minsize(self.px(420), self.px(300))
        win.protocol("WM_DELETE_WINDOW", self._close_help)
        self.help_window = win
        body = tk.Frame(win, bg=PAGE)
        body.pack(fill="both", expand=True, padx=self.px(22), pady=self.px(18))
        wrap = self.px(400)
        tk.Label(body, text=self.t("help_title"), font=self.f_place, fg=INK, bg=PAGE,
                 anchor="w").pack(fill="x", pady=(0, self.px(10)))
        for number, (title, text) in enumerate(UI[self.lang]["help_steps"], 1):
            row = tk.Frame(body, bg=PAGE)
            row.pack(fill="x", pady=self.px(5))
            badge = tk.Canvas(row, width=self.px(26), height=self.px(26), bg=PAGE, highlightthickness=0)
            badge.create_oval(1, 1, self.px(25), self.px(25), fill=SAND, outline=LINE)
            badge.create_text(self.px(13), self.px(13), text=str(number), font=self.f_strong, fill=ACCENT)
            badge.pack(side="left", anchor="n", padx=(0, self.px(10)))
            words = tk.Frame(row, bg=PAGE)
            words.pack(side="left", fill="x", expand=True)
            tk.Label(words, text=title, font=self.f_strong, fg=INK, bg=PAGE, anchor="w",
                     justify="left").pack(fill="x")
            tk.Label(words, text=text, font=self.f_small, fg=MEDIUM, bg=PAGE, anchor="w",
                     justify="left", wraplength=wrap - self.px(36)).pack(fill="x")
        tk.Label(body, text=self.t("help_good_to_know"), font=self.f_strong, fg=INK, bg=PAGE,
                 anchor="w").pack(fill="x", pady=(self.px(12), self.px(4)))
        for note in UI[self.lang]["help_notes"]:
            tk.Label(body, text="•  " + note, font=self.f_small, fg=MEDIUM, bg=PAGE, anchor="w",
                     justify="left", wraplength=wrap).pack(fill="x", pady=self.px(1))
        actions = tk.Frame(body, bg=PAGE)
        actions.pack(fill="x", pady=(self.px(16), 0))
        self._link(actions, self.t("open_profile"), lambda: webbrowser.open(PROFILE_URL),
                   self.f_strong, ACCENT).pack(side="left")
        self._link(actions, self.t("write_us"),
                   lambda: webbrowser.open(f"mailto:{HELP_MAIL}?subject=Fotobox"),
                   self.f_strong, ACCENT).pack(side="left", padx=self.px(18))
        tk.Label(body, text=f"Version {engine.VERSION}", font=self.f_small, fg=MUTED, bg=PAGE,
                 anchor="e").pack(fill="x", pady=(self.px(12), 0))

    def _close_help(self) -> None:
        if self.help_window is not None:
            self.help_window.destroy()
        self.help_window = None


def main() -> None:
    if not prepare_windows():
        root = tk.Tk()
        root.withdraw()
        lang = load_settings().get("lang") or engine.system_language()
        messagebox.showinfo(APP_NAME, UI[lang]["already_running"])
        return
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
