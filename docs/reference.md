# Tool reference

> Reference -- complete list of MCP tools provided by mcp-score.

Score generation is handled by the `score-generate` Claude Code skill (not MCP tools). See the [skill documentation](../README.md#score-generation-skill) for usage.

The MCP server provides 31 tools across 4 categories, grouped here by the module that defines them. All tools work with any connected application — MuseScore, Dorico, or Sibelius — though some operations are limited or unavailable depending on what the application's API can execute safely. For MuseScore, the [agent playbook](agent-playbook.md) is the verified support matrix: several commands are guarded because MuseScore Studio 4.7.4–4.7.7 crashes or silently corrupts the score when they run.

## Connection tools (8)

Manage WebSocket bridges to live score notation applications. Each application has its own connect and disconnect pair, plus two shared tools that work with whichever application is currently active.

Connecting to a new application automatically disconnects any existing active connection.

### `connect_to_musescore`

Connect to a running MuseScore instance. The MCP Score Bridge QML plugin must be installed and running in MuseScore.

| Parameter | Type  | Default       | Description    |
| --------- | ----- | ------------- | -------------- |
| `host`    | `str` | `"localhost"` | WebSocket host |
| `port`    | `int` | `18765`       | WebSocket port |

### `disconnect_from_musescore`

Disconnect from MuseScore. No parameters.

### `connect_to_dorico`

Connect to a running Dorico instance via its built-in Remote Control API. Dorico 4+ has a built-in WebSocket server — no plugin required. The Remote Control API must be enabled in Dorico's preferences.

| Parameter | Type  | Default       | Description                       |
| --------- | ----- | ------------- | --------------------------------- |
| `host`    | `str` | `"localhost"` | WebSocket host                    |
| `port`    | `int` | `4560`        | WebSocket port (Dorico's default) |

### `disconnect_from_dorico`

Disconnect from Dorico. No parameters.

### `connect_to_sibelius`

Connect to a running Sibelius instance via Sibelius Connect. Sibelius 2024.3+ has a built-in WebSocket server — no plugin required. Requires the Sibelius Ultimate tier. The port is configurable in Sibelius's preferences.

| Parameter | Type  | Default       | Description                                 |
| --------- | ----- | ------------- | ------------------------------------------- |
| `host`    | `str` | `"localhost"` | WebSocket host                              |
| `port`    | `int` | `1898`        | WebSocket port (Sibelius Connect's default) |

### `disconnect_from_sibelius`

Disconnect from Sibelius. No parameters.

### `get_live_score_info`

Get information about the currently open score in the connected application. No parameters. Requires an active connection — use one of the `connect_to_*` tools first.

### `ping_score_app`

Check if the connected score application is responsive. No parameters. Does not auto-connect — returns an error if not already connected.

---

## Analysis tools (6)

Read musical content from the connected score application. All analysis tools require an active connection.

**Note on MuseScore:** `read_passage` and `get_measure_content` are ground-truth reads: the live score (including unsaved edits) is exported to MusicXML via the plugin's `exportScore` command and parsed with music21, so every note, chord, rest, voice, and annotation is reported accurately.

**Note on Dorico and Sibelius:** These applications expose a Remote Control WebSocket API that returns application status rather than detailed note content. `read_passage` and `get_measure_content` return a `warning` field when connected to Dorico or Sibelius. `get_selection_properties` is the recommended tool for reading score data with those applications.

### `read_passage`

Read musical content from a range of measures. With MuseScore, returns every note, chord, rest, and annotation per measure and staff (export-based ground truth).

| Parameter       | Type          | Default    | Description                                       |
| --------------- | ------------- | ---------- | ------------------------------------------------- |
| `start_measure` | `int`         | (required) | First measure to read (1-indexed)                 |
| `end_measure`   | `int`         | (required) | Last measure to read (inclusive, 1-indexed)       |
| `staff`         | `int \| None` | `None`     | Staff index (0-indexed). Omit to read all staves. |

Accurate with MuseScore. When connected to Dorico or Sibelius, the response includes a `warning` field explaining the data limitations.

### `get_measure_content`

Read the content of a specific measure and staff. With MuseScore this is an export-based ground-truth read.

| Parameter | Type  | Default    | Description                |
| --------- | ----- | ---------- | -------------------------- |
| `measure` | `int` | (required) | Measure number (1-indexed) |
| `staff`   | `int` | `0`        | Staff index (0-indexed)    |

Accurate with MuseScore. When connected to Dorico or Sibelius, the response includes a `warning` field explaining the data limitations.

### `export_live_score`

Export a snapshot of the live score to a file (MuseScore only). Captures the in-memory score including unsaved edits without touching the user's file — the ground-truth read path.

| Parameter | Type          | Default      | Description                                                                                                         |
| --------- | ------------- | ------------ | ------------------------------------------------------------------------------------------------------------------- |
| `path`    | `str \| None` | `None`       | Absolute output path. Defaults to a unique file in the system temp directory (the reply contains the path).         |
| `format`  | `str`         | `"musicxml"` | One of `musicxml`, `mxl`, `xml`, `pdf`, `mid`, `midi`. `mscz` is rejected (broken in MuseScore Studio 4.7.4–4.7.7). |

### `get_selection_properties`

Get properties of the current selection in the connected application. Behaviour varies by application:

- **MuseScore**: Returns cursor position info (measure, beat, staff).
- **Dorico / Sibelius**: Returns names, types, and values of all properties on the selected items via the Remote Control API's `getproperties` message. This is the closest the WebSocket API gets to reading score data, and is the recommended way to inspect content when connected to Dorico or Sibelius.

No parameters. Requires an active connection.

### `realize_harmony`

Turn a harmonic intention into concrete, correctly spelled pitches — the "I want the dominant of the dominant" to "these four notes" step. Pure theory: **no score and no connection needed**.

| Parameter | Type  | Default | Description                                                                                |
| --------- | ----- | ------- | ------------------------------------------------------------------------------------------ |
| `figure`  | `str` | —       | Roman numeral read in `key` (`"V7/V"`, `"bVII"`, `"Ger65"`) or a chord symbol (`"E-maj7"`) |
| `key`     | `str` | —       | Key to read the figure in; uppercase major, lowercase minor (`"E-"`, `"c"`)                |
| `octave`  | `int` | `4`     | Octave for the lowest note                                                                 |

Use `-` for a flat root: `"B-7"` is B-flat dominant 7, while `"Bb7"` reads as B with a flat-7. The reply's `chord_for_add_live_notes` feeds straight into `add_live_notes` as a `chord` entry. music21 chooses the spelling, so a German augmented sixth comes back with a D-sharp rather than an E-flat.

### `analyze_passage`

Report what a passage is doing, musically. **Advisory only — it never edits and never blocks.**

| Parameter       | Type  | Description                                                     |
| --------------- | ----- | --------------------------------------------------------------- |
| `start_measure` | `int` | First measure (1-indexed)                                       |
| `end_measure`   | `int` | Last measure (inclusive, 1-indexed)                             |
| `staff`         | `int` | Optional staff (0-indexed); omit to analyze all staves together |
| `key`           | `str` | Optional key to read harmony in, instead of the detected one    |

MuseScore only (it needs the MusicXML export). Reports the detected key, a roman-numeral reading of each simultaneity, voice-leading observations (parallel and hidden fifths/octaves, voice crossings) located by measure, and each staff's ambitus.

Treat the output as observations to weigh, not corrections to apply: parallel fifths are an error in a chorale, the point in organum, and ordinary in power chords.

---

## Manipulation tools (15)

Modify the live score in the connected application. All manipulation tools require an active connection.

**MuseScore limitations (verified against MuseScore Studio 4.7.4–4.7.7):** some plugin commands crash MuseScore outright or silently insert corrupt elements, so the corresponding tools refuse MuseScore connections with an explanatory error:

- `set_live_barline` and `add_live_chord_symbol` — the plugin command **crashes MuseScore**; guarded.
- `set_live_key_signature` and `set_live_tempo` — the plugin inserts a **corrupt element** (wrong key / empty tempo mark); guarded.
- `undo_last_action` — reports ok but **does nothing** in MuseScore (the plugin-context undo is a no-op). Verify edits with reads instead of relying on undo.

**Dorico/Sibelius limitations:** their Remote Control WebSocket API interacts with UI commands rather than the score model directly:

- `add_live_chord_symbol`, `set_live_key_signature`, `set_live_tempo` — return an error (these require popover input the API cannot provide).
- `add_live_rehearsal_mark` — succeeds but ignores the `text` parameter; the application auto-numbers.
- `set_live_barline` — works with the four supported barline types.
- `set_live_time_signature`, `append_live_measures`, `add_live_notes`, `process_live_sequence`, `transpose_passage`, `transform_passage`, and the three clef tools — MuseScore only.

### `add_live_rehearsal_mark`

Add a rehearsal mark at the start of the specified measure.

| Parameter | Type  | Description                                        |
| --------- | ----- | -------------------------------------------------- |
| `measure` | `int` | Measure number (1-indexed)                         |
| `text`    | `str` | Rehearsal mark text (e.g. `"A"`, `"B"`, `"Intro"`) |

When connected to Dorico or Sibelius, the `text` parameter is ignored and the application uses its own auto-numbering. The response includes a `warning` field in that case.

### `add_live_chord_symbol`

Add a chord symbol at the start of the specified measure.

| Parameter | Type  | Description                                    |
| --------- | ----- | ---------------------------------------------- |
| `measure` | `int` | Measure number (1-indexed)                     |
| `symbol`  | `str` | Chord symbol (e.g. `"Cmaj7"`, `"Dm7"`, `"G7"`) |

Not supported with any connected application today: Dorico/Sibelius require popover input their API cannot provide, and the MuseScore plugin command crashes MuseScore Studio 4.7.4–4.7.7 (guarded).

### `set_live_barline`

Set a barline type at the end of the specified measure.

| Parameter      | Type  | Description                                                  |
| -------------- | ----- | ------------------------------------------------------------ |
| `measure`      | `int` | Measure number (1-indexed)                                   |
| `barline_type` | `str` | One of `"double"`, `"final"`, `"startRepeat"`, `"endRepeat"` |

Works with Dorico and Sibelius. Disabled for MuseScore (the plugin command crashes MuseScore Studio 4.7.4–4.7.7).

### `set_live_key_signature`

Set the key signature at the specified measure.

| Parameter | Type  | Description                                                                          |
| --------- | ----- | ------------------------------------------------------------------------------------ |
| `measure` | `int` | Measure number (1-indexed)                                                           |
| `fifths`  | `int` | Sharps (positive) or flats (negative): `0` = C major, `2` = D major, `-3` = Eb major |

Not supported with any connected application today: Dorico/Sibelius require popover input their API cannot provide, and MuseScore Studio 4.7.4–4.7.7 inserts a corrupt key signature (guarded).

### `set_live_tempo`

Set the tempo at the specified measure.

| Parameter | Type          | Default    | Description                                         |
| --------- | ------------- | ---------- | --------------------------------------------------- |
| `measure` | `int`         | (required) | Measure number (1-indexed)                          |
| `bpm`     | `int`         | (required) | Beats per minute                                    |
| `text`    | `str \| None` | `None`     | Optional display text (e.g. `"Swing"`, `"Allegro"`) |

Not supported with any connected application today: Dorico/Sibelius require popover input their API cannot provide, and MuseScore Studio 4.7.4–4.7.7 inserts an empty tempo mark (guarded).

### `transpose_passage`

Move a passage up or down, chromatically or within the key.

| Parameter       | Type          | Default    | Description                                                               |
| --------------- | ------------- | ---------- | ------------------------------------------------------------------------- |
| `start_measure` | `int`         | (required) | First measure (1-indexed)                                                 |
| `end_measure`   | `int`         | (required) | Last measure (inclusive, 1-indexed)                                       |
| `staff`         | `int`         | (required) | Staff index (0-indexed)                                                   |
| `semitones`     | `int \| None` | `None`     | Chromatic shift (positive = up, negative = down)                          |
| `voice`         | `int \| None` | `None`     | Voice (0-3); omit to transpose every voice on the staff                   |
| `degrees`       | `int \| None` | `None`     | Scale steps within `key` (`+1` = up a second, `+2` = up a third)          |
| `key`           | `str \| None` | `None`     | The key to stay inside (`"E-"` major, `"c"` minor); needed with `degrees` |

Pass exactly one of `semitones` and `degrees`. They answer different requests: `semitones` moves every note by the same interval ("put it in another key"), while `degrees` moves it by scale steps so it stays in its key ("move that up a third"), with the interval changing size from degree to degree. Notes foreign to the key are pulled onto the nearest scale tone in the direction of travel and listed in the reply's `snapped`.

MuseScore only. Reads a MusicXML snapshot, computes each new pitch **and its spelling** with music21, then applies verified positional edits via the plugin's `setPitches`. Transposing G up 3 semitones gives B-flat, not A-sharp. Every note's `oldPitch` is checked before anything is written, so a passage that changed since the read fails whole rather than half-transposed.

### `undo_last_action`

Undo the last action in the connected score application. No parameters.

**Broken with MuseScore** (Studio 4.7.4–4.7.7): the reply says ok but nothing is undone — the plugin-context undo is a no-op. Verify edits with `read_passage` and correct mistakes with explicit edits instead. Works with Dorico and Sibelius via their `Edit.Undo` command.

### `set_live_time_signature`

Set the time signature at a measure (MuseScore only). Re-bars the music from that measure onward.

| Parameter     | Type  | Description                  |
| ------------- | ----- | ---------------------------- |
| `measure`     | `int` | Measure number (1-indexed)   |
| `numerator`   | `int` | Beats per measure (e.g. `3`) |
| `denominator` | `int` | Beat unit (e.g. `4` for 3/4) |

### `append_live_measures`

Append empty measures to the end of the score (MuseScore only).

| Parameter | Type  | Default | Description                        |
| --------- | ----- | ------- | ---------------------------------- |
| `count`   | `int` | `1`     | Number of measures to append (>=1) |

### `add_live_notes`

Write a run of notes starting at beat 1 of a measure (MuseScore only). Notes are written consecutively — each advances the insertion point by its duration, spilling into following measures — and REPLACE existing content at those beats. Executes atomically via the plugin's `processSequence`.

| Parameter | Type         | Description                                |
| --------- | ------------ | ------------------------------------------ |
| `measure` | `int`        | Starting measure (1-indexed)               |
| `staff`   | `int`        | Staff index (0-indexed)                    |
| `notes`   | `list[dict]` | See below (duration defaults to a quarter) |
| `voice`   | `int`        | Voice within the staff (0-3, default 0)    |

Each entry carries an optional duration (`"numerator"`, `"denominator"`) plus one of:

- `{"name": "E-4"}` — a spelled note. **Prefer this.** `-` or `b` for flats, `#` for sharps. The spelling is preserved exactly, so an ascending C-sharp stays a C-sharp.
- `{"chord": ["C4", "E-4", "G4"]}` — simultaneous notes.
- `{"rest": true}` — a rest.
- `{"pitch": 61}` — a bare MIDI number; add `"key": "E-"` to spell it for that key.

### `process_live_sequence`

Execute a batch of plugin actions in one undo group (MuseScore only). Each step is `{"action": <name>, "params": {...}}`; supported actions: `ping`, `goToMeasure`, `goToStaff`, `addNote`, `addRest`, `addRehearsalMark`, `setTimeSignature`, `setClef`, `appendMeasures`, `selectCurrentMeasure`, `selectCustomRange`. Steps naming crash- or corruption-prone actions are rejected before anything is sent. `addNote` and `addRest` steps report `measure` (the bar written to) and `cursorMeasure` (where the cursor moved on to).

Note: rollback on failure is broken in MuseScore Studio 4.7.4–4.7.7 (the plugin undo is a no-op), so steps before a failure stay applied; the reply carries `failedIndex`/`failedAction`.

| Parameter | Type         | Description                                  |
| --------- | ------------ | -------------------------------------------- |
| `steps`   | `list[dict]` | Ordered list of `{"action", "params"}` dicts |

### `transform_passage`

Apply a classical melodic transformation to a passage (MuseScore only).

| Parameter       | Type          | Default    | Description                                                                                     |
| --------------- | ------------- | ---------- | ----------------------------------------------------------------------------------------------- |
| `operation`     | `str`         | (required) | `"invert"`, `"retrograde"`, or `"sequence"`                                                     |
| `start_measure` | `int`         | (required) | First measure of the source passage (1-indexed)                                                 |
| `end_measure`   | `int`         | (required) | Last measure of the source passage (inclusive)                                                  |
| `staff`         | `int`         | (required) | Staff index (0-indexed)                                                                         |
| `key`           | `str \| None` | `None`     | Key to stay inside; required for `invert` and `sequence`                                        |
| `axis`          | `str \| None` | `None`     | The mirror note for `invert`, octave required (`"G4"`)                                          |
| `voice`         | `int \| None` | `None`     | Voice (0-3). `invert` transforms every voice when omitted; the other two rewrite one, default 0 |
| `copies`        | `int`         | `1`        | How many sequenced copies to write (`sequence` only)                                            |
| `degrees`       | `int`         | `0`        | Scale steps each copy sits above the previous one (`sequence` only; `0` repeats verbatim)       |

- **`invert`** mirrors the line around `axis`, diatonically in `key`: what went up a third now goes down a third. Only pitches change, through the same verified `setPitches` path as `transpose_passage`, so rhythm and barlines are untouched. Notes pulled onto the scale are reported in `snapped`.
- **`retrograde`** writes the passage backwards, pitches _and_ rhythm, by rewriting one voice note by note over the same bars.
- **`sequence`** repeats the passage `copies` times into the measures that follow, each copy `degrees` scale steps from the last. It **writes over** those measures, and refuses (naming the measures it needs) rather than appending when the score is too short.

`retrograde` and `sequence` have to re-enter the music note by note, which the plugin cannot do for everything MuseScore can hold. A passage containing ties, tuplets, grace notes, a meter change, or a voice that does not fill every bar is refused with the reason. Nothing is written unless the whole transformation was planned successfully.

### `get_live_clefs`

List the clefs in the live score, including clef changes in the middle of a measure (MuseScore only). Read-only.

| Parameter | Type          | Default | Description                                     |
| --------- | ------------- | ------- | ----------------------------------------------- |
| `staff`   | `int \| None` | `None`  | Restrict to one staff (0-indexed); omit for all |

Each entry carries `staff`, `measure`, `tick`, `tickInMeasure`, `atMeasureStart`, `generated`, `subtype`, and `name`. **`atMeasureStart: false` marks a mid-measure clef change**, the kind MuseScore's MIDI import inserts to fit notes that stray out of a staff's range and that is usually clutter once the notes move to the right staff. The courtesy clefs MuseScore restates at the start of every system are left out, since they are not changes.

### `set_live_clef`

Set the clef for a staff from a measure onwards (MuseScore only).

| Parameter   | Type  | Default    | Description                                                                                 |
| ----------- | ----- | ---------- | ------------------------------------------------------------------------------------------- |
| `measure`   | `int` | (required) | Measure (1-indexed) where the clef takes effect                                             |
| `clef_type` | `str` | (required) | One of `treble`, `treble8vb`, `treble8va`, `alto`, `tenor`, `bass`, `bass8vb`, `percussion` |
| `staff`     | `int` | `0`        | Staff index (0-indexed)                                                                     |

The clef governs the staff until the next clef change. A clef written where one already stands **replaces** it rather than stacking, which is also the way to get rid of an unwanted clef (see `remove_live_clefs`). An out-of-range measure or staff is refused without writing anything. Reach for this when a part sits persistently above or below its staff: a bass line that has climbed into ledger lines wants a treble clef, not an octave transposition.

### `remove_live_clefs`

Remove clefs from the live score. **Not possible in MuseScore Studio 4.7.4–4.7.7:** the tool always refuses and explains the two routes that do work.

| Parameter          | Type          | Default | Description                                                |
| ------------------ | ------------- | ------- | ---------------------------------------------------------- |
| `staff`            | `int \| None` | `None`  | Restrict to one staff (0-indexed)                          |
| `measure`          | `int \| None` | `None`  | Restrict to a single measure (1-indexed)                   |
| `start_measure`    | `int \| None` | `None`  | First measure of a range (1-indexed)                       |
| `end_measure`      | `int \| None` | `None`  | Last measure of a range (inclusive, 1-indexed)             |
| `mid_measure_only` | `bool`        | `False` | Only clef changes inside a measure, not those at its start |

MuseScore's plugin API has no element-removal call, and a clef cannot be selected for deletion either, so there is no safe way to delete one. Instead, overwrite the clef with `set_live_clef` (writing the clef that should govern at that position), or delete it by hand in MuseScore: click the clef and press Delete. Use `get_live_clefs` to locate the clefs first.

---

## Composition tools (2)

Pure theory: these answer a musical question and hand back notes ready to write with `add_live_notes`. They **need no score and no connection**, and never touch the live score; the caller decides where the result goes. (`realize_harmony`, listed under analysis tools, works the same way.)

### `voice_progression`

Voice a chord progression into independent parts: not only which notes are in each chord, but which note each part sings given where it just was.

| Parameter     | Type                 | Default    | Description                                                                                                   |
| ------------- | -------------------- | ---------- | ------------------------------------------------------------------------------------------------------------- |
| `figures`     | `list[str]`          | (required) | Roman numerals read in `key` (`"ii65"`, `"V7/V"`, `"Ger65"`) or chord symbols (`"Dm7"`, `"E-maj7"`); up to 16 |
| `key`         | `str`                | (required) | Key the roman numerals are read in (`"E-"` major, `"c"` minor)                                                |
| `num_parts`   | `int`                | `4`        | Parts to write, bass included (3 or 4)                                                                        |
| `bass_octave` | `int`                | `3`        | Where the bass part sits                                                                                      |
| `durations`   | `list[dict] \| None` | `None`     | One `{"numerator", "denominator"}` per chord (fractions of a whole note); quarters when omitted               |
| `relax`       | `list[str] \| None`  | `None`     | Voice-leading rules to switch off when nothing satisfies them all                                             |

music21's figured-bass solver searches the voicings that satisfy the classical rules (no parallel fifths or octaves, no voice crossing, sevenths resolved) and returns the first one that does, deterministically, with `solution_count`. The reply's `entries` comes in three shapes for `add_live_notes`: `entries.chords` writes the whole texture on one staff, while `entries.upper` and `entries.bass` split it across a grand staff at the same measure.

When no voicing satisfies every rule, the reply is an error carrying `relaxations_that_help`, the rules whose removal would unblock it. Pass one back in `relax` to retry. The relaxable rules are `forbidParallelFifths`, `forbidParallelOctaves`, `forbidHiddenFifths`, `forbidHiddenOctaves`, `forbidVoiceOverlap`, `forbidVoiceCrossing`, `forbidIncompletePossibilities`, `resolveDominantSeventhProperly`, `resolveDiminishedSeventhProperly`, and `resolveAugmentedSixthProperly`.

The result is a solution, not a judgement: it is the first voicing that breaks no rule. Spacing, doubling, and which line carries the tune are still the musician's call.

### `realize_ornament`

Write out an ornament as the notes it stands for. The plugin cannot attach an ornament _symbol_ to a note, but it can write the notes a trill or a turn means.

| Parameter     | Type  | Default    | Description                                                                  |
| ------------- | ----- | ---------- | ---------------------------------------------------------------------------- |
| `ornament`    | `str` | (required) | `"trill"`, `"mordent"`, `"inverted_mordent"`, `"turn"`, or `"inverted_turn"` |
| `note`        | `str` | (required) | The ornamented note, octave required (`"C5"`)                                |
| `key`         | `str` | (required) | The key deciding the auxiliary notes (`"E-"`, `"c"`)                         |
| `numerator`   | `int` | `1`        | Duration numerator, as a fraction of a whole note                            |
| `denominator` | `int` | `4`        | Duration denominator (4 = quarter, 8 = eighth)                               |

The auxiliary notes follow the key, so the note below C in E-flat is a B-flat, not a B. The written-out run always sums to exactly the duration of the note it replaces, so writing it never shifts the rest of the bar. The reply's `entries_for_add_live_notes` can be written straight in place of the plain note, at its beat and in its voice.
