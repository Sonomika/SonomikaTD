import ast
import json
from pathlib import Path
import unittest
from types import SimpleNamespace


class Cell:
    def __init__(self, value):
        self.val = str(value)

    def __float__(self):
        return float(self.val)


class Table:
    def __init__(self, keys):
        self.data = {name: Cell(value) for name, value in
                     dict(start=10, end=20, trim=0, keys=json.dumps(keys)).items()}

    def __getitem__(self, item):
        return self.data[item[1]]

    def __setitem__(self, item, value):
        self.data[item[1]] = Cell(value)


class ResizeKeysTest(unittest.TestCase):
    def setUp(self):
        source = (Path(__file__).resolve().parents[1] /
                  'production/tox/timeline_track/_build/arr_v92.py').read_text(encoding='utf-8')
        node = next(n for n in ast.parse(source).body
                    if isinstance(n, ast.FunctionDef) and n.name == '_set')
        self.table = Table({'Kick': [[2, .8, 'hold'], [8, 1, 'linear']],
                            'Trail': [[12, .4, 'inout']]})
        namespace = {'json': json, '_tbl': lambda: self.table}
        exec(compile(ast.Module(body=[node], type_ignores=[]), 'arr_set', 'exec'), namespace)
        self.set_clip = namespace['_set']

    def keys(self):
        return json.loads(self.table[1, 'keys'].val)

    def absolute_keys(self):
        origin = float(self.table[1, 'start']) - float(self.table[1, 'trim'])
        return {name: [round(origin + k[0], 3) for k in curve]
                for name, curve in self.keys().items()}

    def test_left_extension_keeps_keys_at_same_timeline_times(self):
        before = self.absolute_keys()
        self.set_clip(1, 8, 20, preserve_keys=True)
        self.assertEqual(before, self.absolute_keys())
        self.assertEqual(self.keys()['Kick'][0], [4, .8, 'hold'])

    def test_left_trim_keeps_keys_including_hidden_keys(self):
        before = self.absolute_keys()
        self.set_clip(1, 14, 20, preserve_keys=True)
        self.assertEqual(before, self.absolute_keys())
        self.assertEqual(self.keys()['Kick'][0][0], -2)

    def test_right_extension_does_not_retime_keys(self):
        before = self.keys()
        self.set_clip(1, 10, 25)
        self.assertEqual(before, self.keys())

    def test_audio_trim_already_compensates_for_start_change(self):
        before = self.keys()
        self.set_clip(1, 12, 20, trim=2, preserve_keys=True)
        self.assertEqual(before, self.keys())
        self.assertEqual(self.absolute_keys()['Kick'], [12, 18])

    def test_moving_whole_clip_keeps_keys_with_content(self):
        before = self.keys()
        self.set_clip(1, 12, 22)
        self.assertEqual(before, self.keys())
        self.assertEqual(self.absolute_keys()['Kick'], [14, 20])

    def test_repeated_drag_updates_do_not_accumulate_offsets(self):
        before = self.absolute_keys()
        for start in [9.9, 9.5, 8.3, 11.4, 10]:
            self.set_clip(1, start, 20, preserve_keys=True)
        self.assertEqual(before, self.absolute_keys())
        self.assertEqual(self.keys()['Trail'][0], [12, .4, 'inout'])


class ResizeHandleTest(unittest.TestCase):
    def test_resize_handles_take_priority_over_nearby_keys(self):
        for mode in ['start', 'end', 'move']:
            with self.subTest(mode=mode):
                storage = {}
                seeks = []
                component = SimpleNamespace(
                    store=lambda k, v: storage.__setitem__(k, v),
                    par=SimpleNamespace(Offset=0),
                    op=lambda _: SimpleNamespace(module=SimpleNamespace(seek=seeks.append)))
                clip = dict(i=1, row=1, col=1, start=0, end=10, trim=0, path='test.tox')
                source = (Path(__file__).resolve().parents[1] /
                          'production/tox/timeline_track/_build/arr_v92.py').read_text(encoding='utf-8')
                node = next(n for n in ast.parse(source).body
                            if isinstance(n, ast.FunctionDef) and n.name == 'row_down')
                namespace = dict(P=component, _sync=lambda: None, _convert_now=lambda: None,
                                 _hit=lambda *args: (clip, mode), view=lambda: (0, 30),
                                 _key_hit=lambda *args: 9.95, focus_clip=lambda c: None,
                                 _clip_edit_begin=lambda mode: None,
                                 _partner=lambda c: None, _song_of=lambda c: None)
                exec(compile(ast.Module(body=[node], type_ignores=[]), 'row_down', 'exec'), namespace)
                namespace['row_down'](1, .33)
                self.assertEqual(storage['arr_drag'][0], 'seek' if mode == 'move' else mode)
                self.assertEqual(len(seeks), 1 if mode == 'move' else 0)


if __name__ == '__main__':
    unittest.main()
