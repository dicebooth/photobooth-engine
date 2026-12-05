import argparse
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from photobooth.backend.backend_manager import BackendManager
from photobooth.core.runner import Runner
from photobooth.settings_manager import Settings
from photobooth.user_interaction import cli_login_and_select_event

"""
This is the main entry point of the application.
It initializes the Runner class and consequently the necessary management instances.
At the end starts the main execution loop according to ui_mode in settings.yaml.
With --web a mobile web portal is started alongside the selected UI.
"""


def parse_args():
    parser = argparse.ArgumentParser(description="Photobooth Engine")
    parser.add_argument('--web', action='store_true',
                        help="start the mobile web portal, reachable from devices on the same local network")
    parser.add_argument('--web-host', default='0.0.0.0', help="address the web portal binds to (default: 0.0.0.0)")
    parser.add_argument('--web-port', type=int, default=8080, help="web portal port (default: 8080)")
    parser.add_argument('--web-http', action='store_true',
                        help="serve the web portal over plain HTTP")
    return parser.parse_args()


def _create_backend(settings: Settings) -> BackendManager:
    return BackendManager(
        backend_url=settings.get_backend_url(),
        firebase_api_key=settings.get_firebase_api_key(),
        firebase_auth_emulator_host=settings.get_firebase_auth_emulator_host(),
    )


def main():
    args = parse_args()
    settings = Settings()
    ui_mode = settings.get_ui_mode()
    backend = _create_backend(settings)

    if ui_mode == "gui":
        import threading
        import tkinter as tk
        from photobooth.core.folder_manager import AssetManager
        from photobooth.gui.photobooth_gui import GUIUserInterface, PhotoboothGUI

        root = tk.Tk()
        assets = AssetManager()
        gui = PhotoboothGUI(root, assets.get_corners_names())
        gui_adapter = GUIUserInterface(gui, assets.get_corners_names())
        web_ui = None

        if args.web:
            from photobooth.web import setup_web_portal
            web_ui = setup_web_portal(
                assets.get_corners_names(),
                args.web_host,
                args.web_port,
                backend=backend,
                https=not args.web_http,
                delegate=gui_adapter,
                gui=gui,
            )
            gui_adapter = web_ui

        runner = Runner(gui_adapter=gui_adapter, backend=backend)

        def on_event_changed(event, folders):
            framed_dir = folders.get_framed_photos_path() if event else None
            gui.set_event_context(event, framed_dir=framed_dir)
            if web_ui is not None:
                web_ui.set_event_context(event, framed_photos_path=framed_dir)

        def handle_logout():
            backend.logout()
            runner.set_event(None)

        runner.on_event_change(on_event_changed)

        if web_ui is not None:
            web_ui.set_reprint_handler(runner.reprint)
            web_ui.set_event_select_handler(runner.set_event)
            web_ui.set_logout_handler(handle_logout)

        def open_selector():
            gui.open_auth_dialog(backend, on_event_selected=runner.set_event, on_logout=handle_logout)

        gui.set_auth_callbacks(
            on_switch_event=open_selector,
            on_logout=lambda: (handle_logout(), open_selector()),
        )
        gui.set_hardware_sources(runner.camera_manager, runner.printer)
        if web_ui is not None:
            web_ui.set_hardware_sources(runner.camera_manager, runner.printer)

        def engine_thread_func():
            runner.prepare()
            while runner.keep_going():
                try:
                    runner.main_execution()
                except Exception as e:
                    print(f"Error in engine main execution loop: {e}")
                    break

        engine_thread = threading.Thread(target=engine_thread_func, daemon=True)
        engine_thread.start()

        root.after(100, open_selector)
        root.mainloop()
    else:
        ui_adapter = None
        if args.web:
            # in cli mode the portal replaces the terminal prompts
            from photobooth.core.folder_manager import AssetManager
            from photobooth.web import setup_web_portal
            ui_adapter = setup_web_portal(
                AssetManager().get_corners_names(),
                args.web_host,
                args.web_port,
                backend=backend,
                https=not args.web_http,
            )

        runner = Runner(gui_adapter=ui_adapter, backend=backend)

        if ui_adapter is not None:
            def on_event_changed(event, folders):
                framed_dir = folders.get_framed_photos_path() if event else None
                ui_adapter.set_event_context(event, framed_photos_path=framed_dir)

            def handle_logout():
                backend.logout()
                runner.set_event(None)

            runner.on_event_change(on_event_changed)
            ui_adapter.set_hardware_sources(runner.camera_manager, runner.printer)
            ui_adapter.set_reprint_handler(runner.reprint)
            ui_adapter.set_event_select_handler(runner.set_event)
            ui_adapter.set_logout_handler(handle_logout)
            print("In attesa di login Firebase e selezione evento dal Web Portal...")
        else:
            event = cli_login_and_select_event(backend)
            runner.set_event(event)

        runner.prepare()
        while runner.keep_going():
            runner.main_execution()


if __name__ == '__main__':
    main()
