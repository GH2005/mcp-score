---
name: mcp-score-audit
description: >
  Audit-and-repair campaign for the mcp-score MCP server and the
  mcp-score-bridge MuseScore QML plugin: enumerate every wire command and
  every MCP tool from SOURCE, exercise each one against a live MuseScore,
  fix what is broken, implement what is missing, then refresh the
  musescore-bridge skill so the documented state matches reality again.
  Use when asked to "test every wire command", "test every MCP tool",
  "audit mcp-score", "re-verify the bridge", "the plugin/server is broken
  again", "find feature gaps in mcp-score", "add a new wire command or MCP
  tool", or when resuming a test-and-fix campaign over the plugin or the
  server. The audit also covers the surfaces that are not ours but that
  the workflow depends on: what this MuseScore build's MusicXML importer
  understands, what survives a copy-paste between documents, and what the
  read_passage digest exposes versus a full export. Use when asked to
  "re-verify what survives a paste", "does MuseScore still import X",
  "check notation fidelity", "re-run the notation probe", or after
  "MuseScore updated" -- those facts are pinned to a MuseScore version and
  drift silently.
  Distinct from the musescore-bridge skill: that one records the
  current verified state, this one is the procedure that regenerates it.
  A campaign is not finished when the code works: it is finished when the
  musescore-bridge skill tells the model how AND when to use the feature,
  because the user describes music and never names a skill or a tool.
metadata:
  version: "1.2"
---

# mcp-score audit & repair

A **process** skill. The `musescore-bridge` skill holds the current
verified state — the support matrix and safety rules for the live path,
the routing tables that pick between the live and file paths, and the
import/paste fidelity tables in `authoring-musicxml.md`. This one is the
procedure that regenerates that state after the plugin, the server, or
MuseScore itself has drifted, broken, or grown a gap.

## Rule 0 — the inventory comes from source, never from documentation

Enumerate the surfaces to test by reading
`src/mcp_score/musescore/mcp-score-bridge.qml` and `src/mcp_score/tools/`.
**Do not seed the audit from `agent-playbook.md` or any doc** — those are
lagging artifacts and have been wrong. On 2026-07-22 the playbook was
missing 5 of 22 wire commands and 11 of 23 MCP tools by name, and the gap
was found only by diffing the docs against source with the Phase 5 script
— reading the playbook could never have revealed it. A surface absent
from the docs is exactly the surface most likely to be broken or
unimplemented, so a doc-derived checklist is blind in precisely the wrong
place.

## Phase 1 — Enumerate from source

Run from the repo root. These are verified to work in this environment
(git-bash `grep` here has no `-P`, hence `sed`):

```bash
Q=src/mcp_score/musescore/mcp-score-bridge.qml

# (A) Wire commands — the handleMessage dispatcher. The full command surface.
sed -n 's/.*case "\([A-Za-z]*\)":[[:space:]]*return handle.*/\1/p' $Q | sort -u

# (B) Actions valid INSIDE processSequence — a second, smaller switch.
grep 'case "' $Q | grep -v 'return handle' \
  | sed -n 's/.*case "\([A-Za-z]*\)".*/\1/p' | sort -u

# (C) MCP tools.
grep -h -A3 "@mcp.tool()" src/mcp_score/tools/*.py \
  | sed -n 's/^\(async \)\{0,1\}def \([A-Za-z_]*\).*/\2/p' | sort -u
```

**The QML has two switches, and the asymmetry is a real gap class.**
Commands in (A) but not (B) cannot be used inside `process_live_sequence`.
Compute the difference and decide, per command, whether that is deliberate
or a gap worth filling:

```bash
comm -23 <(sed -n 's/.*case "\([A-Za-z]*\)":[[:space:]]*return handle.*/\1/p' $Q | sort -u) \
         <(grep 'case "' $Q | grep -v 'return handle' \
           | sed -n 's/.*case "\([A-Za-z]*\)".*/\1/p' | sort -u)
```

Record the three lists as the campaign checklist before touching anything.
Counts last re-derived 2026-11-28 against plugin 0.4.8: 26 wire commands,
17 sequence actions, 31 MCP tools (unchanged since 0.4.5). Treat those as a staleness signal, not
as the answer — re-derive them. (They drift fast: the previous figures
here, 23/15/28 at plugin 0.3.0, were wrong on all three by the time
anyone looked.)

**The asymmetry runs through the guards too.** The sequence switch is a
second implementation of each command, so a refusal written in a
top-level `handle…` function does not protect the sequence path. Until
plugin 0.4.7 the crashing markings were refused at the top level and
reached the crash straight through a raw `processSequence`; only the
Python tool's deny-list stood in front of them. `tests/test_plugin_contract.py`
now pins this statically — extend it when a new guard appears.

**Musical logic belongs in Python, not QML.** The plugin is deliberately
theory-free: it stores pitches and spellings (tpc integers) that
`mcp_score.theory` computes with music21. If an audit finds the QML
deciding what a note should be _called_, or what a figure means, that is
a defect to move server-side, not a feature to extend.

## Phase 2 — Stand up the rig

1. MuseScore running with the plugin dock launched (**Plugins →
   mcp-score-bridge**). The dock must be relaunched after every MuseScore
   restart, or nothing listens on `ws://localhost:18765`.
2. Confirm the _running_ plugin is the one on disk: `getScore` →
   `pluginVersion`. A stale dock silently invalidates every result.
3. Use a **disposable score**, never the user's real work. The live suite
   refuses unless the title contains `untitled`, `scratch`, or `mcp`
   (override: `MCP_SCORE_LIVE_ANY_SCORE=1`). Apply the same discipline to
   manual testing — several commands can crash MuseScore and take all
   unsaved work with them.
4. Know the restart matrix before you edit:
   - **`.qml` change** → **ask the user to restart MuseScore** and
     relaunch the dock. You cannot do this yourself; say so explicitly and
     wait. Re-confirm via `pluginVersion`.
   - **Python change** → restart the MCP client (Claude Code) for tool
     changes; the live suite picks up source directly via
     `uv run --project`, no restart.

## Phase 3 — Exercise every surface

Work the Phase 1 checklist item by item. For each:

- **Verify by export, not by reply.** A reply is not evidence. Snapshot
  and inspect the MusicXML. (The `musescore-bridge` skill's ground-truth
  doctrine covers the mechanics; follow it rather than re-deriving it.)
- Test the wire command _and_ its MCP wrapper — they fail independently
  (a working command with a broken/absent tool is a gap, and vice versa).
- Where the command is also a sequence action, test it inside
  `process_live_sequence` too; the sequence path has its own handler code.
- Anything already known-fatal (crashes or corrupts) stays behind its
  guard. Only probe it on a disposable, **already-saved** score with the
  user's explicit go-ahead, and warn them a crash is the likely outcome.
  Batch these probes just before a restart you need anyway (e.g. after a
  QML edit) — a crash then costs nothing extra.
- **A probe that can block must outlive the block.** A command held up
  by a modal dialog (`mscz` export raises one) replies only after a human
  dismisses it, and if the client has gone by then MuseScore 4.7.7 exits
  on an assertion in `WebSocketServerApi::send`. A throwaway script that
  times out and exits closes its socket on the way out, whatever the
  bridge's own safeguards are. Run such a probe in the background with no
  overall time limit, tell the user to dismiss the dialog, and wait for
  the reply. While a dialog is up, other commands may be served or may queue
  behind it (both observed on 4.7.7), and a second blocking probe can stack
  a second dialog.
- **Probe the guarded wire path too**, not only the tool: every input a
  tool validates in Python is unguarded on the wire (an out-of-range
  measure used to make `add_live_rehearsal_mark` write into whatever bar
  the cursor was in and report success, because the tool ignored the
  refused `goToMeasure` reply).

Classify each surface: **works** / **broken** (record the exact failure
mode and how it presents) / **missing**. That classification is the input
to Phase 5 — capture it as you go, not from memory afterwards.

## Phase 3b — Re-verify the environment surfaces

Not our code, but the workflow rests on them, and they move when MuseScore
updates rather than when we commit. This phase regenerates them. Import
fidelity and paste survival are recorded in
`musescore-bridge/authoring-musicxml.md`; digest coverage is recorded in
the reading routing table in `musescore-bridge/SKILL.md`, because it
decides which read route to take.
Include this phase whenever MuseScore's version has changed since the
banner date, and whenever the campaign was triggered by a notation or
paste question.

```bash
S=.claude/skills
V="$S/musescore-bridge/scripts/verify_fragment.py"

# (A) Import fidelity — ~46 constructs, one cluster per bar.
uv run python $S/mcp-score-audit/scripts/notation_probe.py /tmp/probe.musicxml
uv run python "$V" /tmp/probe.musicxml       # structure + import + round-trip diff

# (B) Paste survival — needs a human: they paste it, then you audit.
uv run python $S/mcp-score-audit/scripts/paste_probe.py /tmp/paste.musicxml
# ... user appends measures and pastes at bar N, then:
#   export_live_score -> /tmp/after.musicxml
uv run python "$V" /tmp/paste.musicxml --against /tmp/after.musicxml --from-measure N
```

- **(A) is fully automatic** — `verify_fragment.py` shells out to
  MuseScore's own converter, so no human and no open score is needed.
  Exit 0 plus a clean round-trip diff means the importer still behaves.
- **(B) needs the user** to press Ctrl+V; there is no plugin API for
  paste. Ask, then audit what landed. Set the target bar's meter to the
  fragment's opening meter first (`set_live_time_signature`); paste into a
  fresh score, because the live suite leaves a corrupt `fifths=-8` key
  signature behind that respells everything after it. The survival split to expect:
  note- and staff-attached markings survive; measure- and system-level
  ones (key, meter, repeats, voltas, barline styles, rehearsal marks,
  tempo marks, dashed lines) do not.
- **(C) digest coverage** — read one feature-rich bar of the probe with
  `read_passage` and compare against the same bar in a full
  `export_live_score`. Record what the digest exposes and what it hides.
  Watch specifically for the fabricated tempo `text` (music21 names a
  tempo from its number, so _Andante_ reports as "maestoso"); if a server
  change fixes that, the note in `SKILL.md` must go.

A regression here is not a bug to fix in our code — it is a fact to
re-record, and possibly a routing rule to change.

## Phase 4 — Fix or implement

End-to-end path for a command:

1. **QML** — add/repair the `case` in `handleMessage` plus its `handle…`
   function: validate params first, wrap mutations in
   `startCmd`/`try`/`finally` `endCmd`. Add it to the `processSequence`
   switch too if it should be sequenceable.
2. **Bridge** — convenience method in `src/mcp_score/bridge/musescore.py`.
3. **Tool** — `@mcp.tool()` in `src/mcp_score/tools/`, guarded with
   `connected_bridge()` / `check_measure` / `_require_musescore`.
4. **Tests** — mocked (runs in CI) **and** live (delta-scoped MusicXML
   diff, so a dirty score cannot cause a false pass or failure).
5. **Bump the plugin `version`** in the QML whenever the QML changes —
   that is what makes `pluginVersion` a usable staleness check.
6. **Make it reachable** — a working, tested, undocumented-as-a-habit
   feature is one nobody will ever invoke. Phase 5 step 2 is where this
   is done and checked; do not treat the implementation as complete
   before it.

For a defect that is MuseScore's rather than ours, do not paper over it:
guard the call, make the tool refuse with an explanation, and record the
failure mode. An honest refusal beats a silent corruption.

## Phase 5 — Refresh the skills (do not skip)

The campaign is not done when the code works; it is done when the
documented state matches reality.

1. Update the `musescore-bridge` skill's `agent-playbook.md`: move rows
   between the works/broken tables, add new surfaces, and update the
   banner's **verification date** and **plugin version**.

   If Phase 3b ran, update `authoring-musicxml.md` too — its survival
   tables, its downgrade list, and its banner's **verification date and
   MuseScore version**. That file makes version-pinned claims about
   software we do not control, so a stale date there is a stronger
   warning than a stale date in the playbook. If a route changed hands
   (something the bridge could not write becoming writable, or vice
   versa), the routing tables in `SKILL.md` change with it — that is the
   part that decides behaviour.

2. **Make the feature reachable without anyone asking for it.** This is
   the step most easily mistaken for done.

   **The user never names the skill, and never asks for a feature by
   name.** They describe music — _"add an inner voice through bar 12"_,
   _"reharmonize the turnaround"_ — and expect the right tool to be
   reached for. A capability that is documented but not reachable does
   not exist in practice: the support matrix records that a surface
   _exists_, which is a different claim from knowing _when to use it_.

   So for every capability you added or changed, do all three. Treat them
   as part of the change, not as follow-up work:

   - **Trigger** — does `SKILL.md`'s `description` fire on the phrasings
     a musician would actually type for this feature, naming no tool, no
     file and no application? Add them. Write _"add an inner voice"_, not
     _"call add_live_notes with voice=1"_.
   - **Habit** — add a row to the habits table in `SKILL.md` saying at
     _which moment_ to reach for it, and what it replaces. If you cannot
     name the moment that should trigger it, the feature is not finished.
   - **Limit** — record what it does **not** decide, so a later session
     does not over-trust it (e.g. `realize_harmony` gives pitch content,
     never a voicing).

   > Example: `add_live_notes` gaining a `voice` argument is not finished
   > when the matrix says "voice 0-3". It is finished when the description
   > fires on _"give the left hand its own line"_ and the habits table
   > says to use `voice=1` rather than stacking a chord into voice 0.

3. Update the safety rules in `SKILL.md` only if a safety-relevant fact
   changed — the seven numbered rules for the live path, and F1–F4 for
   the file path. Keep the numbering stable: the playbook and this skill
   both cite rules by number. Keep them a subset — the playbook stays the
   single source of truth for the live path,
   `authoring-musicxml.md` for the file path; do not let them drift into
   rival lists. The same applies to the habits table: it is the
   imperative short form of the playbook's composing loop, not a second
   opinion.

4. **Prove coverage** — mechanically, in three checks. The playbook check
   is what would have caught the 2026-07-22 gap; the `SKILL.md` check is
   what catches a tool that is documented but unreachable, because
   `SKILL.md` is what loads when the skill fires and the playbook is only
   read if something already sent you there; the script check is what
   catches the file path going dark without any test failing.

```bash
PB=.claude/skills/musescore-bridge/agent-playbook.md
SK=.claude/skills/musescore-bridge/SKILL.md
Q=src/mcp_score/musescore/mcp-score-bridge.qml

TOOLS=$(grep -h -A3 "@mcp.tool()" src/mcp_score/tools/*.py \
  | sed -n 's/^\(async \)\{0,1\}def \([A-Za-z_]*\).*/\2/p' | sort -u)

# Every wire command and every MCP tool is named in the playbook.
{ sed -n 's/.*case "\([A-Za-z]*\)":[[:space:]]*return handle.*/\1/p' $Q
  echo "$TOOLS"
} | sort -u | while read -r n; do
  grep -q "\b$n\b" "$PB" || echo "MISSING FROM PLAYBOOK: $n"
done

# Every MCP tool is also named in SKILL.md, which is the part the model
# actually sees when the skill triggers.
echo "$TOOLS" | while read -r n; do
  grep -q "\b$n\b" "$SK" || echo "UNREACHABLE (not in SKILL.md): $n"
done

# The file path is only reachable if its scripts still run. A silently
# broken builder disables the whole notation route without any test failing.
uv run python .claude/skills/mcp-score-audit/scripts/notation_probe.py /tmp/_smoke.musicxml \
  && uv run python .claude/skills/musescore-bridge/scripts/verify_fragment.py /tmp/_smoke.musicxml \
  || echo "BROKEN: MusicXML authoring scripts"
```

The two name checks passing only proves the names are present, and the
script check only proves the builder still runs. None of them proves the
skill will _fire_. Read the description back and ask honestly: _if the
user said nothing but a musical instruction, would this fire, and would I
know which route and which tool to reach for?_ If not, the campaign is
not finished.

5. Format and test:

```bash
uv run --with "nodejs-bin[cmd]" python -m nodejs.npx --yes prettier@3 --write <changed .md files>
uv run pytest -q                      # CI set; excludes live
uv run pytest -m live tests/live -q   # needs MuseScore + dock
```

## Environment notes

- `npx`/`node` are not on PATH; the `nodejs-bin` PyPI wrapper above is how
  prettier runs here.
- A bare `python` is the Microsoft Store stub. Use `uv run python` or
  `.venv/Scripts/python.exe`.
- `uv sync` fails while an MCP client is running (`mcp-score.exe` is
  locked). Use `uv lock` plus `uv pip install <pkg>`, and `uv run
--no-sync` for tests.
- The pre-push hook runs bare `pytest` and `pyright`: activate the venv
  (`.venv\Scripts\Activate.ps1`) or prepend `.venv/Scripts` to PATH, and
  never bypass the hook with `--no-verify`.
- `gh` is installed and authenticated as GH2005, with the default repo
  pinned to `GH2005/mcp-score`. **All PRs stay inside that fork** — never
  target the upstream author's repository.
- Shell working directory can reset between turns — use absolute paths or
  `cd` into the repo in each call.
