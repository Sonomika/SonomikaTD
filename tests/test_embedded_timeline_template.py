import ast
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch


class EmbeddedTimelineTemplateTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).resolve().parents[1]
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.cache = patch('tempfile.gettempdir', return_value=self.temp.name)
        self.cache.start()
        self.addCleanup(self.cache.stop)
        self.ns = {'os': os, 'project': NS(folder=self.temp.name)}
        names = {'_is_builtin_timeline_template', '_builtin_timeline_template_path',
                 '_norm_asset_path', '_rel_or_abs_path', '_store_asset_path', '_tox_load_path'}
        for filename in ('10_matrix.py', '20_canvas_media.py'):
            text = (self.root / 'scripts/performance_grid/logic' / filename).read_text(encoding='utf-8')
            nodes = [n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef) and n.name in names]
            exec(compile(ast.Module(body=nodes, type_ignores=[]), filename, 'exec'), self.ns)
        self.alias = 'tox/timeline_track/timeline_track.tox'

    def test_missing_installed_template_uses_embedded_payload(self):
        path = self.ns['_norm_asset_path'](self.alias)
        self.assertTrue(Path(path).is_file())
        self.assertEqual(Path(path).read_bytes(),
                         (self.root / 'production' / self.alias).read_bytes())
        self.assertFalse((Path(self.temp.name) / self.alias).exists())

    def test_sets_store_portable_name_and_reload_cache_if_deleted(self):
        path = self.ns['_norm_asset_path'](self.alias)
        stored = self.ns['_store_asset_path'](path)
        self.assertEqual(stored, self.alias)
        Path(path).unlink()
        loaded = self.ns['_tox_load_path'](stored)
        self.assertTrue(Path(loaded).is_file())
        self.assertNotEqual(loaded, stored)

    def test_assignment_and_loaded_path_have_identical_normalization(self):
        assigned = self.ns['_norm_asset_path'](self.alias)
        loaded = self.ns['_norm_asset_path'](assigned)
        self.assertEqual(assigned, loaded)
        self.assertEqual(assigned, os.path.normcase(os.path.realpath(assigned)).replace('\\', '/'))

    def test_existing_installed_template_is_preserved(self):
        installed = Path(self.temp.name) / self.alias
        installed.parent.mkdir(parents=True)
        installed.write_bytes(b'installed override')
        self.assertEqual(Path(self.ns['_norm_asset_path'](self.alias)), installed)

    def test_unrelated_missing_effect_stays_missing(self):
        path = 'tox/factory/missing.tox'
        self.assertEqual(self.ns['_norm_asset_path'](path), path)

    def test_add_button_works_without_installed_template_and_refreshes_editor(self):
        source = (self.root / 'production/tox/timeline_track/_build/arr_v98.py').read_text(encoding='utf-8')
        fn = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == 'add_track')
        calls = []
        root = NS(par=NS(Selectedlayer=NS(eval=lambda: 4), Selectedcol=NS(eval=lambda: 1)))
        logic = NS(_root=lambda: root, _norm_asset_path=self.ns['_norm_asset_path'],
                   load_cell=lambda *args: calls.append(('load', args)))
        timeline = NS(op=lambda name: NS(module=NS(follow_source=lambda: calls.append(('follow',)))))
        ns = dict(self.ns, _logic=lambda: logic, TRACK_TOX=self.alias,
                  reset_owner=lambda key: calls.append(('reset', key)), P=timeline,
                  tick=lambda: calls.append(('tick',)))
        exec(compile(ast.Module(body=[fn], type_ignores=[]), 'add_track', 'exec'), ns)
        ns['add_track']()
        self.assertEqual([c[0] for c in calls], ['reset', 'load', 'follow', 'tick'])
        self.assertTrue(Path(calls[1][1][3]).is_file())
        self.assertFalse((Path(self.temp.name) / self.alias).exists())


if __name__ == '__main__':
    unittest.main()
