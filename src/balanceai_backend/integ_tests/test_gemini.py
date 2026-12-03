"""Real (paid) calls to Gemini. Run with `pytest integ_tests/`; needs
GEMINI_API_KEY in balanceai_backend_secrets/.env or the environment."""

import os

import pytest

from balanceai_backend.services.gemini import GeminiClient


@pytest.mark.integration
class TestGeminiIntegration:
    """Integration tests that make real API calls to Gemini.

    Run with: pytest -m integration
    Requires GEMINI_API_KEY environment variable to be set.

    Rate limits (gemini-2.5-flash): 20 requests per minute.
    """

    RATE_LIMIT_DELAY = 4  # seconds between calls
    MAX_RETRIES = 3
    RETRY_DELAY = 10  # seconds to wait on rate limit error

    @pytest.fixture
    def client(self):
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            pytest.skip("GEMINI_API_KEY environment variable not set")
        return GeminiClient(api_key=api_key)

    def _call_with_retry(self, func, *args, **kwargs):
        import time

        from google.genai.errors import ClientError

        for attempt in range(self.MAX_RETRIES):
            try:
                return func(*args, **kwargs)
            except ClientError as e:
                if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
                    if attempt < self.MAX_RETRIES - 1:
                        wait_time = self.RETRY_DELAY * (attempt + 1)
                        print(f"\nRate limited, waiting {wait_time}s before retry...")
                        time.sleep(wait_time)
                    else:
                        raise
                else:
                    raise

    def test_simple_response(self, client):
        """Test that a basic call returns a non-empty response."""
        import time

        response = self._call_with_retry(
            client.converse,
            user_message="What is 2 + 2? Reply with just the number.",
            system_prompt="You are a helpful assistant. Be concise.",
            max_tokens=10,
        )

        assert response is not None
        assert len(response) > 0
        assert "4" in response

        time.sleep(self.RATE_LIMIT_DELAY)

    def test_financial_query_response_format(self, client):
        """Test that Gemini returns valid JSON for a financial analysis question."""
        import json
        import re
        import time
        from datetime import UTC, datetime

        from balanceai_backend.prompts.financial_query_prompt import financial_query_system_prompt

        response = self._call_with_retry(
            client.converse,
            user_message="How much did I spend at Shell in October 2025?",
            system_prompt=financial_query_system_prompt(datetime.now(UTC).date()),
            max_tokens=1024,
        )

        # Strip markdown code fences if present
        json_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", response)
        json_str = json_match.group(1).strip() if json_match else response.strip()
        parsed = json.loads(json_str)

        assert "sql" in parsed, "Response must contain a 'sql' key"
        assert "description" in parsed, "Response must contain a 'description' key"
        assert parsed["sql"].strip().upper().startswith("SELECT"), "sql must be a SELECT statement"
        # Should filter by counterparty, not description
        assert (
            "counterparty" in parsed["sql"].lower()
        ), "sql should filter by counterparty for merchant queries"

        time.sleep(self.RATE_LIMIT_DELAY)
