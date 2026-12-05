from pathlib import Path
from typing import Any, Dict, List, Optional

from photobooth.backend.backend_endpoint import PhotoAPIClient
from photobooth.core.photo_edit_manager import Tailor


class BackendManager:

    def __init__(
        self,
        backend_url: str,
        firebase_api_key: str = "",
        firebase_auth_emulator_host: str = "",
        client: Optional[PhotoAPIClient] = None,
    ) -> None:
        self._backend = client or PhotoAPIClient(
            base_url=backend_url,
            firebase_api_key=firebase_api_key,
            firebase_auth_emulator_host=firebase_auth_emulator_host,
        )
        self._editor = Tailor()

    @property
    def client(self) -> PhotoAPIClient:
        return self._backend

    @property
    def is_authenticated(self) -> bool:
        return self._backend.is_authenticated

    @property
    def user_email(self) -> Optional[str]:
        return self._backend.user_email

    @property
    def active_event(self) -> Optional[Dict[str, Any]]:
        return self._backend.active_event

    def sign_in(self, email: str, password: str) -> Dict[str, Any]:
        return self._backend.sign_in_with_email_password(email, password)

    def set_id_token(self, id_token: str, user_email: Optional[str] = None, user_uid: Optional[str] = None) -> None:
        self._backend.set_id_token(id_token, user_email=user_email, user_uid=user_uid)

    def get_events(self, id_token: Optional[str] = None) -> List[Dict[str, Any]]:
        return self._backend.get_events(id_token=id_token)

    def verify_token(self, id_token: str) -> Optional[Dict[str, Any]]:
        return self._backend.verify_token(id_token)

    def set_event(self, event: Optional[Dict[str, Any]]) -> None:
        self._backend.set_event(event)

    def logout(self) -> None:
        self._backend.logout()

    def send_photo_and_edit(self, photo_path: str, corner_path: str, event_id: Optional[str] = None):
        target_event_id = event_id or self._backend.event_id
        if not target_event_id or not self._backend.is_authenticated:
            return
        photo = self._editor.prepare_single_photo(photo_path, corner_path)
        photo_name = Path(photo_path).name
        self._backend.upload_pil_background(photo, photo_name, event_id=target_event_id)
