"""Tests for the MuseScore WebSocket bridge client."""

import asyncio
import itertools
import json
from unittest.mock import AsyncMock, patch

import pytest
import websockets.exceptions

from mcp_score.bridge.musescore import MuseScoreBridge


class TestMuseScoreBridgeConnection:
    def test_new_bridge_is_not_connected(self) -> None:
        # Arrange
        bridge = MuseScoreBridge()

        # Act / Assert
        assert bridge.is_connected is False

    @pytest.mark.anyio()
    async def test_connect_without_server_returns_false(self) -> None:
        # Arrange
        bridge = MuseScoreBridge(host="localhost", port=19999)

        # Act
        connected = await bridge.connect()

        # Assert
        assert connected is False
        assert bridge.is_connected is False

    @pytest.mark.anyio()
    async def test_send_command_without_server_returns_error(self) -> None:
        # Arrange
        bridge = MuseScoreBridge(host="localhost", port=19999)

        # Act
        result = await bridge.send_command("ping")

        # Assert
        assert "error" in result
        assert "Cannot connect" in result["error"]

    @pytest.mark.anyio()
    async def test_ping_without_connection_returns_false(self) -> None:
        # Arrange
        bridge = MuseScoreBridge(host="localhost", port=19999)

        # Act
        alive = await bridge.ping()

        # Assert
        assert alive is False


class TestMuseScoreBridgeReconnect:
    @pytest.mark.anyio()
    async def test_reconnect_failure_returns_error(self) -> None:
        """When first send fails and reconnect also fails, return error."""
        # Arrange
        bridge = MuseScoreBridge()
        mock_connection = AsyncMock()
        bridge._connection = mock_connection

        mock_connection.send = AsyncMock()
        mock_connection.recv = AsyncMock(
            side_effect=websockets.exceptions.ConnectionClosed(None, None)
        )

        # Act — force the reconnect attempt to fail regardless of whether a
        # real MuseScore instance happens to be listening on localhost:18765
        with patch(
            "mcp_score.bridge.musescore.websockets.connect",
            side_effect=OSError("connection refused"),
        ):
            result = await bridge.send_command("ping")

        # Assert
        assert "error" in result
        assert bridge._connection is None

    @pytest.mark.anyio()
    async def test_non_text_response_returns_error(self) -> None:
        """Binary WebSocket response should produce an error."""
        # Arrange
        bridge = MuseScoreBridge()
        mock_connection = AsyncMock()
        bridge._connection = mock_connection

        mock_connection.send = AsyncMock()
        mock_connection.recv = AsyncMock(return_value=b"binary data")

        # Act
        result = await bridge._send_raw('{"command": "ping"}')

        # Assert
        assert "error" in result
        assert "non-text" in result["error"]


class TestMuseScoreBridgeClefCommands:
    """Clef convenience methods map to the right wire command and params."""

    @pytest.fixture()
    def anyio_backend(self) -> str:
        return "asyncio"

    @staticmethod
    def _bridge_with_capture() -> tuple[MuseScoreBridge, AsyncMock]:
        bridge = MuseScoreBridge()
        sender = AsyncMock(return_value={"result": {}})
        bridge.send_command = sender  # type: ignore[method-assign]
        return bridge, sender

    @pytest.mark.anyio()
    async def test_get_clefs_without_staff_sends_no_filter(self) -> None:
        bridge, sender = self._bridge_with_capture()

        await bridge.get_clefs()

        sender.assert_awaited_once_with("getClefs", {})

    @pytest.mark.anyio()
    async def test_get_clefs_with_staff_filters(self) -> None:
        bridge, sender = self._bridge_with_capture()

        await bridge.get_clefs(staff=1)

        sender.assert_awaited_once_with("getClefs", {"staff": 1})

    @pytest.mark.anyio()
    async def test_set_clef_sends_named_type(self) -> None:
        bridge, sender = self._bridge_with_capture()

        await bridge.set_clef("bass")

        sender.assert_awaited_once_with("setClef", {"type": "bass"})

    @pytest.mark.anyio()
    async def test_set_clef_subtype_takes_precedence_over_name(self) -> None:
        """An explicit ClefType integer is the escape hatch for variants
        the named table does not cover, so it must win."""
        bridge, sender = self._bridge_with_capture()

        await bridge.set_clef("bass", subtype=7)

        sender.assert_awaited_once_with("setClef", {"subtype": 7})

    @pytest.mark.anyio()
    async def test_remove_clef_omits_unset_filters(self) -> None:
        """Only the filters actually given are sent -- a None must not
        arrive as a filter the plugin would try to match."""
        bridge, sender = self._bridge_with_capture()

        await bridge.remove_clef(staff=1, mid_measure_only=True)

        sender.assert_awaited_once_with(
            "removeClef", {"staff": 1, "midMeasureOnly": True}
        )

    @pytest.mark.anyio()
    async def test_remove_clef_maps_measure_range_to_camel_case(self) -> None:
        bridge, sender = self._bridge_with_capture()

        await bridge.remove_clef(staff=0, start_measure=2, end_measure=6)

        sender.assert_awaited_once_with(
            "removeClef", {"staff": 0, "startMeasure": 2, "endMeasure": 6}
        )

    @pytest.mark.anyio()
    async def test_remove_clef_with_no_filters_sends_empty_params(self) -> None:
        """The plugin owns the refusal, so the bridge must not silently
        invent a filter that would narrow an unfiltered request."""
        bridge, sender = self._bridge_with_capture()

        await bridge.remove_clef()

        sender.assert_awaited_once_with("removeClef", {})


async def _never() -> str:
    await asyncio.sleep(3600)
    return ""


class TestMuseScoreBridgeLateReplies:
    """A timed-out request must never cost the user their MuseScore.

    MuseScore 4.7.7 asserts in WebSocketServerApi::send when the plugin
    replies to a client that has gone, and the whole application dies.
    Seen live: a command blocked behind a modal dialog outlived the
    client's timeout, the client hung up, and dismissing the dialog
    killed MuseScore with every unsaved edit.
    """

    @pytest.fixture()
    def anyio_backend(self) -> str:
        return "asyncio"

    @staticmethod
    def _bridge(*replies: str) -> tuple[MuseScoreBridge, AsyncMock]:
        bridge = MuseScoreBridge()
        bridge.RECV_TIMEOUT = 0.05
        connection = AsyncMock()
        connection.recv = AsyncMock(side_effect=list(replies) if replies else _never)
        bridge._connection = connection
        return bridge, connection

    @pytest.mark.anyio()
    async def test_timeout_keeps_the_socket_and_does_not_resend(self) -> None:
        bridge, connection = self._bridge()

        with patch(
            "mcp_score.bridge.musescore.websockets.connect",
            side_effect=AssertionError("must not reconnect after a timeout"),
        ):
            result = await bridge.send_command("addNote", {"pitch": 60})

        assert "did not answer" in result["error"]
        assert bridge._connection is connection
        connection.close.assert_not_awaited()
        connection.send.assert_awaited_once()
        assert len(bridge._late) == 1

    @pytest.mark.anyio()
    async def test_every_command_carries_a_request_id(self) -> None:
        bridge, connection = self._bridge('{"result": "pong", "id": 1}')

        await bridge.send_command("ping")

        sent = json.loads(connection.send.await_args.args[0])
        assert sent == {"command": "ping", "id": 1}

    @pytest.mark.anyio()
    async def test_a_late_reply_is_not_mistaken_for_the_next_answer(self) -> None:
        bridge, _ = self._bridge(
            '{"result": {"pitch": 60}, "id": 1}',
            '{"result": "pong", "id": 2}',
        )
        bridge._request_ids = itertools.count(2)
        bridge._late = {1}

        result = await bridge.send_command("ping")

        assert result == {"result": "pong"}
        assert bridge._late == set()

    @pytest.mark.anyio()
    async def test_a_reply_without_an_id_is_accepted(self) -> None:
        """Plugins before 0.4.8 do not echo the id."""
        bridge, _ = self._bridge('{"result": "pong"}')

        assert await bridge.send_command("ping") == {"result": "pong"}

    @pytest.mark.anyio()
    async def test_disconnect_with_a_reply_owed_leaves_the_socket_open(self) -> None:
        bridge, connection = self._bridge()
        bridge._late = {7}

        await bridge.disconnect()

        connection.close.assert_not_awaited()
        assert bridge._orphans == [connection]
        assert bridge.is_connected is False

    @pytest.mark.anyio()
    async def test_disconnect_waits_for_the_owed_reply_then_closes(self) -> None:
        bridge, connection = self._bridge('{"result": {}, "id": 7}')
        bridge._late = {7}

        await bridge.disconnect()

        connection.close.assert_awaited_once()
        assert bridge._orphans == []

    @pytest.mark.anyio()
    async def test_connect_disables_protocol_keepalive(self) -> None:
        """A plugin blocked behind a modal cannot answer WebSocket pings;
        with keepalive on, the library itself hangs up mid-command (seen
        live at ~40 s into a blocked export)."""
        bridge = MuseScoreBridge()
        connect = AsyncMock(return_value=AsyncMock())

        with patch("mcp_score.bridge.musescore.websockets.connect", connect):
            assert await bridge.connect() is True

        assert connect.await_args.kwargs.get("ping_interval", "unset") is None
