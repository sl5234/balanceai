from balanceai_backend.config import settings
from balanceai_backend.utils.log_util import HIDDEN, error_text, hidden


class TestHidden:
    def test_hides_content_by_default(self):
        assert hidden({"counterparty": "Blue Bottle Coffee"}) == HIDDEN

    def test_shows_content_when_opted_in(self, monkeypatch):
        monkeypatch.setattr(settings, "log_content", True)
        assert hidden("Blue Bottle Coffee") == "Blue Bottle Coffee"


class TestErrorText:
    def test_only_the_type_by_default(self):
        assert error_text(ValueError("bad value 'Blue Bottle'")) == "ValueError"

    def test_the_message_too_when_opted_in(self, monkeypatch):
        monkeypatch.setattr(settings, "log_content", True)
        assert error_text(ValueError("bad")) == "ValueError: bad"
