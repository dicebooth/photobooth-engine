from pathlib import Path

from photobooth.backend.backend_endpoint import PhotoAPIClient
from photobooth.core.photo_edit_manager import Tailor


class BackendManager():

    def __init__(self, backend_url: str, client_secret: str = None) -> None:
        self._backend = PhotoAPIClient(base_url=backend_url, client_secret=client_secret)
        self._editor = Tailor()

    def send_photo_and_edit(self, photo_path: str, corner_path: str):
        # up to now is more simple to re-edit here, the corner chooser is into another dev branch
        # when it will be ready, this class could simply receive the already edited photo
        photo = self._editor.prepare_single_photo(photo_path, corner_path)
        photo_name = Path(photo_path).name
        self._backend.upload_pil_background(photo, photo_name)
