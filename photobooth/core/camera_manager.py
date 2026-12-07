import os
import time
import shutil
import subprocess

import gphoto2 as gp

from gphoto2 import GPhoto2Error
from photobooth.settings_manager import Settings
from photobooth.user_interaction import UserInterface

"""
PhotoManager class manages the camera operations, such as initialization and photo capturing.
"""


class PhotoManager:

    def __init__(self, settings: Settings):
        self._camera = None
        self._settings = settings

    def stop_camera(self):
        if self._settings.get_mock_camera():
            return
        self._camera.exit()

    def get_shoot_from_camera(self, path, photo_name, user_interactor: UserInterface):
        """
        Method which waits for a photo to be taken from the camera and saves it in the given path with the given name.
        If something goes wrong, the camera is re-initialized and the user is asked to take the photo again by recursion.
        :param path: the path where the photo has to be saved
        :param photo_name: the name of the photo to be saved
        :param user_interactor: the user interactor instance to manage user interactions
        :return: shot photo path
        """

        if self._settings.get_camera_connection() == 'wifi':
            return self.get_shoot_from_wifi(path, photo_name, user_interactor)

        if self._settings.get_mock_camera():
            user_interactor.wait_for_camera_shutter()
            target = os.path.join(path, photo_name)
            mock_dir = self._settings.get_mock_camera_folder()
            mock_source = os.path.join(mock_dir, self._settings.get_mock_camera_photo())
            if not os.path.exists(mock_source) and os.path.exists(mock_dir):
                files = [f for f in os.listdir(mock_dir) if f.lower().endswith(('.jpg', '.jpeg', '.png'))]
                if files:
                    mock_source = os.path.join(mock_dir, files[0])
            shutil.copyfile(mock_source, target)
            os.chmod(target, 0o777)
            user_interactor.notify_shot_taken()
            return target

        try:
            from photobooth.consts import CAMERA_EVENT_TIMEOUT_MS
            user_interactor.wait_for_camera_shutter()
            timeout = CAMERA_EVENT_TIMEOUT_MS  # wait 1s for each event loop

            while True:
                # waits for a camera event
                event_type, event_data = self._camera.wait_for_event(timeout)

                if event_type == gp.GP_EVENT_FILE_ADDED:
                    # a new file is added in the camera
                    folder, file_name = event_data.folder, event_data.name
                    print(f"New photo detected: {file_name} in the folder {folder}")

                    # get the file
                    target = os.path.join(path, photo_name)
                    camera_file = self._camera.file_get(folder, file_name, gp.GP_FILE_TYPE_NORMAL)
                    camera_file.save(target)
                    os.chmod(target, 0o777)

                    # # Introduce a small delay to ensure camera finishes writing to the SD card
                    # time.sleep(1.5)
                    #
                    # # Try to retrieve and save the file (retry up to 3 times if size is 0 or GPhoto2Error occurs)
                    # for attempt in range(3):
                    #     try:
                    #         camera_file = self._camera.file_get(folder, file_name, gp.GP_FILE_TYPE_NORMAL)
                    #         camera_file.save(target)
                    #         if os.path.exists(target) and os.path.getsize(target) > 0:
                    #             break
                    #     except GPhoto2Error as download_err:
                    #         print(f"Attempt {attempt + 1} to retrieve file from camera failed: {download_err}")
                    #     # time.sleep(1.0)

                    user_interactor.notify_shot_taken()

                    return target
        except GPhoto2Error as e:
            print(e)
            print('something went wrong, re-initializing camera')
            self.init_camera()
            return self.get_shoot_from_camera(path, photo_name, user_interactor)

    def get_shoot_from_pc(self, path, photo_name, user_interactor: UserInterface):
        """
        Method which allows taking a photo from the connected camera and saving it in the given path with the given name.
        If something goes wrong, the camera is re-initialized and the user is asked to take the photo again by recursion.
        :param path: the path where the photo has to be saved
        :param photo_name: the name of the photo to be saved
        :param user_interactor: the user interactor instance to manage user interactions
        :return: shot photo path
        """

        if self._settings.get_camera_connection() == 'wifi':
            return self.get_shoot_from_wifi(path, photo_name, user_interactor)

        if self._settings.get_mock_camera():
            user_interactor.press_to_shoot()
            target = os.path.join(path, photo_name)
            mock_dir = self._settings.get_mock_camera_folder()
            mock_source = os.path.join(mock_dir, self._settings.get_mock_camera_photo())
            if not os.path.exists(mock_source) and os.path.exists(mock_dir):
                files = [f for f in os.listdir(mock_dir) if f.lower().endswith(('.jpg', '.jpeg', '.png'))]
                if files:
                    mock_source = os.path.join(mock_dir, files[0])
            shutil.copyfile(mock_source, target)
            os.chmod(target, 0o777)
            user_interactor.notify_shot_taken()
            return target

        try:
            # print('Capturing image')
            user_interactor.press_to_shoot()
            file_path = self._camera.capture(gp.GP_CAPTURE_IMAGE)
            target = os.path.join(path, photo_name)

            # # Introduce a small delay to ensure camera finishes writing to the SD card
            # time.sleep(1.5)
            #
            # # Try to retrieve and save the file (retry up to 3 times if size is 0 or GPhoto2Error occurs)
            # for attempt in range(3):
            #     try:
            #         camera_file = self._camera.file_get(
            #             file_path.folder, file_path.name, gp.GP_FILE_TYPE_NORMAL)
            #         camera_file.save(target)
            #         if os.path.exists(target) and os.path.getsize(target) > 0:
            #             break
            #     except GPhoto2Error as download_err:
            #         print(f"Attempt {attempt+1} to retrieve file from PC trigger failed: {download_err}")
            #     time.sleep(1.0)

            camera_file = self._camera.file_get(
                file_path.folder, file_path.name, gp.GP_FILE_TYPE_NORMAL)
            camera_file.save(target)
            os.chmod(target, 0o777)

            user_interactor.notify_shot_taken()
            # subprocess.call(['xdg-open', target])
            return target
            # print('Camera file path: {0}/{1}'.format(file_path.folder, file_path.name))
        except GPhoto2Error as e:
            print(e)
            print('something went wrong')
            self.init_camera()
            return self.get_shoot_from_pc(path, photo_name, user_interactor)

    def get_photo_id(self, filename: str) -> int:
        """
        Extracts the last sequence of digits from a filename (excluding extension) as an integer ID.
        """
        import re
        name, _ = os.path.splitext(filename)
        digits = re.findall(r'\d+', name)
        if digits:
            return int(digits[-1])
        return 0

    def get_shoot_from_wifi(self, path, photo_name, user_interactor: UserInterface):
        """
        Method which waits for a new photo to appear in the camera-hotfolder and copies it to the given path with the given name.
        :param path: the path where the photo has to be saved
        :param photo_name: the name of the photo to be saved
        :param user_interactor: the user interactor instance to manage user interactions
        :return: shot photo path
        """

        user_interactor.wait_for_camera_shutter()
        hotfolder = self._settings.get_camera_hotfolder_path()
        if not hotfolder:
            print("Warning: camera_hotfolder_path is not configured.")
            return None

        if not os.path.exists(hotfolder):
            os.makedirs(hotfolder, exist_ok=True)

        from photobooth.consts import TEMP_DATA_PATH, WIFI_POLL_DELAY_SEC
        temp_data_path = TEMP_DATA_PATH
        if not hasattr(self, '_last_read_wifi_id'):
            self._last_read_wifi_id = None
            if os.path.exists(temp_data_path):
                try:
                    import yaml
                    with open(temp_data_path, 'r') as f:
                        data = yaml.safe_load(f) or {}
                    self._last_read_wifi_id = data.get('last_read_wifi_id', None)
                except Exception as e:
                    print(f"Error loading last read wifi ID: {e}")

            if self._last_read_wifi_id is None:
                # Initialize with the maximum ID currently in the hotfolder
                existing_files = os.listdir(hotfolder)
                existing_ids = [self.get_photo_id(f) for f in existing_files if f.lower().endswith(('.jpg', '.jpeg', '.png'))]
                self._last_read_wifi_id = max(existing_ids) if existing_ids else 0
                self._save_last_read_wifi_id()

        print(f"Waiting for photo in hotfolder: {hotfolder} with ID > {self._last_read_wifi_id}")

        while True:
            current_files = os.listdir(hotfolder)
            new_candidates = []
            for f in current_files:
                if f.lower().endswith(('.jpg', '.jpeg', '.png')):
                    photo_id = self.get_photo_id(f)
                    if photo_id > self._last_read_wifi_id:
                        new_candidates.append((photo_id, f))

            # Sort by ID progressively
            new_candidates.sort(key=lambda x: x[0])

            if new_candidates:
                chosen_id, new_image_name = new_candidates[0]
                source_path = os.path.join(hotfolder, new_image_name)

                # Wait for file transfer to complete (size stops changing and image is complete)
                last_size = -1
                while True:
                    try:
                        current_size = os.path.getsize(source_path)
                        if current_size == last_size and current_size > 0:
                            if self.is_image_complete(source_path):
                                break
                        last_size = current_size
                    except OSError:
                        pass
                    time.sleep(WIFI_POLL_DELAY_SEC)

                target = os.path.join(path, photo_name)
                shutil.copyfile(source_path, target)
                os.chmod(target, 0o777)

                self._last_read_wifi_id = chosen_id
                self._save_last_read_wifi_id()

                user_interactor.notify_shot_taken()
                return target

            time.sleep(WIFI_POLL_DELAY_SEC)

    def _save_last_read_wifi_id(self):
        """
        Saves the last read wifi ID to temp_data.yaml and removes any obsolete lists.
        """

        from photobooth.consts import TEMP_DATA_PATH
        temp_data_path = TEMP_DATA_PATH
        try:
            import yaml
            data = {}
            if os.path.exists(temp_data_path):
                with open(temp_data_path, 'r') as f:
                    data = yaml.safe_load(f) or {}

            if 'processed_wifi_photos' in data:
                del data['processed_wifi_photos']

            data['last_read_wifi_id'] = self._last_read_wifi_id

            with open(temp_data_path, 'w') as f:
                yaml.dump(data, f, default_flow_style=False, allow_unicode=True)
        except Exception as e:
            print(f"Error saving last read wifi ID: {e}")

    def is_image_complete(self, file_path) -> bool:
        """
        Verifies if the image is valid and not truncated by loading its pixel data.
        """

        try:
            from PIL import Image
            with Image.open(file_path) as img:
                img.load()
            return True
        except Exception:
            return False

    def init_camera(self):
        """
        Method which initializes the camera.
        If something goes wrong, it retries by recursion until the camera is connected.
        """

        if self._settings.get_mock_camera() or self._settings.get_camera_connection() == 'wifi':
            print("Mock camera or WiFi connection enabled. Skipping real camera initialization.")
            return

        from photobooth.consts import CAMERA_RETRY_DELAY_SEC
        while not self.camera_is_connected():
            print('camera not found. check if it\'s connected and try again')
            time.sleep(CAMERA_RETRY_DELAY_SEC)

        print('camera found')

        try:
            _, camera = gp.gp_camera_new()
            self._camera = camera
            self._camera.init()
        except GPhoto2Error as e:
            print(e)
            self.init_camera()

    def camera_is_connected(self) -> bool:
        """
        Method which verifies if the camera set in the settings.yaml file is connected to the PC.
        :return: True if the camera is connected, No if not
        """

        output = subprocess.run(['gphoto2', '--auto-detect'], capture_output=True, text=True)
        for line in output.stdout.split('\n'):
            if self._settings.get_camera_name() in line:
                return True

        return False
