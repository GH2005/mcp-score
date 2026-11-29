"""Static contract between the QML plugin and the Python side.

The plugin implements most commands twice -- once in the handleMessage
dispatcher and again in the processSequence switch -- and the server
describes the sequence surface in prose. These tests read the QML source
and pin the parts that have drifted before, without needing MuseScore.
"""

import re
from pathlib import Path

import mcp_score.tools.manipulation as manipulation
from mcp_score.tools.manipulation import process_live_sequence

QML = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "mcp_score"
    / "musescore"
    / "mcp-score-bridge.qml"
)


def _qml() -> str:
    return QML.read_text(encoding="utf-8")


def _sequence_switch_actions() -> set[str]:
    """Actions accepted inside processSequence (cases that are not the
    dispatcher's ``return handle...`` lines)."""
    return {
        m.group(1)
        for line in _qml().splitlines()
        if "return handle" not in line
        for m in [re.search(r'case "([A-Za-z]+)"', line)]
        if m
    }


def _docstring_supported_actions() -> set[str]:
    doc = process_live_sequence.__doc__ or ""
    match = re.search(r"Supported actions:(.*?)\.\s", doc, re.DOTALL)
    assert match, "process_live_sequence docstring lost its action list"
    return {a.strip() for a in match.group(1).split(",") if a.strip()}


def test_every_documented_sequence_action_exists_in_the_plugin() -> None:
    """The docstring is the tool description the model reads. It once
    advertised a ``transpose`` action the plugin never had."""
    missing = _docstring_supported_actions() - _sequence_switch_actions()
    assert not missing, f"docstring names actions the plugin lacks: {missing}"


def test_documented_actions_exclude_the_ones_the_server_refuses() -> None:
    refused = manipulation._CRASHING_ACTIONS | manipulation._CORRUPTING_ACTIONS  # pyright: ignore[reportPrivateUsage]
    advertised = _docstring_supported_actions() & refused
    assert not advertised, f"docstring advertises refused actions: {advertised}"


def test_crashing_actions_are_guarded_inside_the_sequence_switch() -> None:
    """A raw wire processSequence must not reach a crashing handler just
    because the top-level command refuses it -- the switch is separate code."""
    source = _qml()
    for action in manipulation._CRASHING_ACTIONS:  # pyright: ignore[reportPrivateUsage]
        assert f'sequenceCrashGuard("{action}", params)' in source, (
            f"{action} has no processSequence guard"
        )
