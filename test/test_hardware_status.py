from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import photobooth.utils as utils


def _make_settings(**overrides):
    defaults = {
        "mock_camera": False,
        "camera_connection": "usb",
        "cam_name": "Nikon DSC D3300",
        "camera_hotfolder_path": "",
        "mock_printer": False,
        "enable_hotfolder": False,
        "printer_hotfolder_path": "",
        "printer_name": "Dai_Nippon_Printing_DP_QW410",
    }
    defaults.update(overrides)
    return SimpleNamespace(
        get_mock_camera=lambda: defaults["mock_camera"],
        get_camera_connection=lambda: defaults["camera_connection"],
        get_cam_name=lambda: defaults["cam_name"],
        get_camera_hotfolder_path=lambda: defaults["camera_hotfolder_path"],
        get_mock_printer=lambda: defaults["mock_printer"],
        get_enable_hotfolder=lambda: defaults["enable_hotfolder"],
        get_printer_hotfolder_path=lambda: defaults["printer_hotfolder_path"],
        get_printer_name=lambda: defaults["printer_name"],
    )


def test_camera_is_connected_uses_gphoto2_autodetect():
    settings = _make_settings(cam_name="Nikon DSC D3300")
    fake_list = MagicMock()
    fake_list.count.return_value = 1
    fake_list.get_name.return_value = "Nikon DSC D3300"
    fake_camera_cls = SimpleNamespace(autodetect=lambda: fake_list)

    with patch("gphoto2.Camera", fake_camera_cls):
        assert utils.camera_is_connected(settings) is True


def test_camera_is_connected_false_when_empty_even_with_blank_cam_name():
    settings = _make_settings(cam_name="")
    fake_list = MagicMock()
    fake_list.count.return_value = 0
    fake_camera_cls = SimpleNamespace(autodetect=lambda: fake_list)

    with patch("gphoto2.Camera", fake_camera_cls):
        assert utils.camera_is_connected(settings) is False


def test_check_hardware_status_respects_camera_manager_error():
    settings = _make_settings(mock_printer=True)
    cam_mgr = SimpleNamespace(has_error=True)

    with patch("photobooth.utils.camera_is_connected", return_value=True):
        cam_ok, printer_ok = utils.check_hardware_status(settings, camera_manager=cam_mgr)

    assert cam_ok is False
    assert printer_ok is True


def test_printer_cups_disabled_or_paused_is_false():
    settings = _make_settings(enable_hotfolder=False, printer_name="DP_QW410")
    lpstat_p = SimpleNamespace(returncode=0, stdout="la stampante DP_QW410 è disabilitata da ven 05 dic", stderr="")

    with patch("photobooth.utils.subprocess.run", return_value=lpstat_p):
        assert utils.printer_is_connected(settings) is False


def test_printer_cups_idle_usb_unplugged_is_false():
    settings = _make_settings(enable_hotfolder=False, printer_name="Dai_Nippon_Printing_DP_QW410")
    lpstat_p = SimpleNamespace(returncode=0, stdout="printer Dai_Nippon_Printing_DP_QW410 is idle.", stderr="")
    lpstat_v = SimpleNamespace(
        returncode=0,
        stdout="device for Dai_Nippon_Printing_DP_QW410: usb://Dai%20Nippon%20Printing/DP-QW410",
        stderr="",
    )

    with patch("photobooth.utils.subprocess.run", side_effect=[lpstat_p, lpstat_v]), \
            patch("photobooth.utils._is_usb_device_connected", return_value=False):
        assert utils.printer_is_connected(settings) is False


def test_printer_hotfolder_requires_usb_when_not_in_cups(tmp_path):
    settings = _make_settings(
        enable_hotfolder=True,
        printer_hotfolder_path=str(tmp_path),
        printer_name="Dai_Nippon_Printing_DP_QW410",
    )

    with patch("photobooth.utils._check_cups_printer", return_value=(False, False)), \
            patch("photobooth.utils._is_usb_device_connected", return_value=False):
        assert utils.printer_is_connected(settings) is False

    with patch("photobooth.utils._check_cups_printer", return_value=(False, False)), \
            patch("photobooth.utils._is_usb_device_connected", return_value=True):
        assert utils.printer_is_connected(settings) is True


def test_printer_hotfolder_missing_dir_is_false(tmp_path):
    settings = _make_settings(
        enable_hotfolder=True,
        printer_hotfolder_path=str(tmp_path / "missing"),
        printer_name="Dai_Nippon_Printing_DP_QW410",
    )
    assert utils.printer_is_connected(settings) is False


def test_check_hardware_status_respects_printer_error():
    settings = _make_settings(mock_camera=True, mock_printer=True)
    printer = SimpleNamespace(has_error=True)

    cam_ok, printer_ok = utils.check_hardware_status(settings, printer=printer)
    assert cam_ok is True
    assert printer_ok is False


def test_matches_device_tokens_for_dnp_qw410():
    assert utils._matches_device_tokens("Dai_Nippon_Printing_DP_QW410", "Dai Nippon Printing Photo Printer") is True
    assert utils._matches_device_tokens("Dai_Nippon_Printing_DP_QW410", "Apple Internal Keyboard") is False
