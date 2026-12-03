from concurrent.futures import Future, ThreadPoolExecutor
from typing import Optional

from photobooth.settings_manager import Settings

"""
PeopleCounter counts the faces in a shot photo using YuNet, the face detection model of
libfacedetection (https://github.com/ShiqiYu/libfacedetection), through OpenCV's FaceDetectorYN.
The result is used to suggest the number of copies to print.
"""


class PeopleCounter:

    def __init__(self, settings: Settings = None):
        self._settings = settings or Settings()
        self._enabled = self._settings.get_ai_people_counter()
        self._mock = self._settings.get_mock_people_counter()
        self._detector = None
        self._executor = None

    def is_enabled(self) -> bool:
        return self._enabled

    def prepare(self):
        """
        Loads the model once at startup, so the first count does not pay the loading time.
        """
        if not self._enabled or self._mock:
            if self._mock:
                print("Mock people counter enabled. Skipping model loading.")
            return
        try:
            self._load_detector()
        except Exception as e:
            print(f"Warning: people counter unavailable ({e}). Copies will be asked manually.")
            self._enabled = False

    def count_async(self, photo_path: str) -> Optional[Future]:
        """
        Starts counting in background, so detection overlaps with frame choice and upload.
        :return: a Future resolving to the face count (or None on failure), None if disabled
        """
        if not self._enabled:
            return None
        if self._executor is None:
            self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="people-counter")
        return self._executor.submit(self.count, photo_path)

    def count(self, photo_path: str) -> Optional[int]:
        """
        Counts the faces in the given photo.
        :return: number of faces, or None if detection failed
        """
        if not self._enabled:
            return None
        if self._mock:
            return self._settings.get_mock_people_count()

        try:
            import cv2
            from photobooth.consts import PEOPLE_COUNTER_MAX_SIDE, PEOPLE_COUNTER_MIN_FACE_RATIO

            # decoding at half resolution is much faster on DSLR files; EXIF orientation is applied
            img = cv2.imread(photo_path, cv2.IMREAD_REDUCED_COLOR_2)
            if img is None:
                raise ValueError(f"cannot read image {photo_path}")

            height, width = img.shape[:2]
            scale = PEOPLE_COUNTER_MAX_SIDE / max(height, width)
            if scale < 1:
                img = cv2.resize(img, (int(width * scale), int(height * scale)), interpolation=cv2.INTER_AREA)
                height, width = img.shape[:2]

            detector = self._load_detector()
            detector.setInputSize((width, height))
            _, faces = detector.detect(img)
            if faces is None:
                return 0

            # discard tiny boxes, which are almost always false positives in a photobooth shot
            min_side = max(height, width) * PEOPLE_COUNTER_MIN_FACE_RATIO
            return int(sum(1 for face in faces if min(face[2], face[3]) >= min_side))
        except Exception as e:
            print(f"Warning: people counting failed ({e}).")
            return None

    def stop(self):
        if self._executor is not None:
            self._executor.shutdown(wait=False, cancel_futures=True)
            self._executor = None

    def _load_detector(self):
        if self._detector is None:
            import os
            import cv2
            from photobooth.consts import PEOPLE_COUNTER_MODEL_PATH, PEOPLE_COUNTER_NMS_THRESHOLD

            if not os.path.isfile(PEOPLE_COUNTER_MODEL_PATH):
                raise FileNotFoundError(f"model not found at {PEOPLE_COUNTER_MODEL_PATH}")
            self._detector = cv2.FaceDetectorYN.create(
                PEOPLE_COUNTER_MODEL_PATH, "", (320, 320),
                self._settings.get_people_counter_score(), PEOPLE_COUNTER_NMS_THRESHOLD)
        return self._detector
