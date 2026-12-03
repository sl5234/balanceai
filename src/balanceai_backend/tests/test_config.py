import pytest
from balanceai_backend.config import Settings


class TestSettings:
    def test_keys_load_from_the_environment(self, monkeypatch):
        monkeypatch.setenv("ANTHROPIC_API_KEY", "a-key")
        monkeypatch.setenv("GEMINI_API_KEY", "g-key")
        monkeypatch.setenv("TAVILY_API_KEY", "t-key")
        s = Settings()
        assert (s.anthropic_api_key, s.gemini_api_key, s.tavily_api_key) == (
            "a-key",
            "g-key",
            "t-key",
        )

    def test_require_returns_a_set_value(self, monkeypatch):
        monkeypatch.setenv("ANTHROPIC_API_KEY", "a-key")
        assert Settings().require("anthropic_api_key") == "a-key"

    def test_require_names_a_missing_key_and_where_to_set_it(self, monkeypatch):
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        with pytest.raises(RuntimeError, match=r"ANTHROPIC_API_KEY isn't set.*\.env"):
            Settings().require("anthropic_api_key")

    def test_an_empty_key_counts_as_missing(self, monkeypatch):
        monkeypatch.setenv("TAVILY_API_KEY", "")
        with pytest.raises(RuntimeError, match="TAVILY_API_KEY"):
            Settings().require("tavily_api_key")

    def test_content_logging_is_off_unless_balanceai_log_content_is_set(self, monkeypatch):
        monkeypatch.delenv("BALANCEAI_LOG_CONTENT", raising=False)
        assert Settings().log_content is False
        monkeypatch.setenv("BALANCEAI_LOG_CONTENT", "1")
        assert Settings().log_content is True
