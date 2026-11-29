"""The user docs must name every MCP tool, under the module that defines it.

Six tools once went undocumented for months while the stated tool count
fell further behind with every PR. These checks derive the tool list from
source, so a new tool cannot land without its reference section.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = ROOT / "src" / "mcp_score" / "tools"
REFERENCE = ROOT / "docs" / "reference.md"
ARCHITECTURE = ROOT / "docs" / "architecture.md"
README = ROOT / "README.md"

#: Reference/architecture heading word -> the module whose tools it lists.
CATEGORIES = {
    "Connection": "connection",
    "Analysis": "analysis",
    "Manipulation": "manipulation",
    "Composition": "composition",
}


def _tools_by_module() -> dict[str, set[str]]:
    pattern = re.compile(r"@mcp\.tool\(\)\s*\n(?:async\s+)?def\s+(\w+)")
    return {
        path.stem: set(pattern.findall(path.read_text(encoding="utf-8")))
        for path in sorted(TOOLS_DIR.glob("*.py"))
        if path.stem != "__init__"
    }


def _all_tools() -> set[str]:
    return set().union(*_tools_by_module().values())


def _reference_sections() -> dict[str, tuple[int, set[str]]]:
    """Category -> (count stated in its heading, tools with a section)."""
    text = REFERENCE.read_text(encoding="utf-8")
    parts = re.split(r"^## (\w+) tools \((\d+)\)\s*$", text, flags=re.MULTILINE)
    sections: dict[str, tuple[int, set[str]]] = {}
    for index in range(1, len(parts), 3):
        name, count, body = parts[index], int(parts[index + 1]), parts[index + 2]
        tools = set(re.findall(r"^### `(\w+)`\s*$", body, flags=re.MULTILINE))
        sections[name] = (count, tools)
    return sections


def test_the_source_defines_tools_in_every_documented_module() -> None:
    modules = _tools_by_module()
    assert set(CATEGORIES.values()) == set(modules), (
        "a tool module was added or removed; give it a category in "
        "docs/reference.md and in CATEGORIES here"
    )


def test_every_tool_has_a_reference_section_under_its_own_module() -> None:
    modules = _tools_by_module()
    sections = _reference_sections()
    assert set(sections) == set(CATEGORIES), f"reference categories: {set(sections)}"
    for category, module in CATEGORIES.items():
        stated, documented = sections[category]
        assert documented == modules[module], (
            f"{category}: missing {sorted(modules[module] - documented)}, "
            f"misplaced {sorted(documented - modules[module])}"
        )
        assert stated == len(modules[module]), (
            f"'## {category} tools ({stated})' but {module}.py defines "
            f"{len(modules[module])}"
        )


def test_stated_totals_match_the_source() -> None:
    total = len(_all_tools())
    reference = REFERENCE.read_text(encoding="utf-8")
    architecture = ARCHITECTURE.read_text(encoding="utf-8")
    readme = README.read_text(encoding="utf-8")

    assert f"provides {total} tools across {len(CATEGORIES)} categories" in reference
    assert f"## MCP tools ({total} total)" in architecture
    assert f"MCP server with {total} tools" in readme


def test_architecture_tables_name_every_tool() -> None:
    architecture = ARCHITECTURE.read_text(encoding="utf-8")
    listed = set(re.findall(r"^\| `(\w+)`", architecture, flags=re.MULTILINE))
    missing = _all_tools() - listed
    assert not missing, f"docs/architecture.md tables miss {sorted(missing)}"
