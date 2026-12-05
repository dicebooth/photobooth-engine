from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
import threading
import time
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin
from uuid import UUID

import httpx
from PIL import Image

from photobooth.consts import (
    DEFAULT_BACKEND_URL,
    DEFAULT_TIMEOUT,
    FIREBASE_IDENTITY_TOOLKIT_URL,
    FIREBASE_SECURETOKEN_URL,
    LOGGER_NAME,
)

logger = logging.getLogger(LOGGER_NAME)


class FirebaseAuthError(RuntimeError):
    """Raised when Firebase email/password login or token refresh fails."""


def decode_jwt_payload(token: str) -> Dict[str, Any]:
    """Best-effort decode of a JWT payload (verification is done by the backend)."""
    try:
        parts = token.split(".")
        if len(parts) < 2:
            return {}
        padded = parts[1] + "=" * (-len(parts[1]) % 4)
        return json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
    except Exception:
        return {}


class PhotoAPIClient:
    def __init__(
        self,
        base_url: str = DEFAULT_BACKEND_URL,
        firebase_api_key: str = "",
        firebase_auth_emulator_host: str = "",
        timeout: Tuple[float, float] = DEFAULT_TIMEOUT,
    ):
        self.base_url = (base_url or DEFAULT_BACKEND_URL).rstrip("/")
        self.firebase_api_key = (firebase_api_key or "").strip()
        self.firebase_auth_emulator_host = (firebase_auth_emulator_host or "").strip()

        self.timeout = httpx.Timeout(
            connect=timeout[0],
            read=timeout[1],
            write=timeout[1],
            pool=timeout[0],
        )

        self._id_token: Optional[str] = None
        self._refresh_token: Optional[str] = None
        self.user_email: Optional[str] = None
        self.user_uid: Optional[str] = None
        self.active_event: Optional[Dict[str, Any]] = None

        self._async_lock = asyncio.Lock()
        self._sync_lock = threading.Lock()

    # ---------- Auth ----------

    @property
    def is_authenticated(self) -> bool:
        return bool(self._id_token)

    @property
    def event_id(self) -> Optional[str]:
        return str(self.active_event["id"]) if self.active_event and self.active_event.get("id") else None

    def _headers(self, token_override: Optional[str] = None) -> Dict[str, str]:
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        token = token_override if token_override is not None else self._id_token
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    def _identity_url(self, endpoint: str) -> str:
        api_key = self.firebase_api_key or ("demo-key" if self.firebase_auth_emulator_host else "")
        if not api_key:
            raise FirebaseAuthError("firebase_api_key non configurata in settings.yaml o FIREBASE_API_KEY")
        if self.firebase_auth_emulator_host:
            host = self.firebase_auth_emulator_host.removeprefix("http://").removeprefix("https://").rstrip("/")
            return f"http://{host}/identitytoolkit.googleapis.com/v1/{endpoint}?key={api_key}"
        return f"{FIREBASE_IDENTITY_TOOLKIT_URL}/{endpoint}?key={api_key}"

    def _securetoken_url(self) -> str:
        api_key = self.firebase_api_key or ("demo-key" if self.firebase_auth_emulator_host else "")
        if not api_key:
            raise FirebaseAuthError("firebase_api_key non configurata in settings.yaml o FIREBASE_API_KEY")
        if self.firebase_auth_emulator_host:
            host = self.firebase_auth_emulator_host.removeprefix("http://").removeprefix("https://").rstrip("/")
            return f"http://{host}/securetoken.googleapis.com/v1/token?key={api_key}"
        return f"{FIREBASE_SECURETOKEN_URL}/token?key={api_key}"

    def sign_in_with_email_password(self, email: str, password: str) -> Dict[str, Any]:
        """Authenticate with Firebase Auth (email/password) and store ID + refresh tokens."""
        url = self._identity_url("accounts:signInWithPassword")
        payload = {"email": email.strip(), "password": password, "returnSecureToken": True}
        with self._sync_lock:
            with httpx.Client(timeout=self.timeout) as client:
                try:
                    r = client.post(url, json=payload)
                    if r.status_code >= 400:
                        try:
                            msg = r.json().get("error", {}).get("message", f"HTTP {r.status_code}")
                        except Exception:
                            msg = r.text.strip() or f"HTTP {r.status_code}"
                        raise FirebaseAuthError(msg)
                    data = r.json()
                    self._id_token = data["idToken"]
                    self._refresh_token = data.get("refreshToken")
                    self.user_email = data.get("email") or email.strip()
                    self.user_uid = data.get("localId")
                    logger.info("Firebase login successful for %s", self.user_email)
                    return {
                        "uid": self.user_uid,
                        "email": self.user_email,
                        "id_token": self._id_token,
                    }
                except FirebaseAuthError:
                    raise
                except Exception as exc:
                    logger.error("Firebase login failed: %s", exc)
                    raise FirebaseAuthError(str(exc)) from exc

    def set_id_token(self, id_token: str, user_email: Optional[str] = None, user_uid: Optional[str] = None) -> None:
        """Update the active Firebase ID token (e.g. from the Web Portal client)."""
        claims = decode_jwt_payload(id_token)
        with self._sync_lock:
            self._id_token = id_token
            self.user_email = user_email or claims.get("email") or self.user_email
            self.user_uid = user_uid or claims.get("user_id") or claims.get("sub") or self.user_uid

    def set_event(self, event: Optional[Dict[str, Any]]) -> None:
        with self._sync_lock:
            self.active_event = dict(event) if event else None

    def logout(self) -> None:
        with self._sync_lock:
            self._id_token = None
            self._refresh_token = None
            self.user_email = None
            self.user_uid = None
            self.active_event = None

    def refresh_id_token_sync(self) -> bool:
        """Refresh the Firebase ID token using the stored refresh token (sync)."""
        with self._sync_lock:
            if not self._refresh_token:
                return False
            url = self._securetoken_url()
            with httpx.Client(timeout=self.timeout) as client:
                r = client.post(
                    url,
                    data={"grant_type": "refresh_token", "refresh_token": self._refresh_token},
                )
                r.raise_for_status()
                data = r.json()
                self._id_token = data["id_token"]
                self._refresh_token = data.get("refresh_token", self._refresh_token)
                logger.info("Firebase ID token refreshed (sync)")
                return True

    async def refresh_id_token_async(self) -> bool:
        """Refresh the Firebase ID token using the stored refresh token (async)."""
        async with self._async_lock:
            if not self._refresh_token:
                return False
            url = self._securetoken_url()
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                r = await client.post(
                    url,
                    data={"grant_type": "refresh_token", "refresh_token": self._refresh_token},
                )
                r.raise_for_status()
                data = r.json()
                self._id_token = data["id_token"]
                self._refresh_token = data.get("refresh_token", self._refresh_token)
                logger.info("Firebase ID token refreshed (async)")
                return True

    # ---------- Events ----------

    def get_events(self, id_token: Optional[str] = None) -> List[Dict[str, Any]]:
        """Fetch events accessible to the authenticated user from GET /events."""
        with httpx.Client(timeout=self.timeout, headers=self._headers(id_token)) as client:
            r = client.get(f"{self.base_url}/events")
            if r.status_code == 401 and id_token is None and self.refresh_id_token_sync():
                r = client.get(f"{self.base_url}/events", headers=self._headers())
            r.raise_for_status()
            data = r.json()
            return data if isinstance(data, list) else []

    def verify_token(self, id_token: str) -> Optional[Dict[str, Any]]:
        """
        Verify a Firebase ID token against the backend (GET /events).
        Returns user claims dict if valid, None if unauthorized.
        """
        if not id_token:
            return None
        try:
            self.get_events(id_token=id_token)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in (401, 403):
                return None
            raise
        claims = decode_jwt_payload(id_token)
        return {
            "uid": claims.get("user_id") or claims.get("sub") or "",
            "email": claims.get("email") or "",
            "exp": claims.get("exp"),
        }

    # ---------- Photos ----------

    def _resolve_event_id(self, event_id: Optional[str]) -> str:
        resolved = event_id or self.event_id
        if not resolved:
            raise ValueError("Nessun evento selezionato per l'upload")
        return str(resolved)

    async def upload_pil(
        self,
        img: Image.Image,
        photo_name: str = "unnamed_photo",
        event_id: Optional[str] = None,
    ) -> UUID:
        """Send a PIL image as PNG base64 to POST /photos/{event_id} and return the photo UUID (async)."""
        resolved_event_id = self._resolve_event_id(event_id)
        logger.info("Uploading '%s' to event %s started", photo_name, resolved_event_id)

        if img.mode not in ("RGB", "RGBA", "L", "LA"):
            img = img.convert("RGBA")

        b64 = await asyncio.to_thread(self._to_b64, img)
        payload = {"data": b64, "original_filename": photo_name}
        url = f"{self.base_url}/photos/{resolved_event_id}"

        async with httpx.AsyncClient(timeout=self.timeout, headers=self._headers()) as client:
            try:
                r = await client.post(url, json=payload)

                if r.status_code == 401 and await self.refresh_id_token_async():
                    logger.warning("401 Unauthorized for '%s', retrying after token refresh", photo_name)
                    r = await client.post(url, json=payload, headers=self._headers())

                r.raise_for_status()
                photo_id = UUID(r.json()["id"])
                logger.info("Upload OK '%s' -> %s", photo_name, photo_id)
                return photo_id

            except httpx.TimeoutException:
                logger.error("Upload FAILED (timeout) for '%s'", photo_name)
                raise
            except httpx.ConnectError:
                logger.error("Upload FAILED (backend unreachable) for '%s'. Connection Error", photo_name)
                raise
            except httpx.ReadError:
                logger.error("Upload FAILED (backend unreachable) for '%s'. Read Error", photo_name)
                raise
            except Exception:
                logger.exception("Unhandled error while uploading '%s'", photo_name)
                raise

    def upload_pil_background(
        self,
        img: Image.Image,
        photo_name: str = "unnamed_photo",
        event_id: Optional[str] = None,
    ) -> None:
        """Fire-and-forget upload that never blocks the caller."""
        target_event_id = self._resolve_event_id(event_id)

        def _worker():
            not_sent = True
            while not_sent:
                try:
                    asyncio.run(self.upload_pil(img, photo_name, event_id=target_event_id))
                    not_sent = False
                except (httpx.ConnectError, httpx.TimeoutException, httpx.ReadError):
                    logger.info("The upload of '%s' will be retried in 5 seconds", photo_name)
                    time.sleep(5)
                except Exception:
                    logger.exception("[PhotoAPIClient] Background upload failed for '%s'", photo_name)
                    not_sent = False

        threading.Thread(target=_worker, daemon=True).start()

    def upload_pil_sync(
        self,
        img: Image.Image,
        photo_name: str = "unnamed_photo",
        event_id: Optional[str] = None,
    ) -> UUID:
        """Blocking upload to POST /photos/{event_id}."""
        resolved_event_id = self._resolve_event_id(event_id)
        logger.info("Uploading '%s' to event %s started", photo_name, resolved_event_id)

        if img.mode not in ("RGB", "RGBA", "L", "LA"):
            img = img.convert("RGBA")

        b64 = self._to_b64(img)
        payload = {"data": b64, "original_filename": photo_name}
        url = f"{self.base_url}/photos/{resolved_event_id}"

        with httpx.Client(timeout=self.timeout, headers=self._headers()) as client:
            try:
                r = client.post(url, json=payload)

                if r.status_code == 401 and self.refresh_id_token_sync():
                    logger.warning("401 Unauthorized for '%s' (sync), retrying after token refresh", photo_name)
                    r = client.post(url, json=payload, headers=self._headers())

                r.raise_for_status()
                photo_id = UUID(r.json()["id"])
                logger.info("Upload OK '%s' -> %s", photo_name, photo_id)
                return photo_id

            except httpx.TimeoutException:
                logger.error("Upload FAILED (timeout) for '%s'", photo_name)
                raise
            except httpx.ConnectError:
                logger.error("Upload FAILED (backend unreachable) for '%s'", photo_name)
                raise
            except Exception:
                logger.exception("Unhandled error while uploading '%s'", photo_name)
                raise

    def download_image_by_id(self, photo_id: UUID, event_id: Optional[str] = None) -> Image.Image:
        resolved_event_id = self._resolve_event_id(event_id)
        url = f"{self.base_url}/photos/{resolved_event_id}/{photo_id}"

        with httpx.Client(timeout=self.timeout, headers=self._headers()) as client:
            r = client.get(url)
            if r.status_code == 401 and self.refresh_id_token_sync():
                logger.warning("401 Unauthorized for GET photo %s, retrying", photo_id)
                r = client.get(url, headers=self._headers())
            r.raise_for_status()

            raw_url = urljoin(self.base_url, r.json()["url"])
            r = client.get(raw_url)
            if r.status_code == 401 and self.refresh_id_token_sync():
                r = client.get(raw_url, headers=self._headers())
            r.raise_for_status()

        img = Image.open(io.BytesIO(r.content))
        img.load()
        return img

    def _to_b64(self, img: Image.Image) -> str:
        if img.mode not in ("RGB", "RGBA", "L", "LA"):
            img = img.convert("RGBA")

        img.load()
        img = img.copy()

        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return base64.b64encode(buf.getvalue()).decode("ascii")
