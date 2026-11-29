"""Tests for MCP tool modules — validation, helpers, and tool behavior."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, patch

import pytest

from mcp_score.bridge.musescore import MuseScoreBridge
from mcp_score.tools import (
    NOT_CONNECTED,
    check_measure,
    connected_bridge,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path


def _write_fixture_musicxml(path: str) -> dict[str, object]:
    """Write a tiny 2-measure score (C4+E4, then G4) as MusicXML fixture."""
    from music21 import meter, note, stream

    part = stream.Part()
    first = stream.Measure(number=1)
    first.append(meter.TimeSignature("4/4"))
    first.append(note.Note("C4", quarterLength=1.0))
    first.append(note.Note("E4", quarterLength=1.0))
    second = stream.Measure(number=2)
    second.append(note.Note("G4", quarterLength=2.0))
    part.append(first)
    part.append(second)
    score = stream.Score()
    score.append(part)
    score.write("musicxml", fp=path)
    return {"result": {"written": True, "path": path, "format": "musicxml"}}


def _musescore_bridge_with_fixture_export() -> AsyncMock:
    """A MuseScore-typed mock whose export_score writes the fixture score."""
    mock_bridge = AsyncMock(spec=MuseScoreBridge)
    mock_bridge.is_connected = True
    mock_bridge.export_score = AsyncMock(
        side_effect=lambda path, fmt="musicxml": _write_fixture_musicxml(path)
    )
    return mock_bridge


# ── Helper tests ─────────────────────────────────────────────────────


class TestCheckMeasure:
    def test_valid_measure_returns_none(self) -> None:
        assert check_measure(1) is None

    def test_invalid_measure_returns_error(self) -> None:
        result = check_measure(0)
        assert result is not None
        assert "must be >= 1" in result


class TestConnectedBridge:
    def test_get_connected_bridge_returns_bridge(self) -> None:
        # Arrange
        mock_bridge = AsyncMock()
        mock_bridge.is_connected = True

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = connected_bridge()

        # Assert
        assert result is mock_bridge

    def test_get_disconnected_bridge_returns_none(self) -> None:
        # Arrange
        mock_bridge = AsyncMock()
        mock_bridge.is_connected = False

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = connected_bridge()

        # Assert
        assert result is None

    def test_get_bridge_without_active_returns_none(self) -> None:
        # Arrange / Act
        with patch("mcp_score.tools.get_active_bridge", return_value=None):
            result = connected_bridge()

        # Assert
        assert result is None


# ── Connection tool tests ────────────────────────────────────────────


class TestConnectToMusescore:
    @pytest.mark.anyio()
    async def test_connect_returns_success(self) -> None:
        # Arrange
        from mcp_score.tools.connection import connect_to_musescore

        mock_bridge = AsyncMock()
        mock_bridge.connect = AsyncMock(return_value=True)
        mock_bridge.is_connected = False

        with (
            patch(
                "mcp_score.tools.connection.get_musescore_bridge",
                return_value=mock_bridge,
            ),
            patch(
                "mcp_score.tools.connection.get_active_bridge",
                return_value=None,
            ),
            patch("mcp_score.tools.connection.set_active_bridge"),
        ):
            # Act
            result = json.loads(await connect_to_musescore())

        # Assert
        assert result["success"] is True
        assert "Connected" in result["message"]

    @pytest.mark.anyio()
    async def test_connect_failure_returns_error(self) -> None:
        # Arrange
        from mcp_score.tools.connection import connect_to_musescore

        mock_bridge = AsyncMock()
        mock_bridge.connect = AsyncMock(return_value=False)
        mock_bridge.is_connected = False

        with (
            patch(
                "mcp_score.tools.connection.get_musescore_bridge",
                return_value=mock_bridge,
            ),
            patch(
                "mcp_score.tools.connection.get_active_bridge",
                return_value=None,
            ),
        ):
            # Act
            result = json.loads(await connect_to_musescore())

        # Assert
        assert "error" in result
        assert "Could not connect" in result["error"]


class TestDisconnectFromMusescore:
    @pytest.mark.anyio()
    async def test_disconnect_returns_success(self) -> None:
        # Arrange
        from mcp_score.tools.connection import disconnect_from_musescore

        mock_bridge = AsyncMock()

        with (
            patch(
                "mcp_score.tools.connection.get_musescore_bridge",
                return_value=mock_bridge,
            ),
            patch(
                "mcp_score.tools.connection.get_active_bridge",
                return_value=mock_bridge,
            ),
            patch("mcp_score.tools.connection.set_active_bridge"),
        ):
            # Act
            result = json.loads(await disconnect_from_musescore())

        # Assert
        assert result["success"] is True
        mock_bridge.disconnect.assert_called_once()


class TestGetLiveScoreInfo:
    @pytest.mark.anyio()
    async def test_get_info_without_connection_returns_error(self) -> None:
        # Arrange
        from mcp_score.tools.connection import get_live_score_info

        with patch("mcp_score.tools.get_active_bridge", return_value=None):
            # Act
            result = json.loads(await get_live_score_info())

        # Assert
        assert "error" in result
        assert NOT_CONNECTED in result["error"]

    @pytest.mark.anyio()
    async def test_get_info_returns_score_data(self) -> None:
        # Arrange
        from mcp_score.tools.connection import get_live_score_info

        mock_bridge = AsyncMock()
        mock_bridge.is_connected = True
        mock_bridge.get_score = AsyncMock(
            return_value={"title": "Test Score", "measures": 32}
        )

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await get_live_score_info())

        # Assert
        assert result["title"] == "Test Score"


class TestPingScoreApp:
    @pytest.mark.anyio()
    async def test_ping_without_connection_returns_error(self) -> None:
        # Arrange
        from mcp_score.tools.connection import ping_score_app

        with patch("mcp_score.tools.get_active_bridge", return_value=None):
            # Act
            result = json.loads(await ping_score_app())

        # Assert
        assert "error" in result

    @pytest.mark.anyio()
    async def test_ping_responsive_app_returns_success(self) -> None:
        # Arrange
        from mcp_score.tools.connection import ping_score_app

        mock_bridge = AsyncMock()
        mock_bridge.is_connected = True
        mock_bridge.ping = AsyncMock(return_value=True)
        mock_bridge.application_name = "MuseScore"

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await ping_score_app())

        # Assert
        assert result["success"] is True

    @pytest.mark.anyio()
    async def test_ping_unresponsive_app_returns_error(self) -> None:
        # Arrange
        from mcp_score.tools.connection import ping_score_app

        mock_bridge = AsyncMock()
        mock_bridge.is_connected = True
        mock_bridge.ping = AsyncMock(return_value=False)
        mock_bridge.application_name = "MuseScore"

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await ping_score_app())

        # Assert
        assert "error" in result


# ── Analysis tool tests ──────────────────────────────────────────────


class TestReadPassage:
    @pytest.mark.anyio()
    async def test_read_passage_without_connection_returns_error(self) -> None:
        # Arrange
        from mcp_score.tools.analysis import read_passage

        with patch("mcp_score.tools.get_active_bridge", return_value=None):
            # Act
            result = json.loads(await read_passage(1, 4))

        # Assert
        assert "error" in result

    @pytest.mark.anyio()
    async def test_read_passage_with_invalid_start_returns_error(self) -> None:
        # Arrange
        from mcp_score.tools.analysis import read_passage

        mock_bridge = AsyncMock()
        mock_bridge.is_connected = True

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await read_passage(0, 4))

        # Assert
        assert "must be >= 1" in result["error"]

    @pytest.mark.anyio()
    async def test_read_passage_with_end_before_start_returns_error(self) -> None:
        # Arrange
        from mcp_score.tools.analysis import read_passage

        mock_bridge = AsyncMock()
        mock_bridge.is_connected = True

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await read_passage(5, 3))

        # Assert
        assert "end_measure" in result["error"]

    @pytest.mark.anyio()
    async def test_read_passage_returns_elements_for_range(self) -> None:
        # Arrange
        from mcp_score.tools.analysis import read_passage

        mock_bridge = AsyncMock()
        mock_bridge.is_connected = True
        mock_bridge.get_cursor_info = AsyncMock(return_value={"beat": 1})

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await read_passage(1, 3))

        # Assert
        assert result["success"] is True
        assert len(result["elements"]) == 3
        assert mock_bridge.go_to_measure.call_count == 3

    @pytest.mark.anyio()
    async def test_read_passage_musescore_reports_all_notes(self) -> None:
        # Arrange
        from mcp_score.tools.analysis import read_passage

        mock_bridge = _musescore_bridge_with_fixture_export()

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await read_passage(1, 2, staff=0))

        # Assert
        assert result["success"] is True
        assert len(result["elements"]) == 2
        first_events = result["elements"][0]["staves"]["0"]["events"]
        midis = [e["midi"] for e in first_events if e["kind"] != "rest"]
        assert [60] in midis and [64] in midis
        second_events = result["elements"][1]["staves"]["0"]["events"]
        second_midis = [e["midi"] for e in second_events if e["kind"] != "rest"]
        assert [67] in second_midis

    @pytest.mark.anyio()
    async def test_read_passage_musescore_invalid_staff_returns_error(self) -> None:
        # Arrange
        from mcp_score.tools.analysis import read_passage

        mock_bridge = _musescore_bridge_with_fixture_export()

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await read_passage(1, 2, staff=5))

        # Assert
        assert "staff must be one of" in result["error"]


class TestReadPassageWithStaff:
    @pytest.mark.anyio()
    async def test_read_passage_with_staff_navigates_to_staff(self) -> None:
        # Arrange
        from mcp_score.tools.analysis import read_passage

        mock_bridge = AsyncMock()
        mock_bridge.is_connected = True
        mock_bridge.get_cursor_info = AsyncMock(return_value={"beat": 1})

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            await read_passage(1, 2, staff=3)

        # Assert
        assert mock_bridge.go_to_staff.call_count == 2
        mock_bridge.go_to_staff.assert_called_with(3)

    @pytest.mark.anyio()
    async def test_read_passage_without_staff_skips_staff_navigation(self) -> None:
        # Arrange
        from mcp_score.tools.analysis import read_passage

        mock_bridge = AsyncMock()
        mock_bridge.is_connected = True
        mock_bridge.get_cursor_info = AsyncMock(return_value={"beat": 1})

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            await read_passage(1, 2, staff=None)

        # Assert
        mock_bridge.go_to_staff.assert_not_called()


class TestGetMeasureContent:
    @pytest.mark.anyio()
    async def test_get_measure_without_connection_returns_error(self) -> None:
        # Arrange
        from mcp_score.tools.analysis import get_measure_content

        with patch("mcp_score.tools.get_active_bridge", return_value=None):
            # Act
            result = json.loads(await get_measure_content(1))

        # Assert
        assert "error" in result

    @pytest.mark.anyio()
    async def test_get_measure_with_invalid_number_returns_error(self) -> None:
        # Arrange
        from mcp_score.tools.analysis import get_measure_content

        mock_bridge = AsyncMock()
        mock_bridge.is_connected = True

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await get_measure_content(0))

        # Assert
        assert "must be >= 1" in result["error"]

    @pytest.mark.anyio()
    async def test_get_measure_content_musescore_reads_from_export(self) -> None:
        # Arrange
        from mcp_score.tools.analysis import get_measure_content

        mock_bridge = _musescore_bridge_with_fixture_export()

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await get_measure_content(1, staff=0))

        # Assert
        assert result["success"] is True
        events = result["content"]["events"]
        midis = [e["midi"] for e in events if e["kind"] != "rest"]
        assert [60] in midis and [64] in midis

    @pytest.mark.anyio()
    async def test_get_measure_content_out_of_range_returns_error(self) -> None:
        # Arrange
        from mcp_score.tools.analysis import get_measure_content

        mock_bridge = _musescore_bridge_with_fixture_export()

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await get_measure_content(99))

        # Assert
        assert "out of range" in result["error"]

    @pytest.mark.anyio()
    async def test_get_measure_content_outdated_plugin_returns_hint(self) -> None:
        # Arrange
        from mcp_score.tools.analysis import get_measure_content

        mock_bridge = AsyncMock(spec=MuseScoreBridge)
        mock_bridge.is_connected = True
        mock_bridge.export_score = AsyncMock(
            return_value={"error": "Unknown command: exportScore"}
        )

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await get_measure_content(1))

        # Assert
        assert "install-plugin" in result["error"]


class TestExportLiveScore:
    @pytest.mark.anyio()
    async def test_export_without_connection_returns_error(self) -> None:
        # Arrange
        from mcp_score.tools.analysis import export_live_score

        with patch("mcp_score.tools.get_active_bridge", return_value=None):
            # Act
            result = json.loads(await export_live_score())

        # Assert
        assert "error" in result

    @pytest.mark.anyio()
    async def test_export_with_non_musescore_bridge_returns_error(self) -> None:
        # Arrange
        from mcp_score.tools.analysis import export_live_score

        mock_bridge = AsyncMock()
        mock_bridge.is_connected = True

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await export_live_score())

        # Assert
        assert "only supported with MuseScore" in result["error"]

    @pytest.mark.anyio()
    async def test_export_rejects_mscz(self) -> None:
        # Arrange
        from mcp_score.tools.analysis import export_live_score

        mock_bridge = AsyncMock(spec=MuseScoreBridge)
        mock_bridge.is_connected = True

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await export_live_score(format="mscz"))

        # Assert
        assert "broken" in result["error"]
        mock_bridge.export_score.assert_not_called()

    @pytest.mark.anyio()
    async def test_export_rejects_unknown_format(self) -> None:
        # Arrange
        from mcp_score.tools.analysis import export_live_score

        mock_bridge = AsyncMock(spec=MuseScoreBridge)
        mock_bridge.is_connected = True

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await export_live_score(format="docx"))

        # Assert
        assert "format must be one of" in result["error"]

    @pytest.mark.anyio()
    async def test_export_rejects_relative_path(self) -> None:
        # Arrange
        from mcp_score.tools.analysis import export_live_score

        mock_bridge = AsyncMock(spec=MuseScoreBridge)
        mock_bridge.is_connected = True

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await export_live_score(path="out.musicxml"))

        # Assert
        assert "absolute" in result["error"]

    @pytest.mark.anyio()
    async def test_export_happy_path_returns_target(self, tmp_path: Path) -> None:
        # Arrange
        from mcp_score.tools.analysis import export_live_score

        target = (tmp_path / "snapshot.musicxml").as_posix()
        mock_bridge = AsyncMock(spec=MuseScoreBridge)
        mock_bridge.is_connected = True
        mock_bridge.export_score = AsyncMock(return_value={"result": {"written": True}})

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await export_live_score(path=target))

        # Assert
        assert result["success"] is True
        assert result["path"] == target
        mock_bridge.export_score.assert_called_once_with(target, "musicxml")

    @pytest.mark.anyio()
    async def test_export_outdated_plugin_returns_hint(self) -> None:
        # Arrange
        from mcp_score.tools.analysis import export_live_score

        mock_bridge = AsyncMock(spec=MuseScoreBridge)
        mock_bridge.is_connected = True
        mock_bridge.export_score = AsyncMock(
            return_value={"error": "Unknown command: exportScore"}
        )

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await export_live_score())

        # Assert
        assert "install-plugin" in result["error"]


class TestCompositionTools:
    @pytest.mark.anyio()
    async def test_tools_require_musescore(self) -> None:
        # Arrange
        from mcp_score.tools.manipulation import (
            add_live_notes,
            append_live_measures,
            process_live_sequence,
            set_live_time_signature,
        )

        mock_bridge = AsyncMock()
        mock_bridge.is_connected = True
        mock_bridge.application_name = "Dorico"

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            for coro in (
                set_live_time_signature(1, 4, 4),
                append_live_measures(1),
                add_live_notes(1, 0, [{"pitch": 60}]),
                process_live_sequence([{"action": "ping"}]),
            ):
                # Act
                result = json.loads(await coro)

                # Assert
                assert "only supported with MuseScore" in result["error"]

    @pytest.mark.anyio()
    async def test_set_time_signature_validates_values(self) -> None:
        # Arrange
        from mcp_score.tools.manipulation import set_live_time_signature

        mock_bridge = AsyncMock(spec=MuseScoreBridge)
        mock_bridge.is_connected = True

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await set_live_time_signature(1, 0, 4))

        # Assert
        assert "must be >= 1" in result["error"]

    @pytest.mark.anyio()
    async def test_append_measures_delegates(self) -> None:
        # Arrange
        from mcp_score.tools.manipulation import append_live_measures

        mock_bridge = AsyncMock(spec=MuseScoreBridge)
        mock_bridge.is_connected = True
        mock_bridge.append_measures = AsyncMock(
            return_value={"result": {"count": 2, "totalMeasures": 34}}
        )

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await append_live_measures(2))

        # Assert
        assert result["result"]["totalMeasures"] == 34
        mock_bridge.append_measures.assert_called_once_with(2)

    @pytest.mark.anyio()
    async def test_add_live_notes_builds_sequence_steps(self) -> None:
        # Arrange
        from mcp_score.tools.manipulation import add_live_notes

        mock_bridge = AsyncMock(spec=MuseScoreBridge)
        mock_bridge.is_connected = True
        mock_bridge.process_sequence = AsyncMock(
            return_value={"result": {"results": [], "count": 4}}
        )

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(
                await add_live_notes(
                    3, 1, [{"pitch": 60}, {"pitch": 64, "denominator": 2}]
                )
            )

        # Assert
        assert "error" not in result
        steps = mock_bridge.process_sequence.call_args.args[0]
        assert steps[0] == {
            "action": "goToStaff",
            "params": {"staff": 1, "voice": 0},
        }
        assert steps[1] == {"action": "goToMeasure", "params": {"measure": 3}}
        assert steps[2]["params"]["pitch"] == 60
        # Every note now carries an explicit spelling: MIDI 60 is C4 (tpc 14).
        assert steps[2]["params"]["tpc"] == 14
        assert steps[2]["params"]["duration"] == {"numerator": 1, "denominator": 4}
        assert steps[3]["params"]["duration"] == {"numerator": 1, "denominator": 2}

    @pytest.mark.anyio()
    async def test_add_live_notes_rejects_bad_pitch(self) -> None:
        # Arrange
        from mcp_score.tools.manipulation import add_live_notes

        mock_bridge = AsyncMock(spec=MuseScoreBridge)
        mock_bridge.is_connected = True

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await add_live_notes(1, 0, [{"pitch": 128}]))

        # Assert
        assert "0-127" in result["error"]
        mock_bridge.process_sequence.assert_not_called()

    @pytest.mark.anyio()
    async def test_process_sequence_rejects_crashing_actions(self) -> None:
        # Arrange
        from mcp_score.tools.manipulation import process_live_sequence

        mock_bridge = AsyncMock(spec=MuseScoreBridge)
        mock_bridge.is_connected = True

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await process_live_sequence([{"action": "addDynamic"}]))

        # Assert
        assert "crashes MuseScore" in result["error"]
        mock_bridge.process_sequence.assert_not_called()


class TestCrashGuards:
    @pytest.mark.anyio()
    async def test_barline_and_chord_symbol_refuse_musescore(self) -> None:
        # Arrange
        from mcp_score.tools.manipulation import (
            add_live_chord_symbol,
            set_live_barline,
        )

        mock_bridge = AsyncMock(spec=MuseScoreBridge)
        mock_bridge.is_connected = True

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            for coro in (set_live_barline(1, "double"), add_live_chord_symbol(1, "C")):
                # Act
                result = json.loads(await coro)

                # Assert
                assert "crashes MuseScore" in result["error"]
        mock_bridge.set_barline.assert_not_called()
        mock_bridge.add_chord_symbol.assert_not_called()


class TestGetSelectionProperties:
    @pytest.mark.anyio()
    async def test_get_properties_without_connection_returns_error(self) -> None:
        # Arrange
        from mcp_score.tools.analysis import get_selection_properties

        with patch("mcp_score.tools.get_active_bridge", return_value=None):
            # Act
            result = json.loads(await get_selection_properties())

        # Assert
        assert "error" in result
        assert NOT_CONNECTED in result["error"]

    @pytest.mark.anyio()
    async def test_get_properties_returns_selection_data(self) -> None:
        # Arrange
        from mcp_score.tools.analysis import get_selection_properties

        mock_bridge = AsyncMock()
        mock_bridge.is_connected = True
        mock_bridge.get_properties = AsyncMock(
            return_value={"Properties": [{"Name": "kNoteHideStem"}]}
        )

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await get_selection_properties())

        # Assert
        assert result["Properties"][0]["Name"] == "kNoteHideStem"


class TestTransposePassageErrorBranch:
    @pytest.mark.anyio()
    async def test_transpose_propagates_plugin_error(self) -> None:
        # Arrange — the read succeeds, the write is refused by the plugin.
        from mcp_score.tools.manipulation import transpose_passage

        mock_bridge = _musescore_bridge_with_fixture_export()
        mock_bridge.set_pitches = AsyncMock(return_value={"error": "Invalid range"})

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await transpose_passage(1, 2, 0, 5))

        # Assert — the plugin's error comes straight back
        assert result["error"] == "Invalid range"
        assert mock_bridge.set_pitches.call_count == 1


# ── Manipulation tool tests ──────────────────────────────────────────


class TestManipulationToolsRequireConnection:
    """All manipulation tools must return an error when not connected."""

    @pytest.mark.anyio()
    async def test_add_rehearsal_mark_without_connection_returns_error(self) -> None:
        # Arrange
        from mcp_score.tools.manipulation import add_live_rehearsal_mark

        # Act
        with patch("mcp_score.tools.get_active_bridge", return_value=None):
            result = json.loads(await add_live_rehearsal_mark(1, "A"))

        # Assert
        assert "error" in result

    @pytest.mark.anyio()
    async def test_add_chord_symbol_without_connection_returns_error(self) -> None:
        # Arrange
        from mcp_score.tools.manipulation import add_live_chord_symbol

        # Act
        with patch("mcp_score.tools.get_active_bridge", return_value=None):
            result = json.loads(await add_live_chord_symbol(1, "Cmaj7"))

        # Assert
        assert "error" in result

    @pytest.mark.anyio()
    async def test_set_barline_without_connection_returns_error(self) -> None:
        # Arrange
        from mcp_score.tools.manipulation import set_live_barline

        # Act
        with patch("mcp_score.tools.get_active_bridge", return_value=None):
            result = json.loads(await set_live_barline(1, "double"))

        # Assert
        assert "error" in result

    @pytest.mark.anyio()
    async def test_set_tempo_without_connection_returns_error(self) -> None:
        # Arrange
        from mcp_score.tools.manipulation import set_live_tempo

        # Act
        with patch("mcp_score.tools.get_active_bridge", return_value=None):
            result = json.loads(await set_live_tempo(1, 120))

        # Assert
        assert "error" in result

    @pytest.mark.anyio()
    async def test_transpose_without_connection_returns_error(self) -> None:
        # Arrange
        from mcp_score.tools.manipulation import transpose_passage

        # Act
        with patch("mcp_score.tools.get_active_bridge", return_value=None):
            result = json.loads(await transpose_passage(1, 4, 0, 2))

        # Assert
        assert "error" in result

    @pytest.mark.anyio()
    async def test_undo_without_connection_returns_error(self) -> None:
        # Arrange
        from mcp_score.tools.manipulation import undo_last_action

        # Act
        with patch("mcp_score.tools.get_active_bridge", return_value=None):
            result = json.loads(await undo_last_action())

        # Assert
        assert "error" in result


class TestManipulationMeasureValidation:
    """Manipulation tools must reject invalid measure numbers."""

    @pytest.mark.anyio()
    async def test_add_rehearsal_mark_with_zero_measure_returns_error(self) -> None:
        # Arrange
        from mcp_score.tools.manipulation import add_live_rehearsal_mark

        mock_bridge = AsyncMock()
        mock_bridge.is_connected = True

        # Act
        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(await add_live_rehearsal_mark(0, "A"))

        # Assert
        assert "must be >= 1" in result["error"]

    @pytest.mark.anyio()
    async def test_add_chord_symbol_with_negative_measure_returns_error(self) -> None:
        # Arrange
        from mcp_score.tools.manipulation import add_live_chord_symbol

        mock_bridge = AsyncMock()
        mock_bridge.is_connected = True

        # Act
        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(await add_live_chord_symbol(-1, "Cmaj7"))

        # Assert
        assert "must be >= 1" in result["error"]

    @pytest.mark.anyio()
    async def test_transpose_with_end_before_start_returns_error(self) -> None:
        # Arrange
        from mcp_score.tools.manipulation import transpose_passage

        mock_bridge = AsyncMock(spec=MuseScoreBridge)
        mock_bridge.is_connected = True

        # Act
        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(await transpose_passage(5, 3, 0, 2))

        # Assert
        assert "end_measure" in result["error"]


class TestManipulationHappyPaths:
    """Verify manipulation tools delegate correctly to the bridge."""

    @pytest.mark.anyio()
    async def test_add_rehearsal_mark_navigates_and_delegates(self) -> None:
        # Arrange
        from mcp_score.tools.manipulation import add_live_rehearsal_mark

        mock_bridge = AsyncMock()
        mock_bridge.is_connected = True
        mock_bridge.add_rehearsal_mark = AsyncMock(return_value={"result": "ok"})

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await add_live_rehearsal_mark(5, "B"))

        # Assert
        mock_bridge.go_to_measure.assert_called_once_with(5)
        mock_bridge.add_rehearsal_mark.assert_called_once_with("B")
        assert result["result"] == "ok"

    @pytest.mark.anyio()
    async def test_set_tempo_with_text_delegates_correctly(self) -> None:
        # Arrange
        from mcp_score.tools.manipulation import set_live_tempo

        mock_bridge = AsyncMock()
        mock_bridge.is_connected = True
        mock_bridge.set_tempo = AsyncMock(return_value={"result": "ok"})

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await set_live_tempo(1, 66, "Slow Blues"))

        # Assert
        mock_bridge.set_tempo.assert_called_once_with(66, "Slow Blues")
        assert result["result"] == "ok"

    @pytest.mark.anyio()
    async def test_transpose_sends_spelled_pitch_edits(self) -> None:
        # Arrange — fixture score is C4, E4 (m1) then G4 (m2), all voice 0.
        from mcp_score.tools.manipulation import transpose_passage

        mock_bridge = _musescore_bridge_with_fixture_export()
        mock_bridge.set_pitches = AsyncMock(
            return_value={"result": {"notesChanged": 3}}
        )

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act — up a whole tone: C-E-G becomes D-F#-A.
            result = json.loads(await transpose_passage(1, 2, 0, 2))

        # Assert — the server computes pitch AND spelling, per voice.
        assert result["success"] is True
        assert mock_bridge.set_pitches.call_count == 1
        staff, voice, start, end, edits = mock_bridge.set_pitches.call_args.args
        assert (staff, voice, start, end) == (0, 0, 1, 2)
        assert edits == [
            {"oldPitch": 60, "newPitch": 62, "newTpc": 16},  # C4 -> D4
            {"oldPitch": 64, "newPitch": 66, "newTpc": 20},  # E4 -> F#4
            {"oldPitch": 67, "newPitch": 69, "newTpc": 17},  # G4 -> A4
        ]

    @pytest.mark.anyio()
    async def test_set_barline_navigates_and_delegates(self) -> None:
        # Arrange
        from mcp_score.tools.manipulation import set_live_barline

        mock_bridge = AsyncMock()
        mock_bridge.is_connected = True
        mock_bridge.set_barline = AsyncMock(return_value={"result": {"type": "double"}})

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await set_live_barline(3, "double"))

        # Assert
        mock_bridge.go_to_measure.assert_called_once_with(3)
        mock_bridge.set_barline.assert_called_once_with("double")
        assert result["result"]["type"] == "double"

    @pytest.mark.anyio()
    async def test_set_key_signature_navigates_and_delegates(self) -> None:
        # Arrange
        from mcp_score.tools.manipulation import set_live_key_signature

        mock_bridge = AsyncMock()
        mock_bridge.is_connected = True
        mock_bridge.set_key_signature = AsyncMock(
            return_value={"result": {"fifths": -3}}
        )

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await set_live_key_signature(1, -3))

        # Assert
        mock_bridge.go_to_measure.assert_called_once_with(1)
        mock_bridge.set_key_signature.assert_called_once_with(-3)
        assert result["result"]["fifths"] == -3

    @pytest.mark.anyio()
    async def test_add_chord_symbol_navigates_and_delegates(self) -> None:
        # Arrange
        from mcp_score.tools.manipulation import add_live_chord_symbol

        mock_bridge = AsyncMock()
        mock_bridge.is_connected = True
        mock_bridge.add_chord_symbol = AsyncMock(
            return_value={"result": {"text": "Dm7"}}
        )

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await add_live_chord_symbol(2, "Dm7"))

        # Assert
        mock_bridge.go_to_measure.assert_called_once_with(2)
        mock_bridge.add_chord_symbol.assert_called_once_with("Dm7")
        assert result["result"]["text"] == "Dm7"

    @pytest.mark.anyio()
    async def test_undo_delegates_to_bridge_undo(self) -> None:
        # Arrange
        from mcp_score.tools.manipulation import undo_last_action

        mock_bridge = AsyncMock()
        mock_bridge.is_connected = True
        mock_bridge.undo = AsyncMock(return_value={"result": "ok"})

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await undo_last_action())

        # Assert
        mock_bridge.undo.assert_called_once()
        assert result["result"] == "ok"


class TestEdgeCases:
    """Edge cases that exercise boundary conditions in tool logic."""

    @pytest.mark.anyio()
    async def test_read_passage_single_measure(self) -> None:
        """start == end is a valid single-measure read."""
        from mcp_score.tools.analysis import read_passage

        mock_bridge = AsyncMock()
        mock_bridge.is_connected = True
        mock_bridge.get_cursor_info = AsyncMock(return_value={"beat": 1})

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(await read_passage(5, 5))

        assert result["success"] is True
        assert len(result["elements"]) == 1

    @pytest.mark.anyio()
    async def test_transpose_single_measure(self) -> None:
        """start == end is a valid single-measure transpose."""
        from mcp_score.tools.manipulation import transpose_passage

        mock_bridge = _musescore_bridge_with_fixture_export()
        mock_bridge.set_pitches = AsyncMock(
            return_value={"result": {"notesChanged": 2}}
        )

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(await transpose_passage(1, 1, 0, 2))

        assert "error" not in result
        assert mock_bridge.set_pitches.call_count == 1


class TestBridgeTypeGuards:
    """Tools that use MuseScore-specific commands must reject other bridges."""

    @pytest.mark.anyio()
    async def test_transpose_with_non_musescore_bridge_returns_error(self) -> None:
        # Arrange
        from mcp_score.tools.manipulation import transpose_passage

        mock_bridge = AsyncMock()
        mock_bridge.is_connected = True
        mock_bridge.application_name = "Dorico"

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await transpose_passage(1, 4, 0, 2))

        # Assert
        assert "only supported with MuseScore" in result["error"]

    @pytest.mark.anyio()
    async def test_get_measure_content_with_non_musescore_returns_warning(
        self,
    ) -> None:
        # Arrange
        from mcp_score.tools.analysis import get_measure_content

        mock_bridge = AsyncMock()
        mock_bridge.is_connected = True
        mock_bridge.go_to_measure = AsyncMock(return_value={"result": "ok"})
        mock_bridge.go_to_staff = AsyncMock(return_value={"result": "ok"})

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await get_measure_content(1, staff=0))

        # Assert
        assert "warning" in result
        mock_bridge.send_command.assert_not_called()


class TestNavigationErrorHandling:
    """Tools must propagate navigation errors instead of proceeding."""

    @pytest.mark.anyio()
    async def test_read_passage_with_navigation_error_returns_error(self) -> None:
        # Arrange
        from mcp_score.tools.analysis import read_passage

        mock_bridge = AsyncMock()
        mock_bridge.is_connected = True
        mock_bridge.go_to_measure = AsyncMock(
            return_value={"error": "Measure 99 out of range"}
        )

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act
            result = json.loads(await read_passage(99, 100))

        # Assert
        assert "error" in result
        mock_bridge.get_cursor_info.assert_not_called()

    @pytest.mark.anyio()
    async def test_transpose_with_out_of_range_measure_returns_error(self) -> None:
        # Arrange
        from mcp_score.tools.manipulation import transpose_passage

        mock_bridge = _musescore_bridge_with_fixture_export()
        mock_bridge.set_pitches = AsyncMock()

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            # Act — the fixture score only has 2 measures.
            result = json.loads(await transpose_passage(99, 100, 0, 2))

        # Assert — caught against the snapshot, before anything is written
        assert "out of range" in result["error"]
        mock_bridge.set_pitches.assert_not_called()

    @pytest.mark.anyio()
    async def test_rehearsal_mark_with_refused_measure_writes_nothing(self) -> None:
        """A refused goToMeasure leaves the cursor where it was. Writing
        anyway put the mark in that bar and reported success (seen live:
        a request for bar 9999 landed in bar 116)."""
        from mcp_score.tools.manipulation import add_live_rehearsal_mark

        mock_bridge = AsyncMock(spec=MuseScoreBridge)
        mock_bridge.is_connected = True
        mock_bridge.go_to_measure = AsyncMock(
            return_value={"error": "Measure 9999 out of range (1-116)"}
        )

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(await add_live_rehearsal_mark(9999, "Z"))

        assert "out of range" in result["error"]
        mock_bridge.add_rehearsal_mark.assert_not_called()

    @pytest.mark.anyio()
    @pytest.mark.parametrize(
        ("staff_reply", "measure_reply"),
        [
            ({"error": "Staff 7 out of range (0-1)"}, {"result": "ok"}),
            ({"result": "ok"}, {"error": "Measure 9999 out of range (1-116)"}),
        ],
        ids=["staff-refused", "measure-refused"],
    )
    async def test_set_clef_with_refused_navigation_writes_nothing(
        self, staff_reply: dict[str, str], measure_reply: dict[str, str]
    ) -> None:
        from mcp_score.tools.manipulation import set_live_clef

        mock_bridge = AsyncMock(spec=MuseScoreBridge)
        mock_bridge.is_connected = True
        mock_bridge.go_to_staff = AsyncMock(return_value=staff_reply)
        mock_bridge.go_to_measure = AsyncMock(return_value=measure_reply)

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(await set_live_clef(9999, "bass", staff=7))

        assert "out of range" in result["error"]
        mock_bridge.set_clef.assert_not_called()


class TestSpelledWriting:
    """add_live_notes: spelled names, chords, rests, and voices."""

    @staticmethod
    def _bridge() -> AsyncMock:
        bridge = AsyncMock(spec=MuseScoreBridge)
        bridge.is_connected = True
        bridge.process_sequence = AsyncMock(return_value={"result": {"count": 1}})
        return bridge

    @pytest.mark.anyio()
    async def test_named_note_carries_its_spelling(self) -> None:
        from mcp_score.tools.manipulation import add_live_notes

        mock_bridge = self._bridge()
        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(await add_live_notes(1, 0, [{"name": "D-4"}]))

        assert "error" not in result
        steps = mock_bridge.process_sequence.call_args.args[0]
        assert steps[2]["params"]["pitch"] == 61
        assert steps[2]["params"]["tpc"] == 9  # D-flat, not C-sharp (21)

    @pytest.mark.anyio()
    async def test_flat_and_sharp_spellings_differ_on_the_wire(self) -> None:
        """The same MIDI pitch reaches MuseScore with a different tpc."""
        from mcp_score.tools.manipulation import add_live_notes

        sent: list[int] = []
        for name in ("D-4", "C#4"):
            mock_bridge = self._bridge()
            with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
                await add_live_notes(1, 0, [{"name": name}])
            params = mock_bridge.process_sequence.call_args.args[0][2]["params"]
            assert params["pitch"] == 61
            sent.append(params["tpc"])

        assert sent[0] != sent[1]

    @pytest.mark.anyio()
    async def test_chord_stacks_with_add_to_chord(self) -> None:
        from mcp_score.tools.manipulation import add_live_notes

        mock_bridge = self._bridge()
        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(
                await add_live_notes(1, 0, [{"chord": ["C4", "E-4", "G4"]}])
            )

        assert "error" not in result
        notes = mock_bridge.process_sequence.call_args.args[0][2:]
        assert [step["params"]["pitch"] for step in notes] == [60, 63, 67]
        # Only the first note starts the chord; the rest stack onto it.
        assert "addToChord" not in notes[0]["params"]
        assert all(step["params"]["addToChord"] is True for step in notes[1:])

    @pytest.mark.anyio()
    async def test_rest_entry_uses_add_rest(self) -> None:
        from mcp_score.tools.manipulation import add_live_notes

        mock_bridge = self._bridge()
        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(
                await add_live_notes(1, 0, [{"rest": True, "denominator": 2}])
            )

        assert "error" not in result
        step = mock_bridge.process_sequence.call_args.args[0][2]
        assert step["action"] == "addRest"
        assert step["params"]["duration"] == {"numerator": 1, "denominator": 2}

    @pytest.mark.anyio()
    async def test_voice_is_passed_to_go_to_staff(self) -> None:
        from mcp_score.tools.manipulation import add_live_notes

        mock_bridge = self._bridge()
        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            await add_live_notes(1, 0, [{"name": "G3"}], voice=1)

        steps = mock_bridge.process_sequence.call_args.args[0]
        assert steps[0]["params"]["voice"] == 1

    @pytest.mark.anyio()
    async def test_key_context_spells_a_bare_midi_pitch(self) -> None:
        from mcp_score.tools.manipulation import add_live_notes

        mock_bridge = self._bridge()
        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            await add_live_notes(1, 0, [{"pitch": 68, "key": "E-"}])

        # MIDI 68 in E-flat major is A-flat (tpc 10), not G-sharp (tpc 22).
        assert mock_bridge.process_sequence.call_args.args[0][2]["params"]["tpc"] == 10

    @pytest.mark.anyio()
    async def test_rejects_out_of_range_voice(self) -> None:
        from mcp_score.tools.manipulation import add_live_notes

        mock_bridge = self._bridge()
        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(await add_live_notes(1, 0, [{"name": "C4"}], voice=9))

        assert "voice must be 0-3" in result["error"]
        mock_bridge.process_sequence.assert_not_called()

    @pytest.mark.anyio()
    async def test_rejects_unparseable_name(self) -> None:
        from mcp_score.tools.manipulation import add_live_notes

        mock_bridge = self._bridge()
        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(await add_live_notes(1, 0, [{"name": "H4"}]))

        assert "error" in result
        mock_bridge.process_sequence.assert_not_called()

    @pytest.mark.anyio()
    async def test_rejects_entry_without_a_pitch_source(self) -> None:
        from mcp_score.tools.manipulation import add_live_notes

        mock_bridge = self._bridge()
        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(await add_live_notes(1, 0, [{"denominator": 4}]))

        assert "needs one of" in result["error"]


class TestRealizeHarmony:
    """realize_harmony: a harmonic intention becomes concrete pitches."""

    @pytest.mark.anyio()
    async def test_roman_numeral(self) -> None:
        from mcp_score.tools.analysis import realize_harmony

        result = json.loads(await realize_harmony("V7/V", "E-"))

        assert result["success"] is True
        assert result["chord_for_add_live_notes"] == ["F4", "A4", "C5", "E-5"]

    @pytest.mark.anyio()
    async def test_augmented_sixth_keeps_its_spelling(self) -> None:
        from mcp_score.tools.analysis import realize_harmony

        result = json.loads(await realize_harmony("Ger65", "c", 4))

        names = result["chord_for_add_live_notes"]
        assert any(n.startswith("F#") for n in names)
        assert not any(n.startswith("G-") for n in names)

    @pytest.mark.anyio()
    async def test_needs_no_connection(self) -> None:
        """Pure theory: it works with no score application attached."""
        from mcp_score.tools.analysis import realize_harmony

        with patch("mcp_score.tools.get_active_bridge", return_value=None):
            result = json.loads(await realize_harmony("I", "C"))

        assert result["success"] is True

    @pytest.mark.anyio()
    async def test_unparseable_figure_errors(self) -> None:
        from mcp_score.tools.analysis import realize_harmony

        result = json.loads(await realize_harmony("not-a-chord", "C"))

        assert "error" in result


class TestAnalyzePassage:
    """analyze_passage: advisory observations, never a verdict."""

    @pytest.mark.anyio()
    async def test_reports_key_harmony_and_ambitus(self) -> None:
        from mcp_score.tools.analysis import analyze_passage

        mock_bridge = _musescore_bridge_with_fixture_export()
        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(await analyze_passage(1, 2))

        assert result["success"] is True
        assert "detected" in result["key"]
        assert result["ambitus"][0]["lowest"] == "C4"
        assert result["ambitus"][0]["highest"] == "G4"

    @pytest.mark.anyio()
    async def test_requested_key_overrides_detection(self) -> None:
        from mcp_score.tools.analysis import analyze_passage

        mock_bridge = _musescore_bridge_with_fixture_export()
        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(await analyze_passage(1, 2, key="E-"))

        assert result["key"]["used_for_harmony"] == "E- major"

    @pytest.mark.anyio()
    async def test_never_writes_to_the_score(self) -> None:
        from mcp_score.tools.analysis import analyze_passage

        mock_bridge = _musescore_bridge_with_fixture_export()
        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            await analyze_passage(1, 2)

        mock_bridge.process_sequence.assert_not_called()
        mock_bridge.set_pitches.assert_not_called()
        mock_bridge.add_note.assert_not_called()

    @pytest.mark.anyio()
    async def test_requires_connection(self) -> None:
        from mcp_score.tools.analysis import analyze_passage

        with patch("mcp_score.tools.get_active_bridge", return_value=None):
            result = json.loads(await analyze_passage(1, 2))

        assert result["error"] == NOT_CONNECTED


# ── Write intelligence: voicing, diatonic motion, transformations ────


def _write_tiling_musicxml(path: str) -> dict[str, object]:
    """A 3-measure 4/4 score whose voice 0 fills every bar.

    Measure 1 is C4 D4 quarters plus a G4 half, measure 2 a whole-note
    E4, measure 3 a whole rest — a passage the re-entry path will accept.
    """
    from music21 import meter, note, stream

    part = stream.Part()
    first = stream.Measure(number=1)
    first.append(meter.TimeSignature("4/4"))
    first.append(note.Note("C4", quarterLength=1.0))
    first.append(note.Note("D4", quarterLength=1.0))
    first.append(note.Note("G4", quarterLength=2.0))
    second = stream.Measure(number=2)
    second.append(note.Note("E4", quarterLength=4.0))
    third = stream.Measure(number=3)
    third.append(note.Rest(quarterLength=4.0))
    part.append(first)
    part.append(second)
    part.append(third)
    score = stream.Score()
    score.append(part)
    score.write("musicxml", fp=path)
    return {"result": {"written": True, "path": path, "format": "musicxml"}}


def _bridge_with_tiling_export() -> AsyncMock:
    """A MuseScore mock exporting the 3-measure tiling fixture."""
    mock_bridge = AsyncMock(spec=MuseScoreBridge)
    mock_bridge.is_connected = True
    mock_bridge.export_score = AsyncMock(
        side_effect=lambda path, fmt="musicxml": _write_tiling_musicxml(path)
    )
    mock_bridge.set_pitches = AsyncMock(return_value={"result": {"notesChanged": 1}})
    mock_bridge.process_sequence = AsyncMock(return_value={"result": {"ok": True}})
    return mock_bridge


class TestVoiceProgressionTool:
    """voice_progression: figures in, independent parts out."""

    @pytest.mark.anyio()
    async def test_needs_no_connection(self) -> None:
        from mcp_score.tools.composition import voice_progression

        with patch("mcp_score.tools.get_active_bridge", return_value=None):
            result = json.loads(await voice_progression(["I", "V", "I"], "C"))

        assert result["success"] is True

    @pytest.mark.anyio()
    async def test_entries_are_ready_for_add_live_notes(self) -> None:
        from mcp_score.tools.composition import voice_progression

        result = json.loads(await voice_progression(["I", "IV", "V7", "I"], "C"))

        entries = result["entries"]
        assert len(entries["chords"]) == 4
        assert len(entries["upper"]) == 4
        assert len(entries["bass"]) == 4
        # The whole texture is the bass plus the parts above it.
        for whole, bass, upper in zip(
            entries["chords"], entries["bass"], entries["upper"], strict=True
        ):
            assert whole["chord"][0] == bass["name"]
            assert whole["chord"][1:] == upper["chord"]

    @pytest.mark.anyio()
    async def test_durations_are_applied_to_every_shape(self) -> None:
        from mcp_score.tools.composition import voice_progression

        result = json.loads(
            await voice_progression(
                ["I", "V"], "C", durations=[{"numerator": 1, "denominator": 2}] * 2
            )
        )

        for shape in result["entries"].values():
            assert all(e["denominator"] == 2 for e in shape)

    @pytest.mark.anyio()
    async def test_zero_solutions_reports_what_would_unblock_it(self) -> None:
        from mcp_score.tools.composition import voice_progression

        with patch(
            "mcp_score.theory.plan_progression_voicing",
            return_value={
                "solution_count": 0,
                "chords": [],
                "relaxations_that_help": ["forbidVoiceOverlap"],
            },
        ):
            result = json.loads(await voice_progression(["I", "V"], "C"))

        assert result["solution_count"] == 0
        assert result["relaxations_that_help"] == ["forbidVoiceOverlap"]
        assert "forbidVoiceOverlap" in result["hint"]

    @pytest.mark.anyio()
    async def test_zero_solutions_with_no_single_fix_says_so(self) -> None:
        from mcp_score.tools.composition import voice_progression

        with patch(
            "mcp_score.theory.plan_progression_voicing",
            return_value={
                "solution_count": 0,
                "chords": [],
                "relaxations_that_help": [],
            },
        ):
            result = json.loads(await voice_progression(["I", "V"], "C"))

        assert "no single rule" in result["hint"]

    @pytest.mark.anyio()
    @pytest.mark.parametrize(
        ("figures", "kwargs"),
        [
            ([], {}),
            (["I"] * 17, {}),
            (["I"], {"num_parts": 5}),
            (["I"], {"relax": ["forbidBadTaste"]}),
            (["I"], {"durations": [{"numerator": 1, "denominator": 4}] * 2}),
            (["I"], {"durations": [{"numerator": 0, "denominator": 4}]}),
            (["  "], {}),
        ],
    )
    async def test_validation(
        self, figures: list[str], kwargs: dict[str, object]
    ) -> None:
        from mcp_score.tools.composition import voice_progression

        result = json.loads(await voice_progression(figures, "C", **kwargs))

        assert "error" in result

    @pytest.mark.anyio()
    async def test_writes_nothing_to_stdout(
        self, capsys: pytest.CaptureFixture
    ) -> None:
        """The solver logs warnings; stdout is the MCP transport."""
        from mcp_score.tools.composition import voice_progression

        await voice_progression(["I", "IV", "V7", "I"], "C")

        assert capsys.readouterr().out == ""


class TestRealizeOrnamentTool:
    """realize_ornament: the symbol as writable notes."""

    @pytest.mark.anyio()
    async def test_entries_ready_for_add_live_notes(self) -> None:
        from mcp_score.tools.composition import realize_ornament

        result = json.loads(await realize_ornament("turn", "C5", "C"))

        assert result["success"] is True
        assert [e["name"] for e in result["entries_for_add_live_notes"]] == [
            "D5",
            "C5",
            "B4",
            "C5",
        ]

    @pytest.mark.anyio()
    async def test_needs_no_connection(self) -> None:
        from mcp_score.tools.composition import realize_ornament

        with patch("mcp_score.tools.get_active_bridge", return_value=None):
            result = json.loads(await realize_ornament("trill", "C5", "C"))

        assert result["success"] is True

    @pytest.mark.anyio()
    async def test_unknown_ornament_errors(self) -> None:
        from mcp_score.tools.composition import realize_ornament

        result = json.loads(await realize_ornament("wobble", "C5", "C"))

        assert "error" in result


class TestTransposePassageDiatonic:
    """transpose_passage: chromatic distance or scale steps, not both."""

    @pytest.mark.anyio()
    async def test_semitones_and_degrees_are_mutually_exclusive(self) -> None:
        from mcp_score.tools.manipulation import transpose_passage

        with patch(
            "mcp_score.tools.get_active_bridge",
            return_value=_musescore_bridge_with_fixture_export(),
        ):
            both = json.loads(
                await transpose_passage(1, 1, 0, semitones=2, degrees=1, key="C")
            )
            neither = json.loads(await transpose_passage(1, 1, 0))

        assert "exactly one" in both["error"]
        assert "exactly one" in neither["error"]

    @pytest.mark.anyio()
    async def test_degrees_requires_a_key(self) -> None:
        from mcp_score.tools.manipulation import transpose_passage

        with patch(
            "mcp_score.tools.get_active_bridge",
            return_value=_musescore_bridge_with_fixture_export(),
        ):
            result = json.loads(await transpose_passage(1, 1, 0, degrees=2))

        assert "key" in result["error"]

    @pytest.mark.anyio()
    async def test_diatonic_move_sends_in_key_spellings(self) -> None:
        """C4 and E4 up a third in C are E4 and G4 — not E4 and G#4."""
        from mcp_score.tools.manipulation import transpose_passage

        mock_bridge = _musescore_bridge_with_fixture_export()
        mock_bridge.set_pitches = AsyncMock(
            return_value={"result": {"notesChanged": 2}}
        )

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(await transpose_passage(1, 1, 0, degrees=2, key="C"))

        assert result["success"] is True
        assert result["degrees"] == 2
        edits = mock_bridge.set_pitches.await_args.args[4]
        assert [(e["oldPitch"], e["newPitch"]) for e in edits] == [(60, 64), (64, 67)]

    @pytest.mark.anyio()
    async def test_snapped_notes_are_surfaced(self) -> None:
        from mcp_score.tools.manipulation import transpose_passage

        mock_bridge = _musescore_bridge_with_fixture_export()
        mock_bridge.set_pitches = AsyncMock(
            return_value={"result": {"notesChanged": 2}}
        )

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(await transpose_passage(1, 1, 0, degrees=1, key="E-"))

        # C belongs to E-flat major; E natural does not, so only E4 snaps.
        assert result["snapped"] == [{"measure": 1, "from": "E4", "to": "F4"}]
        assert "foreign" in result["note"]

    @pytest.mark.anyio()
    async def test_chromatic_path_is_unchanged(self) -> None:
        from mcp_score.tools.manipulation import transpose_passage

        mock_bridge = _musescore_bridge_with_fixture_export()
        mock_bridge.set_pitches = AsyncMock(
            return_value={"result": {"notesChanged": 2}}
        )

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(await transpose_passage(1, 1, 0, semitones=2))

        assert result["semitones"] == 2
        assert "degrees" not in result
        assert "snapped" not in result


class TestTransformPassage:
    """transform_passage: invert, retrograde, sequence."""

    @pytest.mark.anyio()
    async def test_requires_a_connection(self) -> None:
        from mcp_score.tools.manipulation import transform_passage

        with patch("mcp_score.tools.get_active_bridge", return_value=None):
            result = json.loads(
                await transform_passage("invert", 1, 1, 0, key="C", axis="G4")
            )

        assert result["error"] == NOT_CONNECTED

    @pytest.mark.anyio()
    async def test_rejects_a_non_musescore_bridge(self) -> None:
        from mcp_score.tools.manipulation import transform_passage

        other = AsyncMock()
        other.is_connected = True
        other.application_name = "Dorico"

        with patch("mcp_score.tools.get_active_bridge", return_value=other):
            result = json.loads(
                await transform_passage("invert", 1, 1, 0, key="C", axis="G4")
            )

        assert "only supported with MuseScore" in result["error"]

    @pytest.mark.anyio()
    @pytest.mark.parametrize(
        ("operation", "kwargs", "expected"),
        [
            ("somersault", {}, "unknown operation"),
            ("invert", {"key": "C"}, "axis"),
            ("invert", {"axis": "G4"}, "key"),
            ("sequence", {}, "key"),
        ],
    )
    async def test_parameter_requirements(
        self, operation: str, kwargs: dict[str, object], expected: str
    ) -> None:
        from mcp_score.tools.manipulation import transform_passage

        mock_bridge = _bridge_with_tiling_export()
        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(await transform_passage(operation, 1, 1, 0, **kwargs))

        assert expected in result["error"]
        mock_bridge.process_sequence.assert_not_awaited()

    @pytest.mark.anyio()
    async def test_invert_repitches_in_place(self) -> None:
        from mcp_score.tools.manipulation import transform_passage

        mock_bridge = _bridge_with_tiling_export()

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(
                await transform_passage("invert", 1, 1, 0, key="C", axis="G4")
            )

        assert result["success"] is True
        edits = mock_bridge.set_pitches.await_args.args[4]
        # C4 D4 G4 mirrored around G4 become D5 C5 G4.
        assert [e["newPitch"] for e in edits] == [74, 72, 67]
        # Rhythm is untouched, so nothing is rewritten note by note.
        mock_bridge.process_sequence.assert_not_awaited()

    @pytest.mark.anyio()
    async def test_retrograde_rewrites_the_passage_backwards(self) -> None:
        from mcp_score.tools.manipulation import transform_passage

        mock_bridge = _bridge_with_tiling_export()

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(await transform_passage("retrograde", 1, 1, 0))

        assert result["success"] is True
        steps = mock_bridge.process_sequence.await_args.args[0]
        notes = [s for s in steps if s["action"] == "addNote"]
        # G4 (half) first, then D4 and C4 quarters.
        assert [n["params"]["pitch"] for n in notes] == [67, 62, 60]
        assert notes[0]["params"]["duration"] == {"numerator": 1, "denominator": 2}

    @pytest.mark.anyio()
    async def test_retrograde_refuses_a_partial_voice(self) -> None:
        from mcp_score.tools.manipulation import transform_passage

        mock_bridge = _bridge_with_tiling_export()

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(await transform_passage("retrograde", 1, 1, 0, voice=2))

        assert "voice 2" in result["error"]
        mock_bridge.process_sequence.assert_not_awaited()

    @pytest.mark.anyio()
    async def test_sequence_positions_every_copy(self) -> None:
        from mcp_score.tools.manipulation import transform_passage

        mock_bridge = _bridge_with_tiling_export()

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(
                await transform_passage(
                    "sequence", 1, 1, 0, key="C", copies=2, degrees=1
                )
            )

        assert result["destination_end"] == 3
        assert [c["measure"] for c in result["copies"]] == [2, 3]
        steps = mock_bridge.process_sequence.await_args.args[0]
        gotos = [s["params"]["measure"] for s in steps if s["action"] == "goToMeasure"]
        assert gotos == [2, 3]
        # One batch, so the whole sequence is a single undo group.
        assert mock_bridge.process_sequence.await_count == 1

    @pytest.mark.anyio()
    async def test_sequence_reports_measures_it_overwrote(self) -> None:
        from mcp_score.tools.manipulation import transform_passage

        mock_bridge = _bridge_with_tiling_export()

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(
                await transform_passage(
                    "sequence", 1, 1, 0, key="C", copies=2, degrees=1
                )
            )

        # Measure 2 holds a whole note; measure 3 holds a rest.
        assert result["overwrote_existing_notes"] == [2]
        assert "replaced" in result["note"]

    @pytest.mark.anyio()
    async def test_sequence_refuses_beyond_the_end_and_writes_nothing(self) -> None:
        from mcp_score.tools.manipulation import transform_passage

        mock_bridge = _bridge_with_tiling_export()

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(
                await transform_passage(
                    "sequence", 1, 1, 0, key="C", copies=9, degrees=1
                )
            )

        assert "append_live_measures" in result["error"]
        mock_bridge.process_sequence.assert_not_awaited()

    @pytest.mark.anyio()
    async def test_end_measure_beyond_the_score_is_rejected(self) -> None:
        from mcp_score.tools.manipulation import transform_passage

        mock_bridge = _bridge_with_tiling_export()

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(
                await transform_passage("invert", 1, 99, 0, key="C", axis="G4")
            )

        assert "out of range" in result["error"]
        mock_bridge.set_pitches.assert_not_awaited()


class TestClefTools:
    """Clef tools: guards, validation, and parameter mapping."""

    @staticmethod
    def _musescore_mock() -> AsyncMock:
        mock_bridge = AsyncMock(spec=MuseScoreBridge)
        mock_bridge.is_connected = True
        return mock_bridge

    @pytest.mark.anyio()
    async def test_get_live_clefs_requires_connection(self) -> None:
        from mcp_score.tools.manipulation import get_live_clefs

        with patch("mcp_score.tools.get_active_bridge", return_value=None):
            result = json.loads(await get_live_clefs())

        assert "Not connected" in result["error"]

    @pytest.mark.anyio()
    async def test_get_live_clefs_passes_staff_through(self) -> None:
        from mcp_score.tools.manipulation import get_live_clefs

        mock_bridge = self._musescore_mock()
        mock_bridge.get_clefs = AsyncMock(return_value={"result": {"clefs": []}})

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            await get_live_clefs(staff=1)

        mock_bridge.get_clefs.assert_awaited_once_with(1)

    @pytest.mark.anyio()
    async def test_get_live_clefs_rejects_non_musescore_bridge(self) -> None:
        from mcp_score.tools.manipulation import get_live_clefs

        mock_bridge = AsyncMock()
        mock_bridge.is_connected = True
        mock_bridge.application_name = "Dorico"

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(await get_live_clefs())

        assert "only supported with MuseScore" in result["error"]

    @pytest.mark.anyio()
    async def test_set_live_clef_rejects_unknown_type(self) -> None:
        """A typo must come back with the valid list, not reach MuseScore."""
        from mcp_score.tools.manipulation import set_live_clef

        mock_bridge = self._musescore_mock()

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(await set_live_clef(1, "trebble"))

        assert "Unknown clef type" in result["error"]
        assert "treble" in result["error"]
        mock_bridge.set_clef.assert_not_awaited()

    @pytest.mark.anyio()
    async def test_set_live_clef_rejects_measure_zero(self) -> None:
        from mcp_score.tools.manipulation import set_live_clef

        mock_bridge = self._musescore_mock()

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(await set_live_clef(0, "bass"))

        assert "must be >= 1" in result["error"]
        mock_bridge.set_clef.assert_not_awaited()

    @pytest.mark.anyio()
    async def test_set_live_clef_positions_staff_before_measure(self) -> None:
        """Staff first, then measure: goToStaff resets the intra-measure
        tick, so doing it after goToMeasure would discard the position."""
        from mcp_score.tools.manipulation import set_live_clef

        mock_bridge = self._musescore_mock()
        mock_bridge.set_clef = AsyncMock(return_value={"result": {"type": "bass"}})
        calls: list[str] = []

        def record(label: str) -> Callable[..., dict[str, str]]:
            def _record(*_args: object, **_kwargs: object) -> dict[str, str]:
                calls.append(label)
                return {"result": "ok"}

            return _record

        mock_bridge.go_to_staff = AsyncMock(side_effect=record("staff"))
        mock_bridge.go_to_measure = AsyncMock(side_effect=record("measure"))

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            await set_live_clef(4, "bass", staff=1)

        assert calls == ["staff", "measure"]
        mock_bridge.go_to_staff.assert_awaited_once_with(1)
        mock_bridge.go_to_measure.assert_awaited_once_with(4)
        mock_bridge.set_clef.assert_awaited_once_with("bass")

    @pytest.mark.anyio()
    async def test_remove_live_clefs_refuses_and_never_reaches_musescore(self) -> None:
        """Clef deletion is impossible in MuseScore Studio 4.7.4-4.7.7.

        The tool must refuse up front rather than send a command that
        cannot succeed: the plugin's reply to a failed removal looks
        enough like a success to be mistaken for one.
        """
        from mcp_score.tools.manipulation import remove_live_clefs

        mock_bridge = self._musescore_mock()

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(
                await remove_live_clefs(
                    staff=1, start_measure=2, end_measure=6, mid_measure_only=True
                )
            )

        assert "cannot be removed" in result["error"]
        mock_bridge.remove_clef.assert_not_awaited()

    @pytest.mark.anyio()
    async def test_remove_live_clefs_names_both_workarounds(self) -> None:
        """A refusal is only useful if it says what to do instead."""
        from mcp_score.tools.manipulation import remove_live_clefs

        mock_bridge = self._musescore_mock()

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(await remove_live_clefs(staff=0))

        assert "set_live_clef" in result["error"]
        assert "get_live_clefs" in result["error"]

    @pytest.mark.anyio()
    async def test_remove_live_clefs_rejects_measure_zero(self) -> None:
        from mcp_score.tools.manipulation import remove_live_clefs

        mock_bridge = self._musescore_mock()

        with patch("mcp_score.tools.get_active_bridge", return_value=mock_bridge):
            result = json.loads(await remove_live_clefs(start_measure=0))

        assert "start_measure must be >= 1" in result["error"]
        mock_bridge.remove_clef.assert_not_awaited()
