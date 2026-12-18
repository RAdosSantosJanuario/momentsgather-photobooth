"""Tests for the uploader's own logic (no server, no network).

    python -m pytest tools/photobooth -q
"""

import threading
import time

import pytest

import photobooth_upload as pb


@pytest.mark.parametrize("link, expected", [
    ("https://momentsgather.com/g/AbC_-1", ("https://momentsgather.com", "AbC_-1", None)),
    ("https://momentsgather.com/g/AbC/?folder=12", ("https://momentsgather.com", "AbC", 12)),
    ("  momentsgather.com/g/AbC?folder=3#top ", ("https://momentsgather.com", "AbC", 3)),
    ("http://127.0.0.1:8000/g/tok", ("http://127.0.0.1:8000", "tok", None)),
    ("https://momentsgather.com/g/anna-und-ben", ("https://momentsgather.com", "anna-und-ben", None)),
])
def test_gallery_links_as_people_paste_them(link, expected):
    assert pb.parse_gallery(link) == expected


@pytest.mark.parametrize("link", [
    "momentsgather.com/gallery", "https://momentsgather.com/e/AbC", "", "ftp://x/g/AbC",
])
def test_anything_else_is_not_a_gallery_link(link):
    with pytest.raises(pb.Stop) as caught:
        pb.parse_gallery(link)
    assert caught.value.code == "bad_link"


@pytest.mark.parametrize("status, detail, kind, code", [
    (401, "Invalid API key", pb.Stop, "key_refused"),
    (403, "Access denied. You must be a member of gathering 'X' to upload images.", pb.Stop, "not_member"),
    (403, "folder_contribution_denied", pb.Stop, "folder_denied"),
    (403, "gallery_contribution_denied", pb.Stop, "gallery_denied"),
    (404, "Folder not found", pb.Stop, "folder_not_found"),
    (404, "Gathering not found", pb.Stop, "not_found"),
    (413, "storage_full", pb.Retry, "full"),
    (413, "File too large. Maximum size for images is 100MB. Your file is 120MB.", pb.Reject, "too_large"),
    (400, "File content mismatch: 'a.jpg' is not a real .jpg file (its content reads as text/plain).",
     pb.Reject, "not_a_picture"),
    (400, "Video uploads are not allowed for this gathering", pb.Reject, "videos_off"),
    (400, "File type '.tif' is not allowed. Allowed types: .jpg", pb.Reject, "type_not_allowed"),
    (422, "", pb.Reject, "refused"),
    (429, "", pb.Retry, "busy"),
    (502, "", pb.Retry, "server"),
])
def test_every_refusal_has_a_name_people_can_read(status, detail, kind, code):
    problem = pb._refusal(status, detail, {})
    assert isinstance(problem, kind) and problem.code == code
    for lang in ("de", "en"):
        assert problem.text(lang)


def test_a_folder_picked_in_the_window_wins_over_the_links(tmp_path):
    link = "https://momentsgather.com/g/tok?folder=4"
    by_link = pb.Uploader(tmp_path, link, "mg_x", lambda *a, **k: None)
    picked = pb.Uploader(tmp_path, link, "mg_x", lambda *a, **k: None, gallery_folder=9)
    top = pb.Uploader(tmp_path, link, "mg_x", lambda *a, **k: None, gallery_folder=None)

    assert (by_link.folder_id, picked.folder_id, top.folder_id) == (4, 9, None)


def test_hosts_keeping_folders_to_themselves_is_named():
    problem = pb._refusal(403, "Only owners can create folders in this gathering", {})
    assert problem.code == "create_denied"


def test_the_folder_is_read_at_start_even_when_a_step_before_the_check_waits(booth, monkeypatch):
    """The window creates a gallery folder before run(), and that may wait on
    the network. first_start() at Start keeps a picture taken meanwhile."""
    events = []
    monkeypatch.setattr(pb, "check", lambda *_: {"gathering": "G", "folder": "Fotobox",
                                                 "account": "A", "storage_full": False})
    sent = []
    monkeypatch.setattr(pb, "upload", lambda *a: sent.append(a[4]))
    uploader = pb.Uploader(booth, "https://momentsgather.com/g/tok", "mg_test",
                           lambda kind, **e: events.append(kind), interval=0.5)
    assert uploader.is_first_start()

    uploader.first_start()                                # Start pressed
    (booth / "IMG_WHILE_OFFLINE.jpg").write_bytes(b"x")  # the folder is still being made
    stop = threading.Event()
    worker = threading.Thread(target=uploader.run, args=(stop,))
    worker.start()
    time.sleep(1.5)
    stop.set()
    worker.join(5)

    assert sent == ["IMG_WHILE_OFFLINE.jpg"]
    assert not uploader.is_first_start()


def test_pictures_already_there_go_up_when_asked(booth, monkeypatch):
    found = {"gathering": "G", "folder": None, "account": "A", "storage_full": False}
    sent = []
    monkeypatch.setattr(pb, "check", lambda *_: found)
    monkeypatch.setattr(pb, "upload", lambda *a: sent.append(a[4]))
    events = []
    uploader = pb.Uploader(booth, "https://momentsgather.com/g/tok", "mg_test",
                           lambda kind, **e: events.append((kind, e)), include_existing=True)

    assert uploader.run(once=True) == 0
    assert sent == ["LAST_WEDDING.jpg"]
    assert ("baseline", {"n": 1, "included": True}) in events


def test_both_languages_say_everything():
    assert set(pb.TEXTS["de"]) == set(pb.TEXTS["en"])


@pytest.fixture
def booth(tmp_path, monkeypatch):
    monkeypatch.setattr(pb, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(pb, "SETTLE_SECONDS", 0.0)
    folder = tmp_path / "Bilder"
    folder.mkdir()
    (folder / "LAST_WEDDING.jpg").write_bytes(b"old")
    return folder


def _run(booth, monkeypatch, check, upload, seconds=1.5):
    events, sent = [], []
    monkeypatch.setattr(pb, "check", check)
    monkeypatch.setattr(pb, "upload", lambda *a: (upload(a[4]), sent.append(a[4])))
    uploader = pb.Uploader(booth, "https://momentsgather.com/g/tok", "mg_test",
                           lambda kind, **e: events.append((kind, e)), interval=0.5)
    stop = threading.Event()
    worker = threading.Thread(target=uploader.run, args=(stop,))
    worker.start()
    time.sleep(0.2)
    (booth / "IMG_1.jpg").write_bytes(b"new picture")
    time.sleep(seconds)
    stop.set()
    worker.join(5)
    return events, sent


def test_a_wrong_key_stops_at_setup_before_any_picture(booth, monkeypatch):
    def refuse(*_):
        raise pb.Stop("key_refused")
    events, sent = _run(booth, monkeypatch, refuse, lambda name: None, seconds=0.3)

    assert [kind for kind, _ in events] == ["baseline", "checking", "stopped"]
    assert events[-1][1]["problem"].code == "key_refused"
    assert sent == []


def test_after_the_check_only_new_pictures_go_up(booth, monkeypatch):
    found = {"gathering": "Anna & Ben", "folder": "Fotobox", "account": "PRADO", "storage_full": False}
    events, sent = _run(booth, monkeypatch, lambda *_: found, lambda name: None)

    kinds = [kind for kind, _ in events]
    assert kinds[:4] == ["baseline", "checking", "connected", "watching"]
    assert sent == ["IMG_1.jpg"]
    assert ("uploaded", {"name": "IMG_1.jpg", "sent": 1, "total": 1}) in events


def test_no_connection_at_setup_waits_and_carries_on(booth, monkeypatch):
    calls = []

    def flaky(*_):
        calls.append(1)
        if len(calls) == 1:
            raise pb.Retry("offline", 0.2)
        return {"gathering": "G", "folder": None, "account": "A", "storage_full": False}

    events, sent = _run(booth, monkeypatch, flaky, lambda name: None)

    assert events[2][0] == "waiting" and events[2][1]["problem"].code == "offline"
    assert "connected" in [kind for kind, _ in events]
    # Taken while it waited for the connection: the party's, so it goes up.
    assert sent == ["IMG_1.jpg"]


def test_pictures_from_a_long_wait_at_setup_still_go_up(booth, monkeypatch):
    """The bug the test above caught: the folder used to be read only once
    the check passed, so every picture taken while the venue's internet was
    down at setup counted as an earlier wedding's and never went up."""
    calls = []

    def offline_for_a_while(*_):
        calls.append(1)
        if len(calls) < 3:
            raise pb.Retry("offline", 0.4)
        return {"gathering": "G", "folder": None, "account": "A", "storage_full": False}

    events, sent = _run(booth, monkeypatch, offline_for_a_while, lambda name: None, seconds=2.5)

    assert sent == ["IMG_1.jpg"]
