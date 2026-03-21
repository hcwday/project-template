"""ReACT 파이프라인 테스트."""


from src.models.react import ToolDefinition
from src.pipelines.react import (
    extract_final_answer,
    format_tools_description,
    get_unused_hint,
    parse_tool_call,
)


class TestToolCallParser:
    def test_parse_valid_tool_call(self):
        text = '''Thought: 분석이 필요하다.
<tool_call>
{"name": "insight_forge", "parameters": {"query": "test query"}}
</tool_call>'''
        result = parse_tool_call(text)
        assert result is not None
        assert result.name == "insight_forge"
        assert result.parameters == {"query": "test query"}

    def test_parse_no_tool_call(self):
        text = "그냥 텍스트입니다."
        result = parse_tool_call(text)
        assert result is None

    def test_parse_invalid_json(self):
        text = "<tool_call>\n{invalid json}\n</tool_call>"
        result = parse_tool_call(text)
        assert result is None


class TestFinalAnswer:
    def test_extract_final_answer(self):
        text = "Thought: 충분한 정보를 확보했다.\n\nFinal Answer: 이것이 최종 답변입니다."
        result = extract_final_answer(text)
        assert result == "이것이 최종 답변입니다."

    def test_extract_no_marker(self):
        text = "마커가 없는 텍스트"
        result = extract_final_answer(text)
        assert result == "마커가 없는 텍스트"


class TestToolsDescription:
    def test_format_tools(self):
        tools = [
            ToolDefinition(name="tool_a", description="설명 A"),
            ToolDefinition(name="tool_b", description="설명 B"),
        ]
        desc = format_tools_description(tools)
        assert "tool_a" in desc
        assert "tool_b" in desc
        assert "설명 A" in desc

    def test_unused_hint(self):
        tools = [
            ToolDefinition(name="tool_a", description="A"),
            ToolDefinition(name="tool_b", description="B"),
            ToolDefinition(name="tool_c", description="C"),
        ]
        hint = get_unused_hint(tools, {"tool_a"})
        assert "tool_b" in hint
        assert "tool_c" in hint
        assert "tool_a" not in hint

    def test_no_unused(self):
        tools = [ToolDefinition(name="tool_a", description="A")]
        hint = get_unused_hint(tools, {"tool_a"})
        assert hint == ""
