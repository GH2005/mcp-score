# MuseScore plugin setup

> How-to guide -- install and configure the mcp-score MuseScore plugin for live manipulation.

## Overview

The MuseScore plugin runs inside MuseScore 4 and opens a WebSocket server on `localhost:18765`. The mcp-score Python server connects to this WebSocket to read from and write to the active score.

The plugin is only needed for **manipulation** and **analysis** tools (reading passages, arranging, transposing, etc.). **Generation** tools work without it -- they produce MusicXML files that MuseScore can open directly.

Plugin 0.3.0 widens the write vocabulary: `addNote` gained `addToChord` and `tpc` (explicit spelling), `goToStaff` gained `voice`, and `addRest` and `setPitches` are new. The wire `transpose` command was removed -- transposition now happens server-side with music21 and arrives as `setPitches` edits. See [agent-playbook.md](agent-playbook.md) for the **verified support matrix** and correct usage pattern of every command -- read it before driving the bridge.

The plugin holds no music theory. It stores pitches and spellings that the Python server computes with music21; note names exist only server-side.

## Prerequisites

- MuseScore 4 (4.0 or later). The plugin uses MuseScore's native
  `api.websocketserver`; the QtWebSockets QML module is NOT available in
  MuseScore 4's plugin runtime.

## Installation

The easiest way is the installer, which copies the plugin to the right
place on every OS:

```bash
mcp-score install-plugin
```

To install manually instead:

1. Locate your MuseScore plugins directory (MuseScore 4 uses the
   Documents folder on every OS):
   - **macOS / Linux / Windows:** `~/Documents/MuseScore4/Plugins/`

2. Copy the plugin file:

   ```bash
   cp src/mcp_score/musescore/mcp-score-bridge.qml ~/Documents/MuseScore4/Plugins/mcp-score-bridge.qml
   ```

3. In MuseScore, go to **Plugins > Plugin Manager** and enable "MCP Score Bridge"

4. Run the plugin: **Plugins > MCP Score Bridge**

After replacing the plugin file you must restart MuseScore and run the
plugin again for the new version to take effect. Verify the running
version with the `getScore` command: its reply carries `pluginVersion`.

The plugin starts a WebSocket server on port 18765. It runs as a dock plugin (invisible) so it stays active as long as MuseScore is open. The mcp-score Python server connects automatically when you use manipulation or analysis tools.

## Verifying the connection

After enabling the plugin, you can verify it is running by checking the MuseScore console (View > Console in some builds) for the message:

```
[mcp-score] Bridge plugin started -- WebSocket server on port 18765
```

You can also test the connection with any WebSocket client:

```bash
# Using websocat (install with: cargo install websocat)
echo '{"command": "ping"}' | websocat ws://localhost:18765

# Expected response: {"result":"pong"}
```

## Protocol

The plugin accepts JSON messages over WebSocket. Each message must have a `command` field and optionally `params` and `id` fields. Responses have either a `result` field (on success) or an `error` field (on failure), plus the request's `id` echoed back when one was sent (plugin 0.4.8+). The Python bridge tags every request with an `id`, so a reply that arrives after its request timed out is discarded rather than mistaken for the answer to the next request.

> **Never disconnect while a reply is owed.** If the plugin answers a client that has already disconnected, MuseScore Studio 4.7.7 fails an assertion in its WebSocket server (`WebSocketServerApi::send`, `it != m_clients.end()`) and the whole application exits, losing unsaved work. A command can be held up for minutes, for example behind a modal error dialog, so a client must wait out every reply. Library keepalive pings don't help either: a blocked plugin can't answer them, and the client library then closes the socket itself. `MuseScoreBridge` turns keepalive off, keeps the socket open on a timeout, and never re-sends a timed-out command.

### Request format

```json
{
    "command": "commandName",
    "params": { ... },
    "id": 42
}
```

### Response format (success)

```json
{
    "result": { ... }
}
```

### Response format (error)

```json
{
  "error": "Description of what went wrong"
}
```

## Available commands

### Score information

| Command         | Params | Description                                                       |
| --------------- | ------ | ----------------------------------------------------------------- |
| `ping`          | none   | Health check. Returns `"pong"`.                                   |
| `getScore`      | none   | Score metadata: title, parts, measure count, key/time signatures. |
| `getCursorInfo` | none   | Current cursor position: measure, staff, beat, element info.      |

### Navigation

| Command       | Params                      | Description                                                                            |
| ------------- | --------------------------- | -------------------------------------------------------------------------------------- |
| `goToMeasure` | `{measure: int}`            | Move cursor to measure (1-indexed).                                                    |
| `goToStaff`   | `{staff: int, voice?: 0-3}` | Move cursor to staff (0-indexed) and optionally a voice. Both persist across commands. |

### Writing notes and rests

| Command   | Params                                                             | Description                                                                                                                                                                                                                                                                                |
| --------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `addNote` | `{pitch, tpc?, addToChord?, duration?, advanceCursorAfterAction?}` | Add a note at cursor. Pitch is MIDI (60 = middle C); `tpc` is the spelling (-1..33) and should always be sent. `addToChord: true` stacks onto the previous note. Duration defaults to 1/4. The reply's `measure` is the bar written to; `cursorMeasure` is the bar the cursor moved on to. |
| `addRest` | `{duration?, advanceCursorAfterAction?}`                           | Add a rest at cursor. Same `measure`/`cursorMeasure` reply as `addNote`.                                                                                                                                                                                                                   |

### Rewriting pitches

| Command      | Params                                                    | Description                                                                                                                                                                                                               |
| ------------ | --------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `setPitches` | `{staff, voice?, startMeasure, endMeasure, edits: [...]}` | Rewrite pitch and spelling over a range. Each edit is `{oldPitch, newPitch, newTpc}` and applies positionally (tick order, then ascending pitch within a chord). Every `oldPitch` is verified before anything is written. |

`newTpc` is required alongside `newPitch`: MuseScore exports a note's spelling, not its MIDI number, so changing one without the other leaves a note that still exports as the old pitch.

### Score markings

| Command            | Params                      | Description                                      |
| ------------------ | --------------------------- | ------------------------------------------------ |
| `addRehearsalMark` | `{text: string}`            | Add rehearsal mark (e.g. "A", "B").              |
| `setBarline`       | `{type: string}`            | Set barline type. See barline types below.       |
| `setKeySignature`  | `{fifths: int}`             | Set key signature (-7 to 7 on circle of fifths). |
| `setTimeSignature` | `{numerator, denominator}`  | Set time signature (e.g. 4/4, 3/4, 6/8).         |
| `setTempo`         | `{bpm: int, text?: string}` | Set tempo marking. Optional text override.       |
| `addChordSymbol`   | `{text: string}`            | Add chord symbol (e.g. "Cmaj7", "Dm7b5").        |
| `addDynamic`       | `{type: string}`            | Add dynamic marking. See dynamic types below.    |

### Score structure

| Command          | Params         | Description                                    |
| ---------------- | -------------- | ---------------------------------------------- |
| `appendMeasures` | `{count: int}` | Append empty measures to the end of the score. |

### Selection

| Command                | Params                                             | Description                                                                                                        |
| ---------------------- | -------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| `selectCurrentMeasure` | none                                               | Select all elements in the measure at the cursor. (Unreliable in MuseScore 4: the selection stays empty.)          |
| `selectCustomRange`    | `{startMeasure, endMeasure, startStaff, endStaff}` | Select a range. Measures are 1-indexed (inclusive). Staves are 0-indexed (inclusive). (Unreliable in MuseScore 4.) |

Nothing in the bridge depends on a selection. To transpose, use the `transpose_passage` MCP tool, which computes new pitches and spellings with music21 and applies them via `setPitches`.

### Undo

| Command | Params | Description                                                                           |
| ------- | ------ | ------------------------------------------------------------------------------------- |
| `undo`  | none   | Undo the last action. (Broken in MuseScore 4.7.4–4.7.7: reports ok but does nothing.) |

### Batch operations

| Command           | Params                                | Description                                                                                                                                                                                                                                                      |
| ----------------- | ------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `processSequence` | `{sequence: [{action, params}, ...]}` | Execute multiple commands in a single undo group. (Rollback on failure is broken in MuseScore 4.7.4–4.7.7: earlier steps stay applied.) The crashing markings are refused inside a sequence too, unless the step's params carry `__experimental: true` (0.4.7+). |

### Snapshots and diagnostics (added in 0.2.0)

| Command       | Params                            | Description                                                                                                                                                                                                                                             |
| ------------- | --------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `exportScore` | `{path: string, format?: string}` | Write the live in-memory score to an absolute path. Default/recommended format `musicxml`; `mscz` is rejected unless `__experimental: true` (broken in 4.7.4–4.7.7: a 0-byte file and a blocking Retry/Abort error dialog). The ground-truth read path. |
| `newScore`    | `{title?, measures?}`             | Creates a score, but in a window the bridge cannot control (MuseScore 4 limitation) -- avoid.                                                                                                                                                           |
| `apiProbe`    | none                              | Runtime introspection of the plugin API (diagnostic).                                                                                                                                                                                                   |

The marking commands `setBarline`, `addChordSymbol`, and `addDynamic` crash MuseScore Studio 4.7.4–4.7.7 and require `__experimental: true`; `setKeySignature` and `setTempo` insert corrupt elements there. See [agent-playbook.md](agent-playbook.md).

### Barline types

`normal`, `double`, `startRepeat`, `endRepeat`, `endStartRepeat`, `final`, `dashed`, `dotted`, `tick`, `short`

### Dynamic types

`pppp`, `ppp`, `pp`, `p`, `mp`, `mf`, `f`, `ff`, `fff`, `ffff`, `fp`, `sfz`, `sffz`, `sfp`, `rfz`, `fz`

### Key signature fifths values

| Value | Major key | Minor key |
| ----- | --------- | --------- |
| -7    | Cb major  | Ab minor  |
| -6    | Gb major  | Eb minor  |
| -5    | Db major  | Bb minor  |
| -4    | Ab major  | F minor   |
| -3    | Eb major  | C minor   |
| -2    | Bb major  | G minor   |
| -1    | F major   | D minor   |
| 0     | C major   | A minor   |
| 1     | G major   | E minor   |
| 2     | D major   | B minor   |
| 3     | A major   | F# minor  |
| 4     | E major   | C# minor  |
| 5     | B major   | G# minor  |
| 6     | F# major  | D# minor  |
| 7     | C# major  | A# minor  |

## Example: writing a melody

This example uses `processSequence` to write a four-note melody in the first measure:

```json
{
  "command": "processSequence",
  "params": {
    "sequence": [
      { "action": "goToMeasure", "params": { "measure": 1 } },
      { "action": "goToStaff", "params": { "staff": 0 } },
      { "action": "addRehearsalMark", "params": { "text": "A" } },
      {
        "action": "addNote",
        "params": {
          "pitch": 60,
          "duration": { "numerator": 1, "denominator": 4 }
        }
      },
      {
        "action": "addNote",
        "params": {
          "pitch": 62,
          "duration": { "numerator": 1, "denominator": 4 }
        }
      },
      {
        "action": "addNote",
        "params": {
          "pitch": 64,
          "duration": { "numerator": 1, "denominator": 4 }
        }
      },
      {
        "action": "addNote",
        "params": {
          "pitch": 65,
          "duration": { "numerator": 1, "denominator": 4 }
        }
      }
    ]
  }
}
```

## Troubleshooting

### Plugin doesn't appear in Plugin Manager

- Verify the `.qml` file is in the correct directory
- Restart MuseScore after adding the plugin
- Check that the file is named with a `.qml` extension

### WebSocket connection fails

- Ensure the plugin is running (look for the `[mcp-score]` log messages in MuseScore's console)
- Verify no other application is using port 18765: `lsof -i :18765` (macOS/Linux) or `Get-NetTCPConnection -LocalPort 18765` (Windows)
- Check MuseScore's console for error messages

**If nothing is listening at all and the plugin looks fine**, the bind may
have been refused rather than the plugin failing. `api.websocketserver.listen()`
reports no error when the OS refuses the port, so the only symptom is an
absent listener. On Windows, check whether the port fell inside a reserved
block:

```powershell
netsh interface ipv4 show excludedportrange protocol=tcp
```

Hyper-V's NAT stack reserves 100-port blocks, chosen at boot, and anything
below the dynamic-range ceiling (`netsh int ipv4 show dynamicport tcp`) is
eligible. A port inside a reserved block fails to bind while still reading
as free, and the block moves between reboots -- so this presents as the
bridge working for months and then failing with nothing changed. Port 18765
is chosen to sit above the dynamic range for this reason.

### "No score is currently open" errors

- Open a score in MuseScore before sending commands
- The plugin operates on the currently active score (`curScore`)

### Commands seem to have no effect

- Write operations require an open, editable score (not a read-only file)
- Check that the cursor position (measure, staff) is within valid ranges
- Use `getScore` to verify the score state and `getCursorInfo` to check cursor position

### processSequence rolls back unexpectedly

- If any step in the sequence fails, all steps are undone
- Check the `failedAction` and `failedIndex` fields in the error response to identify which step failed
- Fix the failing step and retry the entire sequence
