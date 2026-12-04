import ast
from pathlib import Path
from types import SimpleNamespace as NS
import unittest


class TimelineResetTest(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / 'scripts/performance_grid/logic/80_lifecycle_sets.py'
        tree = ast.parse(path.read_text(encoding='utf-8'))
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                    and n.name == '_reset_timeline_for_new_set')
        self.root = None
        ns = {'_root': lambda: self.root, '_refresh_timeline_selection_ui': lambda: None}
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), 'exec'), ns)
        self.reset = ns[node.name]
        self.new_set = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                            and n.name == 'new_performance_set')

    def test_old_clip_and_cached_owners_do_not_survive(self):
        pars = NS(**{name: NS(val='old.wav') for name in
                     ('Clipfile', 'Audiofile', 'Probefile', 'Trackmode', 'Playing', 'Time')})
        storage = {'tl_owner': '4,1', 'cellcfg': {'old': 1}, 'arr_json': 'old', 'tdf': 'keep'}
        wave = {'key': 'old', 'pk': [1], 'rm': [1]}
        background = {'old': 1}
        nodes = {'tl': NS(module=NS(WAVE=wave)), 'arr': NS(module=NS(BG=background))}
        class Table:
            numRows = 3
            def deleteRow(self, row):
                self.numRows -= 1
        table = Table()
        nodes['arrange'] = table
        timeline = NS(par=pars, storage=storage, op=nodes.get,
                      unstore=lambda k: storage.pop(k, None),
                      store=lambda k, v: storage.update({k: v}))
        self.root = NS(op=lambda name: timeline)
        self.reset()
        self.assertEqual(pars.Clipfile.val, '')
        self.assertEqual(pars.Audiofile.val, '')
        self.assertFalse(pars.Trackmode.val)
        self.assertEqual(storage, {'tdf': 'keep', 'tl_owner': 'none', 'live': False})
        self.assertEqual(table.numRows, 1)
        self.assertEqual(wave, {'key': None, 'pk': None, 'rm': None})
        self.assertEqual(background, {})

    def test_missing_timeline_is_supported(self):
        self.reset()
        self.root = NS(op=lambda name: None)
        self.reset()

    def test_new_set_calls_timeline_reset(self):
        self.assertTrue(any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                            and n.func.id == '_reset_timeline_for_new_set'
                            for n in ast.walk(self.new_set)))


if __name__ == '__main__':
    unittest.main()
