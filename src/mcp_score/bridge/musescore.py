"""WebSocket client for the MuseScore plugin bridge."""

from __future__ import annotations

import asyncio
import contextlib
import itertools
import json
import logging
import time
from typing import TYPE_CHECKING, Any

import websockets

from mcp_score.bridge.base import ScoreBridge

if TYPE_CHECKING:
    from websockets.asyncio.client import ClientConnection

__all__ = ["DEFAULT_PORT", "MuseScoreBridge"]

logger = logging.getLogger(__name__)

#: Default WebSocket port for the MuseScore QML plugin.
#:
#: Deliberately above 15000. Windows hands out ports below its dynamic-range
#: ceiling and lets Hyper-V's NAT stack reserve 100-port blocks inside it; a
#: bind into a reserved block fails with access-denied while the port still
#: reads as empty, and the plugin's ``listen()`` reports no error. The old
#: 8765 was swallowed exactly that way. Keep this in step with ``serverPort``
#: in ``mcp-score-bridge.qml``.
DEFAULT_PORT = 18765


class MuseScoreBridge(ScoreBridge):
    """WebSocket client for communicating with the MuseScore QML plugin.

    The QML plugin runs inside MuseScore and exposes a WebSocket server.
    This client sends commands and receives responses.
    """

    #: Timeout in seconds for receiving a response from MuseScore.
    RECV_TIMEOUT: float = 30.0

    def __init__(self, host: str = "localhost", port: int = DEFAULT_PORT) -> None:
        self.host = host
        self.port = port
        self._connection: ClientConnection | None = None
        self._request_ids = itertools.count(1)
        # One request in flight per socket: replies carry no routing beyond
        # the echoed id, and websockets forbids concurrent recv() calls.
        self._lock = asyncio.Lock()
        #: Requests that timed out and whose reply is still to come. While
        #: any are outstanding the socket must not be closed (see
        #: ``_send_locked``).
        self._late: set[int] = set()
        #: Sockets abandoned with replies still owed. Holding a reference
        #: keeps them open; closing them would crash MuseScore.
        self._orphans: list[ClientConnection] = []

    @property
    def application_name(self) -> str:
        """Human-readable application name."""
        return "MuseScore"

    @property
    def uri(self) -> str:
        """WebSocket URI."""
        return f"ws://{self.host}:{self.port}"

    async def connect(self) -> bool:
        """Connect to the MuseScore WebSocket server.

        Returns:
            True if connected successfully, False otherwise.
        """
        try:
            # No protocol keepalive: a plugin blocked behind a modal dialog
            # cannot answer WebSocket pings, so the library would hang up
            # mid-command -- the one thing that must not happen here (see
            # _send_locked). Liveness is checked with the "ping" command.
            self._connection = await websockets.connect(self.uri, ping_interval=None)
            logger.info("Connected to MuseScore at %s", self.uri)
            return True
        except (OSError, websockets.exceptions.WebSocketException) as exception:
            logger.error(
                "Failed to connect to MuseScore at %s: %s", self.uri, exception
            )
            self._connection = None
            return False

    async def disconnect(self) -> None:
        """Close the WebSocket connection.

        If a timed-out request's reply is still owed, wait for it first;
        if it never comes, abandon the socket open rather than close it --
        MuseScore crashes when the plugin replies to a closed client.
        """
        async with self._lock:
            connection = self._connection
            if connection is None:
                return
            self._connection = None
            if self._late and not await self._drain_late(connection):
                logger.warning(
                    "Leaving the MuseScore socket open: replies to requests "
                    "%s are still owed, and closing it would crash MuseScore",
                    sorted(self._late),
                )
                self._orphans.append(connection)
                self._late.clear()
                return
            with contextlib.suppress(websockets.exceptions.WebSocketException, OSError):
                await connection.close()
            logger.info("Disconnected from MuseScore")

    async def _drain_late(self, connection: ClientConnection) -> bool:
        """Read and discard owed late replies; True once none are owed."""
        deadline = time.monotonic() + self.RECV_TIMEOUT
        while self._late:
            try:
                raw = await asyncio.wait_for(
                    connection.recv(), timeout=max(0.0, deadline - time.monotonic())
                )
            except TimeoutError:
                return False
            except websockets.exceptions.ConnectionClosed:
                self._late.clear()
                return True
            with contextlib.suppress(json.JSONDecodeError, TypeError, AttributeError):
                self._late.discard(json.loads(raw).get("id"))
        return True

    async def _send_raw(
        self, command_json: str, request_id: int | None = None
    ) -> dict[str, Any]:
        """Send a raw JSON command string over the active connection.

        With *request_id*, replies echoing a different id are late answers
        to an earlier request that timed out; they are discarded and the
        wait continues. A reply with no id (a plugin older than 0.4.8) is
        accepted as the answer.

        Raises:
            TimeoutError: no matching reply within ``RECV_TIMEOUT``.
        """
        connection = self._connection
        if connection is None:
            return {"error": "No active connection"}

        await connection.send(command_json)
        deadline = time.monotonic() + self.RECV_TIMEOUT
        while True:
            response_raw = await asyncio.wait_for(
                connection.recv(), timeout=max(0.0, deadline - time.monotonic())
            )
            if not isinstance(response_raw, str):
                return {"error": "Received non-text response from MuseScore"}
            logger.debug("Received: %s", response_raw)
            try:
                result: dict[str, Any] = json.loads(response_raw)
            except json.JSONDecodeError as exception:
                return {"error": f"Invalid JSON from MuseScore: {exception}"}
            if not isinstance(result, dict):  # pyright: ignore[reportUnnecessaryIsInstance]
                return {"error": "Received non-object JSON from MuseScore"}
            reply_id = result.pop("id", None)
            if (
                request_id is not None
                and reply_id is not None
                and reply_id != request_id
            ):
                logger.warning("Discarding late reply to request %s", reply_id)
                self._late.discard(reply_id)
                continue
            return result

    async def send_command(
        self, action: str, params: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Send a command to MuseScore and return the response.

        Auto-connects if not already connected. Attempts one reconnect
        on connection failure.

        Args:
            action: Command action name (e.g. "getScore", "addNote").
            params: Optional command parameters.

        Returns:
            Parsed JSON response from MuseScore.
        """
        request_id = next(self._request_ids)
        command: dict[str, Any] = {"command": action, "id": request_id}
        if params is not None:
            command["params"] = params

        command_json = json.dumps(command)
        logger.debug("Sending: %s", command_json)

        async with self._lock:
            if self._connection is None and not await self.connect():
                return {"error": f"Cannot connect to MuseScore at {self.uri}"}
            return await self._send_locked(action, command_json, request_id)

    async def _send_locked(
        self, action: str, command_json: str, request_id: int
    ) -> dict[str, Any]:
        try:
            return await self._send_raw(command_json, request_id)
        except TimeoutError:
            # Do NOT hang up and do NOT re-send. The plugin is still working
            # on the command (typically blocked behind a modal dialog in
            # MuseScore) and will reply when it finishes. If this socket is
            # closed by then, MuseScore 4.7.7 asserts in
            # WebSocketServerApi::send and the application dies, taking
            # unsaved work with it; a re-send would also apply a mutating
            # command twice. Keep the socket: the late reply carries the
            # old id and is discarded by the next request.
            logger.warning("No reply to %s within %ss", action, self.RECV_TIMEOUT)
            self._late.add(request_id)
            return {
                "error": (
                    f"MuseScore did not answer {action!r} within "
                    f"{self.RECV_TIMEOUT:g}s. The command may still be running "
                    "-- check MuseScore for an open dialog. The connection is "
                    "kept open on purpose (closing it now would crash "
                    "MuseScore when the late reply arrives); verify the score "
                    "before repeating the command."
                )
            }
        except (
            websockets.exceptions.ConnectionClosed,
            websockets.exceptions.WebSocketException,
        ):
            logger.warning("Connection lost, attempting reconnect...")
            # The old socket is gone, so no reply can be owed on it.
            self._late.clear()
            with contextlib.suppress(websockets.exceptions.WebSocketException, OSError):
                if self._connection is not None:
                    await self._connection.close()
            self._connection = None
            if not await self.connect():
                return {"error": "Lost connection to MuseScore and reconnect failed"}

            # Retry the command once after reconnecting.
            try:
                return await self._send_raw(command_json, request_id)
            except Exception as exception:  # noqa: BLE001
                return {"error": f"Command failed after reconnect: {exception}"}

    async def ping(self) -> bool:
        """Check if the connection is alive."""
        result = await self.send_command("ping")
        return result.get("result") == "pong"

    # ── Convenience methods ──────────────────────────────────────────

    async def get_score(self) -> dict[str, Any]:
        """Get the current score information."""
        return await self.send_command("getScore")

    async def get_cursor_info(self) -> dict[str, Any]:
        """Get current cursor position info."""
        return await self.send_command("getCursorInfo")

    async def get_properties(self) -> dict[str, Any]:
        """Get properties of the current selection.

        Returns cursor info as MuseScore's equivalent of selection properties.
        """
        return await self.get_cursor_info()

    async def go_to_measure(self, measure: int) -> dict[str, Any]:
        """Navigate to a specific measure (1-indexed)."""
        return await self.send_command("goToMeasure", {"measure": measure})

    async def go_to_staff(self, staff: int, voice: int | None = None) -> dict[str, Any]:
        """Navigate to a specific staff (0-indexed) and optionally a voice.

        Args:
            staff: Staff index (0-indexed).
            voice: Voice within the staff (0-3). ``None`` keeps the
                current voice.
        """
        params: dict[str, Any] = {"staff": staff}
        if voice is not None:
            params["voice"] = voice
        return await self.send_command("goToStaff", params)

    async def add_note(
        self,
        pitch: int,
        duration: dict[str, int],
        advance_cursor: bool = True,
        add_to_chord: bool = False,
        tpc: int | None = None,
    ) -> dict[str, Any]:
        """Add a note at the current cursor position.

        Args:
            pitch: MIDI pitch (0-127).
            duration: ``{"numerator": n, "denominator": d}``.
            advance_cursor: Move the cursor past the note afterwards.
            add_to_chord: Stack onto the previous note instead of
                advancing, building a chord.
            tpc: MuseScore tonal pitch class -- the note's spelling. Send
                it whenever the spelling matters: without it MuseScore
                guesses from the key signature. See
                :func:`mcp_score.theory.name_to_pitch_tpc`.
        """
        params: dict[str, Any] = {
            "pitch": pitch,
            "duration": duration,
            "advanceCursorAfterAction": advance_cursor,
        }
        if add_to_chord:
            params["addToChord"] = True
        if tpc is not None:
            params["tpc"] = tpc
        return await self.send_command("addNote", params)

    async def add_rest(
        self,
        duration: dict[str, int],
        advance_cursor: bool = True,
    ) -> dict[str, Any]:
        """Add a rest at the current cursor position."""
        return await self.send_command(
            "addRest",
            {
                "duration": duration,
                "advanceCursorAfterAction": advance_cursor,
            },
        )

    async def set_pitches(
        self,
        staff: int,
        voice: int,
        start_measure: int,
        end_measure: int,
        edits: list[dict[str, int]],
    ) -> dict[str, Any]:
        """Rewrite the pitch and spelling of notes already in the score.

        Each edit is ``{"oldPitch": int, "newPitch": int, "newTpc": int}``
        and applies positionally: edit N addresses the Nth note of the
        staff+voice across the measure range, ordered by tick and then by
        ascending pitch within a chord. The plugin verifies every
        ``oldPitch`` before writing anything, so a request built from a
        stale snapshot fails whole instead of half-applying.

        ``newTpc`` is required alongside ``newPitch``: MuseScore exports a
        note's spelling rather than its MIDI number, so changing one
        without the other produces a note that still exports as the old
        pitch.
        """
        return await self.send_command(
            "setPitches",
            {
                "staff": staff,
                "voice": voice,
                "startMeasure": start_measure,
                "endMeasure": end_measure,
                "edits": edits,
            },
        )

    async def add_rehearsal_mark(self, text: str) -> dict[str, Any]:
        """Add a rehearsal mark at the current cursor position."""
        return await self.send_command("addRehearsalMark", {"text": text})

    async def set_barline(self, barline_type: str) -> dict[str, Any]:
        """Set a barline at the current cursor position."""
        return await self.send_command("setBarline", {"type": barline_type})

    async def set_key_signature(self, fifths: int) -> dict[str, Any]:
        """Set the key signature (positive = sharps, negative = flats)."""
        return await self.send_command("setKeySignature", {"fifths": fifths})

    async def set_time_signature(
        self, numerator: int, denominator: int
    ) -> dict[str, Any]:
        """Set the time signature."""
        return await self.send_command(
            "setTimeSignature",
            {"numerator": numerator, "denominator": denominator},
        )

    async def get_clefs(self, staff: int | None = None) -> dict[str, Any]:
        """List every clef in the score, in tick order.

        Each entry carries ``staff``, ``measure``, ``tick``,
        ``tickInMeasure``, ``atMeasureStart``, ``subtype`` and ``name``.
        ``atMeasureStart: False`` marks a mid-measure clef change -- the
        kind MuseScore's MIDI import inserts to chase out-of-range notes.

        Args:
            staff: Restrict to one staff (0-indexed). ``None`` reports all.
        """
        params: dict[str, Any] = {}
        if staff is not None:
            params["staff"] = staff
        return await self.send_command("getClefs", params)

    async def set_clef(
        self, clef_type: str | None = None, subtype: int | None = None
    ) -> dict[str, Any]:
        """Insert a clef at the current cursor position.

        Args:
            clef_type: One of treble, treble8vb, treble8va, alto, tenor,
                bass, bass8vb, percussion.
            subtype: Raw MuseScore ClefType integer, for variants the
                named table does not cover (treble is 0 and bass is 20 in
                MuseScore Studio 4.7.4-4.7.7; the values shift between
                versions). Takes precedence over *clef_type*.
        """
        params: dict[str, Any] = {}
        if subtype is not None:
            params["subtype"] = subtype
        elif clef_type is not None:
            params["type"] = clef_type
        return await self.send_command("setClef", params)

    async def remove_clef(
        self,
        staff: int | None = None,
        measure: int | None = None,
        start_measure: int | None = None,
        end_measure: int | None = None,
        tick: int | None = None,
        mid_measure_only: bool = False,
        force: bool = False,
    ) -> dict[str, Any]:
        """Remove clefs matching every filter given.

        At least one filter is required -- the plugin refuses an
        unfiltered call rather than stripping the score of clefs. The
        staff-defining clef at tick 0 is skipped unless *force* is set.

        The motivating case is cleaning up after MuseScore's MIDI import:
        ``remove_clef(staff=1, mid_measure_only=True)``.
        """
        params: dict[str, Any] = {}
        if staff is not None:
            params["staff"] = staff
        if measure is not None:
            params["measure"] = measure
        if start_measure is not None:
            params["startMeasure"] = start_measure
        if end_measure is not None:
            params["endMeasure"] = end_measure
        if tick is not None:
            params["tick"] = tick
        if mid_measure_only:
            params["midMeasureOnly"] = True
        if force:
            params["force"] = True
        return await self.send_command("removeClef", params)

    async def set_tempo(self, bpm: int, text: str | None = None) -> dict[str, Any]:
        """Set the tempo."""
        params: dict[str, Any] = {"bpm": bpm}
        if text is not None:
            params["text"] = text
        return await self.send_command("setTempo", params)

    async def add_chord_symbol(self, text: str) -> dict[str, Any]:
        """Add a chord symbol at the current cursor position."""
        return await self.send_command("addChordSymbol", {"text": text})

    async def add_dynamic(self, dynamic_type: str) -> dict[str, Any]:
        """Add a dynamic marking at the current cursor position."""
        return await self.send_command("addDynamic", {"type": dynamic_type})

    async def append_measures(self, count: int = 1) -> dict[str, Any]:
        """Append measures to the end of the score."""
        return await self.send_command("appendMeasures", {"count": count})

    async def process_sequence(self, commands: list[dict[str, Any]]) -> dict[str, Any]:
        """Execute a sequence of commands atomically."""
        return await self.send_command("processSequence", {"sequence": commands})

    async def export_score(
        self, path: str, export_format: str = "musicxml"
    ) -> dict[str, Any]:
        """Snapshot the live in-memory score to disk via the plugin.

        Captures unsaved edits without touching the user's own file. The
        path should be absolute with forward slashes.
        """
        return await self.send_command(
            "exportScore", {"path": path, "format": export_format}
        )

    async def undo(self) -> dict[str, Any]:
        """Undo the last action."""
        return await self.send_command("undo")
