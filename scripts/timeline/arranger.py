import math
# Timeline arranger.
#  - rows 1-3 = Sonomika layers L1-L3: clips point at grid cells, launched when the playhead enters them
#  - row 0   = audio lane (the waveform), only on a timeline tox: audio clips played by the timeline
# Clips live in the 'arrange' table (timeline seconds), grouped by owner: a timeline tox cell ('layer,col')
# or 'song' (song toxes such as vortex, whose own song drives the timeline).
import os, json
import numpy as np
P = parent()
UI = '/project1/performance_mode/ui'
LOGIC = '/project1/performance_mode/logic'
ROWS = 3        # default number of clip rows
MAXROWS = 5
VIDEO_EXTS = {'.mp4', '.mov', '.avi', '.mkv', '.webm', '.m4v', '.wmv', '.mpg', '.mpeg', '.mxf',
              '.gif', '.png', '.jpg', '.jpeg', '.tif', '.tiff', '.bmp', '.webp'}
AUDIO_EXTS = {'.wav', '.mp3', '.aif', '.aiff', '.flac', '.ogg', '.m4a'}
CLIP_TAG = '__perf_cell_clip__'
COLS = ['row', 'layer', 'col', 'path', 'start', 'end', 'own', 'owner', 'trim', 'fin', 'fout', 'link', 'pars', 'keys']
# clips play INSIDE the timeline tox: 'col' is the clip's instance id (clips/i<col>), 'layer' is unused (0)
TRACK_TOX = 'tox/timeline_track/timeline_track.tox'
FADES = (0.5, 1.0, 2.0)
PEAKS = {}      # audio path -> (peak, rms, file seconds)   quick pass (1200 points)
HANDOFF = {}    # timeline tox path -> time it had when it stopped being the edited timeline
BG = {}         # timeline tox path -> state of a timeline tox playing in the grid that isn't the one being edited
HI = {}         # audio path -> (peak, rms, file seconds)   fine pass (10 ms), built in the background
PENDING = []
HIJOB = {}

def _logic():
	return op(LOGIC).module

def _tbl():
	t = P.op('arrange')
	if t is None:
		t = P.create(td.tableDAT, 'arrange'); t.clear(); t.appendRow(COLS)
	for c in COLS:
		if t[0, c] is None:
			t.appendCol([c] + [('song' if c == 'owner' else ('' if c in ('link', 'pars', 'keys') else '0'))] * (t.numRows - 1))
	return t

def owner():
	return str(P.fetch('tl_owner', 'song'))

def track_mode():
	return bool(P.par.Trackmode.eval())

def nrows():
	try: return max(3, min(MAXROWS, int(P.par.Rows.eval())))
	except Exception: return 3

def rows_of(key):
	t = _lengths(); _lcol(t, 'rows')
	try: return max(3, min(MAXROWS, int(t[str(key), 'rows'].val))) if t.row(str(key)) and t[str(key), 'rows'].val else 3
	except Exception: return 3

def _set_rows_of(key, n):
	t = _lengths(); _lcol(t, 'rows'); key = str(key)
	if not t.row(key): t.appendRow([key, '%.2f' % song_len()] + [''] * (t.numCols - 2))
	t[key, 'rows'] = int(n)

def _sync_rows():
	n = rows_of(owner())
	if int(P.par.Rows.eval()) != n: P.par.Rows = n

def _remap_after_top_insert():
	# Sonomika numbers layers from the top: a new top layer shifts every layer index by one
	t = _tbl()
	for i in range(1, t.numRows):
		if int(t[i, 'row']) > 0: t[i, 'layer'] = int(t[i, 'layer']) + 1
		ow = t[i, 'owner'].val
		if ',' in ow:
			l, c = ow.split(','); t[i, 'owner'] = '%d,%s' % (int(l) + 1, c)
	lt = _lengths()
	for i in range(1, lt.numRows):
		ow = lt[i, 0].val
		if ',' in ow:
			l, c = ow.split(','); lt[i, 0] = '%d,%s' % (int(l) + 1, c)
	ow = owner()
	if ',' in ow:
		l, c = ow.split(','); P.store('tl_owner', '%d,%s' % (int(l) + 1, c))
	for k in ('src_cell', 'src_sel'):
		v = P.fetch(k, None)
		if v: P.store(k, (int(v[0]) + 1, int(v[1])))
	P.unstore('sel_trk'); P.unstore('arr_cur')

def add_row():
	if not track_mode(): return
	n = nrows()
	if n >= MAXROWS: return
	_set_rows_of(owner(), n + 1); _sync_rows(); _changed()

def delete_row(row):
	if not track_mode(): return
	n = nrows(); row = int(row)
	if n <= 3 or not (1 <= row <= n): return
	while True:
		cs = [c for c in clips() if c['row'] == row]
		if not cs: break
		delete_clip(cs[-1]['i'])
	for k in range(row + 1, n + 1):
		for c in sorted([c for c in clips() if c['row'] == k], key=lambda c: c['start']):
			_move_row(c['i'], k - 1)
	_set_rows_of(owner(), n - 1); _sync_rows(); _changed()

def int_layer(row):
	# UI row L1 is the bottom grid row = highest internal layer number
	return int(_logic()._num_layers()) - int(row) + 1

def clips(every=False):
	t = _tbl(); out = []; ow = owner()
	for i in range(1, t.numRows):
		try:
			if not every and t[i, 'owner'].val != ow: continue
			out.append(dict(i=i, row=int(t[i, 'row']), layer=int(t[i, 'layer']), col=int(t[i, 'col']),
				path=t[i, 'path'].val, start=float(t[i, 'start']), end=float(t[i, 'end']), own=int(t[i, 'own']),
				trim=float(t[i, 'trim'] or 0), fin=float(t[i, 'fin'] or 0), fout=float(t[i, 'fout'] or 0),
				link=(t[i, 'link'].val if t[i, 'link'] is not None else ''),
				pars=(t[i, 'pars'].val if t[i, 'pars'] is not None else ''),
				keys=(t[i, 'keys'].val if t[i, 'keys'] is not None else '')))
		except Exception:
			pass
	return out

def has_clips():
	return len(clips()) > 0

def song_len():
	fl = float(P.par.Filelength)
	return fl if fl > 0 else max(0.001, float(P.par.Length))

def song_time():
	return float(P.par.Offset) + float(P.par.Time)

# ---------- zoom: the visible part of the timeline (seconds) ----------
def view():
	SL = song_len()
	if P.par.Zoomed.eval():
		v0 = max(0.0, float(P.par.Viewstart)); v1 = min(SL, float(P.par.Viewend))
		if v1 - v0 > 0.05: return v0, v1
	return 0.0, SL

def t_of(u):
	v0, v1 = view(); return v0 + float(u) * (v1 - v0)

def x_of(t, W):
	v0, v1 = view(); return (float(t) - v0) / max(1e-6, v1 - v0) * W

def u_full(u):
	return t_of(u) / song_len()

def seek_u(u):
	P.op('tl').module.seek(t_of(u) - float(P.par.Offset))

def _set_view(v0, span):
	SL = song_len()
	if span >= SL * 0.999:
		P.par.Zoomed = False; return
	v0 = max(0.0, min(v0, SL - span))
	P.par.Viewstart = v0; P.par.Viewend = v0 + span; P.par.Zoomed = True
	redraw()

def zoom(f):
	v0, v1 = view(); span = v1 - v0; t = song_time()
	c = t if v0 <= t <= v1 else (v0 + v1) * 0.5
	ns = max(1.0, min(song_len(), span * float(f)))
	_set_view(c - (c - v0) * ns / span, ns)

def zoom_fit():
	# show everything on the timeline: from 0 to the last clip / play area end (or the whole length)
	SL = song_len()
	end = max([c['end'] for c in clips()] + [float(P.par.Offset) + float(P.par.Length) if track_mode() else SL] + [0.0])
	if track_mode() and 0.5 < end < SL * 0.9:
		_set_view(0.0, min(SL, end * 1.04 + 0.25))
	else:
		P.par.Zoomed = False; redraw()

def zoom_at(c, f):
	v0, v1 = view(); span = v1 - v0
	ns = max(1.0, min(song_len(), span * float(f)))
	_set_view(c - (c - v0) * ns / span, ns)

def wheel_zoom(u, w):
	if not w: return
	zoom_at(t_of(u), 0.8 if float(w) > 0 else 1.25)

# overview bar (bottom): the whole timeline, a box for the visible part
def ovw_down(u):
	SL = song_len(); t = max(0.0, min(float(u), 1.0)) * SL
	v0, v1 = view(); span = v1 - v0
	if not P.par.Zoomed.eval(): return
	if v0 <= t <= v1: P.store('arr_ovw', t - v0)
	else: _set_view(t - span * 0.5, span); P.store('arr_ovw', span * 0.5)

def ovw_move(u):
	d = P.fetch('arr_ovw', None)
	if d is None or not P.par.Zoomed.eval(): return
	v0, v1 = view(); t = max(0.0, min(float(u), 1.0)) * song_len()
	_set_view(t - d, v1 - v0)

def ovw_up(u):
	P.unstore('arr_ovw')

def name_label():
	# song name for song toxes; nothing otherwise
	if track_mode(): return ''
	f = str(P.par.Audiofile.eval())
	return f.split(':')[-1].split('/')[-1] if f else ''

def _follow_view():
	if not P.par.Zoomed.eval(): return
	v0, v1 = view(); span = v1 - v0; t = song_time()
	if t > v1 - 0.02 * span or t < v0:
		_set_view(t - 0.05 * span, span)

# ---------- timeline tox length ----------
def len_label():
	return 'Length  ' + P.op('tl').module.fmt(song_len())

def len_begin(u):
	P.store('arr_len', (float(u), song_len(), False))

def readout():
	return P.op('tl').module.fmt(song_time())

def len_box_label():
	return P.op('tl').module.fmt(song_len())

def len_step(d):
	_sync(); _convert_now()
	if not track_mode(): return
	set_track_len(owner(), max(1.0, round(song_len() + float(d), 2))); _apply_len()

def time_down(u):
	_sync(); _convert_now()
	if track_mode(): len_begin(u)

def time_move(u):
	d = P.fetch('arr_len', None)
	if not d or not track_mode(): return
	if not d[2] and abs(float(u) - d[0]) * 140.0 < 3: return   # a click, not a drag (yet)
	P.store('arr_len', (d[0], d[1], True)); len_move(u)

def time_up(u):
	d = P.fetch('arr_len', None); P.unstore('arr_len')
	if d and not d[2] and track_mode(): type_length()

def _parse_time(txt):
	txt = str(txt).strip().replace(',', '.')
	if not txt: return None
	try:
		if ':' in txt:
			parts = [float(p) for p in txt.split(':')]
			v = 0.0
			for p in parts: v = v * 60.0 + p
			return v
		return float(txt)
	except Exception:
		return None

def type_length():
	tlm = P.op('tl').module
	def _cb(info):
		if info.get('button') != 'OK': return
		v = _parse_time(info.get('enteredText', ''))
		if v is None or v < 1.0: print('arranger: type a length like 45 or 1:30'); return
		set_track_len(owner(), round(v, 2)); _apply_len()
	try:
		op.TDResources.PopDialog.OpenDefault(text='Timeline length (seconds, or m:ss)', title='Timeline length',
			textEntry=tlm.fmt(song_len()).lstrip('0').lstrip(':') or '0', buttons=['OK', 'Cancel'], callback=_cb,
			escButton=2, enterButton=1)
	except Exception as e:
		print('arranger: dialog error', e)

def len_move(u):
	d = P.fetch('arr_len', None)
	if not d or not track_mode(): return
	u0, L0 = d[0], d[1]
	set_track_len(owner(), max(1.0, round(L0 + (float(u) - u0) * max(30.0, L0), 1))); _apply_len()

def _name(path):
	return os.path.splitext(os.path.basename(str(path)))[0]

def _flen(path):
	pk = PEAKS.get(path)
	return pk[2] if pk else None

# ---------- grid helpers ----------
def _owner_col(ow=None):
	ow = owner() if ow is None else str(ow)
	if ',' not in ow: return None
	try: return int(ow.split(',')[1])
	except Exception: return None

def _is_track_cell(key):
	try:
		l, c = [int(x) for x in str(key).split(',')]
		p = _logic().get_cell(l, c)[1]
		return bool(p) and os.path.basename(str(p)).lower() == 'timeline_track.tox'
	except Exception:
		return False

def _cell_op(layer, col):
	return op('/project1/performance_mode/slots/layer_%d/col_%d/tox' % (int(layer), int(col)))

def _default_len(n):
	# videos: the movie's length; song toxes: their clock's 'total' (read from the parameters, the CHOP may not be cooking)
	try:
		mv = n.op('movie') if n is not None else None
		if mv is not None and mv.OPType == 'moviefileinTOP':
			inf = n.op('movie_info')
			if inf is None:
				inf = n.create(td.infoCHOP, 'movie_info'); inf.par.op = mv
			was = n.allowCooking; n.allowCooking = True
			try:
				mv.cook(force=True); inf.cook(force=True)
				ln, sr = float(inf['length'] or 0), float(inf['sample_rate'] or 0)
			finally:
				n.allowCooking = was
			if ln > 1 and sr > 0: return ln / sr
	except Exception:
		pass
	try:
		k = n.op('clock')
		for j in range(0, 40):
			pn = k.par['const%dname' % j]
			if pn is not None and str(pn.eval()) == 'total':
				v = float(k.par['const%dvalue' % j].eval())
				if v > 0.5: return v
	except Exception:
		pass
	return 8.0

# ---------- clip instances inside the timeline tox ----------
def _abs(path):
	p = str(path)
	if not os.path.isabs(p): p = os.path.join(project.folder, p)
	return os.path.normpath(p).replace(chr(92), '/')

def _cell_tox(key):
	# the timeline tox comp of a grid cell key 'L,C' (None if that cell holds no timeline tox)
	try:
		l, c = [int(x) for x in str(key).split(',')]
	except Exception:
		return None
	try:
		p = _logic().get_cell(l, c)[1]
	except Exception:
		return None
	if not p or os.path.basename(str(p)).lower() != 'timeline_track.tox': return None
	t = _cell_op(l, c)
	if t is not None and t.par['Arrangement'] is None:
		try:
			pg = t.appendCustomPage('Timeline'); pg.appendStr('Arrangement', label='Arrangement')
		except Exception:
			pass
	return t

def _tox():
	return _cell_tox(owner()) if track_mode() else None

def _new_id():
	return max([c['col'] for c in clips(True) if c['row'] > 0] + [0]) + 1

def _snap_pars(n):
	d = {}
	if n is None: return d
	modes = {}
	for p in n.customPars:
		try:
			if p.isPulse or p.isMomentary: continue
			m = str(p.mode).split('.')[-1]
			if m == 'BIND' and p.bindExpr:
				modes[p.name] = ['BIND', p.bindExpr]; continue          # audio / pulse mapping (e.g. Chaos <- Audio Out Hit)
			if m == 'EXPRESSION' and p.expr:
				modes[p.name] = ['EXPRESSION', p.expr]; continue
			if m != 'CONSTANT': continue
			v = p.eval()
			d[p.name] = v if isinstance(v, (int, float, str, bool)) else str(p.val)
		except Exception:
			pass
	if modes: d['__modes__'] = modes
	return d

def _apply_pars(n, pars):
	if not pars: return
	if isinstance(pars, str):
		try: pars = json.loads(pars)
		except Exception: return
	for k, v in pars.items():
		if k == '__modes__': continue
		try:
			q = n.par[k]
			if q is not None and not q.readOnly: q.val = v
		except Exception:
			pass
	for k, (m, e) in (pars.get('__modes__') or {}).items():
		try:
			q = n.par[k]
			if q is None or q.readOnly: continue
			if m == 'BIND': q.bindExpr = e; q.mode = ParMode.BIND
			elif m == 'EXPRESSION': q.expr = e; q.mode = ParMode.EXPRESSION
		except Exception:
			pass

def _out_of(n):
	if n is None: return None
	o = n.op('out1')
	if o is not None and o.isTOP: return o
	outs = sorted([c for c in n.children if c.OPType == 'outTOP'], key=lambda c: c.name)
	return outs[0] if outs else None

def _inst(c, create=True, tox=None):
	# the comp that plays clip c (clips/i<id> inside the timeline tox), loaded on demand
	if c is None or c['row'] == 0: return None
	tox = tox if tox is not None else _tox()
	if tox is None: return None
	cb = tox.op('clips')
	if cb is None:
		if not create: return None
		cb = tox.create(td.baseCOMP, 'clips'); cb.nodeX = 0; cb.nodeY = -400
	nm = 'i%d' % int(c['col'])
	n = cb.op(nm)
	if n is not None or not create: return n
	path = _abs(c['path'])
	if not os.path.isfile(path):
		print('arranger: missing', path); return None
	try:
		if path.lower().endswith('.tox'):
			n = cb.loadTox(path); n.name = nm
		else:
			n = cb.create(td.baseCOMP, nm)
			m = n.create(td.moviefileinTOP, 'movie'); m.par.file = path
			m.par.playmode = 'specify'; m.par.indexunit = 'seconds'
			o = n.create(td.outTOP, 'out1'); o.inputConnectors[0].connect(m)
	except Exception as e:
		print('arranger: could not load', path, e); return None
	n.nodeX = 220 * ((int(c['col']) - 1) % 8); n.nodeY = -220 * ((int(c['col']) - 1) // 8)
	_apply_pars(n, c.get('pars'))
	n.allowCooking = False
	return n

def _net(tox):
	# rows mixed inside the timeline tox: L1 at the bottom, each row fitted to the canvas, faded, laid over the rows below
	if tox.op('mix_out') is not None: return
	W = "op('/settings').par.Canvaswidth"; H = "op('/settings').par.Canvasheight"
	def fit(o):
		o.par.outputresolution = 'custom'; o.par.resolutionw.expr = W; o.par.resolutionh.expr = H
	none = tox.create(td.constantTOP, 'none'); fit(none); none.par.alpha = 0
	none.nodeX = 400; none.nodeY = 300
	prev = none
	for k in range(1, MAXROWS + 1):
		x = 400 + 260 * k
		b = tox.create(td.nullTOP, 'below%d' % k); b.inputConnectors[0].connect(prev); b.nodeX = x - 130; b.nodeY = 300
		s = tox.create(td.selectTOP, 'rsel%d' % k); s.par.top = 'none'; s.nodeX = x; s.nodeY = 150
		f = tox.create(td.fitTOP, 'rfit%d' % k); f.inputConnectors[0].connect(s); fit(f); f.par.fit = 'fitoutside'; f.nodeX = x; f.nodeY = 50
		lv = tox.create(td.levelTOP, 'rlev%d' % k); lv.inputConnectors[0].connect(f); lv.nodeX = x; lv.nodeY = -50
		o = tox.create(td.overTOP, 'rover%d' % k); o.inputConnectors[0].connect(lv); o.inputConnectors[1].connect(prev)
		o.nodeX = x; o.nodeY = -150
		prev = o
	mx = tox.create(td.nullTOP, 'mix_out'); mx.inputConnectors[0].connect(prev); mx.nodeX = 400 + 260 * (MAXROWS + 1); mx.nodeY = -150
	out = tox.op('out1')
	if out is not None: out.inputConnectors[0].connect(mx)

def _wire_input(tox, n, row):
	# A clip lives in tox/clips, while belowN lives in tox. TD wires must
	# connect siblings: bridge the lower-row picture into the clips network.
	if n is None: return
	b = tox.op('below%d' % int(row))
	if b is None: return
	if n.inputConnectors:
		cb = n.parent(); name = '_row_feed_' + n.name
		feed = cb.op(name)
		if feed is None:
			feed = cb.create(td.selectTOP, name)
			feed.nodeX = n.nodeX - 160; feed.nodeY = n.nodeY
		if feed.par.top.eval() != b: feed.par.top = b.path
		feed.allowCooking = True
		if not n.inputConnectors[0].connections or n.inputConnectors[0].connections[0].owner != feed:
			n.inputConnectors[0].connect(feed)
	# Grid-hosted effects may use a named Select TOP instead of an In TOP.
	# Replace any saved grid feed with the timeline's own lower-row mix.
	for name in ('select_video_in', 'select_in', 'video_sel'):
		sel = n.op(name)
		if sel is not None and sel.isTOP:
			sel.par.top.expr = ''
			sel.par.top = b.path

def _show(tox, row, act):
	s = tox.op('rsel%d' % row)
	if s is None: return
	n = _inst(act, tox=tox) if act else None
	o = _out_of(n)
	if o is None:
		s.par.top = tox.op('none').path; return
	n.allowCooking = True
	_wire_input(tox, n, row)
	s.par.top = o.path

def _cook_states(tox, cur):
	cb = tox.op('clips')
	if cb is None: return
	on = {'i%d' % v for v in cur.values() if v is not None}
	for n in cb.children:
		v = n.name in on or (n.name.startswith('_row_feed_') and n.name[len('_row_feed_'):] in on)
		if n.allowCooking != v: n.allowCooking = v

def _sleep(tox):
	if tox is None: return
	for k in range(1, MAXROWS + 1):
		s = tox.op('rsel%d' % k)
		if s is not None and tox.op('none') is not None: s.par.top = tox.op('none').path
	_cook_states(tox, {})

# ---------- saving: the arrangement lives in the timeline tox (its Arrangement parameter, saved with the set) ----------
LCOLS = ['owner', 'length', 'ws', 'we', 'rows', 'onclick']   # onclick: '' / 'restart' (default) or 'continue'

def _lrow(key):
	t = _lengths()
	for c in LCOLS[2:]: _lcol(t, c)
	return t.row(str(key))

def _save(key=None):
	key = str(key or P.fetch('arr_key', '') or '')
	tox = _cell_tox(key)
	if tox is None: return
	t = _tbl(); lt = _lengths(); r = _lrow(key)
	data = {'v': 1, 'clips': []}
	if r:
		for c in LCOLS[1:]:
			data[c] = lt[key, c].val
	cb = tox.op('clips')
	for c in clips(True):
		if t[c['i'], 'owner'].val != key: continue
		n = cb.op('i%d' % c['col']) if (cb is not None and c['row'] > 0) else None
		pars = json.dumps(_snap_pars(n), sort_keys=True) if n is not None else c['pars']
		if n is not None and t[c['i'], 'pars'].val != pars: t[c['i'], 'pars'] = pars
		data['clips'].append(dict(row=c['row'], id=c['col'], path=c['path'], start=round(c['start'], 3), end=round(c['end'], 3),
			trim=round(c['trim'], 3), fin=round(c['fin'], 3), fout=round(c['fout'], 3), link=c['link'], pars=pars, keys=c.get('keys', '')))
	s = json.dumps(data, sort_keys=True, separators=(',', ':'))
	if str(tox.par.Arrangement.eval()) != s:
		tox.par.Arrangement = s
	P.store('arr_json', s)

def _ensure(key):
	# load the timeline tox's arrangement when it becomes the timeline (or when a set restores it)
	key = str(key)
	tox = _cell_tox(key)
	if tox is None: return
	s = str(tox.par.Arrangement.eval())
	if P.fetch('arr_key', None) == key and P.fetch('arr_json', None) == s: return
	old = P.fetch('arr_key', None)
	if old and old != key:
		try: _save(old)
		except Exception as e: print('arranger: save failed', e)
		_left(old)
	_load(key, tox, s)

def _load(key, tox, s):
	t = _tbl(); lt = _lengths(); _lrow(key)
	old_len = [lt[key, c].val for c in LCOLS[1:]] if lt.row(key) else None
	data = None
	if s:
		try: data = json.loads(s)
		except Exception: data = None
	if data is None: data = _migrate(key, old_len)
	for i in range(t.numRows - 1, 0, -1): t.deleteRow(i)
	if lt.row(key): lt.deleteRow(key)
	if data:
		vals = [str(data.get(c, '') or '') for c in LCOLS[1:]]
		if any(vals):
			lt.appendRow([key] + [''] * (lt.numCols - 1))
			for c, v in zip(LCOLS[1:], vals): lt[key, c] = v
		for c in data.get('clips', []):
			pars = c.get('pars', '')
			if not isinstance(pars, str): pars = json.dumps(pars)
			row = dict(row=int(c.get('row', 1)), layer=0, col=int(c.get('id', 0)), path=c.get('path', ''),
				start='%.3f' % float(c.get('start', 0)), end='%.3f' % float(c.get('end', 0)), own=1, owner=key,
				trim='%.3f' % float(c.get('trim', 0)), fin='%.3f' % float(c.get('fin', 0)), fout='%.3f' % float(c.get('fout', 0)),
				link=c.get('link', ''), pars=pars, keys=c.get('keys', '') if isinstance(c.get('keys', ''), str) else json.dumps(c.get('keys')))
			t.appendRow([row[k] for k in COLS])
	P.store('arr_key', key); P.store('arr_json', s)
	for k in ('arr_cur', 'arr_focus', 'arr_drawn', 'arr_drag', 'arr_lfocus', 'arr_ksel', 'arr_pfocus'): P.unstore(k)
	cb = tox.op('clips')
	if cb is not None:   # instances no clip uses any more
		ids = {'i%d' % c['col'] for c in clips(True) if c['row'] > 0}
		for n in list(cb.children):
			if n.name not in ids:
				try: n.destroy()
				except Exception: pass
	if not s and data: _save(key)

def _migrate(key, old_len):
	# clips arranged before clips lived inside the timeline tox: they pointed at grid cells
	lg = P.op('arrange_legacy')
	if lg is None or lg.numRows < 2:
		return dict(zip(LCOLS[1:], old_len)) if old_len else None
	L = _logic(); out = []; nid = 0; clear = set()
	for i in range(lg.numRows - 1, 0, -1):
		if lg[i, 'owner'].val != key: continue
		try:
			row, layer, col = int(lg[i, 'row']), int(lg[i, 'layer']), int(lg[i, 'col'])
			d = dict(row=row, path=lg[i, 'path'].val, start=float(lg[i, 'start']), end=float(lg[i, 'end']),
				trim=float(lg[i, 'trim'] or 0), fin=float(lg[i, 'fin'] or 0), fout=float(lg[i, 'fout'] or 0),
				link=(lg[i, 'link'].val if lg[i, 'link'] is not None else ''), pars='')
			if row > 0:
				nid += 1; d['id'] = nid
				src = _cell_op(layer, col) if L.get_cell(layer, col)[1] else None
				if src is not None: d['pars'] = json.dumps(_snap_pars(src), sort_keys=True)
				if lg[i, 'own'].val == '1': clear.add((layer, col))
			else:
				d['id'] = 0
			out.append(d)
		except Exception as e:
			print('arranger: migrate skipped a clip', e)
		lg.deleteRow(i)
	for layer, col in clear:
		if any(int(lg[j, 'row']) > 0 and int(lg[j, 'layer']) == layer and int(lg[j, 'col']) == col for j in range(1, lg.numRows)):
			continue
		try: L.clear_cell(layer, col)
		except Exception: pass
	data = dict(zip(LCOLS[1:], old_len)) if old_len else {}
	data['clips'] = list(reversed(out))
	if out: print('arranger: moved %d clips of timeline %s inside the timeline tox' % (len(out), key))
	return data

def param_target(layer, col):
	# Sonomika's parameter panel: for the timeline tox, show the clip clicked on the timeline
	# Sonomika keeps TouchDesigner's playbar running; if it was paused (space bar), nothing follows the grid
	# (the timeline strip included), so a cell click restarts it
	try:
		t_ = op('/').time
		if not t_.play: t_.play = True
	except Exception:
		pass
	key = '%d,%d' % (int(layer), int(col))
	if not track_mode() or owner() != key:
		# a timeline tox the timeline hasn't picked up yet: never show its raw Arrangement data
		ct = _cell_tox(key)
		if ct is None or not hasattr(ct.par, 'Arrangement'): return None
		info = ct.op('info')
		if info is None:
			info = ct.create(td.baseCOMP, 'info'); info.nodeX = -300; info.nodeY = 300
		return info
	tox = _tox()
	if tox is None: return None
	if _audio_focus(): return _audio_comp(tox)        # an audio clip: its Volume
	fid = P.fetch('arr_focus', None)
	for c in clips():
		if c['row'] > 0 and c['col'] == fid:
			n = _inst(c)
			if n is not None: return n
	info = tox.op('info')
	if info is None:
		info = tox.create(td.baseCOMP, 'info'); info.nodeX = -300; info.nodeY = 300
	return info

def _hook_logic():
	L = _logic()
	if getattr(L, '_arr_hook', None) is not None: return
	orig = L._cell_params_op
	def _cell_params_op(layer, col):
		try:
			t = op('/project1/performance_mode/timeline/arr').module.param_target(layer, col)
			if t is not None: return t, 'tox'
		except Exception:
			pass
		return orig(layer, col)
	L._cell_params_op = _cell_params_op; L._arr_hook = orig

# ---------- no overlaps on a row ----------
def _others(row, skip=None):
	return sorted([(c['start'], c['end']) for c in clips() if c['row'] == int(row) and c['i'] != skip])

def _free(row, s, e, skip=None):
	return all(not (s < oe - 1e-4 and e > os_ + 1e-4) for os_, oe in _others(row, skip))

def _place_move(row, s, ln, skip):
	# nearest start (to s) where a clip of length ln fits without overlapping
	SL = song_len(); cands = [s]
	for os_, oe in _others(row, skip):
		cands += [oe, os_ - ln]
	ok = [c for c in cands if c >= -1e-6 and c + ln <= SL + 1e-6 and _free(row, max(0.0, c), max(0.0, c) + ln, skip)]
	if not ok: return None
	return max(0.0, min(ok, key=lambda c: abs(c - s)))

def _place_insert(row, s, ln, skip=None):
	# start at s (or right after the clip covering s), shortened to the free gap
	SL = song_len(); s = max(0.0, s)
	for os_, oe in _others(row, skip):
		if os_ - 1e-4 <= s < oe: s = oe
	nxt = min([os_ for os_, oe in _others(row, skip) if os_ >= s - 1e-4] + [SL])
	e = min(s + ln, nxt)
	return (s, e) if e - s >= 0.25 else None

def _bounds(row, i, s0, e0):
	ot = _others(row, i)
	lo = max([oe for os_, oe in ot if oe <= s0 + 1e-4] + [0.0])
	hi = min([os_ for os_, oe in ot if os_ >= e0 - 1e-4] + [song_len()])
	return lo, hi

# ---------- editing ----------
def add_clip(row, layer, col, path, start, end, own, trim=0.0, fin=0.0, fout=0.0, link='', pars='', keys=''):
	pl = _place_insert(row, start, end - start)
	if pl is None:
		print('arranger: no room for a clip there'); return None
	start, end = pl
	if int(row) > 0 and int(col) <= 0: col = _new_id()
	t = _tbl()
	t.appendRow([int(row), 0, int(col), str(path), '%.3f' % start, '%.3f' % end, 1, owner(),
		'%.3f' % trim, '%.3f' % fin, '%.3f' % fout, str(link), str(pars or ''), str(keys or '')])
	P.unstore('arr_cur'); _changed()
	return t.numRows - 1

def _set(i, start, end, trim=None):
	t = _tbl(); t[i, 'start'] = '%.3f' % start; t[i, 'end'] = '%.3f' % end
	if trim is not None: t[i, 'trim'] = '%.3f' % trim

def _changed():
	redraw()
	build_view_wave()

def delete_clip(i, linked=True):
	# deleting one half of a linked song tox / song pair deletes both
	p = _partner(_clip_by_i(i)) if linked else None
	for k in sorted([i] + ([p['i']] if p else []), reverse=True):
		_delete_one(k)
	P.unstore('arr_cur'); _changed()

def _delete_one(i):
	t = _tbl()
	if not (0 < i < t.numRows): return
	row, cid = int(t[i, 'row']), int(t[i, 'col'])
	t.deleteRow(i)
	if row > 0:
		tox = _tox()
		n = tox.op('clips/i%d' % cid) if tox is not None else None
		if n is not None:
			for k in range(1, MAXROWS + 1):
				s = tox.op('rsel%d' % k)
				if s is not None and str(s.par.top.eval()).startswith(n.path): s.par.top = tox.op('none').path
			n.destroy()
		if P.fetch('arr_focus', None) == cid: P.unstore('arr_focus')

def _file_item(items, kinds):
	for it in items:
		p = None
		try:
			if isinstance(it, str): p = it
			elif hasattr(it, 'path'): p = str(it.path)
			else: p = str(it)
		except Exception:
			p = None
		if not p: continue
		p = p.strip().strip('"')
		if p.lower().startswith('file:///'): p = p[8:]
		elif p.lower().startswith('file://'): p = p[7:]
		p = os.path.normpath(p).replace(chr(92), '/')
		ext = os.path.splitext(p)[1].lower()
		if not os.path.isfile(p): continue
		if 'tox' in kinds and ext == '.tox': return 'tox', p
		if 'video' in kinds and ext in VIDEO_EXTS: return 'video', p
		if 'audio' in kinds and ext in AUDIO_EXTS: return 'audio', p
	return None, None

def accepts(items, row=1):
	if not items or not (track_mode() or _song_cell() is not None): return False   # clips live on a timeline tox
	if int(row) == 0:
		return track_mode() and _file_item(items, ('audio',))[0] is not None
	if isinstance(items[0], dict) and items[0].get(CLIP_TAG): return True
	return _file_item(items, ('tox', 'video'))[0] is not None

def drop(row, items, u, at=None):
	if at is None: _sync()
	if not track_mode():
		if _song_cell() is not None: make_timeline(pending=(row, _portable(items), 0.0, t_of(max(0.0, min(float(u), 1.0)))))
		return
	SL = song_len()
	if SL < 1.0:
		print('arranger: the timeline has no length yet'); return
	start = max(0.0, min(t_of(max(0.0, min(float(u), 1.0))) if at is None else float(at), SL - 0.25))
	if int(row) == 0:
		k, path = _file_item(items, ('audio',))
		if k: drop_audio(path, start)
		return
	it = items[0] if items else None
	pars = ''
	if isinstance(it, dict) and it.get(CLIP_TAG):
		path = str(it.get('path', ''))
		try: pars = json.dumps(_snap_pars(_cell_op(int(it['layer']), int(it['col']))), sort_keys=True)
		except Exception: pars = ''
	else:
		ctype, path = _file_item(items, ('tox', 'video'))
		if not ctype: print('arranger: drop a .tox or a video'); return
	if not path: return
	i = add_clip(row, 0, 0, path, start, min(SL, start + 8.0), 1, pars=pars)
	if i is None: return
	if _inst(_clip_by_i(i)) is None:
		_delete_one(i); _changed(); return
	_fit_new(i)

def _fit_new(i, *_):
	t = _tbl()
	if not (0 < i < t.numRows): return
	c = _clip_by_i(i); n = _inst(c)
	row = int(t[i, 'row']); st = float(t[i, 'start']); dl = _default_len(n)
	if track_mode() and row > 0 and _song_of(c):
		# song toxes (vortex...): start at 0 when there's room, and the timeline takes the song's length
		if _free(row, 0.0, dl, i) and _free(0, 0.0, dl): st = 0.0
		others = [x['end'] for x in clips() if x['i'] != i and not (x['row'] == 0 and x['link'] and x['link'] == c.get('link'))]
		end = max([st + dl] + others + ([song_len()] if others else []))   # only an empty timeline shrinks to the song
		set_track_len(owner(), round(end, 2))
		lt = _lengths(); _lcol(lt, 'ws'); _lcol(lt, 'we')
		if lt.row(owner()): lt[owner(), 'ws'] = ''; lt[owner(), 'we'] = ''
		_apply_len()
		_set(i, st, min(song_len(), st + dl))
		add_song(i, quiet=True)
		redraw(); return
	lo, hi = _bounds(row, i, st, float(t[i, 'end']))
	if track_mode() and hi >= song_len() - 1e-3 and st + dl > song_len():
		_grow_to(st + dl); hi = song_len()
	_set(i, st, max(st + 0.25, min(hi, st + dl)))
	redraw()

# ---------- a song tox launched on its own: shown as a timeline (its clip + its song) ----------
def _song_cell():
	# (layer, col, comp, song path, length) when the timeline follows a song tox cell, else None
	if track_mode() or owner() != 'song': return None
	sc = P.fetch('src_cell', None)
	if not sc or P.fetch('live', False): return None
	try:
		l, c = int(sc[0]), int(sc[1])
		ct, path = _logic().get_cell(l, c)
	except Exception:
		return None
	if ct != 'tox' or not path: return None
	n = _cell_op(l, c)
	f = str(P.par.Audiofile.eval())
	if n is None or not f: return None
	return (l, c, n, path, f, _default_len(n) if _default_len(n) > 0.5 else song_len())

def virtual_clips():
	sc = _song_cell()
	if sc is None: return []
	l, c, n, path, song, total = sc
	SL = song_len()
	return [dict(i=-1, row=1, layer=0, col=-1, path=path, start=0.0, end=min(SL, total), own=0, trim=0.0, fin=0.0, fout=0.0, link='v', pars=''),
		dict(i=-2, row=0, layer=0, col=0, path=song, start=0.0, end=SL, own=0, trim=0.0, fin=0.0, fout=0.0, link='v', pars='')]

def _portable(items):
	out = []
	for it in items or []:
		if isinstance(it, dict): out.append(dict(it)); continue
		k, p = _file_item([it], ('tox', 'video', 'audio'))
		if p: out.append(p)
	return out

def _song_menu():
	def _cb(info):
		if info.get('item', '') == 'Edit as timeline': _convert_now()
	try:
		op.TDResources.PopMenu.Open(items=['Edit as timeline'], callback=_cb)
	except Exception as e:
		print('arranger: menu error', e)

def _convert_now():
	# editing a song tox cell's timeline turns the cell into a timeline tox right away (same clips, same length)
	sc = _song_cell()
	if sc is None: return False
	l, c = sc[0], sc[1]; key = '%d,%d' % (l, c)
	t = float(P.par.Time)
	make_timeline()
	tlm = P.op('tl').module
	P.store('tl_owner', key); P.store('sel_trk', ((l, c), True)); P.store('src_sel', (l, c))
	try: P.store('sel_path', ((l, c), str(_logic().get_cell(l, c)[1])))
	except Exception: pass
	tlm._enter_track((l, c), True)
	_ensure(key)
	try: tlm._enter_track((l, c), False)
	except Exception: pass
	try: tlm.seek(t)
	except Exception: pass
	P.unstore('arr_cur'); _changed()
	return True

def make_timeline(pending=None):
	# turn the song tox cell into a timeline tox holding that tox on L1 and its song on A1 (same length)
	sc = _song_cell()
	if sc is None: return
	l, c, n, path, song, total = sc
	total = round(float(total), 2)
	pars = json.dumps(_snap_pars(n), sort_keys=True)
	data = {'v': 1, 'length': '%.2f' % total, 'ws': '', 'we': '', 'rows': '', 'clips': [
		dict(row=1, id=1, path=_abs(path), start=0.0, end=total, trim=0.0, fin=0.0, fout=0.0, link='k1', pars=pars),
		dict(row=0, id=0, path=_abs(song), start=0.0, end=total, trim=0.0, fin=0.0, fout=0.0, link='k1', pars='')]}
	tox = _logic()._norm_asset_path(TRACK_TOX)
	key = '%d,%d' % (l, c)
	reset_owner(key)
	_logic().load_cell(l, c, 'tox', tox)
	t = _cell_op(l, c)
	if t is not None:
		if t.par['Arrangement'] is None: _cell_tox(key)
		try: t.par.Arrangement = json.dumps(data, sort_keys=True, separators=(',', ':'))
		except Exception: pass
	if pending: P.store('arr_pending', (key, pending, absTime.frame + 10))
	print('arranger: %s is now a timeline tox (L1 + its song on A1, %.1f s)' % (_name(path), total))

# ---------- song toxes: their song as a linked clip on A1 ----------
def _song_of(c):
	# the song file a tox clip carries (song toxes like breakthrough_vortex), else None
	if c is None or c['row'] == 0: return None
	try:
		k = P.op('tl').module._cell_audio(_inst(c))
	except Exception:
		k = None
	if not k or k[0] != 'file' or not k[1]: return None
	f = _abs(k[1])
	return f if os.path.isfile(f) else None

def _new_link():
	used = {c['link'] for c in clips(True)}
	n = int(P.fetch('arr_linkn', 0) or 0) + 1
	while ('k%d' % n) in used: n += 1
	P.store('arr_linkn', n)
	return 'k%d' % n

def _partner(c):
	if not c or not c.get('link'): return None
	for o in clips():
		if o['i'] != c['i'] and o['link'] == c['link']: return o
	return None

def add_song(i, quiet=False):
	# put the tox clip's song on A1 under it, same start / length / trim, linked
	c = _clip_by_i(i)
	if not c or c['row'] == 0 or _partner(c): return None
	song = _song_of(c)
	if not song:
		if not quiet: print('arranger: this tox has no song')
		return None
	s, e = c['start'], c['end']
	fl = _flen(song)
	if fl: e = min(e, s + max(0.25, fl - c['trim']))
	if not _free(0, s, e):
		print('arranger: A1 is not free under %s - clear it, then right-click the clip > Add its song' % _name(c['path']))
		return None
	t = _tbl(); k = _new_link()
	t.appendRow([0, 0, 0, song, '%.3f' % s, '%.3f' % e, 0, owner(), '%.3f' % c['trim'], '%.3f' % c['fin'], '%.3f' % c['fout'], k, '', ''])
	t[i, 'link'] = k
	if not fl: _need_peaks(song)
	P.unstore('arr_cur'); _changed()
	return t.numRows - 1

def unlink(i):
	c = _clip_by_i(i); p = _partner(c); t = _tbl()
	for x in (c, p):
		if x: t[x['i'], 'link'] = ''
	redraw()

def clip_time(comp):
	# a song tox inside a timeline tox plays from its own clip: seconds into the clip plus its start trim
	try:
		if comp is None or comp.parent() is None or comp.parent().name != 'clips' or not comp.name.startswith('i'): return None
		tox = comp.parent(2); cid = int(comp.name[1:])
	except Exception:
		return None
	if track_mode() and tox == _tox():
		st = song_time(); cl = clips()
	else:
		bg = BG.get(tox.path)
		if not bg: return None
		st = bg['t']; cl = bg['clips']
	act = None
	for c in cl:
		if c['row'] > 0 and c['col'] == cid and c['start'] <= st < c['end']:
			if act is None or c['start'] >= act['start']: act = c
	return (st - act['start'] + act['trim']) if act else None

# ---------- audio clips (timeline tox only) ----------
def drop_audio(path, start):
	fl = _flen(path)
	i = add_clip(0, 0, 0, path, start, start + (fl if fl else 10.0), 0)
	if i is None: return
	if fl: _extend_to(t_end(i))
	else:
		P.store('arr_fitaudio', list(P.fetch('arr_fitaudio', []) or []) + [(i, path)])
		_need_peaks(path)

def t_end(i):
	return float(_tbl()[i, 'end'])

def _track_cell():
	return _tox()

def _lengths():
	t = P.op('tl_lengths')
	if t is None:
		t = P.create(td.tableDAT, 'tl_lengths'); t.clear(); t.appendRow(['owner', 'length'])
	return t

def track_len(key, default=60.0):
	if track_mode() or _cell_tox(key) is not None: _ensure(key)
	t = _lengths()
	r = t.row(str(key))
	if r:
		try: return max(1.0, float(r[1]))
		except Exception: pass
	return default

def _lcol(t, name):
	if t[0, name] is None:
		t.appendCol([name] + [''] * (t.numRows - 1))

def work_area(key, Ln):
	# play area of a timeline tox (seconds); end '' = follows the timeline end
	t = _lengths(); _lcol(t, 'ws'); _lcol(t, 'we')
	ws, we = 0.0, Ln
	r = t.row(str(key))
	if r:
		try: ws = float(t[str(key), 'ws'].val or 0)
		except Exception: ws = 0.0
		try: we = float(t[str(key), 'we'].val) if t[str(key), 'we'].val else Ln
		except Exception: we = Ln
	ws = max(0.0, min(ws, Ln - 0.25)); we = max(ws + 0.25, min(we, Ln))
	return ws, we

def set_work(ws, we):
	SL = song_len()
	t_abs = song_time()                         # the playhead stays where it is on the timeline
	ws = max(0.0, min(float(ws), SL - 0.25)); we = max(ws + 0.25, min(float(we), SL))
	tlm = P.op('tl').module
	if track_mode():
		t = _lengths(); _lcol(t, 'ws'); _lcol(t, 'we'); key = owner()
		if not t.row(key): t.appendRow([key, '%.2f' % SL, '', ''])
		t[key, 'ws'] = '%.3f' % ws
		t[key, 'we'] = '' if we >= SL - 1e-3 else '%.3f' % we
		tlm._enter_track(P.fetch('src_cell'), False)
	else:
		P.par.Offset = ws; P.par.Length = we - ws
		try: tlm.save_cfg()
		except Exception: pass
	ws2 = float(P.par.Offset); ln2 = float(P.par.Length)
	nt = t_abs - ws2
	if 0.0 <= nt <= ln2:
		if abs(float(P.par.Time) - nt) > 1e-4:
			P.par.Time = nt; P.store('t0', absTime.seconds - nt)   # same moment, so no re-cue
	else:
		tlm.seek(max(0.0, min(nt, ln2)))       # the play area moved past the playhead
	redraw()

def set_track_len(key, v):
	t = _lengths(); key = str(key); v = '%.2f' % max(1.0, float(v))
	if t.row(key): t[key, 'length'] = v
	else: t.appendRow([key, v] + [''] * (t.numCols - 2))

def _apply_len():
	sc = P.fetch('src_cell', None)
	if sc and track_mode():
		P.op('tl').module._enter_track(sc, False)
	redraw()

def _extend_to(end):
	if not track_mode(): return
	if track_len(owner()) < end:
		set_track_len(owner(), float(int(end) + 1)); _apply_len()

def _need_peaks(path):
	if path in PEAKS or path in PENDING: return
	PENDING.append(path)
	if len(PENDING) == 1:
		run("op('%s').module._analyse(0)" % me.path, delayFrames=1)

def _analyse(tries):
	if not PENDING:
		P.par.Probefile = ''; return
	path = PENDING[0]
	if str(P.par.Probefile.eval()) != path:
		P.par.Probefile = path
		run("op('%s').module._analyse(1)" % me.path, delayFrames=3); return
	inf = P.op('probe_info'); inf.cook(force=True)
	try:
		ok = float(inf['open']) > 0 and float(inf['sample_rate']) > 0
	except Exception:
		ok = False
	if not ok:
		if tries < 120:
			run("op('%s').module._analyse(%d)" % (me.path, tries + 1), delayFrames=3)
		else:
			print('arranger: could not open audio', path); PENDING.pop(0); _analyse(0)
		return
	flen = float(inf['file_length']) / float(inf['sample_rate'])
	N = 1200; pr = P.op('probe')
	pk = np.zeros(N, np.float32); rm = np.zeros(N, np.float32)
	for c in range(N):
		pr.par.index = (c + 0.5) / N * flen
		pr.cook(force=True)
		try:
			x = pr.numpyArray()
			if x.size:
				x = x.mean(axis=0); pk[c] = float(np.abs(x).max()); rm[c] = float(np.sqrt(np.mean(x * x)))
		except Exception:
			pass
	nm = max(float(pk.max()), 1e-6)
	PEAKS[path] = (pk / nm, rm / nm, flen)
	PENDING.pop(0)
	fit = list(P.fetch('arr_fitaudio', []) or []); keep = []
	t = _tbl()
	for (i, p) in fit:
		if p == path and 0 < i < t.numRows and t[i, 'path'].val == p:
			st = float(t[i, 'start']); _extend_to(st + flen)
			lo, hi = _bounds(0, i, st, float(t[i, 'end']))
			_set(i, st, min(st + flen, max(hi, st + 0.25)))
		elif p != path:
			keep.append((i, p))
	P.store('arr_fitaudio', keep)
	_changed()
	if PENDING: run("op('%s').module._analyse(0)" % me.path, delayFrames=1)
	else:
		P.par.Probefile = ''
		_next_hi()

def _next_hi():
	# fine waveform pass, a few hundred probe reads per frame so the UI never stalls
	if HIJOB or PENDING: return
	for path in list(PEAKS.keys()):
		if path in HI: continue
		fl = PEAKS[path][2]
		N = int(max(1200, min(60000, fl * 100)))
		HIJOB.update(path=path, N=N, c=0, pk=np.zeros(N, np.float32), rm=np.zeros(N, np.float32), fl=fl)
		run("op('%s').module._hi_step(0)" % me.path, delayFrames=1)
		return

def _hi_step(tries):
	if not HIJOB: return
	if PENDING:   # a new file needs its quick pass first
		HIJOB.clear(); P.par.Probefile = ''; return
	path = HIJOB['path']
	if str(P.par.Probefile.eval()) != path:
		P.par.Probefile = path
		run("op('%s').module._hi_step(1)" % me.path, delayFrames=3); return
	inf = P.op('probe_info'); inf.cook(force=True)
	try: ok = float(inf['open']) > 0
	except Exception: ok = False
	if not ok:
		if tries < 120: run("op('%s').module._hi_step(%d)" % (me.path, tries + 1), delayFrames=3)
		else: HI[path] = PEAKS[path]; HIJOB.clear(); P.par.Probefile = ''
		return
	pr = P.op('probe'); N = HIJOB['N']; fl = HIJOB['fl']; c0 = HIJOB['c']
	for c in range(c0, min(N, c0 + 300)):
		pr.par.index = (c + 0.5) / N * fl
		pr.cook(force=True)
		try:
			x = pr.numpyArray()
			if x.size:
				x = x.mean(axis=0); HIJOB['pk'][c] = float(np.abs(x).max()); HIJOB['rm'][c] = float(np.sqrt(np.mean(x * x)))
		except Exception:
			pass
	HIJOB['c'] = c0 + 300
	if HIJOB['c'] < N:
		run("op('%s').module._hi_step(0)" % me.path, delayFrames=1); return
	nm = max(float(HIJOB['pk'].max()), 1e-6)
	HI[path] = (HIJOB['pk'] / nm, HIJOB['rm'] / nm, fl)
	HIJOB.clear(); P.par.Probefile = ''
	build_view_wave()
	_next_hi()

def _sample(arr_pk, arr_rm, fl, ft, ok):
	# peak / rms at file times ft; when a pixel covers many points take their max
	N = len(arr_pk)
	idx = np.clip((ft / max(fl, 1e-6) * N).astype(np.int64), 0, N - 1)
	if len(idx) > 1 and (idx[-1] - idx[0]) > 1.5 * len(idx):
		edges = np.clip(np.r_[idx, idx[-1] + max(1, (idx[-1] - idx[0]) // max(1, len(idx) - 1))], 0, N)
		lo = np.minimum(edges[:-1], N - 1); hi = np.maximum(edges[1:], lo + 1)
		cpk = np.maximum.reduceat(arr_pk, lo)[:len(lo)] if False else np.array([arr_pk[l:h].max() for l, h in zip(lo, hi)], np.float32)
		crm = np.array([arr_rm[l:h].max() for l, h in zip(lo, hi)], np.float32)
	else:
		cpk = arr_pk[idx]; crm = arr_rm[idx]
	return cpk * ok, crm * ok

def _best(path):
	return HI.get(path) or PEAKS.get(path)

def build_view_wave():
	tlm = P.op('tl').module
	W = int(P.op('wave').par.resolutionw); v0, v1 = view()
	pk = np.zeros(W, np.float32); rm = np.zeros(W, np.float32)
	xs = v0 + (np.arange(W, dtype=np.float32) + 0.5) / W * (v1 - v0)
	if track_mode():
		for c in clips():
			if c['row'] != 0: continue
			b = _best(c['path'])
			if b is None:
				_need_peaks(c['path']); continue
			fpk, frm, fl = b
			m = (xs >= c['start']) & (xs < c['end'])
			if not m.any(): continue
			ft = xs[m] - c['start'] + c['trim']
			ok = ((ft >= 0) & (ft < fl)).astype(np.float32)
			g = np.ones_like(ft)
			if c['fin'] > 0: g = np.minimum(g, (xs[m] - c['start']) / c['fin'])
			if c['fout'] > 0: g = np.minimum(g, (c['end'] - xs[m]) / c['fout'])
			vk = _keys_of(c).get('Volume') if c.get('keys') else None
			if vk: g = np.clip(g, 0, 1) * np.array([_interp(vk, float(t)) for t in ft], np.float32)
			a_, r_ = _sample(fpk, frm, fl, ft, ok * np.clip(g, 0, VOL_MAX))
			pk[m] = np.maximum(pk[m], a_); rm[m] = np.maximum(rm[m], r_)
	else:
		path = str(P.par.Audiofile.eval())
		if path:
			b = _best(path)
			if b is None:
				_need_peaks(path)
			else:
				fpk, frm, fl = b
				ok = ((xs >= 0) & (xs < fl)).astype(np.float32)
				pk, rm = _sample(fpk, frm, fl, xs, ok)
	tlm.WAVE['pk'] = pk; tlm.WAVE['rm'] = rm
	tlm.WAVE['key'] = ('view', owner(), str(P.par.Audiofile.eval()), W, round(v0, 3), round(v1, 3))
	P.op('wave').cook(force=True)

def build_track_wave():
	build_view_wave()

def fit_to_clips():
	# timeline tox: length = end of the last clip
	_sync(); _convert_now()
	if not track_mode(): return
	ends = [c['end'] for c in clips()]
	if not ends: print('arranger: no clips to fit'); return
	set_track_len(owner(), max(1.0, round(max(ends), 2)))
	t = _lengths(); _lcol(t, 'we')
	if t.row(owner()): t[owner(), 'we'] = ''
	_apply_len()

# ---------- mouse on a row ----------
def _row_comp(row):
	if int(row) == 0:
		return op(UI + '/timeline_strip/wave_lane')
	return op(UI + '/timeline_strip/arr_row%d' % int(row))

def _row_w(row):
	r = _row_comp(row)
	return max(1.0, float(r.width) if r is not None else 1880.0)

def _hit(row, u):
	W = _row_w(row); x = float(u) * W; best = None
	for c in clips():
		if c['row'] != row: continue
		x0 = x_of(c['start'], W); x1 = x_of(c['end'], W)
		if abs(x - x0) <= 6: return c, 'start'
		if abs(x - x1) <= 6: return c, 'end'
		if x0 < x < x1: best = (c, 'move')
	return best

def _snap(row, t, skip_i):
	SL = song_len(); W = _row_w(row); v0, v1 = view(); tol = 7.0 / W * (v1 - v0)
	cands = [0.0, SL, song_time()]
	for c in clips():
		if c['i'] != skip_i: cands += [c['start'], c['end']]
	best = min(cands, key=lambda v: abs(v - t))
	return best if abs(best - t) <= tol else t

def _grow_to(t):
	# timeline tox: dragging past the end makes the timeline longer
	if not track_mode(): return
	SL = song_len()
	if t >= SL - 1e-3:
		set_track_len(owner(), round(t + max(0.5, SL * 0.02), 2)); _apply_len()

def _audio_comp(tox):
	# what Sonomika's parameter panel shows for a clicked audio clip: Volume (keyframable on the timeline)
	a = tox.op('audio_clip')
	if a is None:
		a = tox.create(td.baseCOMP, 'audio_clip'); a.nodeX = -300; a.nodeY = 150
	if not hasattr(a.par, 'Volume'):
		pg = a.appendCustomPage('Audio Clip')
		v = pg.appendFloat('Volume', label='Volume')[0]
		v.min = 0; v.max = VOL_MAX; v.clampMin = True; v.clampMax = True; v.normMin = 0; v.normMax = VOL_MAX; v.default = 1.0; v.val = 1.0
	return a

def focus_clip(c):
	# clicking a clip shows its parameters in Sonomika's parameter panel (the timeline tox stays selected)
	if c is None: return
	shown = _ident(c)
	if P.fetch('arr_pfocus', None) == shown and (c['row'] == 0 or P.fetch('arr_focus', None) == c['col']): return
	P.store('arr_pfocus', shown)
	if c['row'] > 0:
		P.store('arr_focus', c['col'])
		if _inst(c) is None: return
	else:
		t_ = _tox()
		if t_ is not None:
			a = _audio_comp(t_); a.par.Volume = _volume(c, song_time()); KAPPLIED[(a.path, 'Volume')] = float(a.par.Volume.eval())
	try:
		l, cc = [int(x) for x in owner().split(',')]
		_logic().focus_cell_params(l, cc)
	except Exception as e:
		print('arranger: could not focus clip', e)

def _sync():
	# the timeline follows the selected cell every few frames: catch up now, before an edit
	try: P.op('tl').module.follow_source()
	except Exception: pass

def row_down(row, u):
	_sync(); _convert_now()
	h = _hit(row, u); v0, v1 = view()
	if h and int(row) > 0 and h[1] == 'move':          # the clip's start / end handles win over a keyframe square there
		kt = _key_hit(h[0], row, u)
		if kt is not None:
			P.store('arr_lfocus', ('v',)); focus_clip(h[0]); P.store('arr_drag', ('seek', 0, float(u), 0.0, 0.0, 0.0, '', row, v1 - v0, None, False))
			P.op('tl').module.seek(max(0.0, kt - float(P.par.Offset))); return
	if h:
		c, mode = h
		if c['row'] == 0: P.store('arr_lfocus', ('a', owner(), c['i'], c['path']))
		else: P.store('arr_lfocus', ('v',))
		focus_clip(c)
		p = _partner(c)
		pd = (p['i'], p['start'], p['end'], p['trim'], p['row'], p['path']) if p else None
		timed = bool(p) or c['row'] == 0 or _song_of(c) is not None
		P.store('arr_drag', (mode, c['i'], float(u), c['start'], c['end'], c['trim'], c['path'], row, v1 - v0, pd, timed))
	else:
		P.store('arr_drag', ('seek', 0, float(u), 0.0, 0.0, 0.0, '', row, v1 - v0, None, False))
		seek_u(u)

def row_move(row, u):
	d = P.fetch('arr_drag', None)
	if not d: return
	mode, i, u0, s0, e0, tr0, path, r0 = d[:8]; span0 = d[8] if len(d) > 8 else (view()[1] - view()[0])
	pd = d[9] if len(d) > 9 else None          # linked partner: (i, start, end, trim, row, path)
	timed = (d[10] if len(d) > 10 else False) or r0 == 0
	SL = song_len(); dt = (float(u) - u0) * span0
	if mode == 'seek':
		seek_u(u); return
	fl = _flen(path) if r0 == 0 else None
	if pd:
		pi, ps0, pe0, ptr0, pr0, ppath = pd; ds = ps0 - s0; de = pe0 - e0; pln = pe0 - ps0
	if mode == 'move':
		ln = e0 - s0; s = _snap(row, s0 + dt, i)
		e = s + ln
		if abs(_snap(row, e, i) - e) > 1e-6 and abs(_snap(row, s0 + dt, i) - (s0 + dt)) < 1e-6:
			e = _snap(row, e, i); s = e - ln
		s = max(0.0, s)
		if track_mode() and s + ln > SL: _grow_to(s + ln); SL = song_len()
		s = min(s, SL - ln)
		if not pd:
			ps = _place_move(r0, s, ln, i)
			if ps is not None: _set(i, ps, ps + ln)
		else:
			cands = [x for x in (_place_move(r0, s, ln, i),) if x is not None]
			b_ = _place_move(pr0, s + ds, pln, pi)
			if b_ is not None: cands.append(b_ - ds)
			ok = [x for x in cands if x >= -1e-6 and x + ln <= SL + 1e-6 and _free(r0, x, x + ln, i)
				and x + ds >= -1e-6 and x + ds + pln <= SL + 1e-6 and _free(pr0, x + ds, x + ds + pln, pi)]
			if ok:
				ps = min(ok, key=lambda x: abs(x - s))
				_set(i, ps, ps + ln); _set(pi, ps + ds, ps + ds + pln)
	elif mode == 'start':
		nb, _hi = _bounds(r0, i, s0, e0)
		lo = max(nb, (s0 - tr0) if timed else 0.0)
		hi_ = e0 - 0.25
		if pd:
			pnb, _x = _bounds(pr0, pi, ps0, pe0)
			lo = max(lo, pnb - ds, (ps0 - ptr0) - ds); hi_ = min(hi_, pe0 - 0.25 - ds)
		s = max(0.0, lo, min(_snap(row, s0 + dt, i), hi_))
		_set(i, s, e0, (tr0 + (s - s0)) if timed else None)
		if pd: _set(pi, s + ds, pe0, ptr0 + (s - s0))
	elif mode == 'end':
		_lo, nb = _bounds(r0, i, s0, e0)
		free_end = nb >= SL - 1e-3 and track_mode()
		hi = (1e9 if free_end else nb)
		if fl is not None: hi = min(hi, s0 + fl - tr0)
		lo_e = s0 + 0.25
		if pd:
			_x, pnb = _bounds(pr0, pi, ps0, pe0)
			if not (pnb >= SL - 1e-3 and track_mode()): hi = min(hi, pnb - de)
			pfl = _flen(ppath) if pr0 == 0 else None
			if pfl is not None: hi = min(hi, ps0 + pfl - ptr0 - de)
			lo_e = max(lo_e, ps0 + 0.25 - de)
		e = min(hi, max(_snap(row, e0 + dt, i), lo_e))
		if free_end and e > SL - 1e-3: _grow_to(e)
		e = min(e, song_len())
		_set(i, s0, e)
		if pd: _set(pi, ps0, min(song_len(), e + de))
	P.unstore('arr_cur'); redraw()
	if r0 == 0 or (pd and pd[4] == 0): P.store('arr_wavedirty', True)

def _row_at(row, v):
	# which clip row (L1-L3) the mouse is over, from the v of the row where the drag started
	y = ROW_Y[int(row)] + float(v) * 24.0
	n = nrows()
	if y < ROW_Y[1]: return 1
	for r in range(1, n + 1):
		if ROW_Y[r] - 2 <= y < ROW_Y[r] + 25: return r
	return n

def _move_row(i, target):
	c = _clip_by_i(i)
	if not c or c['row'] == target or c['row'] == 0: return
	ln = c['end'] - c['start']
	ps = _place_move(target, c['start'], ln, None)
	if ps is None:
		pl = _place_insert(target, c['start'], ln)
		if pl is None: print('arranger: no room on L%d' % target); return
		ps, pe = pl
	else:
		pe = ps + ln
	_tbl()[i, 'row'] = int(target)
	_set(i, ps, pe)
	P.unstore('arr_cur'); _changed()

def row_up(row, u, v=None):
	d = P.fetch('arr_drag', None)
	P.unstore('arr_drag')
	if d and (d[7] == 0 or (len(d) > 9 and d[9] and d[9][4] == 0)) and track_mode(): build_track_wave()
	if d and d[0] == 'move' and d[7] > 0 and v is not None:
		tr = _row_at(d[7], v)
		if tr != d[7]: _move_row(d[1], tr)

def _clip_by_i(i):
	for c in clips():
		if c['i'] == i: return c
	return None

def copy_clip(i):
	c = _clip_by_i(i)
	if c: P.store('arr_clip', dict(row0=(c['row'] == 0), path=c['path'], len=c['end'] - c['start'], trim=c['trim'],
		fin=c['fin'], fout=c['fout'], pars=(json.dumps(_snap_pars(_inst(c)), sort_keys=True) if c['row'] > 0 else ''), keys=c.get('keys', '')))

def paste(row, start):
	cb = P.fetch('arr_clip', None)
	if not cb: return
	if bool(cb.get('row0')) != (int(row) == 0):
		print('arranger: audio clips paste on the audio lane, video/tox clips on L1-L%d' % nrows()); return
	SL = song_len()
	start = max(0.0, min(float(start), SL - 0.25)); ln = min(float(cb['len']), SL - start)
	if int(row) == 0:
		add_clip(0, 0, 0, cb['path'], start, start + ln, 0, cb['trim'], cb['fin'], cb['fout']); return
	i = add_clip(row, 0, 0, cb['path'], start, start + max(0.25, ln), 1, cb['trim'], cb['fin'], cb['fout'], pars=cb.get('pars', ''), keys=cb.get('keys', ''))
	if i is not None: _inst(_clip_by_i(i))

def duplicate(i):
	c = _clip_by_i(i)
	if not c: return
	p = _partner(c)
	pair = [c] + ([p] if p else [])
	base = min(x['start'] for x in pair); top = max(x['end'] for x in pair); sh = top - base
	if track_mode() and top + sh > song_len(): _grow_to(top + sh)
	SL = song_len(); made = []
	for x in pair:
		s = x['start'] + sh; e = min(SL, x['end'] + sh)
		if e - s < 0.25: print('arranger: no room after this clip'); break
		k = add_clip(x['row'], 0, 0, x['path'], s, e, 1, x['trim'], x['fin'], x['fout'],
			pars=(json.dumps(_snap_pars(_inst(x)), sort_keys=True) if x['row'] > 0 else ''), keys=x.get('keys', ''))
		if k is None: break
		made.append(k)
	if p and len(made) == 2:
		lk = _new_link(); t = _tbl()
		for k in made: t[k, 'link'] = lk
		redraw()

def set_fade(i, which, secs):
	c = _clip_by_i(i)
	if not c: return
	secs = max(0.0, min(float(secs), (c['end'] - c['start']) * 0.5))
	_tbl()[i, which] = '%.3f' % secs
	p = _partner(c)
	if p: _tbl()[p['i'], which] = '%.3f' % max(0.0, min(secs, (p['end'] - p['start']) * 0.5))
	_changed()

def _fade_label(kind, v):
	return 'Fade %s: %s' % (kind, 'Off' if v <= 0 else ('%g s' % v))

def row_rclick(row, u):
	_sync()
	if not track_mode():
		if _song_cell() is not None: _song_menu()
		return
	h = _hit(row, u)
	at = t_of(u)
	cb = P.fetch('arr_clip', None)
	can_paste = cb is not None and bool(cb.get('row0')) == (int(row) == 0)
	if h:
		c = h[0]; i = c['i']
		fin_items = [_fade_label('In', v) for v in (0.0,) + FADES]
		fout_items = [_fade_label('Out', v) for v in (0.0,) + FADES]
		pc = _partner(c)
		extra = (['Unlink song'] if pc else []) + (['Add its song'] if (row > 0 and not pc and _song_of(c)) else [])
		if c.get('keys'): extra = extra + ['Clear keyframes']
		extra = extra + ['Undo keyframes', 'Redo keyframes']
		items = ['Duplicate', 'Copy', 'Paste', 'Delete'] + extra + fin_items + fout_items + (['Add row', 'Delete row'] if row > 0 else [])
		checked = [_fade_label('In', v) for v in (0.0,) + FADES if abs(v - c['fin']) < 1e-3] + \
			[_fade_label('Out', v) for v in (0.0,) + FADES if abs(v - c['fout']) < 1e-3]
		def _cb(info):
			it = info.get('item', '')
			if it == 'Duplicate': duplicate(i)
			elif it == 'Copy': copy_clip(i)
			elif it == 'Paste': paste(row, c['end'])
			elif it == 'Delete': delete_clip(i)
			elif it == 'Unlink song': unlink(i)
			elif it == 'Add its song': add_song(i)
			elif it == 'Clear keyframes': clear_keys(i)
			elif it == 'Undo keyframes': kundo()
			elif it == 'Redo keyframes': kredo()
			elif it == 'Add row': add_row()
			elif it == 'Delete row': delete_row(row)
			else:
				for v in (0.0,) + FADES:
					if it == _fade_label('In', v): set_fade(i, 'fin', v)
					if it == _fade_label('Out', v): set_fade(i, 'fout', v)
		dividers = ['Delete'] + extra[-1:] + [fin_items[-1], fout_items[-1]]
	else:
		items = ['Paste'] + (['Add row', 'Delete row'] if row > 0 else []); checked = []; dividers = ['Paste']
		def _cb(info):
			it = info.get('item', '')
			if it == 'Paste': paste(row, at)
			elif it == 'Add row': add_row()
			elif it == 'Delete row': delete_row(row)
	try:
		op.TDResources.PopMenu.Open(items=items, callback=_cb,
			disabledItems=([] if can_paste else ['Paste']) + (['Add row'] if nrows() >= MAXROWS else []) + (['Delete row'] if nrows() <= 3 else []) + ([] if _can('arr_kundo') else ['Undo keyframes']) + ([] if _can('arr_kredo') else ['Redo keyframes']),
			dividersAfterItems=dividers, checkedItems=checked)
	except TypeError:
		op.TDResources.PopMenu.Open(items=items, callback=_cb,
			disabledItems=([] if can_paste else ['Paste']), dividersAfterItems=dividers)
	except Exception as e:
		print('arranger: menu error', e)

def lane_rclick(u):
	if track_mode(): row_rclick(0, u)
	elif _song_cell() is not None: _song_menu()

# ---------- ruler (scrub bar on top) ----------
def ruler_down(u, v=0.0):
	# top half: play area (drag its start / end handle or the bar); bottom half near the end: timeline length
	_sync()
	if float(v) < 0.5 and _song_cell() is not None and abs(float(u) * _row_w(1) - x_of(song_len(), _row_w(1))) <= 10:
		_convert_now()
	W = _row_w(1); x = float(u) * W
	ws = float(P.par.Offset); we = ws + float(P.par.Length)
	xs = x_of(ws, W); xe = x_of(we, W)
	mode = 'scrub'
	if float(v) >= 0.5 and song_len() > 0.5:
		if abs(x - xs) <= 7: mode = 'ws'
		elif abs(x - xe) <= 7: mode = 'we'
		elif xs < x < xe: mode = 'wm'
	elif track_mode() and abs(x - x_of(song_len(), W)) <= 10:
		mode = 'len'
	v0, v1 = view()
	P.store('arr_ruler', (mode, float(u), ws, we, v1 - v0))
	if mode == 'len': len_begin(u)
	elif mode == 'scrub': seek_u(u)

def ruler_move(u):
	d = P.fetch('arr_ruler', None)
	if not d: seek_u(u); return
	mode, u0, ws0, we0 = d[:4]; span0 = d[4] if len(d) > 4 else (view()[1] - view()[0])
	dt = (float(u) - u0) * span0
	if mode == 'scrub': seek_u(u)
	elif mode == 'len': len_move(u)
	elif mode == 'ws': set_work(min(_snap(1, ws0 + dt, None), we0 - 0.25), we0)
	elif mode == 'we':
		we = max(_snap(1, we0 + dt, None), ws0 + 0.25); _grow_to(we); set_work(ws0, we)
	elif mode == 'wm':
		ln = we0 - ws0; s = max(0.0, _snap(1, ws0 + dt, None)); _grow_to(s + ln)
		s = min(s, song_len() - ln); set_work(s, s + ln)

def ruler_up(u):
	P.unstore('arr_ruler')

def ruler_rclick(u):
	def _cb(info):
		if info.get('item', '') == 'Play area: whole timeline': set_work(0.0, song_len())
		elif info.get('item', '') == 'Play area: start at playhead': set_work(song_time(), float(P.par.Offset) + float(P.par.Length))
		elif info.get('item', '') == 'Play area: end at playhead': set_work(float(P.par.Offset), song_time())
	try:
		op.TDResources.PopMenu.Open(items=['Play area: whole timeline', 'Play area: start at playhead', 'Play area: end at playhead'], callback=_cb)
	except Exception as e:
		print('arranger: menu error', e)

# ---------- playback ----------
def _ensure_song():
	return

def _gain(c, st):
	g = 1.0
	if c['fin'] > 0: g = min(g, (st - c['start']) / c['fin'])
	if c['fout'] > 0: g = min(g, (c['end'] - st) / c['fout'])
	g = max(0.0, min(1.0, g))
	if c['row'] == 0 and c.get('keys'): g *= _volume(c, st)
	return g

def _audio_tick(st, cl):
	act = None
	for c in cl:
		if c['row'] == 0 and c['start'] <= st < c['end'] and (act is None or c['start'] >= act['start']):
			act = c
	if act is None:
		if P.par.Clipon.eval(): P.par.Clipon = False
		P.par.Gain = 0.0; P.unstore('arr_akey'); return
	a = P.op('audio'); pos = st - act['start'] + act['trim']
	key = (act['path'], round(act['start'], 3), round(act['trim'], 3))
	sid = P.fetch('seek_id', 0)
	need = key != P.fetch('arr_akey', None) or sid != P.fetch('arr_asid', None)
	if str(P.par.Clipfile.eval()) != act['path']:
		P.par.Clipfile = act['path']; need = True
	if need:
		P.store('arr_akey', key); P.store('arr_asid', sid); P.store('arr_recue', 6)
	rc = int(P.fetch('arr_recue', 0))
	if rc > 0:
		a.par.cuepoint = max(0.0, pos); a.par.cuepulse.pulse(); P.store('arr_recue', rc - 1)
	if not P.par.Clipon.eval(): P.par.Clipon = True
	P.par.Gain = _gain(act, st)

# ---------- keyframes (CapCut-style): per clip, per parameter, linear between keys ----------
PULSE_T = {}    # (instance path, par) -> clip time last frame (pulse keyframes fire when the playhead passes them)
KAPPLIED = {}   # (instance path, par) -> value the keyframes last set (to spot a hand edit)
VOL_MAX = 2.0   # audio Volume keyframes: 0 .. 200 %

def _keys_of(c):
	try: d = json.loads(c.get('keys') or '{}')
	except Exception: d = {}
	return d if isinstance(d, dict) else {}

def _ident(c):
	return ('a', c['path']) if c['row'] == 0 else ('v', c['col'])

def _set_keys(c, d, undoable=True):
	d = dict((k, sorted(v, key=lambda x: x[0])) for k, v in d.items() if v)
	s_ = json.dumps(d, sort_keys=True, separators=(',', ':')) if d else ''
	if undoable and s_ != (c.get('keys') or ''): _undo_push(c)
	t = _tbl()
	if 0 < c['i'] < t.numRows: t[c['i'], 'keys'] = s_
	c['keys'] = s_

# ---------- undo / redo for keyframe edits ----------
# one step = everything done to one clip until the edit stops for a moment (a slider drag, a lane drag ...)
def _undo_push(c):
	g = P.fetch('arr_kgrp', None); idn = [owner(), c['i']] + list(_ident(c))
	if g is None or g[0] != idn:
		u = list(P.fetch('arr_kundo', []) or [])
		u.append((idn, c.get('keys') or '')); P.store('arr_kundo', u[-60:]); P.store('arr_kredo', [])
	P.store('arr_kgrp', (idn, absTime.frame))

def _undo_tick():
	g = P.fetch('arr_kgrp', None)
	if g and absTime.frame - g[1] > 20 and not P.fetch('arr_kdrag', None) and not P.fetch('arr_drag', None):
		P.unstore('arr_kgrp')

def _find(idn):
	own, i, kind, ref = idn
	if own != owner(): return None
	for c in clips():
		if kind == 'v' and c['row'] > 0 and c['col'] == ref: return c
	t = _tbl()
	if kind == 'a':
		for c in clips():
			if c['row'] == 0 and c['i'] == i and c['path'] == ref: return c
		for c in clips():
			if c['row'] == 0 and c['path'] == ref: return c
	return None

def _undo_move(src, dst):
	st_ = list(P.fetch(src, []) or [])
	while st_:
		idn, ks = st_.pop()
		c = _find(idn)
		if c is None: continue
		o = list(P.fetch(dst, []) or []); o.append((idn, c.get('keys') or '')); P.store(dst, o[-60:])
		P.store(src, st_); P.unstore('arr_kgrp')
		_set_keys(c, _keys_of({'keys': ks}), undoable=False)
		KAPPLIED.clear(); P.unstore('arr_ksel'); redraw(); P.unstore('arr_lsig')
		try: _save(owner())
		except Exception: pass
		return True
	P.store(src, st_)
	return False

def kundo():
	if not _undo_move('arr_kundo', 'arr_kredo'): print('arranger: nothing to undo')

def kredo():
	if not _undo_move('arr_kredo', 'arr_kundo'): print('arranger: nothing to redo')

def _can(name):
	return any(_find(e[0]) is not None for e in (P.fetch(name, []) or []))

# ---------- record switch: when it is off, changing a setting never makes keyframes ----------
def rec_on():
	return bool(P.fetch('arr_krec', False))

def toggle_rec():
	P.store('arr_krec', not rec_on())
	if not rec_on(): P.unstore('arr_karm')

def rec_label():
	return 'Rec: On' if rec_on() else 'Rec: Off'

def _ez(x):
	return x[2] if len(x) > 2 else 'linear'

def _interp(ks, ct):
	if ct <= ks[0][0]: return ks[0][1]
	if ct >= ks[-1][0]: return ks[-1][1]
	for a, b in zip(ks, ks[1:]):
		if a[0] <= ct <= b[0]:
			if _ez(a) == 'hold': return a[1] if ct < b[0] else b[1]
			f = (ct - a[0]) / max(1e-6, b[0] - a[0])
			so = _ez(a) in ('out', 'inout'); si = _ez(b) in ('in', 'inout')
			if so and si: f = 0.5 - 0.5 * math.cos(math.pi * f)
			elif so: f = 1.0 - math.cos(f * math.pi * 0.5)
			elif si: f = math.sin(f * math.pi * 0.5)
			return a[1] + (b[1] - a[1]) * f
	return ks[-1][1]

def _tail(ks, t):
	# the easing of the keyframe at time t (kept when its value is replaced)
	for x in ks:
		if abs(x[0] - t) <= 0.04: return list(x[2:])
	return []

def _keyable(n):
	out = []
	for p in (n.customPars if n is not None else []):
		try:
			if (p.isFloat or p.isInt) and not p.isMenu and not p.readOnly and str(p.mode).endswith('CONSTANT') and p.tupletName != 'Audiofile':
				out.append(p)
		except Exception:
			pass
	return out

def _volume(c, st):
	# audio clip Volume keyframes at timeline time st (1.0 when it has none)
	ks = _keys_of(c).get('Volume') if c.get('keys') else None
	return float(_interp(ks, st - c['start'] + c['trim'])) if ks else 1.0

def _apply_keys(n, c, ct, focused):
	# set keyed parameters for clip content time ct; with Rec on, a hand edit on the clicked clip becomes a keyframe
	if n is None: return
	d = _keys_of(c); dirty = False; reset_ = False
	for pn, ks in d.items():
		q = n.par[pn]
		if q is None or not ks: continue
		k_ = (n.path, pn)
		if q.isPulse:
			# a button setting: press it when the playhead passes one of its keyframes (not on a seek / jump)
			lt_ = PULSE_T.get(k_); PULSE_T[k_] = ct
			if lt_ is not None and ct < lt_ - 0.05 and not reset_:
				# the playhead jumped back: stop effects still running from later in the timeline
				reset_ = True; _reset_fx(n)
			if lt_ is not None and 0.0 < ct - lt_ < 0.5 and any(lt_ < x[0] <= ct for x in ks):
				try: q.pulse()
				except Exception: pass
			continue
		cur = float(q.eval()); last = KAPPLIED.get(k_)
		if focused and rec_on() and last is not None and abs(cur - last) > 1e-6:
			ks = [x for x in ks if abs(x[0] - ct) > 0.04] + [[round(ct, 3), cur] + _tail(ks, ct)]
			d[pn] = sorted(ks, key=lambda x: x[0]); dirty = True
			KAPPLIED[k_] = cur
			continue
		v = _interp(ks, ct)
		if q.isInt: v = int(round(v))
		if abs(cur - v) > 1e-7: q.val = v
		KAPPLIED[k_] = float(v)
	if dirty:
		_set_keys(c, d); redraw()

def _reset_fx(n):
	# clear a clip's running pulse effects (stored start times, queued presses, ripple drops)
	try:
		if hasattr(n.par, 'Resetfx'):
			n.par.Resetfx.pulse(); return
		for k in list(n.storage.keys()):
			v = n.storage[k]
			if k.endswith('_start') and isinstance(v, (int, float)): n.store(k, -999.0)
			elif k.endswith('_queue') and isinstance(v, (int, float)): n.store(k, 0)
			elif k == 'ripple_events':
				n.store(k, [(-999.0, 0.0, 0.0, 0.0) for _ in range(len(v) or 12)])
				r_ = n.op('ripple_events_chop')
				if r_ is not None: r_.cook(force=True)
	except Exception:
		pass

def _audio_focus():
	f = P.fetch('arr_lfocus', None)
	return f if (f and f[0] == 'a' and f[1] == owner()) else None

def _audio_param_tick(tox, st):
	# the clicked audio clip's Volume parameter: shows the keyframed volume at the playhead;
	# a change you make sets the volume (one level for the clip), or with Rec on adds a keyframe at the playhead
	if not _audio_focus(): return
	c = _lane_clip(); a = tox.op('audio_clip')
	if c is None or a is None or not hasattr(a.par, 'Volume'): return
	k_ = (a.path, 'Volume'); cur = float(a.par.Volume.eval()); last = KAPPLIED.get(k_)
	ks = _keys_of(c).get('Volume', [])
	if last is not None and abs(cur - last) > 1e-6:
		ct = round(st - c['start'] + c['trim'], 3); inside = c['start'] <= st <= c['end']
		d = _keys_of(c)
		if rec_on() and inside:
			d['Volume'] = [x for x in ks if abs(x[0] - ct) > 0.04] + [[ct, round(cur, 4)] + _tail(ks, ct)]
		elif len(ks) <= 1:
			d['Volume'] = [[ks[0][0] if ks else 0.0, round(cur, 4)]]
		else:
			d = None                                   # animated and Rec off: the keyframes win
		if d is not None:
			_set_keys(c, d); KAPPLIED[k_] = cur; redraw(); P.store('arr_wavedirty', True); return
	v = _volume(c, st)
	if abs(cur - v) > 1e-6: a.par.Volume = v
	KAPPLIED[k_] = float(a.par.Volume.eval())

def _focused_col():
	return None if _audio_focus() else P.fetch('arr_focus', None)

def _focused_clip():
	fid = _focused_col()
	if fid is None: return None
	for c in clips():
		if c['row'] > 0 and c['col'] == fid: return c
	return None

def _lane_clip():
	# the clip whose keyframes the lanes show: the clicked video/tox clip or the clicked audio clip
	a = _audio_focus()
	if a:
		for c in clips():
			if c['row'] == 0 and c['i'] == a[2] and c['path'] == a[3]: return c
		for c in clips():
			if c['row'] == 0 and c['path'] == a[3]: return c
		return None
	return _focused_clip()

def _ct(c):
	return song_time() - c['start'] + c['trim']

def key_here(c=None):
	c = c or _lane_clip()
	if c is None: return False
	ct = _ct(c)
	return any(abs(x[0] - ct) <= 0.04 for ks in _keys_of(c).values() for x in ks)

def _armed(c):
	a = P.fetch('arr_karm', None)
	return a if (a and rec_on() and c is not None and c['row'] > 0 and a[0] == owner() and a[1] == c['col']) else None

def key_label():
	c = _lane_clip() if track_mode() else None
	if c is None: return '+'
	return '-' if key_here(c) else '+'

def key_toggle():
	# Keyframe +: turns Rec on; keys only the settings you then change (plus a key here for settings already animated).
	# On an audio clip it adds a Volume keyframe. Keyframe -: removes the keyframes at the playhead.
	_sync()
	if not track_mode(): return
	c = _lane_clip()
	if c is None: print('arranger: click a clip first, then Keyframe'); return
	st = song_time()
	if not (c['start'] <= st <= c['end']): print('arranger: move the playhead over the clip first'); return
	ct = round(_ct(c), 3); d = _keys_of(c)
	if key_here(c):
		d = dict((k, [x for x in v if abs(x[0] - ct) > 0.04]) for k, v in d.items())
	elif c['row'] == 0:
		ks = d.get('Volume', [])
		d['Volume'] = ks + [[ct, round(_volume(c, st), 4)]]
		_set_sel(c, [['Volume', ct]])
	else:
		n = _inst(c)
		for p in _keyable(n):
			if p.name in d:
				d[p.name] = [x for x in d[p.name] if abs(x[0] - ct) > 0.04] + [[ct, float(p.eval())] + _tail(d[p.name], ct)]
				KAPPLIED[(n.path, p.name)] = float(p.eval())
		P.store('arr_krec', True)
		P.store('arr_karm', (owner(), c['col'], ct, dict((p.name, float(p.eval())) for p in _keyable(n))))
	_set_keys(c, d); redraw()
	try: _save(owner())
	except Exception: pass

def _arm_watch(n, c, ct):
	# with Rec on: the first change to a setting gives it keyframes (its value at the Keyframe + time, and the new one here)
	a = _armed(c)
	if a is None or n is None: return
	if _focused_col() != c['col']: P.unstore('arr_karm'); return
	t0, base = a[2], a[3]; d = _keys_of(c); dirty = False
	for p in _keyable(n):
		cur = float(p.eval())
		if p.name in d: base[p.name] = cur; continue
		b = base.get(p.name)
		if b is None: base[p.name] = cur; continue
		if abs(cur - b) > 1e-6:
			t = round(ct, 3)
			d[p.name] = [[t, cur]] if (t0 is None or abs(t - t0) <= 0.04) else sorted([[t0, b], [t, cur]], key=lambda x: x[0])
			KAPPLIED[(n.path, p.name)] = cur; base[p.name] = cur; dirty = True
	if dirty:
		_set_keys(c, d); redraw()
		try: _save(owner())
		except Exception: pass

def clear_keys(i):
	c = _clip_by_i(i)
	if c: _set_keys(c, {}); redraw()

def _key_times(c):
	return sorted({x[0] for ks in _keys_of(c).values() for x in ks})

def key_jump(direction):
	# previous / next keyframe on the clicked clip (or on any clip when none is clicked)
	if not track_mode(): return
	c0 = _lane_clip(); st = song_time(); ts = []
	for c in ([c0] if (c0 is not None and c0.get('keys')) else clips()):
		for kt in _key_times(c):
			tt = c['start'] - c['trim'] + kt
			if c['start'] - 1e-3 <= tt <= c['end'] + 1e-3: ts.append(tt)
	if direction < 0: cand = [t for t in ts if t < st - 0.01]; tgt = max(cand) if cand else None
	else: cand = [t for t in ts if t > st + 0.01]; tgt = min(cand) if cand else None
	if tgt is not None: P.op('tl').module.seek(max(0.0, tgt - float(P.par.Offset)))

def _key_hit(c, row, u):
	if not c.get('keys'): return None
	W = _row_w(row); x = float(u) * W
	for kt in _key_times(c):
		tt = c['start'] - c['trim'] + kt
		if c['start'] <= tt <= c['end'] and abs(x_of(tt, W) - x) <= 5: return tt
	return None

def _draw_keys(b, c, W, H):
	kts = [c['start'] - c['trim'] + k for k in _key_times(c)] if c.get('keys') else []
	kts = [t for t in kts if c['start'] <= t <= c['end']]
	x0 = x_of(c['start'], W)
	for j, tt in enumerate(kts):
		nm = 'key_%d' % j; d = b.op(nm)
		if d is None:
			d = b.create(td.containerCOMP, nm); d.par.w = 7; d.par.h = 7; d.par.clickthrough = True
			d.par.bgcolorr = d.par.bgcolorg = d.par.bgcolorb = 0.92; d.par.bgalpha = 1
		d.par.x = int(round(x_of(tt, W) - x0)) - 3; d.par.y = 2
	j = len(kts)
	while b.op('key_%d' % j) is not None:
		b.op('key_%d' % j).destroy(); j += 1

# ---------- keyframe lanes: one lane per animated setting, under the clicked clip ----------
LANE_H = 16
MAXLANES = 6
NX = 32         # the timeline starts here; x 8 .. 28 holds the row names (L1 .. A1)
TW = 1868       # timeline width (NX + TW = 1900)
NW = NX - 12    # name column width
LW = float(TW)
TLP = "op('/project1/performance_mode/timeline')"

def _lane_box():
	return op(UI + '/timeline_strip/arr_lanes')

def lanes_open():
	return bool(P.par.Lanesopen.eval()) if hasattr(P.par, 'Lanesopen') else True

def toggle_lanes():
	if hasattr(P.par, 'Lanesopen'): P.par.Lanesopen = not lanes_open()

def lanes_label():
	return 'Hide lanes' if lanes_open() else 'Show lanes'

def _lanes():
	# the clicked clip and the settings on it that change over time (2+ keyframes with different values)
	if not track_mode(): return None, []
	c = _lane_clip()
	if c is not None and c['row'] == 0: return c, ['Volume']      # audio clip: its Volume lane, always
	if c is None or not c.get('keys'): return c, []
	d = _keys_of(c); n = _inst(c, create=False)
	order = [p.name for p in _keyable(n)] if n is not None else []
	order = [k for k in d if n is not None and n.par[k] is not None and n.par[k].isPulse] + order   # button lanes first
	order += sorted(k for k in d if k not in order)
	names = [pn for pn in order if pn in d and (len({round(float(x[1]), 6) for x in d[pn]}) > 1 or (n is not None and n.par[pn] is not None and n.par[pn].isPulse))]
	return c, names[:MAXLANES]

def _lane_tt(c, kt):
	return c['start'] - c['trim'] + kt

def _lanes_tick():
	B = _lane_box()
	if B is None or not hasattr(P.par, 'Laneh'): return
	if P.fetch('arr_kdrag', None) or P.fetch('arr_drag', None):
		_lanes_draw(B, False); return          # no layout change while dragging
	c, names = _lanes()
	if not lanes_open(): names = []
	h = len(names) * LANE_H + 3 if names else 0
	r = max(1, c['row']) if names else 0       # audio: the lane sits just above A1
	if int(P.par.Laneh.eval()) != h: P.par.Laneh = h
	if int(P.par.Lanerow.eval()) != r: P.par.Lanerow = r
	P.store('arr_lanes', (_ident(c) if c else None, names))
	_lanes_draw(B, True)

# selected keyframes: [[setting, time in the clip], ...] on the clicked clip
def _sel(c=None):
	c = c or _lane_clip()
	s_ = P.fetch('arr_ksel', None)
	if not s_ or c is None or not isinstance(s_, dict) or s_.get('own') != owner() or tuple(s_.get('col') or ()) != tuple(_ident(c)): return []
	return [list(x) for x in s_.get('keys', [])]

def _set_sel(c, keys):
	if c is None or not keys: P.unstore('arr_ksel'); return
	P.store('arr_ksel', {'own': owner(), 'col': _ident(c), 'keys': [[pn, round(float(t), 3)] for pn, t in keys]})

def _is_sel(sel, pn, kt):
	return any(x[0] == pn and abs(x[1] - kt) < 1e-4 for x in sel)

def _lanes_draw(B, full):
	cid, names = P.fetch('arr_lanes', (None, []))
	c = _lane_clip()
	if c is None or _ident(c) != cid: names = []
	W = LW
	NB = op(UI + '/timeline_strip/arr_lnames')
	sel = _sel(c) if c is not None else []
	box = P.fetch('arr_kbox', None)
	sig = (tuple(names), c.get('keys') if c else '', view(), (c['start'], c['end'], c['trim']) if c else None, json.dumps(sel), box)
	redo = full and P.fetch('arr_lsig', None) != sig
	if not full and P.fetch('arr_kdrag', None): redo = P.fetch('arr_lsig', None) != sig
	if redo: P.store('arr_lsig', sig)
	n = _inst(c, create=False) if (c is not None and names and c['row'] > 0) else None
	d = _keys_of(c) if (c is not None and names) else {}
	mq = B.op('marq')
	if mq is not None:
		if box:
			x0_, x1_ = sorted((box[0] * W, box[2] * W)); H_ = float(B.height); y0_, y1_ = sorted((box[1] * H_, box[3] * H_))
			mq.par.x = int(x0_); mq.par.w = max(1, int(x1_ - x0_)); mq.par.y = int(y0_); mq.par.h = max(1, int(y1_ - y0_))
		if bool(mq.par.display.eval()) != bool(box): mq.par.display = bool(box)
	if NB is not None:
		for k in range(len(names), MAXLANES):
			nl = NB.op('ln_%d' % k)
			if nl is not None and nl.par.display.eval(): nl.par.display = False
	for k in range(MAXLANES):
		L_ = B.op('lane_%d' % k)
		if L_ is None: continue
		on = k < len(names)
		if bool(L_.par.display.eval()) != on: L_.par.display = on
		if not on: continue
		pn = names[k]
		lab = _lane_label(c, n, pn)
		nl = None
		if nl is not None:
			if not nl.par.display.eval(): nl.par.display = True
			nlt = nl.op('label_text')
			try:
				if nlt.evalTextSize(lab)[0] > NW - 5: lab = lab.rsplit(' ', 1)[0]     # no room for the value: name only
			except Exception:
				pass
			if nlt.par.text.eval() != lab: nlt.par.text = lab
			if redo: nl.par.y = (len(names) - 1 - k) * LANE_H
		lt = L_.op('label_text')
		if lt.par.text.eval() != lab: lt.par.text = lab
		if lt.par.alignx.eval() != 'left': lt.par.alignx = 'left'
		if abs(float(lt.par.positionx.eval()) - 4) > 0.5: lt.par.positionx = 4
		if not redo: continue
		L_.par.x = 0; L_.par.w = int(W); L_.par.h = LANE_H - 1
		L_.par.y = (len(names) - 1 - k) * LANE_H
		x0 = x_of(c['start'], W); x1 = x_of(c['end'], W)
		sp = L_.op('span')
		sp.par.x = int(round(max(0, x0))); sp.par.w = max(1, int(round(min(W, x1) - max(0, x0))))
		sp.par.display = x1 > 0 and x0 < W
		kxs = [x for x in d.get(pn, []) if c['start'] <= _lane_tt(c, x[0]) <= c['end']]
		kts = [x[0] for x in kxs]
		for j, kt in enumerate(kts):
			nm = 'k_%d' % j; sq = L_.op(nm)
			if sq is None:
				sq = L_.create(td.containerCOMP, nm); sq.par.w = 7; sq.par.h = 7; sq.par.y = 4
				sq.par.clickthrough = True; sq.par.bgalpha = 1
			on_ = _is_sel(sel, pn, kt)
			v_ = 0.5 if on_ else 0.92
			sq.par.bgcolorr = sq.par.bgcolorg = sq.par.bgcolorb = v_
			e_ = _ez(kxs[j]); w_, h_ = (5, 11) if e_ in ('in', 'out', 'inout') else ((9, 5) if e_ == 'hold' else (7, 7))
			sq.par.w = w_; sq.par.h = h_; sq.par.y = int((LANE_H - 1 - h_) / 2)
			sq.par.x = int(round(x_of(_lane_tt(c, kt), W))) - w_ // 2
		j = len(kts)
		while L_.op('k_%d' % j) is not None:
			L_.op('k_%d' % j).destroy(); j += 1

def _lane_value(c, n, pn):
	if c['row'] == 0: return _volume(c, song_time())
	q = n.par[pn] if n is not None else None
	return float(q.eval()) if q is not None else None

def _lane_label(c, n, pn):
	if c['row'] == 0: return 'Volume %d%%' % int(round(_volume(c, song_time()) * 100))
	q = n.par[pn] if n is not None else None
	if q is not None and q.isPulse: return q.label
	return '%s %s' % (q.label if q is not None else pn, ('%.2f' % float(q.eval())) if q is not None else '')

def _vrange(c, pn):
	if c['row'] == 0: return 0.0, VOL_MAX
	n = _inst(c, create=False); q = n.par[pn] if n is not None else None
	if q is None: return 0.0, 1.0
	lo = q.min if q.clampMin else q.normMin; hi = q.max if q.clampMax else q.normMax
	return float(lo), float(hi if hi > lo else lo + 1.0)

def klnames_click(v):
	# clicking a setting's name selects all its keyframes
	c, names = _ctx()
	k = _lane_at(v)
	if c is None or k is None: return
	pn = names[k]
	_set_sel(c, [[pn, x[0]] for x in _keys_of(c).get(pn, [])]); _lanes_draw(_lane_box(), True)

def _lane_at(v):
	cid, names = P.fetch('arr_lanes', (None, []))
	if not names: return None
	B = _lane_box(); H_ = float(B.height) if B is not None else len(names) * LANE_H
	k = len(names) - 1 - int(max(0.0, min(H_ - 1, float(v) * H_)) // LANE_H)
	return k if 0 <= k < len(names) else None

def _ctx():
	cid, names = P.fetch('arr_lanes', (None, []))
	c = _lane_clip()
	if c is None or _ident(c) != cid or not names: return None, []
	return c, names

def _key_at(c, pn, u):
	x = float(u) * LW; best = None
	for kv in _keys_of(c).get(pn, []):
		dx = abs(x_of(_lane_tt(c, kv[0]), LW) - x)
		if dx <= 5 and (best is None or dx < best[0]): best = (dx, kv[0])
	return best[1] if best else None

def _span(c):
	return c['trim'], c['trim'] + (c['end'] - c['start'])

def klanes_down(u, v, shift=False, ctrl=False, alt=False):
	c, names = _ctx()
	if c is None: return
	k = _lane_at(v); pn = names[k] if k is not None else None
	kt = _key_at(c, pn, u) if pn else None
	sel = _sel(c); add = bool(shift or ctrl)
	v0, v1 = view()
	if kt is not None and alt:
		# Alt-drag left / right on a keyframe changes its value
		ks = _keys_of(c).get(pn, []); val = None
		for x in ks:
			if abs(x[0] - kt) < 1e-4: val = float(x[1])
		if val is None: return
		_set_sel(c, [[pn, kt]])
		P.store('arr_kdrag', ('val', float(u), pn, kt, val)); return
	if kt is not None:
		if add:
			sel = [x for x in sel if not (x[0] == pn and abs(x[1] - kt) < 1e-4)] if _is_sel(sel, pn, kt) else sel + [[pn, kt]]
			_set_sel(c, sel); P.store('arr_kdrag', ('none',)); return
		if not _is_sel(sel, pn, kt): sel = [[pn, kt]]
		_set_sel(c, sel)
		P.store('arr_kdrag', ('move', float(u), v1 - v0, json.dumps(_keys_of(c)), json.dumps(sel), kt))
	else:
		base = sel if add else []
		if not add: P.unstore('arr_ksel')
		P.store('arr_kdrag', ('box', float(u), float(v), json.dumps(base)))

def _moved(d0, sel, dt):
	d = dict((k, list(v)) for k, v in d0.items())
	moving = {}
	for pn, kt in sel:
		for x in d.get(pn, []):
			if abs(x[0] - kt) < 1e-4: moving.setdefault(pn, []).append([round(x[0] + dt, 3), x[1]] + list(x[2:]))
	for pn, mv in moving.items():
		keep = [x for x in d[pn] if not _is_sel(sel, pn, x[0])]
		keep = [x for x in keep if all(abs(x[0] - m[0]) >= 1e-4 for m in mv)]   # dropped on another keyframe: replaces it
		d[pn] = sorted(keep + mv, key=lambda x: x[0])
	return d, [[pn, round(kt + dt, 3)] for pn, kt in sel]

def klanes_move(u, v):
	dg = P.fetch('arr_kdrag', None)
	if not dg: return
	c, names = _ctx()
	if c is None: return
	if dg[0] == 'val':
		_, u0, pn, kt, val0 = dg
		lo, hi = _vrange(c, pn)
		nv = max(lo, min(hi, val0 + (float(u) - u0) * LW / 300.0 * (hi - lo)))
		n = _inst(c, create=False) if c['row'] > 0 else None
		q = n.par[pn] if n is not None else None
		if q is not None and q.isInt: nv = float(int(round(nv)))
		d = _keys_of(c)
		d[pn] = [([x[0], round(nv, 4)] + list(x[2:])) if abs(x[0] - kt) < 1e-4 else x for x in d.get(pn, [])]
		_set_keys(c, d); KAPPLIED.clear(); redraw(); _lanes_draw(_lane_box(), True)
		if c['row'] == 0: P.store('arr_wavedirty', True)
		return
	if dg[0] == 'move':
		_, u0, span, d0s, sels, grab = dg
		sel = json.loads(sels); dt = (float(u) - u0) * span
		lo, hi = _span(c)
		ph = song_time() - c['start'] + c['trim']
		if abs(x_of(_lane_tt(c, grab + dt), LW) - x_of(_lane_tt(c, ph), LW)) <= 7: dt = ph - grab   # snap to the playhead
		ts = [kt for _, kt in sel]
		dt = max(lo - min(ts), min(hi - max(ts), dt))
		d, nsel = _moved(json.loads(d0s), sel, round(dt, 3))
		if c.get('keys') != json.dumps(dict((k, sorted(v, key=lambda x: x[0])) for k, v in d.items() if v), sort_keys=True, separators=(',', ':')):
			_set_keys(c, d); _set_sel(c, nsel); KAPPLIED.clear(); redraw()
		_lanes_draw(_lane_box(), True)
	elif dg[0] == 'box':
		_, u0, v0_, bases = dg
		box = (u0, v0_, float(u), float(v)); P.store('arr_kbox', box)
		lo_u, hi_u = sorted((u0, float(u))); lo_v, hi_v = sorted((v0_, float(v)))
		B = _lane_box(); H_ = float(B.height)
		sel = json.loads(bases); d = _keys_of(c)
		for k, pn in enumerate(names):
			yc = ((len(names) - 1 - k) * LANE_H + 7.5) / H_
			if not (lo_v <= yc <= hi_v): continue
			for x in d.get(pn, []):
				ux = x_of(_lane_tt(c, x[0]), LW) / LW
				if lo_u <= ux <= hi_u and not _is_sel(sel, pn, x[0]): sel.append([pn, x[0]])
		_set_sel(c, sel); _lanes_draw(B, True)

def klanes_up(u, v):
	dg = P.fetch('arr_kdrag', None)
	P.unstore('arr_kdrag'); P.unstore('arr_kbox')
	if not dg: return
	if dg[0] == 'box' and abs(float(u) - dg[1]) * LW < 3 and abs(float(v) - dg[2]) * float(_lane_box().height) < 3:
		seek_u(u)                                   # a click on an empty part: move the playhead there
	if dg[0] in ('move', 'val'):
		try: _save(owner())
		except Exception: pass
		c, _n = _ctx()
		if c is not None and c['row'] == 0: build_track_wave()
	_lanes_draw(_lane_box(), True)

def _kedit(c, d, sel=None):
	_set_keys(c, d); KAPPLIED.clear(); _set_sel(c, sel or []); redraw(); _lanes_draw(_lane_box(), True)
	if c['row'] == 0: build_track_wave()
	try: _save(owner())
	except Exception: pass

def kdelete(c=None):
	c = c or _lane_clip(); sel = _sel(c)
	if c is None or not sel: return
	d = _keys_of(c)
	for pn in list(d): d[pn] = [x for x in d[pn] if not _is_sel(sel, pn, x[0])]
	_kedit(c, d)

def kcopy(c=None):
	c = c or _lane_clip(); sel = _sel(c)
	if c is None or not sel: return
	d = _keys_of(c); t0 = min(kt for _, kt in sel); cb = {}
	for pn, kt in sel:
		for x in d.get(pn, []):
			if abs(x[0] - kt) < 1e-4: cb.setdefault(pn, []).append([round(x[0] - t0, 3), x[1]] + list(x[2:]))
	P.store('arr_kclip', cb)

def kpaste(c=None):
	# pasted at the playhead (the earliest copied keyframe lands on it), onto the same settings of the clicked clip
	c = c or _lane_clip(); cb = P.fetch('arr_kclip', None)
	if c is None or not cb: return
	if c['row'] == 0: ok = {'Volume'}
	else:
		n = _inst(c, create=False); ok = set(p.name for p in _keyable(n)) if n is not None else set(cb) - {'Volume'}
	lo, hi = _span(c); at = song_time() - c['start'] + c['trim']
	if not (lo - 1e-3 <= at <= hi + 1e-3): print('arranger: move the playhead over the clip to paste keyframes'); return
	d = _keys_of(c); sel = []
	for pn, ks in cb.items():
		if pn not in ok: continue
		new = [[round(at + x[0], 3), x[1]] + list(x[2:]) for x in ks if at + x[0] <= hi + 1e-3]
		if not new: continue
		d[pn] = sorted([x for x in d.get(pn, []) if all(abs(x[0] - m[0]) >= 1e-4 for m in new)] + new, key=lambda x: x[0])
		sel += [[pn, m[0]] for m in new]
	_kedit(c, d, sel)

def kreverse(c=None):
	# time-reverse the selected keyframes (like After Effects): first becomes last
	c = c or _lane_clip(); sel = _sel(c)
	if c is None or len(sel) < 2: return
	t0 = min(kt for _, kt in sel); t1 = max(kt for _, kt in sel)
	d = _keys_of(c); nd = {}
	for pn, ks in d.items():
		sw = {'in': 'out', 'out': 'in'}
		mv = [[round(t0 + t1 - x[0], 3), x[1]] + ([sw.get(_ez(x), _ez(x))] if len(x) > 2 else []) for x in ks if _is_sel(sel, pn, x[0])]
		rest = [x for x in ks if not _is_sel(sel, pn, x[0]) and all(abs(x[0] - m[0]) >= 1e-4 for m in mv)]
		nd[pn] = sorted(rest + mv, key=lambda x: x[0])
	_kedit(c, nd, [[pn, round(t0 + t1 - kt, 3)] for pn, kt in sel])

def kduplicate(c=None):
	# copies of the selected keyframes, starting half a second after the last one
	c = c or _lane_clip(); sel = _sel(c)
	if c is None or not sel: return
	lo, hi = _span(c)
	t0 = min(kt for _, kt in sel); t1 = max(kt for _, kt in sel); off = round(t1 - t0 + 0.5, 3)
	d = _keys_of(c); nsel = []
	for pn, kt in sel:
		for x in list(d.get(pn, [])):
			if abs(x[0] - kt) < 1e-4 and kt + off <= hi + 1e-3:
				nt = round(kt + off, 3)
				d[pn] = [y for y in d[pn] if abs(y[0] - nt) >= 1e-4] + [[nt, x[1]] + list(x[2:])]
				nsel.append([pn, nt])
	if not nsel: print('arranger: no room after these keyframes in the clip'); return
	_kedit(c, d, nsel)

EASES = [('Linear', 'linear'), ('Ease in', 'in'), ('Ease out', 'out'), ('Ease in and out', 'inout'), ('Hold', 'hold')]

def kease(mode, c=None):
	c = c or _lane_clip(); sel = _sel(c)
	if c is None or not sel: return
	d = _keys_of(c)
	for pn in d:
		d[pn] = [([x[0], x[1]] + ([] if mode == 'linear' else [mode])) if _is_sel(sel, pn, x[0]) else x for x in d[pn]]
	_kedit(c, d, sel)

def _sel_ease(c, sel):
	d = _keys_of(c); es = set()
	for pn, kt in sel:
		for x in d.get(pn, []):
			if abs(x[0] - kt) < 1e-4: es.add(_ez(x))
	return es.pop() if len(es) == 1 else None

def kset_value(val, c=None):
	c = c or _lane_clip(); sel = _sel(c)
	if c is None or not sel: return
	d = _keys_of(c)
	for pn in d:
		d[pn] = [([x[0], val] + list(x[2:])) if _is_sel(sel, pn, x[0]) else x for x in d[pn]]
	_kedit(c, d, sel)

def kselect_all(c=None):
	c = c or _lane_clip()
	if c is None: return
	cid, names = P.fetch('arr_lanes', (None, []))
	d = _keys_of(c)
	_set_sel(c, [[pn, x[0]] for pn in names for x in d.get(pn, [])]); _lanes_draw(_lane_box(), True)

def klanes_rclick(u, v):
	c, names = _ctx()
	if c is None: return
	k = _lane_at(v); pn = names[k] if k is not None else None
	kt = _key_at(c, pn, u) if pn else None
	if kt is not None and not _is_sel(_sel(c), pn, kt): _set_sel(c, [[pn, kt]]); _lanes_draw(_lane_box(), True)
	sel = _sel(c)
	lo, hi = _span(c); at = round(t_of(u) - c['start'] + c['trim'], 3)
	inside = lo <= at <= hi and pn is not None
	vols = ['Volume 0%', 'Volume 50%', 'Volume 100%', 'Volume 150%'] if c['row'] == 0 else []
	items = ['Undo', 'Redo', 'Copy', 'Paste', 'Duplicate', 'Delete', 'Reverse'] + [e[0] for e in EASES] + vols + ['Select all', 'Go to keyframe', 'Add keyframe here']
	cur_e = _sel_ease(c, sel) if sel else None
	checked = [e[0] for e in EASES if e[1] == cur_e]
	dis = ([] if _can('arr_kundo') else ['Undo']) + ([] if _can('arr_kredo') else ['Redo']) + ([] if sel else ['Copy', 'Duplicate', 'Delete'] + [e[0] for e in EASES] + vols) + ([] if P.fetch('arr_kclip', None) else ['Paste']) + \
		([] if len(sel) > 1 else ['Reverse']) + ([] if kt is not None else ['Go to keyframe']) + ([] if (inside and kt is None) else ['Add keyframe here'])
	def _cb(info):
		it = info.get('item', '')
		if it == 'Undo': kundo()
		elif it == 'Redo': kredo()
		elif it.startswith('Volume '): kset_value(float(it[7:-1]) / 100.0, c)
		elif it == 'Copy': kcopy(c)
		elif it == 'Paste': kpaste(c)
		elif it == 'Delete': kdelete(c)
		elif it == 'Duplicate': kduplicate(c)
		elif it in dict(EASES): kease(dict(EASES)[it], c)
		elif it == 'Reverse': kreverse(c)
		elif it == 'Select all': kselect_all(c)
		elif it == 'Go to keyframe': P.op('tl').module.seek(max(0.0, _lane_tt(c, kt) - float(P.par.Offset)))
		elif it == 'Add keyframe here':
			d = _keys_of(c); ks = d.get(pn, [])
			n = _inst(c, create=False) if c['row'] > 0 else None; q = n.par[pn] if n is not None else None
			val = float(_interp(ks, at)) if ks else (float(q.eval()) if q is not None else 1.0)
			d[pn] = sorted([x for x in ks if abs(x[0] - at) > 0.04] + [[at, val]], key=lambda x: x[0])
			_kedit(c, d, [[pn, at]])
	try:
		op.TDResources.PopMenu.Open(items=items, callback=_cb, disabledItems=dis, dividersAfterItems=['Redo', 'Reverse', 'Hold'] + (vols[-1:]) + ['Select all'], checkedItems=checked)
	except TypeError:
		op.TDResources.PopMenu.Open(items=items, callback=_cb, disabledItems=dis)
	except Exception as e:
		print('arranger: menu error', e)

# ---------- clicking a timeline tox: restart it (default) or let it carry on ----------
def onclick_mode(key):
	key = str(key)
	if track_mode() and key == owner():
		t = _lengths()
		v = t[key, 'onclick'].val if (t.row(key) and t[0, 'onclick'] is not None) else ''
	else:
		tox = _cell_tox(key)
		try: v = str(json.loads(str(tox.par.Arrangement.eval()) or '{}').get('onclick', '')) if tox is not None else ''
		except Exception: v = ''
	return 'continue' if v == 'continue' else 'restart'

def onclick_label():
	return 'On Cell Click:  ' + ('Continue' if onclick_mode(owner()) == 'continue' else 'Restart') if track_mode() else 'On Cell Click:  Restart'

def toggle_onclick():
	_sync(); _convert_now()
	if not track_mode(): return
	key = owner(); _lrow(key); t = _lengths()
	if not t.row(key): t.appendRow([key, '%.2f' % song_len()] + [''] * (t.numCols - 2))
	t[key, 'onclick'] = 'restart' if onclick_mode(key) == 'continue' else 'continue'
	_save(key)

def _restart(key):
	if onclick_mode(key) != 'restart': return
	tox = _cell_tox(key)
	if tox is None: return
	if track_mode() and key == owner():
		P.op('tl').module.seek(0.0)          # back to the start of its play area
	st = BG.get(tox.path)
	if st is not None:
		st['t'] = st['ws']; st['akey'] = None
	HANDOFF.pop(tox.path, None)

def click_check():
	# called right after the timeline follows the selection: a click on a timeline tox (selecting or launching it)
	L = _logic()
	try:
		r = L._root(); sel = (int(float(r.par.Selectedlayer.eval())), int(float(r.par.Selectedcol.eval())))
		nl = int(L._num_layers()); src = dict((l, int(L._get_layer_src_col(l))) for l in range(1, nl + 1))
	except Exception:
		return
	psel = P.fetch('arr_psel', None); psrc = P.fetch('arr_psrc', None)
	P.store('arr_psel', sel); P.store('arr_psrc', src)
	if psel is None or psrc is None: return
	keys = set()
	if tuple(sel) != tuple(psel): keys.add('%d,%d' % sel)
	for l, c in src.items():
		if c > 0 and psrc.get(l) != c: keys.add('%d,%d' % (l, c))
	for k in keys:
		if _cell_tox(k) is not None: _restart(k)

def handoff_time(key):
	# a timeline tox that was playing in the background: where it is now (so selecting it doesn't restart it)
	tox = _cell_tox(key)
	if tox is None: return None
	st = BG.get(tox.path)
	if st: return st['t']
	ho = HANDOFF.get(tox.path)              # not playing in the grid: where it was when it was last edited
	return ho[0] if isinstance(ho, tuple) else None

def owner_launched():
	# is the timeline tox being edited playing in the grid (its layer shows its column)?
	try:
		l, c = [int(x) for x in owner().split(',')]
		return int(_logic()._get_layer_src_col(l)) == c
	except Exception:
		return False

def _bg_tick():
	L = _logic()
	try: playing = bool(L.global_transport_playing())
	except Exception: playing = False
	ow = owner() if track_mode() else None
	seen = set()
	try: nl = int(L._num_layers())
	except Exception: nl = 0
	for layer in range(1, nl + 1):
		try: col = int(L._get_layer_src_col(layer))
		except Exception: continue
		key = '%d,%d' % (layer, col)
		if col <= 0 or key == ow: continue
		tox = _cell_tox(key)
		if tox is None: continue
		seen.add(tox.path)
		try: _bg_play(tox, playing)
		except Exception as e:
			if absTime.frame % 300 == 0: print('arranger: background timeline', key, e)
	for path in list(BG.keys()):
		if path not in seen: _bg_stop(path)

def _bg_play(tox, playing):
	s = str(tox.par.Arrangement.eval()); now = absTime.seconds
	st = BG.get(tox.path)
	if st is None or st['s'] != s:
		try: data = json.loads(s) if s else {}
		except Exception: data = {}
		cl = []
		for c in data.get('clips', []):
			try:
				cl.append(dict(row=int(c.get('row', 1)), col=int(c.get('id', 0)), path=c.get('path', ''), start=float(c.get('start', 0)),
					end=float(c.get('end', 0)), trim=float(c.get('trim', 0) or 0), fin=float(c.get('fin', 0) or 0),
					fout=float(c.get('fout', 0) or 0), pars=c.get('pars', ''), link=c.get('link', ''),
					keys=c.get('keys', '') if isinstance(c.get('keys', ''), str) else json.dumps(c.get('keys'))))
			except Exception:
				pass
		try: ln = float(data.get('length') or 60.0)
		except Exception: ln = 60.0
		try: ws = float(data.get('ws') or 0.0)
		except Exception: ws = 0.0
		try: we = float(data.get('we') or ln)
		except Exception: we = ln
		try: rows = int(data.get('rows') or 3)
		except Exception: rows = 3
		ho = HANDOFF.pop(tox.path, None)
		t0 = st['t'] if st else (ho[0] if ho else ws)
		cur0 = dict(st['cur']) if st else (dict(ho[1]) if ho else {})
		st = dict(s=s, clips=cl, ws=ws, we=max(ws + 0.25, we), rows=rows, t=t0, pt=now, cur=cur0, akey=None)
		BG[tox.path] = st
	if playing: st['t'] += now - st['pt']
	st['pt'] = now
	if st['t'] >= st['we'] or st['t'] < st['ws']:
		st['t'] = st['ws']; st['akey'] = None
	t = st['t']
	_net(tox)
	cur = st['cur']; changed = False
	for row in range(1, MAXROWS + 1):
		act = None
		if row <= st['rows']:
			for c in st['clips']:
				if c['row'] == row and c['start'] <= t < c['end'] and (act is None or c['start'] >= act['start']): act = c
		key = act['col'] if act else None
		if row not in cur or cur[row] != key or (key is not None and tox.op('clips/i%d' % key) is None):
			cur[row] = key; changed = True; _show(tox, row, act)
		lv = tox.op('rlev%d' % row)
		g = _gain(act, t) if act else 1.0
		if lv is not None and abs(float(lv.par.opacity) - g) > 1e-4: lv.par.opacity = g
		if act is not None:
			m = tox.op('clips/i%d/movie' % act['col'])
			if m is not None: m.par.index = t - act['start'] + act['trim']
			if act.get('keys'): _apply_keys(tox.op('clips/i%d' % act['col']), act, t - act['start'] + act['trim'], False)
	if changed: _cook_states(tox, cur)
	# its audio clips play through its own player
	act = None
	for c in st['clips']:
		if c['row'] == 0 and c['start'] <= t < c['end'] and (act is None or c['start'] >= act['start']): act = c
	a = tox.op('bg_audio'); o = tox.op('bg_out')
	if a is None:
		a = tox.create(td.audiofileinCHOP, 'bg_audio'); a.nodeX = 400; a.nodeY = -500
		o = tox.create(td.audiodeviceoutCHOP, 'bg_out'); o.inputConnectors[0].connect(a); o.nodeX = 600; o.nodeY = -500
	if act is None:
		if a.par.play.eval(): a.par.play = False
		if o.par.active.eval(): o.par.active = False
		st['akey'] = None; return
	key = (act['path'], act['start'], act['trim'])
	if str(a.par.file.eval()) != act['path']: a.par.file = act['path']
	if st['akey'] != key:
		st['akey'] = key; st['recue'] = 6
	if st.get('recue', 0) > 0:
		a.par.cuepoint = max(0.0, t - act['start'] + act['trim']); a.par.cuepulse.pulse(); st['recue'] -= 1
	if bool(a.par.play.eval()) != playing: a.par.play = playing
	if bool(o.par.active.eval()) != playing: o.par.active = playing
	o.par.volume = _gain(act, t)

def _bg_stop(path):
	st = BG.pop(path, None)
	tox = op(path)
	if tox is None: return
	try:
		if not (track_mode() and tox == _tox()): _sleep(tox)
		a = tox.op('bg_audio'); o = tox.op('bg_out')
		if a is not None: a.par.play = False
		if o is not None: o.par.active = False
	except Exception:
		pass

def _restore_opacity():
	# (clips used to fade whole Sonomika layers; put back any layer left faded)
	bases = dict(P.fetch('arr_base', {}) or {})
	if not bases: return
	L = _logic()
	for layer, v in bases.items():
		try: L.set_layer_opacity(int(layer), float(v))
		except Exception: pass
	P.store('arr_base', {})

def _left(key):
	# the edited timeline tox stops being edited: it keeps playing in the background from where it was
	if P.fetch('arr_left', None) == key: return
	P.store('arr_left', key)
	ot = _cell_tox(key)
	if ot is None: return
	try: _save(key)
	except Exception: pass
	HANDOFF[ot.path] = (float(P.fetch('arr_last_t', 0.0)), dict(P.fetch('arr_cur', {}) or {}))
	try:
		l, c = [int(x) for x in str(key).split(',')]
		launched = int(_logic()._get_layer_src_col(l)) == c
	except Exception:
		launched = False
	if not launched: _sleep(ot)   # still playing in the grid: the background player takes over as is (no flash)

# ---------- audio analysis (Settings > Audio > Audio Source = Timeline) hears every playing timeline ----------
AN_TL = "op('/project1/performance_mode/logic').module.global_transport_playing()"

def _an_nodes():
	o = P.op('an_owner')
	if o is None:
		o = P.create(td.selectCHOP, 'an_owner'); o.nodeX = 900; o.nodeY = -900
		o.par.chop = P.op('audio').path
		og = P.create(td.mathCHOP, 'an_owner_g'); og.nodeX = 1050; og.nodeY = -900; og.inputConnectors[0].connect(o)
		og.par.gain.expr = "float(parent().par.Clipon) * float(parent().par.Gain)"
		b = P.create(td.selectCHOP, 'an_bg'); b.nodeX = 900; b.nodeY = -1000; b.par.chop = P.op('audio').path
		bg = P.create(td.mathCHOP, 'an_bg_g'); bg.nodeX = 1050; bg.nodeY = -1000; bg.inputConnectors[0].connect(b); bg.par.gain = 0
		mx = P.create(td.mathCHOP, 'an_mix'); mx.nodeX = 1200; mx.nodeY = -950
		mx.inputConnectors[0].connect(og); mx.inputConnectors[1].connect(bg)
		try: mx.par.chopop = 'add'
		except Exception: pass
		out = P.create(td.nullCHOP, 'an_out'); out.nodeX = 1350; out.nodeY = -950; out.inputConnectors[0].connect(mx)
	return P.op('an_bg'), P.op('an_bg_g'), P.op('an_out')

def _analysis_tick():
	s = op('/settings')
	if s is None or s.par['Audiosource'] is None or str(s.par.Audiosource.eval()) != 'timeline': return
	try: eng = _logic()._audio_engine()
	except Exception: eng = None
	if eng is None or eng.op('timeline_source') is None: return
	b, bg, out = _an_nodes()
	# a timeline launched from the grid (not the one being edited) plays through its own bg_audio
	src = None
	for path, st in BG.items():
		t_ = op(path)
		if t_ is not None and t_.op('bg_audio') is not None and t_.op('bg_audio').par.play.eval(): src = t_; break
	want = src.op('bg_audio').path if src is not None else P.op('audio').path
	if b.par.chop.eval() != want: b.par.chop = want
	ge = ("op('%s').par.volume" % src.op('bg_out').path) if src is not None and src.op('bg_out') is not None else ''
	if ge:
		if bg.par.gain.expr != ge: bg.par.gain.expr = ge
	elif bg.par.gain.expr or float(bg.par.gain.eval()) != 0.0:
		bg.par.gain.expr = ''; bg.par.gain = 0
	tsel = eng.op('timeline_source'); w = "op('%s') or op('source_silence')" % out.path
	if tsel.par.chop.expr != w: tsel.par.chop.expr = w
	gate = eng.op('timeline_gate')
	if gate is not None and gate.par.gain.expr != "float(%s)" % AN_TL: gate.par.gain.expr = "float(%s)" % AN_TL


TOPBAR = ('tl_time', 'tl_len_minus', 'tl_len_box', 'tl_len_plus', 'tl_len_grp', 'tl_fitclips', 'tl_kprev', 'tl_keyframe', 'tl_knext',
	'tl_rec', 'tl_lanes', 'tl_klbl', 'tl_zoom_out', 'tl_zoom_in', 'tl_end', 'tl_onclick', 'tl_name')

def tick():
	_hook_logic()
	k = P.fetch('arr_key', None)
	if k and (not track_mode() or owner() != k): _left(k)
	if track_mode():
		_ensure(owner())
		if P.fetch('arr_key', None) == owner():
			P.unstore('arr_left'); P.store('arr_last_t', song_time())
	try: _bg_tick()
	except Exception as e:
		if absTime.frame % 300 == 0: print('arranger: background timelines', e)
	if P.fetch('arr_drawn', None) != owner():
		P.store('arr_drawn', owner()); P.unstore('arr_cur'); _restore_opacity(); _sync_rows(); _changed()
	vk = (round(view()[0], 3), round(view()[1], 3))
	if P.fetch('arr_view', None) != vk:
		P.store('arr_view', vk); redraw(); build_view_wave()
	if P.par.Playing.eval(): _follow_view()
	if P.fetch('arr_wavedirty', False) and not P.fetch('arr_drag', None):
		P.store('arr_wavedirty', False)
		if track_mode(): build_track_wave()
	cv = op(UI + '/timeline_strip/arr_cover')
	if cv is not None:
		want = not track_mode() and _song_cell() is None
		if cv.par.display.expr: cv.par.display.expr = ''
		if bool(cv.par.display.eval()) != want: cv.par.display = want
		# no timeline tox in the selected cell: no top-bar buttons either (only the Add Timeline Tox cover)
		S_ = cv.parent()
		for n_ in TOPBAR:
			b_ = S_.op(n_)
			if b_ is not None and bool(b_.par.display.eval()) == want:
				if b_.par.display.expr: b_.par.display.expr = ''
				b_.par.display = not want
	try: _analysis_tick()
	except Exception as e:
		if absTime.frame % 300 == 0: print('arranger: audio analysis', e)
	try: _undo_tick()
	except Exception: pass
	try: _lanes_tick()
	except Exception as e:
		if absTime.frame % 300 == 0: print('arranger: keyframe lanes', e)
	if not track_mode():
		P.unstore('arr_cur')
		if absTime.frame % 15 == 0:
			k = (owner(), P.fetch('src_cell', None), round(song_len(), 2))
			if P.fetch('arr_vkey', None) != k: P.store('arr_vkey', k); redraw()
		return
	pd = P.fetch('arr_pending', None)
	if pd and owner() == pd[0] and absTime.frame >= (pd[2] if len(pd) > 2 else 0):
		P.unstore('arr_pending')
		try: drop(*pd[1])
		except Exception as e: print('arranger: drop failed', e)
	if absTime.frame % 10 == 0 and not P.fetch('arr_drag', None):
		try: _save(owner())
		except Exception as e:
			if absTime.frame % 300 == 0: print('arranger: save failed', e)
	tox = _tox()
	if tox is None: return
	_net(tox)
	cl = clips(); st = song_time()
	_audio_tick(st, cl)
	try: _audio_param_tick(tox, st)
	except Exception as e:
		if absTime.frame % 300 == 0: print('arranger: audio volume', e)
	cur = dict(P.fetch('arr_cur', {}) or {}); changed = False; n = nrows()
	for row in range(1, MAXROWS + 1):
		act = None
		if row <= n:
			for c in cl:
				if c['row'] == row and c['start'] <= st < c['end'] and (act is None or c['start'] >= act['start']):
					act = c
		key = act['col'] if act else None
		if row not in cur or cur[row] != key or (key is not None and tox.op('clips/i%d' % key) is None):
			cur[row] = key; changed = True; _show(tox, row, act)
		lv = tox.op('rlev%d' % row)
		g = _gain(act, st) if act else 1.0
		if lv is not None and abs(float(lv.par.opacity) - g) > 1e-4: lv.par.opacity = g
		if act is not None:
			m = tox.op('clips/i%d/movie' % act['col'])
			if m is not None: m.par.index = st - act['start'] + act['trim']
			if act.get('keys'): _apply_keys(tox.op('clips/i%d' % act['col']), act, st - act['start'] + act['trim'], _focused_col() == act['col'])
			if rec_on() and act.get('keys') and _focused_col() == act['col'] and P.fetch('arr_karm', None) is None:
				_ni = tox.op('clips/i%d' % act['col'])   # a clip with keyframes: changing any setting keys it
				P.store('arr_karm', (owner(), act['col'], None, dict((p.name, float(p.eval())) for p in _keyable(_ni))))
			if P.fetch('arr_karm', None) and _focused_col() == act['col']:
				_arm_watch(tox.op('clips/i%d' % act['col']), act, st - act['start'] + act['trim'])
	if changed:
		P.store('arr_cur', cur); _colors(cur); _cook_states(tox, cur)

# ---------- drawing ----------
def _colors(cur=None):
	cur = cur if cur is not None else (P.fetch('arr_cur', {}) or {})
	for row in range(1, MAXROWS + 1):
		R = _row_comp(row)
		if R is None: continue
		key = cur.get(row)
		for k in R.children:
			if not k.name.startswith('clip_'): continue
			on = key is not None and key == k.fetch('lc', None)
			v = (0.44, 0.44, 0.44) if on else (0.25, 0.25, 0.25)
			k.par.bgcolorr, k.par.bgcolorg, k.par.bgcolorb = v

def _new_clip_panel(R, nm, audio):
	SRC = op(UI + '/scene_bar/open_effects_folder')
	b = R.copy(SRC, name=nm)
	for ch in list(b.children):
		if ch.OPType == 'panelexecuteDAT': ch.destroy()
	b.par.clickthrough = True
	try: b.par.drop = 'dropparent'; b.par.drag = 'dragno'
	except Exception: pass
	lt = b.op('label_text'); lt.par.alignx = 'left'
	lt.par.font = 'Segoe UI'; lt.par.fontsizex = 8; lt.par.fontsizey = 8
	lt.par.fontcolorr = lt.par.fontcolorg = lt.par.fontcolorb = 0.7
	if audio:
		lt.par.aligny = 'top'; lt.par.bgalpha = 0
		b.par.bgcolorr = b.par.bgcolorg = b.par.bgcolorb = 0.6; b.par.bgalpha = 0.12
	b.par.top = lt
	# start / end handles
	for hn in ('hl', 'hr'):
		h = b.create(td.containerCOMP, hn)
		h.par.w = 5; h.par.y = 0; h.par.h.expr = 'parent().height'
		h.par.x.expr = '0' if hn == 'hl' else 'parent().width - 5'
		h.par.bgcolorr = h.par.bgcolorg = h.par.bgcolorb = 0.72; h.par.bgalpha = 0.9
		h.par.clickthrough = True
	return b

def redraw():
	SL = song_len()
	for row in range(0, MAXROWS + 1):
		R = _row_comp(row)
		if R is None: continue
		W = float(R.width); H = float(R.height)
		src = clips() if track_mode() else virtual_clips()
		mine = sorted([c for c in src if c['row'] == row], key=lambda c: c['start'])
		if row > nrows(): mine = []
		for k, c in enumerate(mine):
			nm = 'clip_%d' % k; b = R.op(nm)
			if b is None: b = _new_clip_panel(R, nm, row == 0)
			x0 = int(round(x_of(c['start'], W))); x1 = int(round(x_of(c['end'], W)))
			w = max(10, x1 - x0)
			vis = x1 >= 0 and x0 <= W
			if bool(b.par.display.eval()) != vis: b.par.display = vis
			if int(b.par.x.eval()) != x0: b.par.x = x0
			if int(b.par.w.eval()) != w: b.par.w = w
			b.par.y = 1; b.par.h = int(H) - 2
			lt = b.op('label_text')
			lab = '  ' + ('/ ' if c['fin'] > 0 else '') + _name(c['path']) + ('  (linked)' if c['link'] else '') + (' \\' if c['fout'] > 0 else '')
			if lt.par.text.eval() != lab: lt.par.text = lab
			rw = max(10, min(w, 2048))
			if int(lt.par.resolutionw.eval()) != rw: lt.par.resolutionw = rw
			lt.par.resolutionh = int(H) - 2
			b.store('lc', c['col'])
			_draw_keys(b, c, W, H)
		k = len(mine)
		while R.op('clip_%d' % k) is not None:
			R.op('clip_%d' % k).destroy(); k += 1
	_colors()

# ---------- Add Timeline Tox ----------
def add_track():
	# put a new, empty timeline_track.tox into the selected grid cell
	L = _logic(); r = L._root()
	tox = L._norm_asset_path(TRACK_TOX)
	if not os.path.isfile(tox):
		print('arranger: missing', TRACK_TOX); return
	try:
		layer = int(float(r.par.Selectedlayer.eval())); col = int(float(r.par.Selectedcol.eval()))
	except Exception:
		print('arranger: select a cell first'); return
	if hasattr(L, 'cell_accepts_tox_clip_load') and not L.cell_accepts_tox_clip_load(layer, col):
		print('arranger: the selected cell cannot take a .tox'); return
	reset_owner('%d,%d' % (layer, col))   # a new timeline tox starts empty
	L.load_cell(layer, col, 'tox', tox)
	P.op('tl').module.follow_source()
	tick()   # reveal the empty arranger immediately, including while paused

def reset_owner(key):
	# a new timeline tox starts empty: forget clips / length kept for this cell
	key = str(key); t = _tbl()
	for i in range(t.numRows - 1, 0, -1):
		if t[i, 'owner'].val == key: t.deleteRow(i)
	lt = P.op('tl_lengths')
	if lt is not None and lt.row(key): lt.deleteRow(key)
	lg = P.op('arrange_legacy')
	if lg is not None:
		for i in range(lg.numRows - 1, 0, -1):
			if lg[i, 'owner'].val == key: lg.deleteRow(i)
	if P.fetch('arr_key', None) == key:
		P.unstore('arr_key'); P.unstore('arr_json')
	P.unstore('arr_cur'); _changed()

# ---------- UI ----------
STRIP_H = 200
ROW_Y = {k: 74 + 27 * (k - 1) for k in range(1, MAXROWS + 1)}
OLD_DY = "((op('/project1/performance_mode/timeline').par.Rows - 3) * 27)"
DY = "((op('/project1/performance_mode/timeline').par.Rows - 3) * 27 + op('/project1/performance_mode/timeline').par.Laneh)"   # extra height for rows 4 / 5 and keyframe lanes
RULER_Y = 154
CTRL_Y = 177

def _name_panel(parent_, nm, text, h):
	b = _new_clip_panel(parent_, nm, False)
	for hn in ('hl', 'hr'):
		if b.op(hn): b.op(hn).destroy()
	b.par.x = 8 if parent_.name == 'timeline_strip' else 0; b.par.w = NW; b.par.h = h; b.par.y = 0
	b.par.bgalpha = 0; b.par.clickthrough = True
	lt = b.op('label_text'); lt.par.text = text; lt.par.bgalpha = 0; lt.par.resolutionw = NW; lt.par.resolutionh = h
	lt.par.positionx = 3
	return b

def install_ui(S, SRC):
	if not hasattr(P.par, 'Laneh'):
		pg = P.par.Rows.page
		a = pg.appendInt('Laneh', label='Keyframe lanes height')[0]; a.readOnly = False
		b_ = pg.appendInt('Lanerow', label='Keyframe lanes row')[0]
	if not hasattr(P.par, 'Lanesopen'):
		t_ = P.par.Rows.page.appendToggle('Lanesopen', label='Keyframe lanes open')[0]; t_.default = True; t_.val = True
	for o in [S] + list(S.findChildren(depth=1)):
		for p_ in o.pars():
			try:
				if p_.expr and OLD_DY in p_.expr and DY not in p_.expr: p_.expr = p_.expr.replace(OLD_DY, DY)
			except Exception: pass
	S.par.h.expr = "%d + %s" % (STRIP_H, DY)
	e = S.op('edge')
	if e: e.par.y.expr = "%d + %s" % (STRIP_H - 1, DY)
	for k in S.children:
		if k.isPanel and int(k.par.y.eval()) == 80:
			k.par.y.expr = "%d + %s" % (CTRL_Y, DY)
	nm = S.op('tl_name')
	if nm:
		nm.par.x = 885; nm.par.w = 1010
		nm.op('label_text').par.resolutionw = 1010
	cb = P.op('arr_dragdrop')
	ins = P.op('install').module
	# audio lane = the waveform: drop audio files on it (timeline tox), right-click its clips
	Wl = S.op('wave_lane')
	if P.op('wave_view_l') is not None: Wl.par.top = P.op('wave_view_l').path
	Wl.par.drag = 'dragno'; Wl.par.drop = 'usecallbacks'; Wl.par.builtindrop = False
	Wl.par.dragdropcallbacks = cb.path
	ins._exec(Wl, 'lane_right', 'rselect', """def onOffToOn(panel):
	op('/project1/performance_mode/timeline').op('arr').module.lane_rclick(float(panel.owner.panel.u))
	return
""")
	for row in range(1, MAXROWS + 1):
		R = S.create(td.containerCOMP, 'arr_row%d' % row)
		R.par.x = NX; R.par.y = ROW_Y[row]; R.par.w = TW; R.par.h = 24
		R.par.y.expr = "%d + (%s.par.Laneh if 0 < %s.par.Lanerow <= %d else 0)" % (ROW_Y[row], TLP, TLP, row)
		R.par.display.expr = "op('/project1/performance_mode/timeline').par.Rows >= %d" % row
		R.par.top = P.op('row_bg%d' % row).path
		R.par.drag = 'dragno'; R.par.drop = 'usecallbacks'; R.par.builtindrop = False
		R.par.dragdropcallbacks = cb.path
		ex = ins._exec(R, 'row_click', 'lselect', """def onOffToOn(panel):
	op('/project1/performance_mode/timeline').op('arr').module.row_down(%d, float(panel.owner.panel.u))
	return

def onOnToOff(panel):
	op('/project1/performance_mode/timeline').op('arr').module.row_up(%d, float(panel.owner.panel.u), float(panel.owner.panel.v))
	return
""" % (row, row))
		ex.par.ontooff = True
		ins._exec(R, 'row_drag', 'u', """def onValueChange(panel, prev):
	c = panel.owner
	if not c.panel.lselect: return
	op('/project1/performance_mode/timeline').op('arr').module.row_move(%d, float(c.panel.u))
	return
""" % row, on='valuechange')
		ins._exec(R, 'row_right', 'rselect', """def onOffToOn(panel):
	op('/project1/performance_mode/timeline').op('arr').module.row_rclick(%d, float(panel.owner.panel.u))
	return
""" % row)
	AM = "op('/project1/performance_mode/timeline').op('arr').module"
	nm = S.op('tl_name')
	if nm:
		nm.par.x = 885; nm.par.w = 760; nm.op('label_text').par.resolutionw = 760
	ins._text_button(SRC, S, 'tl_zoom_out', '-', 1506, CTRL_Y, 24, 22, AM + ".zoom(2.0)")
	ins._text_button(SRC, S, 'tl_zoom_in', '+', 1538, CTRL_Y, 24, 22, AM + ".zoom(0.5)")
	for n_ in ('tl_zoom_out', 'tl_zoom_in'):
		S.op(n_).par.y.expr = "%d + %s" % (CTRL_Y, DY)
	if S.op('tl_zoom_fit'): S.op('tl_zoom_fit').destroy()
	TM = "op('/project1/performance_mode/timeline').par.Trackmode"
	# no Full song button; Fit to animation only for song toxes
	if S.op('tl_full'): S.op('tl_full').par.display.expr = ''; S.op('tl_full').par.display = False
	if S.op('tl_fit'): S.op('tl_fit').par.display.expr = ''; S.op('tl_fit').par.display = False   # same top bar for every cell
	# time readout (left) + timeline tox length: [-] [Length 00:30.00] [+]   (drag the box or click it to type)
	rd = S.op('tl_time')
	if rd is not None:
		rd.op('label_text').par.text.expr = AM + ".readout()"
		rd.par.w.expr = ''; rd.par.w = 70; rd.par.x = 32   # the time sits far left, at the start of the timeline
		rd.op('label_text').par.resolutionw.expr = ''; rd.op('label_text').par.resolutionw = 70   # = box width: not squashed
	mi = ins._text_button(SRC, S, 'tl_len_minus', '-', 114, CTRL_Y, 24, 22, AM + ".len_step(-1)")
	pl = ins._text_button(SRC, S, 'tl_len_plus', '+', 226, CTRL_Y, 24, 22, AM + ".len_step(1)")
	bx = S.copy(SRC, name='tl_len_box')
	for k in list(bx.children):
		if k.OPType == 'panelexecuteDAT': k.destroy()
	bx.par.x = 140; bx.par.w = 84; bx.par.h = 22
	bl = bx.op('label_text'); bl.par.resolutionw = 84; bl.par.resolutionh = 22
	# 'Length' caption in front of [-] 00:30.00 [+]
	if S.op('tl_len_lbl'): S.op('tl_len_lbl').destroy()
	lb = S.copy(SRC, name='tl_len_lbl')
	for k in list(lb.children):
		if k.OPType == 'panelexecuteDAT': k.destroy()
	lb.par.x = 430; lb.par.w = 16; lb.par.h = 22; lb.par.y.expr = "%d + %s" % (CTRL_Y, DY)
	lb.par.clickthrough = True
	ll = lb.op('label_text'); ll.par.text.expr = ''; ll.par.text = '/'; ll.par.resolutionw = 16; ll.par.resolutionh = 22
	ll.par.bgalpha = 0; lb.par.bgalpha = 0
	lb.par.top = ll
	lb.par.display = False
	# one box around  Length [-] 00:30.00 [+]
	if S.op('tl_len_grp'): S.op('tl_len_grp').destroy()
	gp = S.copy(SRC, name='tl_len_grp')
	for k in list(gp.children):
		if k.OPType == 'panelexecuteDAT': k.destroy()
	gp.op('label_text').par.text.expr = ''; gp.op('label_text').par.text = ''
	gp.par.x = 110; gp.par.w = 144; gp.par.h = 22; gp.par.y.expr = "%d + %s" % (CTRL_Y, DY)
	gp.par.clickthrough = True; gp.par.layer = 0
	gp.op('label_text').par.resolutionw = 144
	bl.par.text.expr = AM + ".len_box_label()"
	bx.par.top = bl
	for o in (mi, pl, bx):
		o.par.y.expr = "%d + %s" % (CTRL_Y, DY)
		o.par.display.expr = ''; o.par.display = True
		o.par.layer = 1
		o.par.bgalpha = 0
		if o.op('label_text'): o.op('label_text').par.bgalpha = 0   # sit inside the one box
	ex = ins._exec(bx, 'len_down', 'lselect', """def onOffToOn(panel):
	op('/project1/performance_mode/timeline').op('arr').module.time_down(float(panel.owner.panel.u))
	return

def onOnToOff(panel):
	op('/project1/performance_mode/timeline').op('arr').module.time_up(float(panel.owner.panel.u))
	return
""")
	ex.par.ontooff = True
	ins._exec(bx, 'len_drag', 'u', """def onValueChange(panel, prev):
	c = panel.owner
	if not c.panel.lselect: return
	op('/project1/performance_mode/timeline').op('arr').module.time_move(float(c.panel.u))
	return
""", on='valuechange')
	fb = ins._text_button(SRC, S, 'tl_fitclips', 'Fit to clips', 262, CTRL_Y, 110, 22, AM + ".fit_to_clips()")
	fb.par.y.expr = "%d + %s" % (CTRL_Y, DY)
	fb.par.display.expr = ''; fb.par.display = True
	oc = ins._text_button(SRC, S, 'tl_onclick', 'On Cell Click:  Restart', 1728, CTRL_Y, 170, 22, AM + ".toggle_onclick()")
	oc.par.y.expr = "%d + %s" % (CTRL_Y, DY)
	oc.op('label_text').par.text.expr = AM + ".onclick_label()"
	if S.op('tl_end'): S.op('tl_end').par.x = 1570   # left: time | length | Fit to clips | < Keyframe > | Rec | lanes;  right: - + | At end | On Click (8 px apart)
	kb = ins._text_button(SRC, S, 'tl_keyframe', 'Keyframe', 694, CTRL_Y, 110, 22, AM + ".key_toggle()")
	kb.par.y.expr = "%d + %s" % (CTRL_Y, DY)
	kb.op('label_text').par.text.expr = AM + ".key_label()"
	if rd is not None:   # the time is a readout, not a button: plain text, no box, not clickable
		rd.par.layer = 0; rd.par.bgalpha = 0
		rd.op('label_text').par.bgalpha = 0
		rd.par.clickthrough = True
		rd.par.h.expr = ''; rd.par.h = 22; rd.par.y.expr = "%d + %s" % (CTRL_Y - 2, DY)   # 2 px down: same baseline as the Keyframes label
		rt, ot = rd.op('label_text'), oc.op('label_text')       # same font, size and vertical centring as the buttons
		for pn in ('font', 'fontsizex', 'fontsizey', 'fontautosize', 'keepfontratio', 'aligny', 'textoffsety', 'resolutionh',
				'fontcolorr', 'fontcolorg', 'fontcolorb'):
			try:
				q = rt.par[pn]
				if q is not None and ot.par[pn] is not None:
					q.expr = ''; q.val = ot.par[pn].eval()
			except Exception:
				pass
	# keyframe lanes: under the clicked clip's row, one per animated setting
	LB = S.create(td.containerCOMP, 'arr_lanes')
	LB.par.x = NX; LB.par.w = TW
	LB.par.y.expr = "%d + 27 * (max(1, %s.par.Lanerow) - 1)" % (ROW_Y[1], TLP)
	LB.par.h.expr = "max(1, %s.par.Laneh - 3)" % TLP
	LB.par.display.expr = "%s.par.Laneh > 0" % TLP
	LB.par.bgalpha = 0; LB.par.drop = 'dropno'; LB.par.drag = 'dragno'
	for k in range(MAXLANES):
		L_ = _new_clip_panel(LB, 'lane_%d' % k, False)
		for hn in ('hl', 'hr'):
			if L_.op(hn): L_.op(hn).destroy()
		L_.par.clickthrough = True
		L_.par.x = 0; L_.par.w = TW; L_.par.h = LANE_H - 1; L_.par.y = 0; L_.par.display = False
		L_.par.bgcolorr = L_.par.bgcolorg = L_.par.bgcolorb = 0.13; L_.par.bgalpha = 1
		lt = L_.op('label_text'); lt.par.bgalpha = 0; lt.par.resolutionw = TW; lt.par.resolutionh = LANE_H - 1
		lt.par.fontcolorr = lt.par.fontcolorg = lt.par.fontcolorb = 0.62
		sp = L_.create(td.containerCOMP, 'span')
		sp.par.y = 0; sp.par.h = LANE_H - 1; sp.par.clickthrough = True
		sp.par.bgcolorr = sp.par.bgcolorg = sp.par.bgcolorb = 1.0; sp.par.bgalpha = 0.07
	mq = LB.create(td.containerCOMP, 'marq')
	mq.par.clickthrough = True; mq.par.display = False
	mq.par.bgcolorr = mq.par.bgcolorg = mq.par.bgcolorb = 0.85; mq.par.bgalpha = 0.15
	try: mq.par.alignorder = 100
	except Exception: pass
	ex = ins._exec(LB, 'lanes_click', 'lselect', """def onOffToOn(panel):
	c = panel.owner.panel
	op('/project1/performance_mode/timeline').op('arr').module.klanes_down(float(c.u), float(c.v), bool(c.shift), bool(c.ctrl), bool(c.alt))
	return

def onOnToOff(panel):
	op('/project1/performance_mode/timeline').op('arr').module.klanes_up(float(panel.owner.panel.u), float(panel.owner.panel.v))
	return
""")
	ex.par.ontooff = True
	for pv in ('u', 'v'):
		ins._exec(LB, 'lanes_drag_' + pv, pv, """def onValueChange(panel, prev):
	c = panel.owner
	if not c.panel.lselect: return
	op('/project1/performance_mode/timeline').op('arr').module.klanes_move(float(c.panel.u), float(c.panel.v))
	return
""", on='valuechange')
	ins._exec(LB, 'lanes_right', 'rselect', """def onOffToOn(panel):
	op('/project1/performance_mode/timeline').op('arr').module.klanes_rclick(float(panel.owner.panel.u), float(panel.owner.panel.v))
	return
""")
	# top bar after On Click:  [<] [Keyframe] [>]  [Rec]  [Hide lanes]   (8 px apart)
	S.op('tl_keyframe').par.x = 504; S.op('tl_keyframe').par.w = 24; S.op('tl_keyframe').op('label_text').par.resolutionw = 24
	for nm_, txt_, x_, w_, cmd_ in (('tl_kprev', '<', 472, 24, ".key_jump(-1)"), ('tl_knext', '>', 536, 24, ".key_jump(1)"),
			('tl_rec', 'Rec: Off', 568, 70, ".toggle_rec()"), ('tl_lanes', 'Hide lanes', 646, 96, ".toggle_lanes()")):
		b_ = ins._text_button(SRC, S, nm_, txt_, x_, CTRL_Y, w_, 22, AM + cmd_)
		b_.par.y.expr = "%d + %s" % (CTRL_Y, DY)
	S.op('tl_rec').op('label_text').par.text.expr = AM + ".rec_label()"
	# 'Keyframes' caption in front of  < + >   (plain text, like the time readout)
	if S.op('tl_klbl'): S.op('tl_klbl').destroy()
	if S.op('tl_tlbl'): S.op('tl_tlbl').destroy()
	rlt = S.op('tl_time').op('label_text'); rlt.par.alignx = 'left'; rlt.par.positionx = 0   # the time text starts where the timeline starts
	kl = S.copy(S.op('tl_time'), name='tl_klbl')          # same plain text look as the time readout
	for k_ in list(kl.children):
		if k_.OPType == 'panelexecuteDAT': k_.destroy()
	kl.par.x = 388; kl.par.w = 76; kl.par.y.expr = "%d + %s" % (CTRL_Y, DY)   # level with the button text, 16 px after Fit to clips
	kl.par.display.expr = ''; kl.par.display = True
	klt = kl.op('label_text'); klt.par.text.expr = ''; klt.par.text = 'Keyframes'; klt.par.alignx = 'center'
	klt.par.resolutionw.expr = ''; klt.par.resolutionw = 76
	kl.par.top = klt
	S.op('tl_lanes').op('label_text').par.text.expr = AM + ".lanes_label()"
	nm3 = S.op('tl_name')
	if nm3 is not None:
		nm3.par.x = 750; nm3.par.w = 748; nm3.op('label_text').par.resolutionw = 748
	# name column on the left (x 20 .. 116): row names, A1, and the keyframe lane names
	for n_ in ('wave', 'ovw_bg', 'row_bg', 'ruler_bg'):
		o_ = P.op(n_)
		if o_ is not None: o_.par.resolutionw = TW
	for k in range(1, MAXROWS + 1):
		o_ = P.op('row_lbl%d' % k)
		if o_ is not None: o_.par.text = ''
		np_ = _name_panel(S, 'nm_row%d' % k, 'L%d' % k, 24)
		np_.par.y.expr = S.op('arr_row%d' % k).par.y.expr
		np_.par.display.expr = S.op('arr_row%d' % k).par.display.expr
	if P.op('wave_lbl') is not None: P.op('wave_lbl').par.text = ''
	Wl.par.x = NX; Wl.par.w = TW
	wn = _name_panel(S, 'nm_wave', 'A1', 24)
	wn.par.y.expr = "int(%s) + int(%s) - 24" % ("op('%s').par.y" % Wl.path, "op('%s').par.h" % Wl.path)
	NB = S.create(td.containerCOMP, 'arr_lnames')
	NB.par.x = 8; NB.par.w = NW
	for pn_ in ('y', 'h', 'display'):
		NB.par[pn_].expr = LB.par[pn_].expr
	NB.par.bgalpha = 0
	for k in range(MAXLANES):
		ln = _name_panel(NB, 'ln_%d' % k, '', LANE_H - 1)
		ln.par.x = 0; ln.par.display = False
		ln.par.bgcolorr = ln.par.bgcolorg = ln.par.bgcolorb = 0.13; ln.par.bgalpha = 1
	ex = ins._exec(NB, 'names_click', 'lselect', """def onOffToOn(panel):
	op('/project1/performance_mode/timeline').op('arr').module.klnames_click(float(panel.owner.panel.v))
	return
""")
	P.unstore('arr_lsig'); P.unstore('arr_ksel')
	# ruler: click / drag to scrub
	Ru = S.create(td.containerCOMP, 'arr_ruler')
	Ru.par.x = NX; Ru.par.y.expr = "%d + %s" % (RULER_Y, DY); Ru.par.w = TW; Ru.par.h = 18
	Ru.par.top = P.op('ruler_bg').path
	ex = ins._exec(Ru, 'ruler_click', 'lselect', """def onOffToOn(panel):
	op('/project1/performance_mode/timeline').op('arr').module.ruler_down(float(panel.owner.panel.u), float(panel.owner.panel.v))
	return

def onOnToOff(panel):
	op('/project1/performance_mode/timeline').op('arr').module.ruler_up(float(panel.owner.panel.u))
	return
""")
	ex.par.ontooff = True
	ins._exec(Ru, 'ruler_right', 'rselect', """def onOffToOn(panel):
	op('/project1/performance_mode/timeline').op('arr').module.ruler_rclick(float(panel.owner.panel.u))
	return
""")
	ins._exec(Ru, 'ruler_drag', 'u', """def onValueChange(panel, prev):
	c = panel.owner
	if not c.panel.lselect: return
	op('/project1/performance_mode/timeline').op('arr').module.ruler_move(float(c.panel.u))
	return
""", on='valuechange')
	# playhead line over the ruler, the clip rows and the waveform (drawn last = on top)
	ph = S.create(td.containerCOMP, 'arr_playhead')
	TLX = "op('/project1/performance_mode/timeline')"
	FLX = "max(0.001, %s.par.Filelength if %s.par.Filelength > 0 else %s.par.Length)" % (TLX, TLX, TLX)
	UX = "(((%s.par.Offset + %s.par.Time) / %s) - (%s.par.Viewstart / %s if %s.par.Zoomed else 0.0)) / max(1e-6, ((%s.par.Viewend - %s.par.Viewstart) / %s) if %s.par.Zoomed else 1.0)" % (TLX, TLX, FLX, TLX, FLX, TLX, TLX, TLX, FLX, TLX)
	ph.par.x.expr = "%d + int(min(1.0, max(0.0, %s)) * %d) - 1" % (NX, UX, TW)
	ph.par.bgalpha.expr = "0.9 if 0.0 <= (%s) <= 1.0 else 0.0" % UX
	ph.par.y = 10; ph.par.w = 2; ph.par.h.expr = "%d + %s" % (RULER_Y + 9 - 10, DY)   # stops below the play area handles
	ph.par.bgcolorr = 1; ph.par.bgcolorg = 1; ph.par.bgcolorb = 1
	ph.par.clickthrough = True
	try: ph.par.alignorder = 1000; ph.par.layer = 5
	except Exception: pass
	# song name label: blank when there is no song
	nm2 = S.op('tl_name')
	if nm2 is not None: nm2.op('label_text').par.text.expr = AM + ".name_label()"
	# mouse wheel over the ruler zooms around the mouse
	ins._exec(Ru, 'ruler_wheel', 'wheel', """def onValueChange(panel, prev):
	op('/project1/performance_mode/timeline').op('arr').module.wheel_zoom(float(panel.owner.panel.rollu), float(panel.wheel))
	return
""", on='valuechange')
	# overview bar along the bottom: whole timeline + box for the visible part (drag to scroll, click to jump)
	Ov = S.create(td.containerCOMP, 'arr_overview')
	Ov.par.x = NX; Ov.par.y = 1; Ov.par.w = TW; Ov.par.h = 8
	Ov.par.top = P.op('ovw_bg').path
	ex = ins._exec(Ov, 'ovw_click', 'lselect', """def onOffToOn(panel):
	op('/project1/performance_mode/timeline').op('arr').module.ovw_down(float(panel.owner.panel.u))
	return

def onOnToOff(panel):
	op('/project1/performance_mode/timeline').op('arr').module.ovw_up(float(panel.owner.panel.u))
	return
""")
	ex.par.ontooff = True
	ins._exec(Ov, 'ovw_drag', 'u', """def onValueChange(panel, prev):
	c = panel.owner
	if not c.panel.lselect: return
	op('/project1/performance_mode/timeline').op('arr').module.ovw_move(float(c.panel.u))
	return
""", on='valuechange')
	# grey cover with the Add Timeline Tox button, shown only when the selected cell has no timeline tox
	TL = "op('/project1/performance_mode/timeline')"
	CH = RULER_Y + 18 - 10
	cv = S.create(td.containerCOMP, 'arr_cover')
	cv.par.x = 0; cv.par.y = 0; cv.par.w.expr = "parent().width"; cv.par.h.expr = "parent().height - 1"   # the whole strip (under its top edge line)
	cv.par.bgcolorr = cv.par.bgcolorg = cv.par.bgcolorb = 0.16; cv.par.bgalpha = 1
	cv.par.display.expr = ''; cv.par.display = not track_mode() and _song_cell() is None   # set by tick()
	cv.par.drop = 'dropno'; cv.par.drag = 'dragno'
	cv.par.layer = 10   # drawn above the rows, ruler and waveform
	ab = ins._text_button(SRC, cv, 'add_tl', 'Add Timeline Tox', (1880 - 180) // 2, (CH - 28) // 2, 180, 28,
		"op('/project1/performance_mode/timeline').op('arr').module.add_track()")
	ab.par.y.expr = "int((parent().height - 28) / 2)"
	ab.par.x.expr = "int((parent().width - 180) / 2)"
	redraw()
