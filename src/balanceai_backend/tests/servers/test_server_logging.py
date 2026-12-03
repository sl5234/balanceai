"""The servers log to LOGS_DIR, and only once started: importing them (as
tests do) writes no log file."""

import logging
from unittest.mock import patch

from balanceai_backend.servers import bookkeeping_server, link_bank_server


def _file_handlers(logger: logging.Logger) -> list[logging.FileHandler]:
    return [h for h in logger.handlers if isinstance(h, logging.FileHandler)]


class TestImportingWritesNoLog:
    def test_bookkeeping_server(self):
        assert _file_handlers(bookkeeping_server.logger) == []

    def test_link_bank_server(self):
        assert _file_handlers(logging.getLogger("balanceai_backend")) == []


class TestLogToFile:
    def test_bookkeeping_server_logs_to_logs_dir(self, tmp_path):
        logger = bookkeeping_server.logger
        with patch.object(bookkeeping_server, "LOGS_DIR", tmp_path / "logs"):
            bookkeeping_server._log_to_file()
        try:
            [handler] = _file_handlers(logger)
            assert handler.baseFilename == str(tmp_path / "logs" / "bookkeeping_server.log")
        finally:
            for h in _file_handlers(logger):
                logger.removeHandler(h)
                h.close()

    def test_link_bank_server_logs_to_logs_dir(self, tmp_path):
        logger = logging.getLogger("balanceai_backend")
        level = logger.level
        with patch.object(link_bank_server, "LOGS_DIR", tmp_path / "logs"):
            link_bank_server._log_to_file()
        try:
            [handler] = _file_handlers(logger)
            assert handler.baseFilename == str(tmp_path / "logs" / "link_bank_server.log")
        finally:
            for h in _file_handlers(logger):
                logger.removeHandler(h)
                h.close()
            logger.setLevel(level)
