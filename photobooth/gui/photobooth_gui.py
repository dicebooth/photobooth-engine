"""
Photobooth GUI module using Tkinter.
"""
import tkinter as tk
from tkinter import ttk
import os
import threading
import queue
from PIL import Image, ImageTk

from photobooth.consts import HARDWARE_CHECK_INTERVAL_SEC
from photobooth.settings_manager import Settings
from photobooth.utils import check_hardware_status


class PhotoboothGUI:
    """
    Graphical User Interface for the Photobooth Engine.
    Provides camera and printer status indicators, last photo preview,
    photo approval/rejection controls, copy count selector, and a bottom gallery carousel.
    """

    def __init__(self, root: tk.Tk, effect_list: list = None):
        self.root = root
        self.root.title("Photobooth Engine")
        self.root.geometry("1024x720")
        self.root.minsize(850, 600)

        self._settings = Settings()
        self.effect_list = effect_list or []

        # Inter-thread communication queues
        self.action_queue = queue.Queue()
        self.response_queue = queue.Queue()
        # Which answer the engine is waiting for ('approval', 'copies' or None).
        # Guards against double answers when both the GUI and the web portal are active.
        self._awaiting = None
        self._response_lock = threading.Lock()

        # Internal state variables
        self.camera_connected = False
        self.printer_connected = False
        self._camera_manager = None
        self._printer = None
        self._stop_status_checker = threading.Event()
        self.current_photo_path = None
        self._photo_image_ref = None
        self._auth_dialog = None
        self._on_switch_event_cb = None
        self._on_logout_cb = None
        self._framed_dir = None

        # Carousel photo gallery list: stores items as (image_or_path, thumbnail_photo_ref)
        self.gallery_items = []
        self.selected_item_index = None

        # Build UI layout
        self._setup_styles()
        self._build_header()
        self._build_main_area()
        self._build_carousel()
        self._build_statusbar()

        # Hide main window until login and event selection complete
        self.root.withdraw()

        # Start background hardware status checker and main-thread UI queue pump
        self._drain_action_queue()
        self._start_status_checker()

    def run_on_ui(self, fn):
        """Schedule a callable to run on the Tkinter main thread (safe from any background thread)."""
        self.action_queue.put(fn)

    def _drain_action_queue(self):
        while True:
            try:
                fn = self.action_queue.get_nowait()
            except queue.Empty:
                break
            try:
                fn()
            except Exception as exc:
                print(f"Error in GUI callback: {exc}")
        self.root.after(30, self._drain_action_queue)

    def _load_existing_framed_photos(self, framed_dir: str = None):
        try:
            if framed_dir is None:
                from photobooth.core.folder_manager import FolderManager
                folder_mgr = FolderManager(self._settings.get_main_folder_path())
                framed_dir = folder_mgr.get_framed_photos_path()
            self._framed_dir = framed_dir
            self.gallery_items.clear()
            self.selected_item_index = None
            self._rebuild_carousel_widgets()
            if framed_dir and os.path.exists(framed_dir):
                files = [f for f in os.listdir(framed_dir) if f.lower().endswith(('.jpg', '.jpeg', '.png'))]
                import re
                def natural_sort_key(s):
                    return [int(text) if text.isdigit() else text.lower() for text in re.split(r'(\d+)', s)]
                files.sort(key=natural_sort_key)

                # Add files so newest (last sorted) ends up at index 0 on left
                for f in files:
                    full_p = os.path.join(framed_dir, f)
                    self.add_photo_to_carousel(full_p)
        except Exception as e:
            print(f"Error loading existing framed photos into carousel: {e}")

    def set_auth_callbacks(self, on_switch_event=None, on_logout=None):
        self._on_switch_event_cb = on_switch_event
        self._on_logout_cb = on_logout

    def set_event_context(self, event: dict = None, framed_dir: str = None):
        """Thread-safe update of the active event title and carousel folder."""
        def _apply():
            if event:
                self.title_lbl.config(text=f"PHOTOBOOTH ENGINE · {event.get('name', '')}")
                self.root.title(f"Photobooth Engine - {event.get('name', '')}")
                self._load_existing_framed_photos(framed_dir)
                if self._auth_dialog is not None and self._auth_dialog.winfo_exists():
                    self._auth_dialog.destroy()
                    self._auth_dialog = None
                self.root.deiconify()
                self.root.lift()
            else:
                self.title_lbl.config(text="PHOTOBOOTH ENGINE")
                self.root.title("Photobooth Engine")
                self.gallery_items.clear()
                self.selected_item_index = None
                self._rebuild_carousel_widgets()
                self.root.withdraw()
        self.run_on_ui(_apply)

    def open_auth_dialog(self, backend, on_event_selected, on_logout=None):
        """Show modal Firebase Login + Event Selection dialog on the Tkinter main thread."""
        if self._auth_dialog is not None and self._auth_dialog.winfo_exists():
            self._auth_dialog.lift()
            return

        root_visible = bool(self.root.winfo_viewable())
        dlg = tk.Toplevel(self.root)
        dlg.title("Accesso e Selezione Evento")
        dlg.geometry("460x480")
        dlg.configure(bg="#1E1E24")
        if root_visible:
            dlg.transient(self.root)
            dlg.grab_set()
        else:
            dlg.protocol("WM_DELETE_WINDOW", self.root.destroy)
        self._auth_dialog = dlg

        container = ttk.Frame(dlg, style="Main.TFrame", padding=20)
        container.pack(fill=tk.BOTH, expand=True)

        def _clear():
            for w in container.winfo_children():
                w.destroy()

        def _show_login(error_msg: str = ""):
            _clear()
            ttk.Label(container, text="Login Firebase", style="Section.TLabel", background="#1E1E24").pack(anchor=tk.W, pady=(0, 14))

            ttk.Label(container, text="Email", style="Sidebar.TLabel", background="#1E1E24").pack(anchor=tk.W)
            email_var = tk.StringVar()
            email_entry = ttk.Entry(container, textvariable=email_var)
            email_entry.pack(fill=tk.X, pady=(4, 12))

            ttk.Label(container, text="Password", style="Sidebar.TLabel", background="#1E1E24").pack(anchor=tk.W)
            pwd_var = tk.StringVar()
            pwd_entry = ttk.Entry(container, textvariable=pwd_var, show="*")
            pwd_entry.pack(fill=tk.X, pady=(4, 14))

            err_lbl = ttk.Label(container, text=error_msg, foreground="#EF5350", background="#1E1E24")
            err_lbl.pack(anchor=tk.W, pady=(0, 10))

            submit_btn = ttk.Button(container, text="Accedi", style="Print.TButton")
            submit_btn.pack(fill=tk.X, ipady=6)

            def _do_login(_event=None):
                email = email_var.get().strip()
                pwd = pwd_var.get()
                if not email or not pwd:
                    err_lbl.config(text="Inserisci email e password.")
                    return
                submit_btn.config(state=tk.DISABLED, text="Accesso in corso...")
                err_lbl.config(text="")

                def _worker():
                    try:
                        backend.sign_in(email, pwd)
                        self.run_on_ui(_show_events)
                    except Exception as exc:
                        self.run_on_ui(lambda m=str(exc): _show_login(f"Autenticazione fallita: {m}"))

                threading.Thread(target=_worker, daemon=True).start()

            submit_btn.config(command=_do_login)
            pwd_entry.bind("<Return>", _do_login)
            email_entry.focus_set()

        def _show_events():
            _clear()
            top = ttk.Frame(container, style="Main.TFrame")
            top.pack(fill=tk.X, pady=(0, 12))
            ttk.Label(top, text="Seleziona Evento", style="Section.TLabel", background="#1E1E24").pack(side=tk.LEFT)

            def _do_logout():
                backend.logout()
                if on_logout:
                    on_logout()
                _show_login()

            ttk.Button(top, text="Esci", command=_do_logout).pack(side=tk.RIGHT)
            status_lbl = ttk.Label(container, text="Caricamento eventi...", style="Sidebar.TLabel", background="#1E1E24")
            status_lbl.pack(anchor=tk.W, pady=(0, 8))

            list_frame = ttk.Frame(container, style="Main.TFrame")
            list_frame.pack(fill=tk.BOTH, expand=True)

            def _render_events(events, error_msg=None):
                if not dlg.winfo_exists():
                    return
                for w in list_frame.winfo_children():
                    w.destroy()
                if error_msg:
                    status_lbl.config(text=f"Errore: {error_msg}", foreground="#EF5350")
                    ttk.Button(list_frame, text="Riprova", command=_show_events).pack(pady=8)
                    return
                if not events:
                    status_lbl.config(text="Nessun evento disponibile per questo account.")
                    ttk.Button(list_frame, text="Ricarica", command=_show_events).pack(pady=8)
                    return

                if len(events) == 1 and not root_visible:
                    _select(events[0])
                    return

                status_lbl.config(text=f"Account: {backend.user_email or ''}", foreground="#B0B0C0")
                for ev in events:
                    city = f" · {ev['city']}" if ev.get("city") else ""
                    label = f"{ev['name']}{city}"
                    btn = ttk.Button(
                        list_frame,
                        text=label,
                        style="Print.TButton",
                        command=lambda chosen=ev: _select(chosen),
                    )
                    btn.pack(fill=tk.X, pady=4, ipady=6)

            def _select(ev):
                if dlg.winfo_exists():
                    dlg.destroy()
                self._auth_dialog = None
                on_event_selected(ev)

            def _fetch():
                try:
                    evs = backend.get_events()
                    self.run_on_ui(lambda: _render_events(evs))
                except Exception as exc:
                    self.run_on_ui(lambda m=str(exc): _render_events([], error_msg=m))

            threading.Thread(target=_fetch, daemon=True).start()

        if backend.is_authenticated:
            _show_events()
        else:
            _show_login()


    def _setup_styles(self):
        self.root.configure(bg="#1E1E24")
        self.style = ttk.Style()
        self.style.theme_use("clam")

        self.style.configure("Header.TFrame", background="#121216")
        self.style.configure("Main.TFrame", background="#1E1E24")
        self.style.configure("Sidebar.TFrame", background="#282830")
        self.style.configure("Carousel.TFrame", background="#18181F")

        self.style.configure("Title.TLabel", background="#121216", foreground="#FFFFFF", font=("Helvetica", 16, "bold"))
        self.style.configure("HeaderStatus.TLabel", background="#121216", foreground="#E0E0E0", font=("Helvetica", 11))
        self.style.configure("Section.TLabel", background="#282830", foreground="#FFFFFF", font=("Helvetica", 13, "bold"))
        self.style.configure("Sidebar.TLabel", background="#282830", foreground="#B0B0C0", font=("Helvetica", 11))

        self.style.configure("Approve.TButton", font=("Helvetica", 12, "bold"), background="#2E7D32", foreground="#FFFFFF")
        self.style.map("Approve.TButton", background=[("active", "#388E3C"), ("disabled", "#1B3E1E")])

        self.style.configure("Reject.TButton", font=("Helvetica", 12, "bold"), background="#C62828", foreground="#FFFFFF")
        self.style.map("Reject.TButton", background=[("active", "#D32F2F"), ("disabled", "#5C1313")])

        self.style.configure("Print.TButton", font=("Helvetica", 12, "bold"), background="#0288D1", foreground="#FFFFFF")
        self.style.map("Print.TButton", background=[("active", "#039BE5"), ("disabled", "#01456B")])

    def _build_header(self):
        header = ttk.Frame(self.root, style="Header.TFrame", padding=(16, 12))
        header.pack(side=tk.TOP, fill=tk.X)

        self.title_lbl = ttk.Label(header, text="PHOTOBOOTH ENGINE", style="Title.TLabel")
        self.title_lbl.pack(side=tk.LEFT)

        indicators_frame = ttk.Frame(header, style="Header.TFrame")
        indicators_frame.pack(side=tk.RIGHT)

        ttk.Button(
            indicators_frame,
            text="Cambia evento",
            command=lambda: self._on_switch_event_cb() if self._on_switch_event_cb else None,
        ).pack(side=tk.LEFT, padx=(0, 8))

        ttk.Button(
            indicators_frame,
            text="Logout",
            command=lambda: self._on_logout_cb() if self._on_logout_cb else None,
        ).pack(side=tk.LEFT, padx=(0, 16))

        # Camera Indicator
        self.cam_indicator = tk.Canvas(indicators_frame, width=16, height=16, bg="#121216", highlightthickness=0)
        self.cam_indicator.pack(side=tk.LEFT, padx=(0, 6))
        self.cam_dot = self.cam_indicator.create_oval(2, 2, 14, 14, fill="#D32F2F", outline="")

        cam_text = ttk.Label(indicators_frame, text="Fotocamera", style="HeaderStatus.TLabel")
        cam_text.pack(side=tk.LEFT, padx=(0, 6))

        self.cam_conn_icon = tk.Canvas(indicators_frame, width=18, height=18, bg="#121216", highlightthickness=0)
        self.cam_conn_icon.pack(side=tk.LEFT, padx=(0, 20))
        self._cam_conn_mode = None
        self.update_camera_connection_mode(self._settings.get_camera_connection())

        # Printer Indicator
        self.print_indicator = tk.Canvas(indicators_frame, width=16, height=16, bg="#121216", highlightthickness=0)
        self.print_indicator.pack(side=tk.LEFT, padx=(0, 6))
        self.print_dot = self.print_indicator.create_oval(2, 2, 14, 14, fill="#D32F2F", outline="")

        print_text = ttk.Label(indicators_frame, text="Stampante", style="HeaderStatus.TLabel")
        print_text.pack(side=tk.LEFT)

    def _build_main_area(self):
        main_frame = ttk.Frame(self.root, style="Main.TFrame", padding=12)
        main_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        # Left Panel: Image Preview
        left_panel = ttk.Frame(main_frame, style="Main.TFrame")
        left_panel.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 8))

        preview_title = ttk.Label(left_panel, text="Anteprima Foto", font=("Helvetica", 14, "bold"), background="#1E1E24", foreground="#FFFFFF")
        preview_title.pack(side=tk.TOP, anchor=tk.W, pady=(0, 8))

        self.preview_container = tk.Frame(left_panel, bg="#101014", bd=2, relief=tk.SUNKEN)
        self.preview_container.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        self.preview_container.bind("<Configure>", self._on_preview_resize)

        self.preview_label = tk.Label(self.preview_container, bg="#101014", text="Nessuna foto da mostrare", fg="#606070", font=("Helvetica", 13))
        self.preview_label.pack(fill=tk.BOTH, expand=True)

        # Right Panel: Sidebar Controls
        sidebar = ttk.Frame(main_frame, style="Sidebar.TFrame", width=280, padding=16)
        sidebar.pack(side=tk.RIGHT, fill=tk.Y)
        sidebar.pack_propagate(False)

        side_title = ttk.Label(sidebar, text="Controlli", style="Section.TLabel")
        side_title.pack(side=tk.TOP, anchor=tk.W, pady=(0, 16))

        # Photo Decision Section
        decision_label = ttk.Label(sidebar, text="Approvazione Foto", style="Sidebar.TLabel")
        decision_label.pack(side=tk.TOP, anchor=tk.W, pady=(8, 4))

        self.btn_approve = ttk.Button(sidebar, text="✔ Approva (Y)", style="Approve.TButton", state=tk.DISABLED, command=self._on_approve)
        self.btn_approve.pack(side=tk.TOP, fill=tk.X, pady=4, ipady=6)

        self.btn_reject = ttk.Button(sidebar, text="✖ Scarta (N)", style="Reject.TButton", state=tk.DISABLED, command=self._on_reject)
        self.btn_reject.pack(side=tk.TOP, fill=tk.X, pady=4, ipady=6)

        ttk.Separator(sidebar, orient=tk.HORIZONTAL).pack(side=tk.TOP, fill=tk.X, pady=16)

        # Print Copies Section
        copies_label = ttk.Label(sidebar, text="Numero Copie da Stampare", style="Sidebar.TLabel")
        copies_label.pack(side=tk.TOP, anchor=tk.W, pady=(8, 4))

        copies_frame = ttk.Frame(sidebar, style="Sidebar.TFrame")
        copies_frame.pack(side=tk.TOP, fill=tk.X, pady=4)

        min_copies = self._settings.get_min_num_photos()
        max_copies = self._settings.get_max_num_photos()

        self.spin_copies = tk.Spinbox(copies_frame, from_=min_copies, to=max_copies, font=("Helvetica", 14), width=6, state="disabled", justify=tk.CENTER)
        self.spin_copies.pack(side=tk.LEFT, padx=(0, 8))

        self.btn_confirm_copies = ttk.Button(sidebar, text="🖨 Conferma Stampa", style="Print.TButton", state=tk.DISABLED, command=self._on_confirm_copies)
        self.btn_confirm_copies.pack(side=tk.TOP, fill=tk.X, pady=(8, 4), ipady=6)

        self.btn_back = ttk.Button(sidebar, text="↩ Indietro", style="Reject.TButton", state=tk.DISABLED, command=self._on_back)
        self.btn_back.pack(side=tk.TOP, fill=tk.X, pady=4, ipady=6)

        ttk.Separator(sidebar, orient=tk.HORIZONTAL).pack(side=tk.TOP, fill=tk.X, pady=16)

        # Status / Instructions Info Box
        self.info_lbl = ttk.Label(sidebar, text="In attesa di scatto...", style="Sidebar.TLabel", wraplength=240)
        self.info_lbl.pack(side=tk.TOP, anchor=tk.W)

    def _build_carousel(self):
        self.carousel_container = ttk.Frame(self.root, style="Carousel.TFrame", padding=(12, 4))
        self.carousel_container.pack(side=tk.TOP, fill=tk.X)

        header_frame = ttk.Frame(self.carousel_container, style="Carousel.TFrame")
        header_frame.pack(side=tk.TOP, fill=tk.X)

        lbl = ttk.Label(header_frame, text="Galleria Scatti", font=("Helvetica", 10, "bold"), background="#18181F", foreground="#A0A0B0")
        lbl.pack(side=tk.LEFT)

        # Toggle Button (Center Arrow)
        self.carousel_expanded = False
        self.btn_toggle_carousel = tk.Button(
            header_frame,
            text="▲",
            font=("Helvetica", 11, "bold"),
            bg="#18181F",
            fg="#F57C00",
            activebackground="#282830",
            activeforeground="#FF9800",
            bd=0,
            relief=tk.FLAT,
            cursor="hand2",
            command=self._toggle_carousel
        )
        self.btn_toggle_carousel.pack(side=tk.TOP, anchor=tk.CENTER)

        # Body frame containing scrollable canvas and scrollbar (collapsed by default)
        self.carousel_body = ttk.Frame(self.carousel_container, style="Carousel.TFrame")


        # Horizontal Scrollable Canvas
        self.carousel_canvas = tk.Canvas(self.carousel_body, height=95, bg="#18181F", highlightthickness=0)
        self.carousel_canvas.pack(side=tk.TOP, fill=tk.X, expand=True)

        self.carousel_scrollbar = ttk.Scrollbar(self.carousel_body, orient=tk.HORIZONTAL, command=self.carousel_canvas.xview)
        self.carousel_canvas.configure(xscrollcommand=self.carousel_scrollbar.set)
        self.carousel_scrollbar.pack(side=tk.BOTTOM, fill=tk.X)

        self.carousel_inner = tk.Frame(self.carousel_canvas, bg="#18181F")
        self.carousel_canvas.create_window((0, 0), window=self.carousel_inner, anchor=tk.NW)

        self.carousel_inner.bind("<Configure>", lambda e: self.carousel_canvas.configure(scrollregion=self.carousel_canvas.bbox("all")))

    def _toggle_carousel(self):
        if self.carousel_expanded:
            self.carousel_body.pack_forget()
            self.btn_toggle_carousel.config(text="▲")
            self.carousel_expanded = False
        else:
            self.carousel_body.pack(side=tk.TOP, fill=tk.X, expand=True, pady=(4, 0))
            self.btn_toggle_carousel.config(text="▼")
            self.carousel_expanded = True


    def _build_statusbar(self):
        statusbar = ttk.Frame(self.root, style="Header.TFrame", padding=(12, 4))
        statusbar.pack(side=tk.BOTTOM, fill=tk.X)

        self.status_text = ttk.Label(statusbar, text="Pronto", style="HeaderStatus.TLabel")
        self.status_text.pack(side=tk.LEFT)

    def add_photo_to_carousel(self, image_or_path):
        """
        Adds a new photo to the carousel at the leftmost position (index 0) and selects it automatically.
        """
        try:
            if isinstance(image_or_path, str) and os.path.exists(image_or_path):
                img = Image.open(image_or_path)
            elif isinstance(image_or_path, Image.Image):
                img = image_or_path
            else:
                return
        except Exception as e:
            print(f"Error loading carousel thumbnail: {e}")
            return

        # Generate 80x80 thumbnail
        thumb_img = img.copy()
        thumb_img.thumbnail((80, 80), Image.Resampling.LANCZOS)
        thumb_photo = ImageTk.PhotoImage(thumb_img)

        item = {
            "image_or_path": image_or_path,
            "thumb_photo": thumb_photo,
            "widget_frame": None,
            "label": None
        }

        # Insert at top/left (index 0)
        self.gallery_items.insert(0, item)
        self._rebuild_carousel_widgets()
        self.select_carousel_item(0)

    def _rebuild_carousel_widgets(self):
        for child in self.carousel_inner.winfo_children():
            child.destroy()

        for idx, item in enumerate(self.gallery_items):
            frame = tk.Frame(self.carousel_inner, bg="#282830", bd=2, relief=tk.RAISED, cursor="hand2")
            frame.pack(side=tk.LEFT, padx=4, pady=2)

            lbl = tk.Label(frame, image=item["thumb_photo"], bg="#101014")
            lbl.pack(fill=tk.BOTH, expand=True)

            item["widget_frame"] = frame
            item["label"] = lbl

            # Bind click events
            frame.bind("<Button-1>", lambda e, index=idx: self.select_carousel_item(index))
            lbl.bind("<Button-1>", lambda e, index=idx: self.select_carousel_item(index))

    def select_carousel_item(self, index: int):
        if not self.gallery_items or index < 0 or index >= len(self.gallery_items):
            return

        self.selected_item_index = index

        # Highlight selected thumbnail with yellow border
        for idx, item in enumerate(self.gallery_items):
            if idx == index:
                item["widget_frame"].config(bg="#F57C00", bd=3)
            else:
                item["widget_frame"].config(bg="#282830", bd=2)

        # Display preview of selected item
        selected_item = self.gallery_items[index]
        self.show_preview(selected_item["image_or_path"])

    def set_status_message(self, text: str):
        self.status_text.config(text=text)

    def set_hardware_sources(self, camera_manager=None, printer=None):
        """Attach runtime camera and printer managers so hardware errors are reflected immediately."""
        self._camera_manager = camera_manager
        self._printer = printer

    def update_camera_connection_mode(self, mode: str):
        """Draw a white USB or WiFi icon next to the camera indicator."""
        normalized = (mode or "usb").strip().lower()
        if normalized == self._cam_conn_mode:
            return
        self._cam_conn_mode = normalized
        try:
            c = self.cam_conn_icon
            c.delete("all")
            if normalized == "wifi":
                # White WiFi waves + dot
                c.create_arc(1, 3, 17, 19, start=45, extent=90, style=tk.ARC, outline="#FFFFFF", width=1.6)
                c.create_arc(3.5, 6, 14.5, 17, start=45, extent=90, style=tk.ARC, outline="#FFFFFF", width=1.6)
                c.create_arc(6, 9, 12, 15, start=45, extent=90, style=tk.ARC, outline="#FFFFFF", width=1.6)
                c.create_oval(7.5, 13, 10.5, 16, fill="#FFFFFF", outline="")
            else:
                # White USB trident icon
                c.create_line(9, 14, 9, 4, fill="#FFFFFF", width=1.6)
                c.create_polygon(9, 1.5, 6.5, 5, 11.5, 5, fill="#FFFFFF", outline="")
                c.create_oval(7, 13.5, 11, 17, fill="#FFFFFF", outline="")
                c.create_line(9, 12, 4.5, 9, 4.5, 6.5, fill="#FFFFFF", width=1.4)
                c.create_rectangle(3, 4.5, 6, 7.5, fill="#FFFFFF", outline="")
                c.create_line(9, 10, 13.5, 7.5, 13.5, 6, fill="#FFFFFF", width=1.4)
                c.create_oval(12, 4, 15, 7, fill="#FFFFFF", outline="")
        except tk.TclError:
            pass

    def update_camera_status(self, connected: bool):
        self.camera_connected = connected
        color = "#388E3C" if connected else "#D32F2F"
        try:
            self.cam_indicator.itemconfig(self.cam_dot, fill=color)
        except tk.TclError:
            pass

    def update_printer_status(self, connected: bool):
        self.printer_connected = connected
        color = "#388E3C" if connected else "#D32F2F"
        try:
            self.print_indicator.itemconfig(self.print_dot, fill=color)
        except tk.TclError:
            pass

    def _start_status_checker(self):
        def check_loop():
            while not self._stop_status_checker.is_set():
                cam_ok, printer_ok = check_hardware_status(
                    self._settings,
                    camera_manager=self._camera_manager,
                    printer=self._printer,
                )
                self.run_on_ui(lambda c=cam_ok: self.update_camera_status(c))
                self.run_on_ui(lambda p=printer_ok: self.update_printer_status(p))
                self._stop_status_checker.wait(HARDWARE_CHECK_INTERVAL_SEC)

        threading.Thread(target=check_loop, daemon=True).start()

    def show_preview(self, image_or_path):
        if isinstance(image_or_path, str) and os.path.exists(image_or_path):
            self.current_photo_path = image_or_path
            try:
                img = Image.open(image_or_path)
            except Exception as e:
                print(f"Error loading image preview: {e}")
                return
        elif isinstance(image_or_path, Image.Image):
            img = image_or_path
            self.current_photo_path = None
        else:
            return

        self._current_pil_img = img.copy()
        self._render_preview()

    def _on_preview_resize(self, event):
        if hasattr(self, '_current_pil_img') and self._current_pil_img:
            self._render_preview()

    def _render_preview(self):
        if not hasattr(self, '_current_pil_img') or not self._current_pil_img:
            return

        w = self.preview_container.winfo_width()
        h = self.preview_container.winfo_height()

        if w <= 10 or h <= 10:
            w, h = 600, 450

        img = self._current_pil_img.copy()
        img.thumbnail((w - 8, h - 8), Image.Resampling.LANCZOS)

        photo = ImageTk.PhotoImage(img)
        self._photo_image_ref = photo
        self.preview_label.config(image=photo, text="")

    def enable_approval(self):
        self.btn_approve.config(state=tk.NORMAL)
        self.btn_reject.config(state=tk.NORMAL)
        self.info_lbl.config(text="Approva o scarta la foto scattata.")
        self.set_status_message("In attesa di approvazione foto...")

    def disable_approval(self):
        self.btn_approve.config(state=tk.DISABLED)
        self.btn_reject.config(state=tk.DISABLED)

    def enable_copies(self):
        self.spin_copies.config(state="normal")
        self.btn_confirm_copies.config(state=tk.NORMAL)
        self.btn_back.config(state=tk.NORMAL)
        self.info_lbl.config(text="Seleziona il numero di copie e conferma la stampa.")
        self.set_status_message("In attesa scelta numero copie...")

    def disable_copies(self):
        self.spin_copies.config(state="disabled")
        self.btn_confirm_copies.config(state=tk.DISABLED)
        self.btn_back.config(state=tk.DISABLED)

    def submit_response(self, kind: str, value) -> bool:
        """
        Delivers an answer to the engine if it is waiting for that kind of answer.
        Thread-safe: called by GUI buttons and by the web portal.
        :param kind: 'approval' or 'copies'
        :param value: bool for approval, int for copies
        :return: True if the answer has been accepted
        """
        with self._response_lock:
            if self._awaiting != kind:
                return False
            self._awaiting = None
            self.response_queue.put(value)

        if kind == 'approval':
            self.run_on_ui(self.disable_approval)
        else:
            self.run_on_ui(self.disable_copies)
        return True

    def _on_approve(self):
        self.submit_response('approval', True)

    def _on_reject(self):
        self.submit_response('approval', False)

    def _on_confirm_copies(self):
        try:
            val = int(self.spin_copies.get())
            min_num = self._settings.get_min_num_photos()
            max_num = self._settings.get_max_num_photos()
            if min_num <= val <= max_num:
                self.submit_response('copies', val)
            else:
                self.info_lbl.config(text=f"Numero copie deve essere tra {min_num} e {max_num}.")
        except ValueError:
            self.info_lbl.config(text="Inserisci un numero valido.")

    def _on_back(self):
        # None means: undo the approval and show the framed photo again
        self.submit_response('copies', None)

    def remove_last_carousel_item(self):
        """
        Removes the most recent item (at index 0) from the carousel and resets preview if empty.
        """
        if self.gallery_items:
            self.gallery_items.pop(0)
            self._rebuild_carousel_widgets()
            if self.gallery_items:
                self.select_carousel_item(0)
            else:
                self.current_photo_path = None
                if hasattr(self, '_current_pil_img'):
                    self._current_pil_img = None
                self.preview_label.config(image="", text="Nessuna foto da mostrare")

    def request_approval(self, photo_path_or_img) -> bool:
        with self._response_lock:
            self._awaiting = 'approval'
        self.run_on_ui(lambda: self.add_photo_to_carousel(photo_path_or_img))
        self.run_on_ui(self.enable_approval)
        res = self.response_queue.get()
        if not res:
            self.run_on_ui(self.remove_last_carousel_item)
        return res

    def request_copies(self) -> int:
        with self._response_lock:
            self._awaiting = 'copies'
        self.run_on_ui(self.enable_copies)
        res = self.response_queue.get()
        return res



class GUIUserInterface:
    """
    Adapter class for UserInterface when running in GUI mode.
    Maintains compatibility with Runner and engine calls.
    """

    def __init__(self, gui: PhotoboothGUI, polaroid_effect_list: list):
        self.gui = gui
        self.effect_list = polaroid_effect_list
        self._settings = Settings()

    def confirm_shot(self, photo_path, os_platform) -> bool:
        return self.gui.request_approval(photo_path)

    def show_preview_image(self, preview_img) -> bool:
        return self.gui.request_approval(preview_img)

    def choose_times_to_print(self):
        """
        :return: number of copies, or None if the user went back to the photo approval
        """
        times = self.gui.request_copies()
        if times is None:
            # the photo will be added again to the carousel when shown for approval
            self.gui.run_on_ui(self.gui.remove_last_carousel_item)
        return times

    def choose_polaroid_effect(self) -> str:
        if not self.effect_list:
            return ""
        return self.effect_list[0] + ".png"

    def wait_for_camera_shutter(self):
        self.gui.run_on_ui(lambda: self.gui.set_status_message("Pronto! Premi il pulsante sulla fotocamera per scattare."))
        self.gui.run_on_ui(lambda: self.gui.info_lbl.config(text="Premi il pulsante sulla fotocamera."))

    def press_to_shoot(self):
        self.gui.run_on_ui(lambda: self.gui.set_status_message("Premi per scattare..."))
        self.gui.run_on_ui(lambda: self.gui.info_lbl.config(text="In attesa di scatto..."))

    def notify_shot_taken(self):
        self.gui.run_on_ui(lambda: self.gui.set_status_message("Foto acquisita con successo."))

    def visualize_current_photos(self, path):
        photos_list = os.listdir(path)
        if photos_list:
            return os.path.join(path, photos_list[0])
        return ""
