"""Patch only input routing in the portable timeline UI asset, offline."""
import ast
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BIN = Path('C:/Program Files/Derivative/TouchDesigner/bin')
TARGET = ROOT / 'production/timeline/timeline.tox'


def patch_functions(original, corrected):
    names = {'_wire_input', '_cook_states', 'add_track', 'make_timeline'}
    fixes = {n.name: ast.get_source_segment(corrected, n)
             for n in ast.parse(corrected).body
             if isinstance(n, ast.FunctionDef) and n.name in names}
    nodes = [n for n in ast.parse(original).body
             if isinstance(n, ast.FunctionDef) and n.name in names]
    assert {n.name for n in nodes} == names
    lines = original.splitlines(keepends=True)
    for node in sorted(nodes, key=lambda n: n.lineno, reverse=True):
        lines[node.lineno - 1:node.end_lineno] = [fixes[node.name] + '\n']
    return ''.join(lines)


def main(target=TARGET):
    target = Path(target).resolve()
    # A short temporary root avoids Windows MAX_PATH failures in expanded
    # project UI networks, whose nested panel names can be very long.
    work = Path(tempfile.mkdtemp(prefix='td_patch_'))
    asset = work / target.name
    shutil.copy2(target, work / ('original' + target.suffix))
    shutil.copy2(target, asset)
    subprocess.run([str(BIN / 'toeexpand.exe'), str(asset)], capture_output=True)
    expanded = work / (target.name + '.dir')
    matches = list(expanded.rglob('arr.text'))
    assert len(matches) == 1, matches
    dat = matches[0]
    raw = dat.read_bytes()
    offsets = [i for i in range(min(64, len(raw) - 4))
               if struct.unpack('>I', raw[i:i + 4])[0] == len(raw) - i - 4]
    assert len(offsets) == 1, offsets
    offset = offsets[0]
    original = raw[offset + 4:].decode('utf-8')
    corrected = (ROOT / 'production/tox/timeline_track/_build/arr_v98.py').read_text(encoding='utf-8')
    updated = patch_functions(original, corrected).encode('utf-8')
    dat.write_bytes(raw[:offset] + struct.pack('>I', len(updated)) + updated)
    asset.unlink()
    subprocess.run([str(BIN / 'toecollapse.exe'), str(asset)], capture_output=True)
    assert asset.exists() and asset.stat().st_size > 1000
    shutil.copy2(asset, target)
    print('Patched', target, '; original backup:', work / ('original' + target.suffix))


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--target', type=Path, default=TARGET)
    main(parser.parse_args().target)
