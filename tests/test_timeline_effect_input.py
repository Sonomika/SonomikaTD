import ast
from pathlib import Path
from types import SimpleNamespace as NS
import unittest


class Connector:
    def __init__(self, owner):
        self.owner = owner
        self.connections = []

    def connect(self, source):
        if source.parent() is not self.owner.parent():
            raise ValueError('TOP connectors require sibling nodes')
        self.connections = [NS(owner=source)]


class Node:
    def __init__(self, name, parent=None, inputs=False):
        self.name, self._parent = name, parent
        self.path = (parent.path if parent else '') + '/' + name
        self.nodes = {}
        self.nodeX = self.nodeY = 0
        self.allowCooking = False
        self.isTOP = True
        self.par = NS(top='')
        self.inputConnectors = [Connector(self)] if inputs else []
        if parent:
            parent.nodes[name] = self

    def parent(self):
        return self._parent

    def op(self, name):
        return self.nodes.get(name)

    @property
    def children(self):
        return list(self.nodes.values())

    def create(self, kind, name):
        node = Node(name, self)
        class TopPar:
            def eval(self):
                return None
        node.par.top = TopPar()
        return node


class TimelineInputTest(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / 'production/tox/timeline_track/_build/arr_v98.py'
        tree = ast.parse(path.read_text(encoding='utf-8'))
        functions = [n for n in tree.body if isinstance(n, ast.FunctionDef)
                     and n.name in ('_wire_input', '_cook_states')]
        ns = {'td': NS(selectTOP='selectTOP')}
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(path), 'exec'), ns)
        self.wire, self.states = ns['_wire_input'], ns['_cook_states']
        self.tox = Node('timeline')
        self.below = Node('below2', self.tox)
        self.clips = Node('clips', self.tox)
        self.effect = Node('i2', self.clips, inputs=True)

    def test_effect_receives_lower_rows_through_sibling_bridge(self):
        self.wire(self.tox, self.effect, 2)
        feed = self.clips.op('_row_feed_i2')
        self.assertIsNotNone(feed)
        self.assertEqual(feed.par.top, self.below.path)
        self.assertIs(self.effect.inputConnectors[0].connections[0].owner, feed)

    def test_bridge_follows_clip_cooking_state(self):
        self.wire(self.tox, self.effect, 2)
        feed = self.clips.op('_row_feed_i2')
        self.states(self.tox, {2: 2})
        self.assertTrue(feed.allowCooking)
        self.assertTrue(self.effect.allowCooking)
        self.states(self.tox, {})
        self.assertFalse(feed.allowCooking)
        self.assertFalse(self.effect.allowCooking)


if __name__ == '__main__':
    unittest.main()
