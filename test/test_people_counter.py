import builtins

import pytest
from PIL import Image

from photobooth.core.people_counter import PeopleCounter
from photobooth.user_interaction import UserInterface

GROUP_PHOTO = './test/assets/in/CODEMI25_0305_01.jpg'  # 14 people


class FakeSettings:
    """In-memory replacement of Settings, so tests do not depend on settings.yaml."""

    def __init__(self, **overrides):
        self.values = {
            'ai_people_counter': True,
            'mock_people_counter': False,
            'mock_people_count': 3,
            'people_counter_score': 0.7,
            'min_num_photos': 1,
            'max_num_photos': 50,
            'warn_num_photos': 20,
        }
        self.values.update(overrides)

    def __getattr__(self, name):
        key = name.removeprefix('get_')
        if key in self.values:
            return lambda: self.values[key]
        raise AttributeError(name)


def make_ui(settings, answers):
    ui = UserInterface([])
    ui._settings = settings
    answers = iter(answers)
    return ui, (lambda *_: next(answers))


# ---------- PeopleCounter ----------

def test_counts_group_photo():
    counter = PeopleCounter(FakeSettings())
    counter.prepare()
    assert counter.count(GROUP_PHOTO) == 14


def test_no_faces_returns_zero(tmp_path):
    empty_photo = str(tmp_path / 'empty.jpg')
    Image.new('RGB', (3000, 2000), (240, 240, 240)).save(empty_photo)
    assert PeopleCounter(FakeSettings()).count(empty_photo) == 0


def test_count_async():
    counter = PeopleCounter(FakeSettings())
    assert counter.count_async(GROUP_PHOTO).result() == 14
    counter.stop()


def test_mock_skips_model():
    counter = PeopleCounter(FakeSettings(mock_people_counter=True))
    counter.prepare()
    assert counter._detector is None
    assert counter.count('does/not/exist.jpg') == 3


def test_disabled_returns_none():
    counter = PeopleCounter(FakeSettings(ai_people_counter=False))
    assert counter.count(GROUP_PHOTO) is None
    assert counter.count_async(GROUP_PHOTO) is None


def test_unreadable_photo_returns_none():
    assert PeopleCounter(FakeSettings()).count('does/not/exist.jpg') is None


def test_missing_model_disables_counter(monkeypatch):
    monkeypatch.setattr('photobooth.consts.PEOPLE_COUNTER_MODEL_PATH', 'missing.onnx')
    counter = PeopleCounter(FakeSettings())
    counter.prepare()
    assert not counter.is_enabled()
    assert counter.count_async(GROUP_PHOTO) is None


# ---------- choose_times_to_print ----------

@pytest.mark.parametrize('suggested, answers, expected', [
    (4, [''], 4),               # enter confirms the suggestion
    (4, ['y'], 4),
    (4, ['n', '6'], 6),         # rejected -> manual input
    (4, ['x', 'n', '2'], 2),    # invalid answer is asked again
    (0, ['5'], 5),              # no faces -> manual input
    (None, ['3'], 3),           # counter disabled/failed -> manual input
    (99, ['7'], 7),             # out of range -> manual input
    (None, ['25', 'y'], 25),    # high number confirmed (used to loop forever)
    (None, ['25', 'n', '2'], 2),
])
def test_choose_times_to_print(monkeypatch, suggested, answers, expected):
    ui, fake_input = make_ui(FakeSettings(), answers)
    monkeypatch.setattr(builtins, 'input', fake_input)
    assert ui.choose_times_to_print(suggested) == expected
