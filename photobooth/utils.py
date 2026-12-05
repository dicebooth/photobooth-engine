import os
import platform
import re
import subprocess

from photobooth.settings_manager import Settings


def get_asset_path_from_name(asset_name : str) -> str:
    """
    Method which returns the effect path starting from its name.
    :return: effect path
    """

    # WARNING: if this function is not in the main folder of the project,
    # it will not work properly
    current_working_dir = os.getcwd()
    output_path = os.path.join(current_working_dir, 'Assets')
    output_path = os.path.join(output_path, asset_name)
    return output_path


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

def get_string_from_photo_number(photo_number):
    """
    Method which returns the photo number as string.
    :return: photo number as string
    """

    if len(str(photo_number)) == 1:
        return f"0{photo_number}"

    return photo_number

def get_string_from_session_number(session_number):
    """
    Method which returns the session number as string.
    :return: session number as string
    """

    if len(str(session_number)) == 1:
        return f"000{session_number}"
    elif len(str(session_number)) == 2:
        return f"00{session_number}"
    elif len(str(session_number)) == 3:
        return f"0{session_number}"

    return session_number

_CUPS_ERROR_MARKERS = (
    "disabled",
    "disabilitata",
    "paused",
    "in pausa",
    "offline",
    "non in linea",
    "not connected",
    "non connessa",
    "disconnected",
    "scollegata",
    "waiting for printer",
    "in attesa della stampante",
)


def _matches_device_tokens(device_name: str, candidate_text: str) -> bool:
    """Return True when significant tokens of device_name appear in candidate_text."""
    tokens = [t for t in re.split(r"[_\-\s]+", device_name.strip().lower()) if len(t) >= 3]
    if not tokens:
        return False
    haystack = candidate_text.lower()
    matched = sum(1 for t in tokens if t in haystack)
    required = min(2, len(tokens))
    return matched >= required


def _is_usb_device_connected(device_name: str) -> bool:
    """Check if a USB device matching device_name is attached (macOS ioreg / Linux lsusb)."""
    if not device_name or not device_name.strip():
        return False

    system = platform.system()
    try:
        if system == "Darwin":
            res = subprocess.run(["ioreg", "-p", "IOUSB", "-w0", "-l"], capture_output=True, text=True, timeout=2)
            if res.returncode != 0:
                return False
            for block in res.stdout.split("+-o "):
                names = re.findall(r'"USB (?:Vendor|Product) Name"\s*=\s*"([^"]+)"', block)
                if names and _matches_device_tokens(device_name, " ".join(names)):
                    return True
            return False
        if system == "Linux":
            res = subprocess.run(["lsusb"], capture_output=True, text=True, timeout=2)
            if res.returncode != 0:
                return False
            return any(_matches_device_tokens(device_name, line) for line in res.stdout.splitlines())
    except Exception:
        return False

    return False


def _check_cups_printer(printer_name: str) -> tuple:
    """
    Check CUPS printer availability.
    :return: (known_by_cups, is_ok)
    """
    try:
        res = subprocess.run(["lpstat", "-p", printer_name], capture_output=True, text=True, timeout=3)
    except Exception:
        return False, False

    if res.returncode != 0:
        return False, False

    status_text = f"{res.stdout}\n{res.stderr}".lower()
    if any(marker in status_text for marker in _CUPS_ERROR_MARKERS):
        return True, False

    # If CUPS backs this queue via USB, verify the USB device is actually plugged in.
    try:
        uri_res = subprocess.run(["lpstat", "-v", printer_name], capture_output=True, text=True, timeout=3)
        if uri_res.returncode == 0 and "usb://" in uri_res.stdout.lower():
            return True, _is_usb_device_connected(printer_name)
    except Exception:
        pass

    return True, True


def camera_is_connected(settings_manager: Settings) -> bool:
    """
    Verify if the camera configured in settings.yaml is connected via libgphoto2.
    :return: True if the camera is connected, False otherwise
    """
    cam_name = (settings_manager.get_cam_name() or "").strip()

    try:
        import gphoto2 as gp
        camera_list = gp.Camera.autodetect()
        count = camera_list.count()
        if count <= 0:
            return False
        if not cam_name:
            return True
        return any(cam_name in camera_list.get_name(i) for i in range(count))
    except Exception:
        pass

    try:
        output = subprocess.run(['gphoto2', '--auto-detect'], capture_output=True, text=True, timeout=3)
        if output.returncode != 0:
            return False
        lines = output.stdout.splitlines()[2:]
        if not cam_name:
            return any(line.strip() for line in lines)
        return any(cam_name in line for line in lines)
    except Exception:
        return False


def printer_is_connected(settings_manager: Settings) -> bool:
    """
    Verify printer availability according to settings.yaml (mock, hotfolder, CUPS, and USB).
    """
    if settings_manager.get_mock_printer():
        return True

    printer_name = (settings_manager.get_printer_name() or "").strip()

    if settings_manager.get_enable_hotfolder():
        hotfolder_path = settings_manager.get_printer_hotfolder_path()
        if not hotfolder_path or not os.path.isdir(hotfolder_path) or not os.access(hotfolder_path, os.W_OK):
            return False
        if not printer_name:
            return True
        known_by_cups, cups_ok = _check_cups_printer(printer_name)
        if known_by_cups:
            return cups_ok
        return _is_usb_device_connected(printer_name)

    if not printer_name:
        return False
    known_by_cups, cups_ok = _check_cups_printer(printer_name)
    return known_by_cups and cups_ok


def check_hardware_status(settings_manager: Settings, camera_manager=None, printer=None) -> tuple:
    """
    Verify camera and printer availability according to settings.yaml and runtime manager state.
    :return: (camera_ok, printer_ok)
    """
    try:
        if settings_manager.get_mock_camera():
            cam_ok = True
        elif settings_manager.get_camera_connection() == 'wifi':
            cam_ok = bool((settings_manager.get_camera_hotfolder_path() or "").strip())
        else:
            cam_ok = camera_is_connected(settings_manager)
            if cam_ok and camera_manager is not None and getattr(camera_manager, "has_error", False):
                cam_ok = False
    except Exception:
        cam_ok = False

    try:
        printer_ok = printer_is_connected(settings_manager)
        if printer_ok and printer is not None and getattr(printer, "has_error", False):
            printer_ok = False
    except Exception:
        printer_ok = False

    return cam_ok, printer_ok
