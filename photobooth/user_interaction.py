import os
import shutil
import subprocess

from PIL import Image

from photobooth.core.folder_manager import AssetManager, FolderManager
from photobooth.settings_manager import Settings
from photobooth.utils import Platform, detect_os

"""
UserInterface class offers methods to manage user interaction through choices about photo goodness, effects to apply and so on.
"""


class UserInterface:

    def __init__(self, assets: AssetManager, folders: FolderManager, settings: Settings):
        self._assets = assets
        self._folders = folders
        self._effect_list = self._assets.get_corners_names()
        self._settings = settings

    def choose_polaroid_effect(self) -> str:
        """
        Method which shows a menu in order to allow the user to choose the wanted effect (if there are more than one in the asset folder).
        :return: effect path
        """

        print('Choose which effect to apply')

        while True:
            index = 1
            for effect_name in self._effect_list:
                print(f'[{index}]: {effect_name}')
                index = index + 1

            chosen_edit = input('pick a number: ')
            if chosen_edit.isdigit():
                chosen_edit = int(chosen_edit)
                if 0 < chosen_edit <= len(self._effect_list):
                    print('alright')
                    break

            print('Some error occurred, please try again')

        frame_name = self._effect_list[chosen_edit - 1]
        extension = self._assets.get_extension_from_frame_name(frame_name)
        return frame_name + extension

    def confirm_shot(self, photo_path, os_platform: Platform) -> bool:
        """
        Method which shows the preview of the shot photo in order to allow the user to choose if it's good or not.
        :param photo_path: photo path
        :param os_platform: os where photobooth is running
        :return: True if the photo is good, False if not
        """

        if self._settings.get_terminal_preview():
            self._show_terminal_preview(photo_path)
        else:
            if os_platform.is_linux():
                # image = Image.open(photo_path)
                # image.show()
                subprocess.run(["xdg-open", photo_path])
            elif os_platform.is_wsl():
                self._open_file_from_wsl(photo_path)
            elif os_platform.is_macos():
                # On macOS, the best way to open a file is using the 'open' command.
                # If running as root (via sudo), we try to open it in the context of the original user
                # to ensure it appears in their GUI session.
                abs_photo_path = os.path.abspath(photo_path)
                if os.geteuid() == 0:
                    try:
                        # SUDO_USER gives the name of the user who invoked sudo.
                        # os.getlogin() might return root or raise an error in non-TTY contexts.
                        user = os.environ.get('SUDO_USER') or os.getlogin()
                        subprocess.run(["sudo", "-u", user, "open", abs_photo_path])
                    except Exception:
                        # Graceful fallback: just try 'open' directly if user detection fails.
                        subprocess.run(["open", abs_photo_path])
                else:
                    subprocess.run(["open", abs_photo_path])

        while True:
            print('Do you like it? [y]/n')

            decision = input('choose: ')

            decision_clean = decision.strip().lower()
            if decision_clean in ('y', ''):
                return True
            elif decision_clean == 'n':
                return False

            print('Some error occurred, please try again')

    def choose_times_to_print(self, suggested: int = None) -> int:
        """
        Method which asks the number of photos to print.
        If a suggested number is given (e.g. people counted by AI), the user only has to confirm it,
        otherwise (or if the user rejects it) the number is inserted manually.
        :param suggested: number of copies to propose, None to ask directly
        :return: times number to print the photo
        """

        min_num = self._settings.get_min_num_photos()
        max_num = self._settings.get_max_num_photos()

        if suggested is not None:
            if min_num <= suggested <= max_num:
                while True:
                    print(f'Detected {suggested} people. Print {suggested} copies? [y]/n')
                    decision = input('choose: ').strip().lower()
                    if decision in ('y', ''):
                        return suggested
                    if decision == 'n':
                        break
                    print('Some error occurred, please try again')
            else:
                print(f'Detected {suggested} people, please insert the number manually.')

        return self._ask_times_manually(min_num, max_num)

    def _ask_times_manually(self, min_num: int, max_num: int) -> int:
        """
        Method which shows a menu in order to allow the user to insert the number of photos to print.
        :return: times number to print the photo
        """

        print('How many copies of the photo do you want to print?')
        while True:
            times = input(f'choose between {min_num} up to {max_num}: ')
            if times.isdigit():
                times = int(times)
                if min_num <= times <= max_num:
                    warn_limit = self._settings.get_warn_num_photos()
                    if times >= warn_limit:
                        print(f'WARNING: You selected a high number of copies ({times} copies).')
                        print('you choose ' + str(times) + ' copies, is it correct?')
                        ui_input_clean = input('[y]/n: ').strip().lower()
                        if ui_input_clean not in ('y', ''):
                            print('Some error occurred, please try again')
                            continue
                    print('all right')
                    return times
            print('Some error occurred, please try again')

    def wait_for_camera_shutter(self):
        """
        Method which notifies the user to press the shutter button on the camera.
        """

        print('Ready! Press the shutter button on the camera to take the photo.')

    def press_to_shoot(self):
        """
        Method which allows the user to press a key on the keyboard in order to take a photo.
        """

        input('press any key to shoot')

    def notify_shot_taken(self):
        """
        Method which prints a message to notify the user that a shot happened.
        """

    def show_preview_image(self, preview_img: Image) -> bool:
        """
        Method which shows the preview of the shot photo in order to allow the user to choose if it's good or not.
        :param photo_path: photo path
        :param os_platform: os where photobooth is running
        :return: True if the photo is good, False if not
        """

        print('here the edit')
        self._show_image(preview_img)
        print('do you like it?')
        while True:
            choiche = input('[y]/n: ')
            choiche_clean = choiche.strip().lower()
            if choiche_clean in ('y', ''):
                return True
            elif choiche_clean == 'n':
                return False
            else:
                print('some error occurred')

    def visualize_current_photos(self):
        """
        Method used in case of disaster recovery procedure execution.
        Shows a menu in order to allow the user to choose the photo they want to recover.
        :param path: current folder path
        """

        current_folder_path = self._folders.get_current_path()
        originals_folder_path = self._folders.get_originals_path()

        photos_list = os.listdir(current_folder_path)
        import re
        def natural_sort_key(s):
            return [int(text) if text.isdigit() else text.lower() for text in re.split(r'(\d+)', s)]

        photos_list.sort(key=natural_sort_key)

        # subprocess.run(["nautilus", path]) #TODO make it cross platform

        while True:
            try:
                for i in range(0, len(photos_list)):
                    print(f"{i + 1}. Visualize {photos_list[i]}")
                choice = int(input("Enter your choice: "))
                if 1 <= choice <= (len(photos_list)):
                    op_sys = detect_os()
                    if self.confirm_shot(os.path.join(current_folder_path, photos_list[choice - 1]), op_sys):
                        return os.path.join(current_folder_path, photos_list[choice - 1])
                    else:
                        shutil.move(os.path.join(current_folder_path, photos_list[choice - 1]),
                                    os.path.join(originals_folder_path, photos_list[choice - 1]))
                        print('Photo rejected, retrying...')
                        return
            except ValueError:
                print("Please enter a valid choice")

    def _show_image(self, img: Image):
        """
        Helper method to show an image in a native viewer.
        On macOS, if running as root, it ensures the temporary file has correct permissions for the logged-in user.
        """

        if self._settings.get_terminal_preview():
            self._show_terminal_preview(img)
            return

        import tempfile
        os_platform = detect_os()

        if os_platform.is_macos() and os.geteuid() == 0:
            # On macOS as root, PIL .show() creates a file that the user GUI cannot read.
            # We manually save to a world-readable temp file and use native 'open'.
            fd, temp_path = tempfile.mkstemp(suffix='.png')
            os.close(fd)
            img.save(temp_path)
            os.chmod(temp_path, 0o777)

            user = os.environ.get('SUDO_USER') or os.getlogin()
            try:
                subprocess.run(["sudo", "-u", user, "open", temp_path])
            except Exception:
                subprocess.run(["open", temp_path])
        elif os_platform.is_wsl():
            # WSL has no Linux image viewer, so PIL .show() silently does nothing.
            # The image only lives in memory: save it to a temp file and open it with the Windows viewer.
            try:
                temp_path = self._new_wsl_preview_path('.jpg')
                img.convert('RGB').save(temp_path, quality=90)
                self._open_in_windows_viewer(temp_path)
            except OSError as e:
                print(f"Error saving preview: {e}")
        else:
            img.show()

    def _open_file_from_wsl(self, path):
        """
        Opens a file of the WSL filesystem with the default Windows application.
        Windows sees WSL files as network files (\\\\wsl.localhost\\...) and asks permission before opening them
        ('Open File - Security Warning'), so a copy in the Windows temp folder is opened instead.
        """

        try:
            preview_path = self._new_wsl_preview_path(os.path.splitext(path)[1])
            shutil.copyfile(path, preview_path)
            self._open_in_windows_viewer(preview_path)
        except OSError as e:
            print(f"Error copying preview: {e}")

    def _open_in_windows_viewer(self, path):
        """
        Opens a file from WSL with the default Windows application.
        """

        try:
            windows_path = subprocess.check_output(['wslpath', '-w', path]).decode().strip()
            # single quotes keep paths with spaces intact; inner single quotes are escaped by doubling them
            escaped_path = windows_path.replace("'", "''")
            subprocess.run(['powershell.exe', '-NoProfile', '-Command', f"Start-Process -FilePath '{escaped_path}'"])
        except (OSError, subprocess.CalledProcessError) as e:
            print(f"Error opening preview in Windows: {e}")

    def _new_wsl_preview_path(self, suffix: str) -> str:
        """
        Returns a new temp file path for a preview, in the Windows temp folder when available,
        and deletes the previous preview.
        """

        import tempfile
        self._remove_last_wsl_preview()
        fd, temp_path = tempfile.mkstemp(prefix='photobooth_preview_', suffix=suffix,
                                         dir=self._get_windows_temp_dir())
        os.close(fd)
        self._last_wsl_preview = temp_path
        return temp_path

    def _get_windows_temp_dir(self):
        """
        Returns the Windows temp folder as a WSL path (e.g. /mnt/c/Users/<user>/AppData/Local/Temp).
        It is computed once; if it cannot be found, None is returned and the Linux temp folder is used.
        """

        if not hasattr(self, '_windows_temp_dir'):
            self._windows_temp_dir = None
            try:
                windows_temp = subprocess.check_output(
                    ['powershell.exe', '-NoProfile', '-Command', '[IO.Path]::GetTempPath()']).decode().strip()
                linux_temp = subprocess.check_output(['wslpath', '-u', windows_temp]).decode().strip()
                if os.path.isdir(linux_temp):
                    self._windows_temp_dir = linux_temp
            except (OSError, subprocess.CalledProcessError) as e:
                print(f"Windows temp folder not found, preview may ask for permission: {e}")
        return self._windows_temp_dir

    def _remove_last_wsl_preview(self):
        """
        Deletes the temp file of the previous preview: the Windows viewer opens it asynchronously,
        so it cannot be removed right after opening it.
        """

        last_preview = getattr(self, '_last_wsl_preview', None)
        if last_preview:
            try:
                os.remove(last_preview)
            except OSError:
                pass
            self._last_wsl_preview = None

    def cleanup_old_previews(self):
        """
        Deletes the preview files left by previous runs (WSL only).
        """

        if not detect_os().is_wsl():
            return

        import glob
        import tempfile
        temp_dir = self._get_windows_temp_dir() or tempfile.gettempdir()
        for f in glob.glob(os.path.join(temp_dir, 'photobooth_preview_*')):
            try:
                os.remove(f)
            except OSError:
                pass  # e.g. still open in the Windows viewer

    def _show_terminal_preview(self, image_or_path):
        """
        Shows a preview of the photo in the terminal directly using timg.
        """

        import timg
        import shutil

        try:
            obj = timg.Renderer()
            if isinstance(image_or_path, str):
                obj.load_image_from_file(image_or_path)
            elif isinstance(image_or_path, Image.Image):
                obj.load_image(image_or_path)
            else:
                raise ValueError("Unsupported image type")

            columns, lines = shutil.get_terminal_size()
            width, height = obj.image.size

            # Determine dimension bounds in terminal characters/cells (rows).
            # Columns are automatically calculated based on the photo's aspect ratio.
            # If terminal_preview_rows is 0 or not set, it falls back to auto-fitting current terminal size.
            custom_rows = self._settings.get_terminal_preview_rows()

            if custom_rows > 0:
                new_h = custom_rows
                new_w = int(new_h * (width / height))
            else:
                max_w = max(10, columns - 4)
                max_h = max(10, lines - 6)
                scale = min(max_w / width, max_h / height)
                new_w = int(width * scale)
                new_h = int(height * scale)

            obj.resize(new_w, new_h)
            obj.render(timg.Ansi24HblockMethod)
        except Exception as e:
            print(f"Error rendering terminal preview: {e}")
