import os

# Paths
SETTINGS_PATH = "./settings.yaml"
TEMP_DATA_PATH = "temp_data.yaml"

# Default configuration values
DEFAULT_PRINT_SIZE = "4x6"
DEFAULT_CAPTURE_MODE = "pc"
DEFAULT_CAMERA_CONNECTION = "usb"
DEFAULT_MOCK_CAMERA = False
DEFAULT_MOCK_PRINTER = False
DEFAULT_ENABLE_HOTFOLDER = False
DEFAULT_PREVIEW_PRE_FRAME = True
DEFAULT_PREVIEW_POST_FRAME = True
DEFAULT_TERMINAL_PREVIEW = False
DEFAULT_TERMINAL_PREVIEW_ROWS = 0
DEFAULT_MIN_NUM_PHOTOS = 1
DEFAULT_MAX_NUM_PHOTOS = 99
DEFAULT_WARN_NUM_PHOTOS = 20
DEFAULT_MOCK_CAMERA_FOLDER = "./test/assets/in"
DEFAULT_MOCK_CAMERA_PHOTO = "CODEMI25_0305_01.jpg"
DEFAULT_FRAME_PATH = "test/assets/frame.png"

# AI people counter (libfacedetection YuNet model via OpenCV)
DEFAULT_AI_PEOPLE_COUNTER = True
DEFAULT_MOCK_PEOPLE_COUNTER = False
DEFAULT_MOCK_PEOPLE_COUNT = 2
DEFAULT_PEOPLE_COUNTER_SCORE = 0.7  # min confidence for a face to be counted
PEOPLE_COUNTER_MODEL_PATH = os.path.join(os.path.dirname(__file__), 'models', 'face_detection_yunet_2023mar.onnx')
PEOPLE_COUNTER_NMS_THRESHOLD = 0.3
PEOPLE_COUNTER_MAX_SIDE = 1600  # photo is downscaled to this long side before detection
PEOPLE_COUNTER_MIN_FACE_RATIO = 0.02  # faces smaller than this fraction of the long side are ignored

# Logger settings
LOGGER_NAME = "photobooth.upload"
UPLOAD_LOG_FILE = "photobooth-upload.log"

# Backend defaults
DEFAULT_BACKEND_URL = "http://localhost:8000"
DEFAULT_CLIENT_ID = "agent"
DEFAULT_TIMEOUT = (5.0, 30.0)
DEFAULT_ENABLE_BACKEND = True

# Camera/WiFi settings
CAMERA_EVENT_TIMEOUT_MS = 1000
CAMERA_RETRY_DELAY_SEC = 2
WIFI_POLL_DELAY_SEC = 0.5

# Image manipulation
FINAL_PADDING_PERCENTAGE = 98
IMAGE_SIZE_4X3 = (2000, 1500)
IMAGE_SIZE_4X6 = (2000, 3000)
ALPHA_THRESHOLD = 128
PADDING_BACKGROUND_COLOR = (240, 240, 240)

# Printer options mapping
POSSIBLE_PRINTER_OPTIONS = {
    "StpiShrinkOutput": ["Shrink", "Crop", "Expand"],  # Opzione Gutenprint (se disponibile)
    "fit-to-page": [True, False],  # Opzione CUPS standard
    "scaling": list(range(1, 201)),  # Percentuale di ridimensionamento (1-200)
    "ImageableArea": ["Auto", "Custom"],  # Area stampabile
    "fitplot": [True, False],  # Adattamento immagine alla pagina
    "crop-to-fit": [True, False],  # Ritaglio immagine per adattarla alla pagina
    "page-border": ["None", "Single", "Double", "Thick"],  # Aggiunta di bordi
}

BEST_OPTION_VALUE = {
    "StpiShrinkOutput": "Shrink",
    "fit-to-page": True,  # Opzione CUPS standard
    "scaling": 100,  # Percentuale di ridimensionamento (1-200)
    "ImageableArea": "Auto",  # Area stampabile
    "fitplot": True,  # Adattamento immagine alla pagina
    "crop-to-fit": False,  # Ritaglio immagine per adattarla alla pagina
    "page-border": "None",  # Aggiunta di bordi
}
