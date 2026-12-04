import ast
from pathlib import Path
from types import SimpleNamespace as NS
import unittest


class Top:
    def __init__(self):
        self.par = NS(top=None, topfill=None)
        self.lock = False
        self.storage = {}
        self.cooks = 0

    def cook(self, **kwargs):
        self.cooks += 1

    def fetch(self, key, default=None, **kwargs):
        return self.storage.get(key, default)

    def store(self, key, value, **kwargs):
        self.storage[key] = value


class PausedThumbnailTest(unittest.TestCase):
    def setUp(self):
        source = (Path(__file__).resolve().parents[1] /
                  'scripts/performance_grid/logic/50_cell_ui.py').read_text(encoding='utf-8')
        fn = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef)
                  and n.name == '_refresh_cell_preview')
        self.preview, self.thumb, self.source = Top(), Top(), Top()
        self.playing = False
        self.allowed = True
        self.path = 'effect.tox'
        ns = dict(_root=lambda: object(), _grid_cell=lambda *a: object(),
                  _ensure_cell_layout=lambda c: (self.thumb, None, self.preview, None),
                  _cell_content=lambda *a: ('tox', self.path),
                  global_transport_playing=lambda: self.playing,
                  _active_scene=lambda: 1, _thumbnail_quality=lambda: 75,
                  _is_composition_cell=lambda *a: True,
                  _thumbnail_refresh_allowed=lambda *a, **k: self.allowed,
                  _slot_preview_top=lambda *a: self.source, CELL_TOPFILL='best')
        exec(compile(ast.Module(body=[fn], type_ignores=[]), 'thumbnail', 'exec'), ns)
        self.refresh = ns[fn.name]

    def test_pause_holds_thumbnail_without_force_cooking_effect(self):
        self.refresh(3, 1)
        self.assertTrue(self.preview.lock)
        self.assertEqual(self.source.cooks, 0)
        self.assertEqual(self.preview.cooks, 1)
        for _ in range(10):
            self.refresh(3, 1)
        self.assertEqual(self.preview.cooks, 1)
        self.assertTrue(self.preview.lock)

    def test_play_releases_hold_even_when_refresh_is_throttled(self):
        self.refresh(3, 1)
        self.playing = True
        self.allowed = False
        self.refresh(3, 1)
        self.assertFalse(self.preview.lock)

    def test_replacing_effect_refreshes_held_texture(self):
        self.refresh(3, 1)
        self.path = 'new.tox'
        self.refresh(3, 1)
        self.assertEqual(self.preview.cooks, 2)
        self.assertTrue(self.preview.lock)


if __name__ == '__main__':
    unittest.main()
