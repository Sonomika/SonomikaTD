import ast
from pathlib import Path
from types import SimpleNamespace as NS
import unittest


def par(value):
    return NS(eval=lambda: value)


class RecordingSourceTest(unittest.TestCase):
    def setUp(self):
        source = (Path(__file__).resolve().parents[1] /
                  'scripts/performance_grid/logic/00_bootstrap.py').read_text(encoding='utf-8')
        node = next(n for n in ast.parse(source).body
                    if isinstance(n, ast.FunctionDef) and n.name == '_recording_audio_source')
        self.stream = NS(numChans=2, numSamples=735, rate=44100, cook=lambda **kw: None)
        self.timeline_audio = NS(par=NS(file=par('music.mp3')), errors=lambda: '')
        self.device = NS(par=NS(active=par(False)), errors=lambda: '')
        self.engine = NS(allowCooking=False,
                         op=lambda name: {'out_record': self.stream, 'audiodevin1': self.device}[name])
        self.source = 'timeline'
        self.active = False
        self.namespace = dict(
            _audio_engine=lambda: self.engine,
            _ensure_audio_engine=lambda: self.engine,
            _ensure_audio_source_router=lambda eng: None,
            _audio_source=lambda: self.source,
            _audio_active=lambda: self.active,
            _root=lambda: NS(op=lambda name: NS(op=lambda name: self.timeline_audio)))
        exec(compile(ast.Module(body=[node], type_ignores=[]), 'recording_audio_source', 'exec'), self.namespace)

    def capture(self):
        return self.namespace['_recording_audio_source']()

    def test_timeline_records_without_capture_device_or_analysis(self):
        self.assertIs(self.capture(), self.stream)
        self.assertTrue(self.engine.allowCooking)

    def test_missing_timeline_file_falls_back_to_video_only(self):
        self.timeline_audio.par.file = par('')
        self.assertIsNone(self.capture())

    def test_unopened_device_is_not_used(self):
        self.source = 'device'
        self.active = True
        self.assertIsNone(self.capture())

    def test_open_device_still_records(self):
        self.source = 'device'
        self.active = True
        self.device.par.active = par(True)
        self.assertIs(self.capture(), self.stream)

    def test_invalid_audio_stream_is_not_attached(self):
        self.stream.numChans = 0
        self.assertIsNone(self.capture())


if __name__ == '__main__':
    unittest.main()
