# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

### Added

- Score generation via Claude Code skill (music21 -> MusicXML)
- MCP server with 31 tools for live score manipulation (MuseScore, Dorico, Sibelius)
- Multi-bridge architecture: MuseScore QML plugin, Dorico Remote Control, Sibelius Connect
- MuseScore 4 QML plugin with WebSocket bridge (26 commands, native api.websocketserver transport)
- CLI install commands: `mcp-score install-skill`, `mcp-score install-plugin`
- Comprehensive test suite (388 tests: 282 mocked + 106 live against a running MuseScore)
- Full documentation (architecture, reference, getting-started)
- GitHub security: CodeQL scanning, branch protection
- Score metadata: subtitle (movementName), arranger (Contributor), copyright support
- Prompt request PR workflow in CONTRIBUTING.md
- Ground-truth read path: `export_live_score` tool + plugin `exportScore` command snapshot the live score to MusicXML, parsed via `src/mcp_score/musicxml.py` (music21)
- Composition tools: `add_live_notes`, `process_live_sequence`, `set_live_time_signature`, `append_live_measures`
- Live test suite (`tests/live/`, `pytest -m live`) verifying every tool and wire command against a running MuseScore by diffing MusicXML snapshots
- Plugin `apiProbe` diagnostic command and `pluginVersion` reporting in `getScore`
- Agent playbook (`docs/agent-playbook.md`): verified MuseScore support matrix and usage patterns
- `mcp_score.theory`: music21-backed spelling, harmonic realization, transposition planning, and passage analysis
- `realize_harmony` tool: roman numeral or chord symbol to correctly spelled pitches (needs no score connection)
- `analyze_passage` tool: advisory report on a live passage -- detected key, roman-numeral harmony, voice-leading observations (parallel/hidden fifths and octaves, voice crossing), per-staff ambitus. Never edits, never blocks
- Plugin 0.3.0 write vocabulary: `addNote` gained `addToChord` and `tpc` (explicit enharmonic spelling), `goToStaff` gained `voice`, plus new `addRest` and `setPitches` commands
- `add_live_notes` accepts spelled note names, chords, rests, and a voice argument
- `voice_progression` tool: a chord progression voiced into independent parts by music21's figured-bass solver, which searches the voicings that satisfy the classical voice-leading rules. Returns the first rule-satisfying solution deterministically, with the solution count, entries shaped for one staff or split across a grand staff, and -- when nothing satisfies the rules -- the rules that would unblock it (needs no score connection)
- `transform_passage` tool: `invert` (diatonic mirror around an axis note, re-pitching in place), `retrograde` (pitches and rhythm reversed), and `sequence` (the motif repeated into the following measures, each copy shifted by scale steps). Retrograde and sequence rewrite the passage note by note and refuse anything the wire cannot reproduce -- ties, tuplets, grace notes, a meter change, or a voice that does not fill every bar
- `realize_ornament` tool: writes out a trill, mordent, inverted mordent, turn, or inverted turn as the notes it stands for, key-aware and summing to exactly the duration of the note it replaces (needs no score connection)
- `transpose_passage` gained diatonic motion: `degrees` plus `key` moves a passage by scale steps and keeps it in the key (`degrees=2` is "up a third"), reporting every chromatic note it pulled onto the scale. `semitones` remains the chromatic path; exactly one of the two is required
- `realize_harmony` reports `metadata`: root, bass, inversion, quality, and the key a secondary function tonicizes
- Snapshots record a note's tie type, so the transformations that re-enter music can refuse a tied passage instead of re-attacking the far side of the tie
- Clef support (plugin 0.4.5): `getClefs`, `setClef` and `removeClef` wire commands with `get_live_clefs` and `set_live_clef` tools. `getClefs` reports every clef with its measure, tick, whether it sits at a measure start, and whether MuseScore generated it, hiding the courtesy clefs restated at each system start. `setClef` writes any of eight named clefs at a measure start or mid-measure, and replaces a clef already at that position rather than stacking
- Clefs surface in the existing reads: `getScore` carries `clefCount` and `midMeasureClefs`, `getCursorInfo` carries the clef governing the cursor, and each measure's `clef` in a snapshot is now a list of `{sign, offset}` -- the offset being what distinguishes a mid-measure clef change from a normal staff clef

### Changed

- music21 upgraded to v10.5
- Transposition moved out of the plugin: `transpose_passage` now reads a snapshot, computes each new pitch **and its spelling** with music21, and applies verified positional edits via `setPitches`. It transposes every voice, not just voice 0
- The wire `transpose` command and the plugin's hand-rolled tonal-pitch-class tables were removed -- the plugin holds no music theory
- Element descriptions report raw `(pitch, tpc)`; note names are rendered server-side
- Plugin transport ported to MuseScore's native `api.websocketserver` (the QtWebSockets QML module does not exist in MuseScore 4's plugin runtime)
- `read_passage`/`get_measure_content` rewritten onto the export-based ground-truth path for MuseScore (the cursor walk saw at most the first element of a measure)
- Plugin tracks the intra-measure cursor position so consecutive `addNote` commands accumulate instead of overwriting
- Plugin version bumped to 0.4.8
- **Bridge WebSocket port moved from 8765 to 18765.** 8765 sat below Windows' dynamic-port ceiling, where Hyper-V's NAT stack (`hns`/`winnat`) reserves 100-port blocks chosen at boot. A reserved `8671-8770` block swallowed it and the bridge stopped connecting with no change on either side. The failure is invisible from both ends: `api.websocketserver.listen()` returns normally when the OS refuses the bind, and the port then reads as _free_ rather than taken, so a healthy-looking plugin serves nothing. 18765 sits above the dynamic range, out of reach of both the reservations and transient ephemeral use. The live suite now derives its port from `DEFAULT_PORT` rather than restating the literal
- Re-audited against MuseScore Studio 4.7.7 (2026-11-28). Every recorded defect still reproduces (crashing markings, corrupt key/tempo inserts, no-op undo, undeletable clefs, `newScore`, `mscz`), import fidelity and paste survival are unchanged, and the version pins in messages and docs now read 4.7.4-4.7.7
- Wire requests may carry an `id`, which the plugin echoes back (0.4.8); `MuseScoreBridge` tags every request with one and discards late replies to timed-out requests instead of reading them as the next answer
- `addNote`/`addRest` replies carry `cursorMeasure` (where the cursor moved) alongside `measure`, which now names the bar actually written to
- The plugin's `mscz` refusal accepts `__experimental: true`, so a new MuseScore build can be re-checked without editing the plugin

### Fixed

- Docs: `docs/reference.md` and `docs/architecture.md` now cover all 31 tools. `get_live_clefs`, `set_live_clef`, `remove_live_clefs`, `transform_passage`, `voice_progression` and `realize_ornament` had no section, `transpose_passage` lacked its diatonic `degrees`/`key` parameters, and the stated totals (25 and 23) were stale. Tools are now grouped by defining module, with a new Composition category, and `tests/test_docs_contract.py` derives the tool list from source so an undocumented tool or a wrong count fails CI
- **A command that outlived the bridge's 30 s timeout could kill MuseScore.** On timeout `MuseScoreBridge` closed the socket, reconnected and re-sent the command. When the original finally finished -- typically after a human dismissed a modal dialog -- the plugin replied to the vanished client and MuseScore 4.7.7 exited on an assertion in `WebSocketServerApi::send`, losing unsaved work; a mutating command was also applied twice. The bridge now keeps the socket on a timeout and never re-sends, disables the `websockets` keepalive (a blocked plugin cannot answer protocol pings, so the library itself hung up at ~40 s), serializes requests behind a lock, and on `disconnect()` waits for owed replies and otherwise leaves the socket open
- The crashing markings (`setBarline`, `addChordSymbol`, `addDynamic`) are now refused inside the plugin's `processSequence` switch as well. Only the top-level handlers carried the guard, so a raw wire sequence reached the crash; `tests/test_plugin_contract.py` pins the guard statically
- `add_live_rehearsal_mark` and `set_live_clef` refuse an out-of-range measure or staff. They ignored the refused navigation reply and wrote into whatever bar the cursor was in, reporting success (a request for bar 9999 landed in bar 116)
- `process_live_sequence`'s description listed a `transpose` action the plugin does not have and advertised the refused `setKeySignature`/`setTempo`, while omitting `addRest` and `setClef`
- `verify_fragment.py --against` read the target to the end of the score, so the target's own meter at the paste bar and its final barline counted as survivors -- a lost time signature reported "OK". It now reads only the bars the paste fills and ignores opening attributes on both sides

- Transposition off the end of the MIDI range is refused instead of silently landing octaves away. music21's `Pitch.midi` folds an out-of-range pitch back inside 0-127, so the existing range guard could never fire: transposing a top-of-range note up an octave wrote it an octave _down_. Range checks now read pitch space directly
- Voices are now labelled by containment rather than by a context search, which previously reported a neighbouring measure's voice for any measure with no explicit voices -- mislabelling reads and misrouting transposition edits
- Voice numbers map correctly for multi-staff parts (MusicXML numbers voices across a part, 1-4 for the upper staff and 5-8 for the lower; MuseScore numbers 0-3 per staff)
- Consecutive `addNote` steps inside `processSequence` no longer overwrite each other (shared cursor threading)
- `getScore` parts report staff ranges again (derived from `startTrack`/`endTrack`; the MuseScore 3 staff properties are undefined in MuseScore 4)
- `getCursorInfo` beat computation (via `measure.timesigActual`)
- Docs: the MuseScore plugins directory is `~/Documents/MuseScore4/Plugins` on every OS (previously claimed `%APPDATA%` on Windows)
- Docs: the playbook no longer suggests a rendered PNG as a general "visual check" of a snapshot. A blind test scored 40% on pitch read from a render (all fifteen errors displaced upward by one or two diatonic steps) against 100% for parsing the same file, so a render is now documented as answering layout and density only. Recorded as a gotcha, with the general rule it illustrates: trust a fact that is named (MusicXML, MIDI), never one recovered from position

### Security

- Commands that crash MuseScore Studio 4.7.4 outright (`setBarline`, `addChordSymbol`, `addDynamic`) are gated behind an explicit `__experimental` flag and refused by the MCP tools
- Commands that silently corrupt the score in MuseScore Studio 4.7.4 (`setKeySignature`, `setTempo`) are guarded with explanatory errors
- `exportScore` rejects the `mscz` format (writes a 0-byte file and blocks MuseScore with a modal dialog in 4.7.4)
- `removeClef` is refused: MuseScore Studio 4.7.4 exposes no element-removal call and `selection.select()` returns false for a Clef, so no deletion route exists. The tool explains the two that do work (overwrite via `set_live_clef`, or delete by hand) rather than reporting a removal that did not happen

- Skill now asks user for missing metadata (title, composer, arranger, subtitle, copyright) instead of silently using defaults
- Chord repetition intervals are context-aware: divides phrase length evenly instead of fixed "every 4 bars"
- Skill documents volta brackets (1st/2nd endings) via `spanner.RepeatBracket`
- Skill documents MuseScore subtitle/arranger display limitation (known issue, data is in MusicXML)
- Dependabot: bumped setup-uv 7.3.0→7.3.1, upload-artifact 4→7, download-artifact 4→8
