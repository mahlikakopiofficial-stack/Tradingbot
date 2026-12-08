from app.strategies.pairs import research_pair


def test_needs_history():
    assert research_pair([1, 2])["status"] == "insufficient_history"


def test_research_only():
    result = research_pair(list(range(29)) + [100])
    assert result["status"] == "research_only"
    assert "warning" in result
