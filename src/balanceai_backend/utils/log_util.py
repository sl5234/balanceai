"""Keep financial content out of the logs unless the user opts in (SBL-4)."""

from balanceai_backend.config import settings

HIDDEN = "<hidden: set BALANCEAI_LOG_CONTENT=1 to log>"


def hidden(value: object) -> object:
    """The value to log: itself if content logging is on, else a placeholder."""
    return value if settings.log_content else HIDDEN


def error_text(error: BaseException) -> str:
    """An error for the log: its message if content logging is on (messages
    can quote values), else only its type, e.g. 'OperationalError'."""
    return f"{type(error).__name__}: {error}" if settings.log_content else type(error).__name__
