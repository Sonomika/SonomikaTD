import ast
from pathlib import Path
from types import SimpleNamespace as NS
import unittest


SOURCE = (Path(__file__).resolve().parents[1] /
          'scripts/performance_grid/logic/20_canvas_media.py').read_text(encoding='utf-8')


def function(name, namespace):
    node = next(n for n in ast.parse(SOURCE).body
                if isinstance(n, ast.FunctionDef) and n.name == name)
    exec(compile(ast.Module(body=[node], type_ignores=[]), name, 'exec'), namespace)
    return namespace[name]


class PausedToxRoutingTest(unittest.TestCase):
    def test_paused_composition_refresh_never_wakes_loaded_tox(self):
        tox = NS(allowCooking=False)
        slot = NS(op=lambda name: tox if name == 'tox' else None, unstore=lambda key: None)
        pauses = []
        ns = dict(_asset_file_missing=lambda *a: False,
                  _norm_asset_path=lambda p: p, _tox_load_path=lambda p: p,
                  _slot_tox_path=lambda s: 'effect.tox',
                  global_transport_playing=lambda: False,
                  _pause_slot=lambda *a, **k: pauses.append(k))
        wire = function('_wire_tox', ns)
        for _ in range(20):
            wire(slot, 'effect.tox')
        self.assertFalse(tox.allowCooking)
        self.assertEqual(len(pauses), 20)

    def test_stale_freeze_flag_recaptures_unlocked_output_once(self):
        state = {'sonomika_transport_tox_locked': True}
        cooks = []
        source = NS(lock=False, allowCooking=True, cook=lambda **k: cooks.append(1))
        slot = NS(fetch=lambda k, default, **kw: state.get(k, default),
                  store=lambda k, value, **kw: state.update({k: value}))
        freeze = function('_set_slot_tox_transport_frozen',
                          {'_slot_freeze_source': lambda *a: source})
        freeze(slot, True)
        self.assertTrue(source.lock)
        self.assertFalse(source.allowCooking)
        freeze(slot, True)
        self.assertEqual(cooks, [1])

    def test_clearing_previous_logo_releases_pick_and_fitted_frames(self):
        state = {'sonomika_transport_tox_locked': True}
        names = ('video_fit', 'video_canvas_fit', 'tox_pick', 'tox_fit',
                 'freeze_hold', 'pick', 'out1')
        nodes = {name: NS(lock=True) for name in names}
        nodes['tox'] = NS(par=NS(externaltox='old_logo.tox'), allowCooking=True)
        slot = NS(op=nodes.get, unstore=lambda key: state.pop(key, None))
        reset = function('_reset_slot_media', dict(
            _slot=lambda *a: slot, _route_slot_pass_only=lambda s: None,
            _clear_video_prime_cache=lambda *a: None))
        reset(3, 1)
        self.assertTrue(all(not nodes[name].lock for name in names))
        self.assertEqual(nodes['tox'].par.externaltox, '')
        self.assertFalse(nodes['tox'].allowCooking)
        self.assertNotIn('sonomika_transport_tox_locked', state)


if __name__ == '__main__':
    unittest.main()
