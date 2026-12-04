# timeline_track.tox

An empty timeline for Sonomika. Put it in a cell with **Add Timeline Tox** (timeline strip), then select or launch it:
the timeline shows its own arrangement - audio clips on the waveform lane, video / tox clips on rows L1-L3.
It has no parameters and no picture of its own (transparent output).

The blank template is also embedded in Sonomika's saved logic. **Add Timeline
Tox** and set loading work without this standalone file; the host creates its
loading cache automatically. Saved sets keep the portable built-in template
reference. Media and external effects used by the arrangement remain separate.

Set the length on the timeline strip: drag the Length field, or drag the end marker on the ruler.
It also grows automatically when an audio clip runs past the end.

Dragging a clip edge trims or extends its visible range without moving existing
keyframes on the timeline. Keys outside the trimmed range are retained and return
when the clip is extended again. Moving the whole clip moves its keyframes with it.

Clip moves and edge resizes each create one TouchDesigner undo step. Use Ctrl+Z
to undo and Ctrl+Y to redo, or right-click a clip and choose Undo / Redo. Position,
row, trim, timeline length and keyframe timing are restored together.
