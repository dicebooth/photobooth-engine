import os
import platform
import subprocess

from photobooth.settings_manager import Settings


def get_name_from_path(file_path :str) -> str:
    """
    Method which returns the last path part
    :return: last path part
    """

    return os.path.basename(file_path)


class Platform:

    def __init__(self, platform_name):
        self._platform = platform_name

    def is_wsl(self):
        if self._platform == 'WSL':
            return True
        else:
            return False

    def is_linux(self):
        if self._platform == 'Linux':
            return True
        else:
            return False

    def is_macos(self):
        if self._platform == 'macOS':
            return True
        else:
            return False


def detect_os():
    os_name = platform.system()

    output_obj = None
    if os_name == 'Linux':
        # check if wsl
        if 'microsoft' in platform.release().lower():
            output_obj = Platform('WSL')
        else:
            output_obj = Platform('Linux')
    elif os_name == 'Darwin':
        output_obj = Platform('macOS')
    elif os_name == 'Windows':
        output_obj = Platform('Windows')

    return output_obj
