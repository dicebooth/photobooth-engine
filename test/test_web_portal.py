import json
import threading
import urllib.error
import urllib.request

import pytest
from PIL import Image

import photobooth.web.session as session_module
from photobooth.web.server import start_portal_server
from photobooth.web.session import WebSession, PHASE_APPROVAL, PHASE_COPIES
from photobooth.web.web_user_interface import WebUserInterface

TOKEN = "firebase-test-id-token"


def fake_verifier(token: str):
    if token == TOKEN:
        return {"uid": "user-1", "email": "operator@example.com"}
    return None


class FakeBackend:
    def __init__(self):
        self.events = [
            {"id": "ev-1", "name": "DevFest Bari", "slug": "devfest-bari", "city": "Bari"},
            {"id": "ev-2", "name": "Cloud Day", "slug": "cloud-day", "city": "Roma"},
        ]
        self.last_token = None
        self.client = type("C", (), {"firebase_api_key": "fake-key", "firebase_auth_emulator_host": "localhost:9099"})()

    def verify_token(self, token: str):
        return fake_verifier(token)

    def set_id_token(self, token: str, user_email=None, user_uid=None):
        self.last_token = token

    def get_events(self, id_token=None):
        return self.events


class FakeSettings:
    def get_min_num_photos(self):
        return 1

    def get_max_num_photos(self):
        return 10

    def get_warn_num_photos(self):
        return 5

    def get_event_name(self):
        return "Test"


@pytest.fixture
def session(tmp_path, monkeypatch):
    monkeypatch.setattr(session_module, "Settings", FakeSettings)
    Image.new("RGB", (40, 30), "red").save(tmp_path / "Test_0001_01.jpg")
    return WebSession(str(tmp_path))


@pytest.fixture
def server(session):
    backend = FakeBackend()
    srv = start_portal_server(session, "127.0.0.1", 0, backend=backend, token_verifier=fake_verifier)
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def call(url, body=None, token=TOKEN):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                 headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=5) as res:
            return res.status, res.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_answers_are_accepted_only_when_requested(session):
    assert not session.submit(PHASE_APPROVAL, True)

    session.set_phase(PHASE_APPROVAL)
    assert session.submit(PHASE_APPROVAL, True)
    # a second tap (or a second phone) must not leak an answer into the next request
    assert not session.submit(PHASE_APPROVAL, False)
    assert session.wait_response() is True


def test_web_interface_flow(session):
    ui = WebUserInterface(session, ["frame"])
    results = []
    engine = threading.Thread(target=lambda: results.extend([ui.show_preview_image(Image.new("RGB", (10, 10))),
                                                             ui.choose_times_to_print()]))
    engine.start()

    for kind, value in ((PHASE_APPROVAL, True), (PHASE_COPIES, 3)):
        state = session.wait_for_change(-1, 1)
        while state["phase"] != kind:
            state = session.wait_for_change(state["version"], 1)
        assert session.submit(kind, value)

    engine.join(timeout=5)
    assert results == [True, 3]


def test_api_requires_token(server):
    assert call(f"{server}/api/state", token="wrong")[0] == 401
    status, body = call(f"{server}/api/state")
    assert status == 200
    assert json.loads(body)["copies"] == {"min": 1, "max": 10, "warn": 5}


def test_api_validates_answers(server, session):
    assert call(f"{server}/api/approval", {"accepted": True})[0] == 409
    session.set_phase(PHASE_COPIES)
    assert call(f"{server}/api/copies", {"copies": 11})[0] == 400
    assert call(f"{server}/api/copies", {"copies": True})[0] == 400
    assert call(f"{server}/api/copies", {"copies": 2})[0] == 200
    assert session.wait_response() == 2


def test_gallery(server):
    status, body = call(f"{server}/api/gallery")
    photos = json.loads(body)["photos"]
    assert [p["name"] for p in photos] == ["Test_0001_01.jpg"]
    assert call(f"{server}/api/gallery/Test_0001_01.jpg?thumb=1")[0] == 200
    assert call(f"{server}/api/gallery/..%2Fsecret.jpg")[0] == 404


def test_https_portal(session, tmp_path):
    import ssl
    from photobooth.web.certificate import ensure_certificate

    cert_files = ensure_certificate(["192.168.1.10"], str(tmp_path / "cert"))
    # the certificate is reused, so phones that accepted it are not asked again
    assert ensure_certificate([], str(tmp_path / "cert")) == cert_files

    srv = start_portal_server(session, "127.0.0.1", 0, cert_files=cert_files, token_verifier=fake_verifier)
    try:
        ctx = ssl.create_default_context(cafile=cert_files[0])
        req = urllib.request.Request(f"https://localhost:{srv.server_address[1]}/api/state",
                                     headers={"Authorization": f"Bearer {TOKEN}"})
        with urllib.request.urlopen(req, timeout=5, context=ctx) as res:
            assert res.status == 200
    finally:
        srv.shutdown()


def test_https_client_disconnect_is_silent(session, tmp_path, capsys):
    import socket
    import ssl
    import time
    from photobooth.web.certificate import ensure_certificate

    srv = start_portal_server(session, "127.0.0.1", 0,
                              cert_files=ensure_certificate([], str(tmp_path / "cert")),
                              token_verifier=fake_verifier)
    try:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        # a phone dropping the connection without TLS close_notify while the server answers
        tls = ctx.wrap_socket(socket.create_connection(srv.server_address))
        tls.send(b"GET /api/state HTTP/1.1\r\nHost: x\r\n\r\n")
        socket.socket(fileno=tls.detach()).close()
        time.sleep(0.5)
    finally:
        srv.shutdown()
    assert "Traceback" not in capsys.readouterr().err


def test_back_from_copies(server, session):
    assert call(f"{server}/api/back", {})[0] == 409
    session.set_phase(PHASE_COPIES)
    assert call(f"{server}/api/back", {})[0] == 200
    assert session.wait_response() is None


def test_reprint(server, session):
    requests = []
    session.set_reprint_handler(lambda name, copies: requests.append((name, copies)) or 1)

    assert call(f"{server}/api/reprint", {"name": "Test_0001_01.jpg", "copies": 11})[0] == 400
    assert call(f"{server}/api/reprint", {"name": "missing.jpg", "copies": 1})[0] == 404

    status, body = call(f"{server}/api/reprint", {"name": "Test_0001_01.jpg", "copies": 2})
    assert status == 200 and json.loads(body) == {"ok": True, "pending": 1}
    assert requests == [("Test_0001_01.jpg", 2)]


def test_already_framed_photos_are_printed_as_they_are(tmp_path):
    from photobooth.core.photo_edit_manager import Tailor

    framed = tmp_path / "framed.jpg"
    Image.new("RGB", (300, 400), "blue").save(framed)
    editor = Tailor("4x3")
    editor.set_infos([str(framed), str(framed)], ["", ""], str(tmp_path))

    with Image.open(editor.edit()) as sheet:
        # two framed photos stacked on a 4x6 sheet, no frame applied on top
        r, g, b = sheet.convert("RGB").getpixel((sheet.width // 2, sheet.height // 4))
        assert b > 200 and r < 50 and g < 50


def test_multi_event_endpoints_and_logout(server, session):
    status, body = call(f"{server}/api/config", token=None)
    assert status == 200
    assert json.loads(body) == {"apiKey": "fake-key", "emulatorHost": "localhost:9099"}

    status, body = call(f"{server}/api/user-events")
    assert status == 200
    events = json.loads(body)["events"]
    assert [e["id"] for e in events] == ["ev-1", "ev-2"]

    selected = []
    session.set_event_select_handler(lambda ev: (selected.append(ev), session.set_event_context(ev)))

    status, body = call(f"{server}/api/event", events[0])
    assert status == 200
    assert selected[0]["id"] == "ev-1"
    assert session.snapshot()["event"]["slug"] == "devfest-bari"
    assert session.snapshot()["event_name"] == "DevFest Bari"

    status, _ = call(f"{server}/api/logout", {})
    assert status == 200
    assert session.snapshot()["event"] is None


def test_per_event_folder_and_queue_isolation(tmp_path):
    from photobooth.core.folder_manager import FolderManager
    from photobooth.core.queue_manager import QueueManager

    ev1 = FolderManager(str(tmp_path), event_folder="devfest-bari")
    ev2 = FolderManager(str(tmp_path), event_folder="cloud-day")

    assert ev1.get_framed_photos_path() != ev2.get_framed_photos_path()
    assert ev1.get_temp_data_path() != ev2.get_temp_data_path()

    q1 = QueueManager("4x6", queue_path=ev1.get_temp_data_path())
    q2 = QueueManager("4x6", queue_path=ev2.get_temp_data_path())
    q1.add_photo("a.jpg", 1)
    q1.add_edit("frame.png", 1)

    q2.load_queue()
    assert q1.pending_count() == 1
    assert q2.pending_count() == 0


def test_photo_api_client_firebase_auth_and_event_upload(monkeypatch):
    import httpx
    from uuid import uuid4
    from photobooth.backend.backend_endpoint import PhotoAPIClient

    calls = []
    photo_uuid = str(uuid4())

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, str(request.url), request.headers.get("Authorization"), request.content))
        if "accounts:signInWithPassword" in str(request.url):
            return httpx.Response(200, json={
                "idToken": "id-tok-1",
                "refreshToken": "ref-tok-1",
                "email": "user@example.com",
                "localId": "uid-1",
            })
        if request.url.path == "/events":
            return httpx.Response(200, json=[{"id": "ev-99", "name": "Test Event", "slug": "test-event"}])
        if request.url.path == "/photos/ev-99":
            body = json.loads(request.content)
            assert body["original_filename"] == "shot.jpg"
            assert request.headers["Authorization"] == "Bearer id-tok-1"
            return httpx.Response(201, json={"id": photo_uuid})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    orig_client = httpx.Client

    def patched_client(*args, **kwargs):
        kwargs["transport"] = transport
        return orig_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "Client", patched_client)

    client = PhotoAPIClient(base_url="http://api.test", firebase_api_key="test-key")
    client.sign_in_with_email_password("user@example.com", "secret")
    assert client.is_authenticated
    events = client.get_events()
    assert events[0]["id"] == "ev-99"
    client.set_event(events[0])

    uploaded = client.upload_pil_sync(Image.new("RGB", (10, 10), "green"), "shot.jpg")
    assert str(uploaded) == photo_uuid
