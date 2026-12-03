"""Tests for the Gemini service."""

from unittest.mock import MagicMock, patch

from balanceai_backend.services.gemini import GeminiClient, converse


class TestGeminiClient:
    """Tests for GeminiClient class."""

    def test_init_with_explicit_api_key(self):
        """Test client initialization with explicit API key."""
        with patch("balanceai_backend.services.gemini.genai") as mock_genai:
            client = GeminiClient(api_key="test-key")
            mock_genai.Client.assert_called_once_with(api_key="test-key")
            assert client.model_id == "gemini-2.5-flash-lite"

    def test_init_defaults_to_settings(self):
        """Test client initialization falls back to settings.gemini_api_key."""
        with (
            patch("balanceai_backend.services.gemini.genai") as mock_genai,
            patch("balanceai_backend.services.gemini.settings") as mock_settings,
        ):
            mock_settings.require.return_value = "settings-key"
            GeminiClient()
            mock_settings.require.assert_called_once_with("gemini_api_key")
            mock_genai.Client.assert_called_once_with(api_key="settings-key")

    def test_custom_model_id(self):
        """Test client initialization with a custom model ID."""
        with (
            patch("balanceai_backend.services.gemini.genai"),
            patch("balanceai_backend.services.gemini.settings") as mock_settings,
        ):
            mock_settings.gemini_api_key = "test-key"
            client = GeminiClient(model_id="gemini-2.5-pro")
            assert client.model_id == "gemini-2.5-pro"

    def test_converse(self):
        """Test the converse method passes arguments correctly and returns text."""
        with patch("balanceai_backend.services.gemini.genai") as mock_genai:
            mock_response = MagicMock()
            mock_response.text = "Test response"
            mock_genai_instance = MagicMock()
            mock_genai_instance.models.generate_content.return_value = mock_response
            mock_genai.Client.return_value = mock_genai_instance

            client = GeminiClient(api_key="test-key")
            result = client.converse(
                user_message="Hello",
                system_prompt="Be helpful",
                max_tokens=100,
            )

            assert result == "Test response"
            mock_genai_instance.models.generate_content.assert_called_once_with(
                model="gemini-2.5-flash-lite",
                contents="Hello",
                config={
                    "system_instruction": "Be helpful",
                    "max_output_tokens": 100,
                },
            )

    def test_converse_default_max_tokens(self):
        """Test that converse uses 1024 as default max_tokens."""
        with patch("balanceai_backend.services.gemini.genai") as mock_genai:
            mock_response = MagicMock()
            mock_response.text = "response"
            mock_genai_instance = MagicMock()
            mock_genai_instance.models.generate_content.return_value = mock_response
            mock_genai.Client.return_value = mock_genai_instance

            client = GeminiClient(api_key="test-key")
            client.converse(user_message="Hi", system_prompt="prompt")

            call_kwargs = mock_genai_instance.models.generate_content.call_args
            assert call_kwargs.kwargs["config"]["max_output_tokens"] == 1024


class TestConverseFunction:
    """Tests for the standalone converse function."""

    def test_delegates_to_client(self):
        """Test that converse delegates to client.converse with correct args."""
        mock_client = MagicMock(spec=GeminiClient)
        mock_client.converse.return_value = "Function response"

        result = converse(
            client=mock_client,
            user_message="Test message",
            system_prompt="Test prompt",
            max_tokens=512,
        )

        assert result == "Function response"
        mock_client.converse.assert_called_once_with(
            user_message="Test message",
            system_prompt="Test prompt",
            max_tokens=512,
        )

    def test_default_max_tokens(self):
        """Test that converse uses 1024 as default max_tokens."""
        mock_client = MagicMock(spec=GeminiClient)
        mock_client.converse.return_value = "response"

        converse(client=mock_client, user_message="Hi", system_prompt="prompt")

        mock_client.converse.assert_called_once_with(
            user_message="Hi",
            system_prompt="prompt",
            max_tokens=1024,
        )
