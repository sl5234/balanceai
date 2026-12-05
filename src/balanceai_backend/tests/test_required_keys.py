"""Tools that need an AI key check for it first and fail with what to add;
Tavily is optional, so without its key classification just skips web lookups."""

import asyncio
import logging
from unittest.mock import MagicMock, patch

import pytest
from balanceai_backend.config import settings
from balanceai_backend.servers.bookkeeping_server import (
    analyze_financial_question,
    create_report_definition,
    upload_receipt,
)
from balanceai_backend.servers.link_bank_server import sync_bank_transactions
from balanceai_backend.source_transactions.classify_transactions import _search_web

_BK = "balanceai_backend.servers.bookkeeping_server"


@pytest.fixture
def no_anthropic_key(monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", None)


class TestAnthropicKeyIsRequired:
    def test_upload_receipt_asks_for_the_key_before_reading(self, no_anthropic_key):
        with (
            patch(f"{_BK}.read_receipt") as read,
            pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY isn't set"),
        ):
            asyncio.run(upload_receipt(MagicMock(), "receipt.jpg"))
        read.assert_not_called()

    def test_analyze_asks_for_the_key_before_calling_the_ai(self, no_anthropic_key):
        with (
            patch(f"{_BK}.anthropic_service.parse") as parse,
            pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY isn't set"),
        ):
            asyncio.run(analyze_financial_question(MagicMock(), "How much did I spend?"))
        parse.assert_not_called()

    def test_sync_asks_for_the_key_before_saving_anything(self, no_anthropic_key):
        with (
            patch(
                "balanceai_backend.servers.link_bank_server.sync_source_transactions_from_plaid"
            ) as sync,
            pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY isn't set"),
        ):
            sync_bank_transactions()
        sync.assert_not_called()


class TestGeminiKeyIsRequiredForReports:
    def test_create_report_definition_asks_for_the_key_first(self, monkeypatch):
        monkeypatch.setattr(settings, "gemini_api_key", None)
        with (
            patch(f"{_BK}.gemini_converse") as converse,
            patch(f"{_BK}._save_report_definition") as save,
            pytest.raises(RuntimeError, match="GEMINI_API_KEY isn't set"),
        ):
            create_report_definition(name="x", prompt="x", unparameterized_sql="SELECT 1")
        converse.assert_not_called()
        save.assert_not_called()


class TestTavilyKeyIsOptional:
    def test_no_key_means_no_web_lookups_and_no_warnings(self, monkeypatch, caplog):
        monkeypatch.setattr(settings, "tavily_api_key", None)
        source = MagicMock(description="SQ *BLUE BOTTLE", category=None, category_confidence=None)
        with (
            patch(
                "balanceai_backend.source_transactions.classify_transactions.tavily_service.search"
            ) as search,
            caplog.at_level(logging.DEBUG),
        ):
            assert _search_web([source]) == {}
        search.assert_not_called()
        assert not [r for r in caplog.records if r.levelno >= logging.WARNING]
