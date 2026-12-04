# Sonomika Manual

Sonomika is a TouchDesigner performance VJ tool that makes running many TOX files easy.

## Getting Started

Open the Sonomika `.toe` file in TouchDesigner and switch to **Perform Mode** (select the `perform` operator and press **F1**). Day-to-day use does not require opening the network editor — everything lives in the Perform window.

If you do open the network: **perform** is the UI, **project1** holds the grid engine, **settings** (at project root `/settings`) is the parameter COMP behind the Settings panel, and **out1** / **SonomikaTD** are video outputs.

## What You See

- **Cells** are the slots where you load videos or TOX effects.
- **Rows** are visual layers. The bottom row is the base video row. Rows above it are usually FX rows.
- **Columns** are performance positions. Selecting a column changes what is active across the grid.
- **Selected Cell** shows controls for the currently selected video or TOX, plus **Cell** and **Global** tabs for stacking extra effects.
- **Scene bar** — numbered scene buttons above the grid; each scene has its own grid layout and global FX stack.
- **Timeline icon** — the three offset grey lines in the top bar open or close [Timeline mode](#timeline-mode).
- **Settings** contains canvas, sets, OSC, grid OSC, pulse, audio, MIDI, fade, performance, and about controls.
- **Performance bar** shows GPU memory, frame time, and FPS.

## Loading Videos And TOX Effects

Drag a video file or `.tox` file onto a cell.

Videos usually go on the bottom base row. TOX effects usually go on rows above the base row so they can process what is below them. Some TOX files generate their own visuals, so they may still work without an input.

Right-click a loaded cell to open the cell menu:

- **Reload** — re-read the same file from disk (keeps session parameters when possible).
- **Relink** — pick a new path if the file moved or was renamed; Sonomika updates the cell and restores last-known parameters / map binds when it can.
- **Edit TOX** — open the `.tox` in a separate TouchDesigner process (TOX cells only).
- **Render Scale** / **Freeze** — performance controls for that cell.
- **Copy** / **Cut** / **Paste** / **Delete** — clipboard and clear.

If a cell still points at a file that is no longer on disk, the name strip under the thumbnail shows the missing file's name in red with a red **!** badge. Use **Relink** to point it at the new location, or re-open a performance set that still has saved parameter state for that cell.

## Rows And Columns

### Rows

Right-click a **row label** (L1, L2, …) on the left side of the grid.

- **Add Row Above** — inserts a new empty FX row above that row.
- **Delete Row** — removes the row and shifts rows below it up.

The bottom row (L1) is the base video row and **cannot be deleted**. You can have between 4 and 9 rows total.

### Columns

Right-click a **column header** at the top of the grid.

- **Insert Column** — adds a new empty column before the one you clicked, shifting existing columns to the right.
- **Copy Column** / **Paste Column** — duplicate a column's loaded cells to another column.
- **Delete Column** — clears all cells in that column (the column slot stays; content is removed).

Click a column header to select that performance column during a show.

## Scenes

The **scene bar** above the grid holds separate layouts (up to **32** scenes). Each scene keeps its own cells, row/column sizes, and **Global** FX stack.

- Click a **scene number** to switch to that scene.
- Click **+** to add a new scene.
- **Drag a scene button** onto another scene number to **reorder** scenes.
- Right-click a scene button for **Duplicate Scene** or **Delete Scene**.

Scenes are for switching between different setups during a show. Use **Settings -> Sets** to save and load the whole project to disk.

## Stacked Effects (Cell And Global)

Below the grid, the **Selected Cell** panel has two tabs for chaining multiple TOX effects.

### Cell tab (per-cell FX)

Select a loaded **TOX** cell, then open the **Cell** tab.

- The **source** row is the main effect loaded in the grid cell.
- Drag another `.tox` onto the **Cell** tab to add a stacked effect on that cell (up to 8).
- Stacked effects only work on **TOX cells**, not video cells.

**Change order** — drag an effect's **row header** onto another row header to reorder the chain. Drag the source row onto a stacked row (or the reverse) to **swap** them.

**Per-effect controls** — click a row header to expand/collapse its parameters. Use the bypass toggle to disable one step without removing it. Right-click a row for **Reload**, **Relink**, **Edit TOX**, **Copy**, **Cut**, **Paste**, or **Delete**.

Effects run in list order: source first, then each stacked effect below it in the panel.

### Global tab (program-wide FX)

Open the **Global** tab to add effects that process the **full composed output** after the grid (up to 8).

- Drag a `.tox` onto the **Global** tab to add an effect.
- Drag **row headers** to reorder the global chain.
- Use expand, bypass, and right-click menu the same way as **Cell** tab effects.

Global FX is stored **per scene** — switching scenes can load a different global stack.

## Basic Performance Workflow

1. Set the canvas size in **Settings -> Canvas**.
2. Load videos into the bottom row.
3. Right-click a row label and choose **Add Row Above** when you need more FX layers.
4. Load TOX effects into FX rows.
5. Select columns while performing (click column headers, or use MIDI/OSC).
6. Adjust heavy cells with Render Scale or Freeze.
7. Save the setup as a performance set.

## Cell Controls

### Render Scale

Render Scale makes a cell process at a lower resolution, then scales it back up for the final output. This is useful for heavy effects.

- `100%` gives full quality.
- `75%` is a good default for many FX.
- `67%`, `50%`, and `25%` are faster but softer.

Use lower values for heavy TOX effects, high resolution videos, or cells that are not visually sharp/detail-critical.

### Freeze

Freeze pauses a cell where possible.

For videos, Freeze holds the current frame. For TOX effects, Sonomika tries to pause internal animation/source nodes without freezing the whole column. Frozen cells show a small black `F` badge with white text.

## Settings

The Perform **Settings** panel is driven by the **`/settings`** COMP at the project root (not inside `project1`). After upgrading an older project, pulse **Reload Scripts (Dev)** on **About** once so paths and panels heal correctly.

### About

**Install a package**

1. Choose a ZIP with **Install Package File**.
2. Press **Install Package**.
3. Check **Install Status**.

**Make a package from your current set**

1. Save or open the set you want to package.
2. Open **Settings -> About** and press **Make Package**.
3. Check **Package Status**. The finished ZIP is saved in the `packages`
   folder.

### Canvas

Use **Settings -> Canvas** to choose the main output resolution.

- **Canvas Preset** — built-in sizes: `1920x1080` (landscape), `1080x1920` (portrait), and `1080x1080` (square). Choosing a preset updates **Canvas Width** and **Canvas Height** immediately.
- **Canvas Width** / **Canvas Height** — set a custom size directly, or fine-tune after picking a preset.
- **Background Color** — letterbox/fill color when content does not match the canvas aspect.
- **Save Canvas Size** — stores the current width and height as a reusable custom preset (it appears in the preset menu).

### Sets

Performance sets save the grid state, loaded cells, and relevant settings. Use them to prepare different shows, scenes, or performance layouts.

### OSC

Use **Settings -> OSC** to receive OSC from other apps and hardware.

- **OSC Active** — turn incoming OSC on or off.
- **OSC Port** / **IP** — listen address (default port `7000`, IP `127.0.0.1` for same-machine apps).
- **Last Address** / **Last Value** — debug readouts for the most recent message.

Slots **1**–**8** map incoming addresses to normalized values:

- **N Address** — OSC path to listen for (for example `/live/track1/volume`).
- **N Min** / **N Max** — output range after mapping (incoming `0`–`1` is scaled to this range).
- **N Value** — live mapped result. Link TOX custom parameters or CHOP exports to these values with expressions.

Recommended maxforlive device to send parameter OSC from Ableton https://resolume.com/blog/8717

### GrdOSC

Use **Settings -> GrdOSC** to trigger the grid from OSC (for example Ableton Live clip-launch pads or a custom controller).

- **Grid OSC Active** — turn grid triggering on or off.
- **OSC Port** / **IP** — where Sonomika listens for grid messages (defaults match the **OSC** tab).
- **Address Prefix** — path prefix for grid addresses (default `/live`).
- **Simple** — reference list of per-column addresses, e.g. `/live/col1`, `/live/col2`, … Sending a bang or a value `≥ 0.5` to `/live/colN` selects column `N` across all rows.
- **Advanced** — reference for per-row routing, e.g. `/live/col1_L2_col2_L4` assigns layer 2 to column 1 and layer 4 to column 2.
- **Last Address** — debug readout for the last grid OSC message.

Use **Simple** addresses when every row should follow the same column. Use **Advanced** when FX rows need different column sources.

Recommended maxforlive device to send OSC from Ableton for the Grid https://structurevoid.gumroad.com/l/void-cue-2-osc


### Pulse

Use **Settings -> Pulse** for tempo-synced rhythmic outputs — useful for driving effects or sending OSC to external tools.

- **Active** — master on/off for the pulse engine.
- **Custom BPM** — when off, pulses follow TouchDesigner timeline tempo; when on, use **BPM** below.
- **BPM** — manual tempo when **Custom BPM** is on.

Six pulse slots (**1**–**6**), each with:

- **N Active** — enable this slot.
- **N Division** — rhythmic interval (`1/32` through `8 Bars`).
- **N Skip %** — probability to skip a hit (adds variation).
- **N LFO** — when on, oscillates smoothly between **N Min** and **N Max** over the division; when off, sends short pulse hits.
- **N Min** / **N Max** — output range for the slot.
- **N Value** — live readout.

When a slot fires, Sonomika also sends OSC to `/sonomika/pulse1` … `/sonomika/pulse6` on the **OSC** tab IP/port. Turn on **Active** and at least one slot **N Active** to hear or see output.

### Audio

Use **Settings -> Audio** for input-device or timeline audio analysis. When the Audio tab is open, an **Audio Spectrum** strip sits above the settings controls (always visible on this tab). Spectrum animation cooks while **Audio Active** is on; analysis CHOPs stay live at full rate when Active.

**Device / analysis**

- **Audio Source** — choose **Input Device** for live capture or **Timeline** for the audio clip playing on the selected timeline. Timeline analysis follows playback, clip volume and pauses, and is silent outside audio clips. Both sources use the same Gain, Low, High, Peak and trigger controls.
  Recording with **Record Audio** enabled follows this source too. Timeline music is captured at its playback volume, independently of analysis Gain, with sample-rate conversion for the recording codec.
- **Input Device** — audio capture device (matches TouchDesigner audio device list); enabled when Audio Source is Input Device.
- **Refresh Audio Input** — restart capture and rescan devices if input stops streaming (no app restart needed).
- **Audio Active** — turn analysis on or off. When off, the spectrum strip stays visible but greyed out.
- **Gain** — input boost.

**Spectrum strip**

- Drag the **Low** and **High** band blocks left/right to move them; drag edges to change width.
- Drag the horizontal threshold grips on each band (and Peak) to set sensitivity.
- Side meters show live **Low** / **High** / **Peak** levels and trigger flashes.

**Outputs (map these into effects)**

- **Low** / **High** / **Peak** — continuous `0`–`1` levels.
- **Low Trigger** / **High Trigger** / **Peak Trigger** — gate outputs when the level crosses the threshold.
- **Reverse Low / High / Peak Trigger** — invert each trigger gate.
- **Low / High / Peak Threshold** — numeric threshold values (same as the spectrum grips).

**Driving an effect parameter**

Drag **Low**, **High**, **Peak**, or a **Trigger** readout from the Audio settings onto a Pulse slot or TOX parameter, then click **Bind**. That links the `0`–`1` audio value live — no expressions to paste.

Start with **Audio Active** on, pick your **Input Device**, then adjust **Gain** and thresholds on the spectrum while watching the side meters and **Low** / **High** / **Peak** readouts.

### MIDI

Use **Dialogs -> MIDI Device Mapper** in TouchDesigner to create a MIDI mapper. Then open **Settings -> Midi**, select the same MIDI device ID, choose a template, set **Takeover Mode**, and press **Load Template**.

**Takeover Mode** controls how MIDI knobs interact with on-screen sliders when values do not match:

- **None** — knob position jumps the slider immediately (absolute mapping).
- **Pickup** — knob must cross the current slider value before it takes control (no jump on touch).
- **Value Scaling** — knob moves the slider smoothly toward the knob position each tick (default for new sets).

Built-in templates:

When MIDI is working, the **Received** field updates as you press pads or turn knobs.

To make a custom MIDI setup, use `templates/midi/README.md` as the guide. A good workflow is to note the controller's MIDI notes and CC indices in TouchDesigner's MIDI Device Mapper, then ask ChatGPT to create a Sonomika MIDI template JSON using that guide. Save the new `.json` file in `templates/midi/`, reload scripts if needed, then select the template and press **Load Template**.

### Fade

Use **Settings -> Fade** to control crossfades when switching content during a performance.

- **Fade** — master on/off for all crossfading.
- **Crossfade Cells** — smooth blend when a layer row switches which column it reads from (for example, changing source on an FX row).
- **Crossfade Column** — smooth blend when you select a different performance column across the grid.
- **Crossfade Duration (sec)** — how long column crossfades take (default `1.0`; range `0.05`–`10`).

Turn **Fade** off for instant cuts. For live shows, start with column crossfade on and a duration around `0.5`–`1.5` seconds, then adjust to taste.

### Performance

- **All Cell Render Scale** changes the render scale of existing loaded cells.
- **FX render scale** sets the default render scale for new TOX cells loaded into FX rows.
- **Thumbnail FPS** controls how often cell previews update.
- **Thumbnail Quality** controls preview resolution without changing the main output.

Good starting values:

- Thumbnail FPS: `5`
- Thumbnail Quality: `75%`
- FX render scale: `75%`

## Timeline Mode

Timeline mode lets you arrange videos, images, TOX generators, effects, audio and parameter changes over time inside one grid cell. Each **Timeline TOX** holds its own arrangement. The timeline strip follows the selected cell; selecting another Timeline TOX opens that cell's arrangement.

### Create A Timeline

1. Click the **Timeline icon** in the top bar: three offset grey lines.
2. Select an empty grid cell. The strip shows **Add Timeline Tox**.
3. Click **Add Timeline Tox** to put a blank timeline in that cell.
4. Set its duration using the time field beside **Fit to clips**. Click to type seconds or a time such as `01:30.00`, drag the field to adjust, or use the adjacent **− / +** buttons to change it by one second.
5. Drag your source onto timeline row **L1**, then add effects on rows above it.

A blank Timeline TOX has transparent output until it contains visual clips. **New Set** clears the previous set's timeline media and arrangement. An empty cell shows the add prompt immediately, including while paused.

The blank Timeline TOX template is embedded in the main Sonomika project, so it does not need to be included as a separate file when distributing Sonomika. Videos, audio and external effects used by your clips still need to be available.

### Add Sources, Effects And Audio

Drop a video, image or `.tox` onto a visual row at the time you want it to start. You can also drag a loaded grid cell into a visual row; the timeline creates a clip instance with that cell's current custom parameter settings.

- **L1** is the bottom visual row. Start with a video, image or generator here.
- **L2 and higher** composite above the rows below. Input-based effects receive the combined picture from the lower rows. For example, put a generator on L1 and Strobe Slices on L2, with their time ranges overlapping.
- **A1** is the audio lane. Drop an audio file onto its waveform area, then move or trim it like a visual clip.

Timeline rows belong to the Timeline TOX; they are separate from the main grid's layers. A timeline starts with three visual rows and supports up to five. Right-click a visual row or clip for **Add row** or **Delete row**. At least three visual rows remain.

A TOX that needs input will have no picture when the lower rows are empty at that time. A generator can produce a picture without input. Outside all visual clips, the timeline output is transparent.

### Select, Move And Trim Clips

Click a clip to show its controls in the **Selected Cell** parameter panel. The Timeline TOX remains selected in the grid while you edit the clip inside it. Selecting an audio clip shows its **Volume** control.

- Drag a clip's body left or right to move it in time. Visual clips can also be dragged between visual rows.
- Drag the left or right edge to trim or extend the clip. Placement snaps to nearby boundaries and prevents overlapping clips on the same row.
- Extending the last clip beyond the current timeline end can grow the timeline. **Fit to clips** sets the duration to the end of the last clip.
- Right-click a clip for **Duplicate**, **Copy**, **Paste** or **Delete**. Right-click empty row space to paste at that position.
- Use **Fade In** / **Fade Out** in the clip menu for Off, `0.5 s`, `1 s` or `2 s` fades. Visual fades change opacity; audio fades change volume.

Moving a clip moves its keyframes with it. Trimming an edge keeps keyframes at their original positions in the source: keys outside the trimmed range remain stored and reappear when the clip is extended. Clip moves and edge resizes support **Ctrl+Z / Ctrl+Y** undo and redo.

Some TOX files expose their own song. Adding one to a timeline can also add its song on A1 as a linked audio clip. **Unlink song** separates the pair; **Add its song** adds the associated audio when available. Linked clips move and trim together.

### Playback, Play Area And Navigation

Use the main **Play**, **Pause** and **Back to Start** controls. Click or drag on the timeline ruler, or click empty row space, to move the playhead. Paused grid thumbnails hold a still image and resume updating on Play.

The timeline has both a total duration and a **play area** within that duration. Drag the play-area handles in the upper half of the ruler to change its start or end, or drag the bar between them to move the range. The ruler's right-click menu provides **Play area: whole timeline**, **start at playhead** and **end at playhead**.

- **At end** cycles between **Loop**, **Stop** and **Next column**.
- **On Cell Click** switches between **Restart** and **Continue** for that Timeline TOX. Restart returns it to the start when clicked; Continue lets it carry on.
- The right-hand **− / +** buttons zoom out or in. These are separate from the duration buttons on the left. Mouse-wheel zoom is also available over the timeline.
- When zoomed in, use the overview bar at the bottom to move the visible range. The view follows the playhead during playback.

Closing the timeline strip hides the editor. It does not stop a Timeline TOX that is still launched in the grid; use **Pause** to pause playback.

### Parameter Keyframes

Use keyframes to animate numeric TOX controls or an audio clip's Volume.

1. Click the clip you want to animate and move the playhead inside its range.
2. Click **+** in the **Keyframes** group. For a visual clip, this enables **Rec** and arms the current position as a starting point.
3. Move the playhead to another time and change a parameter in the Selected Cell panel. Only parameters you change are added to the animation; already animated parameters also receive keys at the armed position.
4. Repeat at other times, then turn **Rec: Off** to stop recording parameter changes.

For an audio clip, the Keyframes **+** button adds a Volume key at the current position. At a position that already contains keys, the button becomes **−** and removes the keys there. The **< / >** buttons jump to the previous or next keyframe. With Rec off, ordinary parameter changes do not create new keys.

**Show lanes / Hide lanes** expands or collapses the animated parameter lanes beneath the focused clip. In those lanes:

- Click a key to select it; use **Shift-click** or **Ctrl-click** to add or remove keys from the selection. Drag empty space to box-select keys.
- Drag selected keys horizontally to move them in time. **Alt-drag** a key horizontally to change its value.
- Right-click for **Copy**, **Paste**, **Duplicate**, **Delete**, **Reverse**, **Select all**, **Go to keyframe** or **Add keyframe here**, where available.
- Choose **Linear**, **Ease in**, **Ease out**, **Ease in and out** or **Hold** from the keyframe menu to change interpolation. Hold keeps a value until the next key.
- Use the menu's **Undo / Redo**, or **Ctrl+Z / Ctrl+Y**, to undo or redo edits. A clip's menu also offers **Clear keyframes**.

### Audio Analysis And Saving

To drive effects from timeline music, choose **Settings -> Audio -> Audio Source -> Timeline** and enable **Audio Active**. Analysis follows playing timeline audio, its Volume and pauses. See [Audio](#audio) for band thresholds and parameter binding. Recording with **Record Audio** enabled also follows the selected audio source.

Save the performance set through **Settings -> Sets** to keep each Timeline TOX's clips, parameters, keyframes, length and play-area settings. Clips reference their source files, so keep those files available when reopening the set or use the package workflow when moving a show.

## Tips For Better Performance

Please note Sonomika is already tuned for performance.

- Lower Render Scale on heavy TOX cells first.
- Use **FX render scale** so new FX cells start lighter.
- Lower Thumbnail FPS if the interface feels heavy.
- Lower Thumbnail Quality if previews are using too much GPU.
- Freeze cells that do not need to keep moving.
- Keep full `100%` scale only where the image needs to stay sharp.

## Troubleshooting

### A Cell Looks Soft Or Low Resolution

Check the cell Render Scale. Set it back to `100%` if you need full quality. Also check **FX render scale**, because new FX cells may start below full resolution.

### A Heavy Effect Slows Down The Project

Lower that cell's Render Scale first. If it is still heavy, lower Thumbnail FPS or Thumbnail Quality, then freeze cells that do not need to animate.

### MIDI Is Not Working

Check that the controller is mapped in TouchDesigner's MIDI Device Mapper. Make sure the same mapper ID is selected in **Settings -> Midi -> MIDI Device**, a template is selected, and **Load Template** has been pressed.

### OSC Or Grid OSC Is Not Working

Check **OSC Active** or **Grid OSC Active** is on, the port matches your sending app, and firewall rules allow UDP on that port. Watch **Last Address** / **Last Value** (OSC) or **Last Address** (GrdOSC) while sending test messages. For grid control, addresses must start with your **Address Prefix** (default `/live`).

### Pulse Or Audio Readouts Stay Flat

For **Pulse**, turn on **Active**, enable at least one slot, and make sure TouchDesigner transport is playing (or turn on **Custom BPM**). For **Audio**, turn on **Audio Active**, select the correct **Input Device**, and raise **Gain** if levels are low. Open the **Audio** settings tab so you can see the spectrum meters. If readouts stay flat while audio is playing, press **Refresh Audio Input**.

### A Cell Shows “missing”

The stored path no longer points at a readable file (moved folder, renamed TOX, external drive offline). Right-click the cell → **Relink** and choose the new file. Re-opening a performance **Set** can also restore saved parameter state after Relink. Stacked **Cell** / **Global** effects have the same **Relink** item in their right-click menus.

### A TOX Does Not Follow Render Scale

Some TOX files have fixed internal resolutions. TOX files work best when their internal TOPs follow the input resolution or use custom resolution settings linked to the input.

## Making Effects For Sonomika

Use bundled TOX as a guide.

TOX files run best in Sonomika when they follow the incoming resolution and avoid unnecessary cooking.

- Make the final output TOP follow the input resolution where possible.
- Avoid hard-coded internal resolutions unless the effect really needs them.
- If you use `fitTOP`, `resolutionTOP`, `scriptTOP`, or render TOPs, make their width/height follow the input or expose resolution controls.
- Keep Script TOP work light. Cache static drawings, avoid rebuilding large NumPy images every frame, and use GPU TOPs for compositing when possible.
- Pause or gate animation drivers cleanly. Effects that use timers, LFOs, noise, feedback, or execute DATs should tolerate being paused.
- Bypass or disable unused branches so inactive parts of a TOX do not keep cooking.
- Expose useful custom parameters with clear names so they appear nicely in the Selected Cell panel.
- Test the TOX at `100%`, `75%`, `50%`, and frozen state to make sure it still behaves correctly.
