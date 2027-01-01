"""Tests for the cross_reference API endpoint."""

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from django.http import HttpRequest
from django.test import SimpleTestCase
from ninja.testing import TestAsyncClient

from ai.views.cross_reference import post_cross_reference, router
from fAIth.test_helpers.csrf_helpers import add_csrf_token


class TestCrossReferenceView(SimpleTestCase):
    """Tests for the cross_reference API endpoint."""

    def setUp(self):
        """Set up test fixtures."""
        self.base_path = Path("ai", "llm", "prompts", "cross_reference")

    def _call_cross_reference(self, request, payload):
        """Helper to call async cross_reference function."""
        return asyncio.run(post_cross_reference(request, payload))

    def _build_request(self):
        """Build a request with the required state."""
        request = add_csrf_token(HttpRequest())
        request.method = "POST"
        request.state = {
            "milvus_db": AsyncMock(),
            "completions_obj": AsyncMock(),
        }
        return request

    def _build_payload(self):
        """Build a mock payload matching CrossReferenceInputSerializer fields."""
        payload = MagicMock()
        payload.selected_text = "For God so loved the world"
        payload.verses_text = "16) For God so loved the world, that he gave his only begotten Son, that whosoever believeth in him should not perish, but have everlasting life."
        payload.book = "John"
        payload.chapter = "3"
        payload.collection_name = "bsb"
        return payload

    def test_cross_reference_success(self):
        """Test successful cross_reference endpoint with valid payload."""
        request = self._build_request()
        payload = self._build_payload()

        with (
            patch("ai.views.cross_reference.async_read_file") as mock_read_file,
            patch("ai.views.cross_reference.stringify_vdb_results") as mock_stringify,
            patch("ai.views.cross_reference.get_verse_numbers", new_callable=AsyncMock) as mock_get_verses,
            patch("ai.views.cross_reference.cross_references_query", new_callable=AsyncMock) as mock_xref_query,
            patch(
                "ai.views.cross_reference.stringify_cross_reference_results", new_callable=AsyncMock
            ) as mock_stringify_xref,
            patch("ai.views.cross_reference.clean_llm_output") as mock_clean,
            patch("ai.views.cross_reference.render_to_string") as mock_render,
        ):
            request.state["milvus_db"].search = AsyncMock(return_value=[])
            request.state["completions_obj"].completions = AsyncMock(return_value="Cross-reference analysis.")

            async def mock_read(path):
                if "system.md" in str(path):
                    return "You are a knowledgeable Bible study assistant."
                elif "user.md" in str(path):
                    return (
                        "Selected text: {selected_text}\nContext: {vdb_context}\n"
                        "Cross-references: {cross_references_context}"
                    )
                return ""

            mock_read_file.side_effect = mock_read
            mock_stringify.return_value = (
                "If anyone confesses that Jesus is the Son of God, God abides in him, and he in God. (1 John 4:15)"
            )
            mock_get_verses.return_value = [16]
            mock_xref_query.return_value = [{"reference": "Romans 5:8"}]
            mock_stringify_xref.return_value = "Romans 5:8 - God proves His love for us."
            mock_clean.return_value = "<p>Cross-reference analysis.</p>"
            mock_render.return_value = "<html>Response</html>"

            response = self._call_cross_reference(request, payload)

            assert response.status_code == 200
            assert "text/html" in response["content-type"]
            assert b"Response" in response.content

            # Verify database search was called once for selected_text
            request.state["milvus_db"].search.assert_called_once()
            search_kwargs = request.state["milvus_db"].search.call_args.kwargs
            assert search_kwargs["collection_name"] == "bsb"
            assert search_kwargs["query"] == "For God so loved the world"

            # Verify cross-reference lookup was called with expected verse range
            mock_get_verses.assert_awaited_once_with(payload.verses_text)
            mock_xref_query.assert_awaited_once_with(
                version="bsb",
                starting_verse={"book": "John", "chapter": "3", "verse_number": 16},
                ending_verse={"book": "John", "chapter": "3", "verse_number": 16},
            )
            mock_stringify_xref.assert_awaited_once_with([{"reference": "Romans 5:8"}])

    def test_cross_reference_calls_llm_completions(self):
        """Test that cross_reference calls the LLM completions service with all formatted fields."""
        request = self._build_request()
        payload = self._build_payload()

        with (
            patch("ai.views.cross_reference.async_read_file") as mock_read_file,
            patch("ai.views.cross_reference.stringify_vdb_results") as mock_stringify,
            patch("ai.views.cross_reference.get_verse_numbers", new_callable=AsyncMock) as mock_get_verses,
            patch("ai.views.cross_reference.cross_references_query", new_callable=AsyncMock) as mock_xref_query,
            patch(
                "ai.views.cross_reference.stringify_cross_reference_results", new_callable=AsyncMock
            ) as mock_stringify_xref,
            patch("ai.views.cross_reference.clean_llm_output") as mock_clean,
            patch("ai.views.cross_reference.render_to_string") as mock_render,
        ):
            request.state["milvus_db"].search = AsyncMock(return_value=[])
            request.state["completions_obj"].completions = AsyncMock(return_value="Cross-reference analysis.")

            async def mock_read(path):
                if "system.md" in str(path):
                    return "You are a knowledgeable Bible study assistant."
                elif "user.md" in str(path):
                    return (
                        "Selected text: {selected_text}\nContext: {vdb_context}\n"
                        "Cross-references: {cross_references_context}\n"
                        "Verses: {verses_text}\nBook: {book}\nChapter: {chapter}\nVersion: {collection_name}"
                    )
                return ""

            mock_read_file.side_effect = mock_read
            mock_stringify.return_value = (
                "If anyone confesses that Jesus is the Son of God, God abides in him, and he in God. (1 John 4:15)"
            )
            mock_get_verses.return_value = [16, 17]
            mock_xref_query.return_value = [{"reference": "Romans 5:8"}]
            mock_stringify_xref.return_value = "Romans 5:8 - God proves His love for us."
            mock_clean.return_value = "<p>Cross-reference analysis.</p>"
            mock_render.return_value = "Rendered template"

            _ = self._call_cross_reference(request, payload)

            request.state["completions_obj"].completions.assert_called_once()
            call_args = request.state["completions_obj"].completions.call_args
            assert call_args[0][0] == "You are a knowledgeable Bible study assistant."
            user_prompt = call_args[0][1]
            assert "For God so loved the world" in user_prompt
            assert "16) For God so loved the world" in user_prompt
            assert "John" in user_prompt
            assert "3" in user_prompt
            assert "bsb" in user_prompt
            assert "1 John 4:15" in user_prompt
            assert "Romans 5:8" in user_prompt

            mock_xref_query.assert_awaited_once_with(
                version="bsb",
                starting_verse={"book": "John", "chapter": "3", "verse_number": 16},
                ending_verse={"book": "John", "chapter": "3", "verse_number": 17},
            )

    def test_cross_reference_handles_empty_vector_results(self):
        """Test that cross_reference handles empty vector database results."""
        request = self._build_request()
        payload = self._build_payload()

        with (
            patch("ai.views.cross_reference.async_read_file") as mock_read_file,
            patch("ai.views.cross_reference.unify_vdb_results") as mock_unify,
            patch("ai.views.cross_reference.stringify_vdb_results") as mock_stringify,
            patch("ai.views.cross_reference.get_verse_numbers", new_callable=AsyncMock) as mock_get_verses,
            patch("ai.views.cross_reference.cross_references_query", new_callable=AsyncMock) as mock_xref_query,
            patch(
                "ai.views.cross_reference.stringify_cross_reference_results", new_callable=AsyncMock
            ) as mock_stringify_xref,
            patch("ai.views.cross_reference.clean_llm_output") as mock_clean,
            patch("ai.views.cross_reference.render_to_string") as mock_render,
        ):
            request.state["milvus_db"].search = AsyncMock(return_value=[])
            request.state["completions_obj"].completions = AsyncMock(return_value="Cross-reference analysis.")

            async def mock_read(path):
                return "Bible study prompt"

            mock_read_file.side_effect = mock_read
            mock_unify.return_value = []
            mock_stringify.return_value = ""
            mock_get_verses.return_value = [16]
            mock_xref_query.return_value = []
            mock_stringify_xref.return_value = ""
            mock_clean.return_value = "<p>Cross-reference analysis.</p>"
            mock_render.return_value = "Template"

            response = self._call_cross_reference(request, payload)

            assert response.status_code == 200
            assert mock_stringify.call_count == 1

    def test_cross_reference_skips_query_when_no_verse_numbers(self):
        """Test that cross_references_query is skipped when get_verse_numbers returns empty."""
        request = self._build_request()
        payload = self._build_payload()

        with (
            patch("ai.views.cross_reference.async_read_file") as mock_read_file,
            patch("ai.views.cross_reference.stringify_vdb_results") as mock_stringify,
            patch("ai.views.cross_reference.get_verse_numbers", new_callable=AsyncMock) as mock_get_verses,
            patch("ai.views.cross_reference.cross_references_query", new_callable=AsyncMock) as mock_xref_query,
            patch(
                "ai.views.cross_reference.stringify_cross_reference_results", new_callable=AsyncMock
            ) as mock_stringify_xref,
            patch("ai.views.cross_reference.clean_llm_output") as mock_clean,
            patch("ai.views.cross_reference.render_to_string") as mock_render,
        ):
            request.state["milvus_db"].search = AsyncMock(return_value=[])
            request.state["completions_obj"].completions = AsyncMock(return_value="Cross-reference analysis.")

            async def mock_read(path):
                return "Bible study prompt"

            mock_read_file.side_effect = mock_read
            mock_stringify.return_value = ""
            mock_get_verses.return_value = []
            mock_stringify_xref.return_value = ""
            mock_clean.return_value = "<p>Cross-reference analysis.</p>"
            mock_render.return_value = "<html>Response</html>"

            response = self._call_cross_reference(request, payload)

            assert response.status_code == 200
            mock_xref_query.assert_not_awaited()
            mock_stringify_xref.assert_awaited_once_with([])

    def test_cross_reference_loads_correct_prompt_files(self):
        """Test that cross_reference loads prompts from correct file paths."""
        request = self._build_request()
        payload = self._build_payload()

        with (
            patch("ai.views.cross_reference.async_read_file") as mock_read_file,
            patch("ai.views.cross_reference.stringify_vdb_results") as mock_stringify,
            patch("ai.views.cross_reference.get_verse_numbers", new_callable=AsyncMock) as mock_get_verses,
            patch("ai.views.cross_reference.cross_references_query", new_callable=AsyncMock) as mock_xref_query,
            patch(
                "ai.views.cross_reference.stringify_cross_reference_results", new_callable=AsyncMock
            ) as mock_stringify_xref,
            patch("ai.views.cross_reference.clean_llm_output") as mock_clean,
            patch("ai.views.cross_reference.render_to_string") as mock_render,
        ):
            request.state["milvus_db"].search = AsyncMock(return_value=[])
            request.state["completions_obj"].completions = AsyncMock(return_value="Cross-reference analysis.")

            async def mock_read(path):
                return "Bible study prompt"

            mock_read_file.side_effect = mock_read
            mock_stringify.return_value = ""
            mock_get_verses.return_value = [16]
            mock_xref_query.return_value = []
            mock_stringify_xref.return_value = ""
            mock_clean.return_value = "<p>Cross-reference analysis.</p>"
            mock_render.return_value = "<html>Response</html>"

            _ = self._call_cross_reference(request, payload)

            assert mock_read_file.call_count == 2
            call_paths = [call[0][0] for call in mock_read_file.call_args_list]
            assert call_paths == [
                self.base_path.joinpath("system.md"),
                self.base_path.joinpath("user.md"),
            ]

    def test_cross_reference_renders_template(self):
        """Test that cross_reference renders the response template."""
        request = self._build_request()
        payload = self._build_payload()

        with (
            patch("ai.views.cross_reference.async_read_file") as mock_read_file,
            patch("ai.views.cross_reference.stringify_vdb_results") as mock_stringify,
            patch("ai.views.cross_reference.get_verse_numbers", new_callable=AsyncMock) as mock_get_verses,
            patch("ai.views.cross_reference.cross_references_query", new_callable=AsyncMock) as mock_xref_query,
            patch(
                "ai.views.cross_reference.stringify_cross_reference_results", new_callable=AsyncMock
            ) as mock_stringify_xref,
            patch("ai.views.cross_reference.clean_llm_output") as mock_clean,
            patch("ai.views.cross_reference.render_to_string") as mock_render,
        ):
            request.state["milvus_db"].search = AsyncMock(return_value=[])
            request.state["completions_obj"].completions = AsyncMock(return_value="Cross-reference analysis.")

            async def mock_read(path):
                return "Bible study prompt"

            mock_read_file.side_effect = mock_read
            mock_stringify.return_value = ""
            mock_get_verses.return_value = [16]
            mock_xref_query.return_value = []
            mock_stringify_xref.return_value = ""
            mock_clean.return_value = "<p>Cross-reference analysis.</p>"
            mock_render.return_value = "<html><body>Response</body></html>"

            _ = self._call_cross_reference(request, payload)

            mock_render.assert_called_once()
            call_args = mock_render.call_args
            assert call_args[0][0] == "partials/server_response_partial.html"
            assert call_args[0][1]["response_content"] is not None

    def test_cross_reference_response_content_type(self):
        """Test that cross_reference returns HTML content type."""
        request = self._build_request()
        payload = self._build_payload()

        with (
            patch("ai.views.cross_reference.async_read_file") as mock_read_file,
            patch("ai.views.cross_reference.stringify_vdb_results") as mock_stringify,
            patch("ai.views.cross_reference.get_verse_numbers", new_callable=AsyncMock) as mock_get_verses,
            patch("ai.views.cross_reference.cross_references_query", new_callable=AsyncMock) as mock_xref_query,
            patch(
                "ai.views.cross_reference.stringify_cross_reference_results", new_callable=AsyncMock
            ) as mock_stringify_xref,
            patch("ai.views.cross_reference.clean_llm_output") as mock_clean,
            patch("ai.views.cross_reference.render_to_string") as mock_render,
        ):
            request.state["milvus_db"].search = AsyncMock(return_value=[])
            request.state["completions_obj"].completions = AsyncMock(return_value="Cross-reference analysis.")

            async def mock_read(path):
                return "Bible study prompt"

            mock_read_file.side_effect = mock_read
            mock_stringify.return_value = ""
            mock_get_verses.return_value = [16]
            mock_xref_query.return_value = []
            mock_stringify_xref.return_value = ""
            mock_clean.return_value = "<p>Cross-reference analysis.</p>"
            mock_render.return_value = "<html>Response</html>"

            response = self._call_cross_reference(request, payload)

            assert "text/html" in response["content-type"]

    def test_cross_reference_uses_milvus_search_limit(self):
        """Test that cross_reference uses the full configured MILVUS_SEARCH_LIMIT."""
        request = self._build_request()
        payload = self._build_payload()

        with (
            patch("ai.views.cross_reference.async_read_file") as mock_read_file,
            patch("ai.views.cross_reference.stringify_vdb_results") as mock_stringify,
            patch("ai.views.cross_reference.get_verse_numbers", new_callable=AsyncMock) as mock_get_verses,
            patch("ai.views.cross_reference.cross_references_query", new_callable=AsyncMock) as mock_xref_query,
            patch(
                "ai.views.cross_reference.stringify_cross_reference_results", new_callable=AsyncMock
            ) as mock_stringify_xref,
            patch("ai.views.cross_reference.clean_llm_output") as mock_clean,
            patch("ai.views.cross_reference.render_to_string") as mock_render,
            patch("ai.views.cross_reference.MILVUS_SEARCH_LIMIT", 10),
        ):
            request.state["milvus_db"].search = AsyncMock(return_value=[])
            request.state["completions_obj"].completions = AsyncMock(return_value="Cross-reference analysis.")

            async def mock_read(path):
                return "Bible study prompt"

            mock_read_file.side_effect = mock_read
            mock_stringify.return_value = ""
            mock_get_verses.return_value = [16]
            mock_xref_query.return_value = []
            mock_stringify_xref.return_value = ""
            mock_clean.return_value = "<p>Cross-reference analysis.</p>"
            mock_render.return_value = "<html>Response</html>"

            _ = self._call_cross_reference(request, payload)

            request.state["milvus_db"].search.assert_called_once()
            assert request.state["milvus_db"].search.call_args.kwargs["limit"] == 10

    def _assert_500_error(self, response, message_substring):
        """Assert a 500 HTML error response containing the given message."""
        assert response.status_code == 500
        assert "text/html" in response["content-type"]
        assert message_substring.encode() in response.content

    def test_cross_reference_error_searching_vector_database(self):
        """Test that a vector database search failure returns a 500 error."""
        request = self._build_request()
        payload = self._build_payload()

        with (
            patch("ai.views.cross_reference.unify_vdb_results") as mock_unify,
            patch("ai.views.cross_reference.render_to_string") as mock_render,
        ):
            request.state["milvus_db"].search = AsyncMock(side_effect=RuntimeError("Milvus unreachable"))

            response = self._call_cross_reference(request, payload)

            self._assert_500_error(response, "Error searching vector database")
            mock_unify.assert_not_called()
            mock_render.assert_not_called()

    def test_cross_reference_error_unifying_vector_database_results(self):
        """Test that a failure unifying/stringifying VDB results returns a 500 error."""
        request = self._build_request()
        payload = self._build_payload()

        with (
            patch("ai.views.cross_reference.unify_vdb_results") as mock_unify,
            patch("ai.views.cross_reference.render_to_string") as mock_render,
        ):
            request.state["milvus_db"].search = AsyncMock(return_value=[])
            mock_unify.side_effect = RuntimeError("unify failed")

            response = self._call_cross_reference(request, payload)

            self._assert_500_error(response, "Error unifying vector database results")
            mock_render.assert_not_called()

    def test_cross_reference_error_getting_cross_references(self):
        """Test that a cross-reference lookup failure returns a 500 error."""
        request = self._build_request()
        payload = self._build_payload()

        with (
            patch("ai.views.cross_reference.unify_vdb_results") as mock_unify,
            patch("ai.views.cross_reference.stringify_vdb_results") as mock_stringify,
            patch("ai.views.cross_reference.get_verse_numbers", new_callable=AsyncMock) as mock_get_verses,
            patch("ai.views.cross_reference.cross_references_query", new_callable=AsyncMock) as mock_xref_query,
            patch("ai.views.cross_reference.render_to_string") as mock_render,
        ):
            request.state["milvus_db"].search = AsyncMock(return_value=[])
            mock_unify.return_value = []
            mock_stringify.return_value = ""
            mock_get_verses.return_value = [16]
            mock_xref_query.side_effect = RuntimeError("DB unreachable")

            response = self._call_cross_reference(request, payload)

            self._assert_500_error(response, "Error getting cross-references")
            mock_render.assert_not_called()

    def test_cross_reference_error_formatting_user_prompt(self):
        """Test that a failure loading/formatting prompts returns a 500 error."""
        request = self._build_request()
        payload = self._build_payload()

        with (
            patch("ai.views.cross_reference.async_read_file") as mock_read_file,
            patch("ai.views.cross_reference.unify_vdb_results") as mock_unify,
            patch("ai.views.cross_reference.stringify_vdb_results") as mock_stringify,
            patch("ai.views.cross_reference.get_verse_numbers", new_callable=AsyncMock) as mock_get_verses,
            patch(
                "ai.views.cross_reference.stringify_cross_reference_results", new_callable=AsyncMock
            ) as mock_stringify_xref,
            patch("ai.views.cross_reference.render_to_string") as mock_render,
        ):
            request.state["milvus_db"].search = AsyncMock(return_value=[])
            mock_unify.return_value = []
            mock_stringify.return_value = ""
            mock_get_verses.return_value = []
            mock_stringify_xref.return_value = ""
            mock_read_file.side_effect = FileNotFoundError("missing system.md")

            response = self._call_cross_reference(request, payload)

            self._assert_500_error(response, "Error formatting user prompt")
            mock_render.assert_not_called()

    def test_cross_reference_error_stripping_whitespace(self):
        """Test that a failure stripping prompts returns a 500 error.

        system_prompt is a non-string so .strip() raises AttributeError after the
        formatting block succeeds.
        """
        request = self._build_request()
        payload = self._build_payload()

        with (
            patch("ai.views.cross_reference.async_read_file") as mock_read_file,
            patch("ai.views.cross_reference.unify_vdb_results") as mock_unify,
            patch("ai.views.cross_reference.stringify_vdb_results") as mock_stringify,
            patch("ai.views.cross_reference.get_verse_numbers", new_callable=AsyncMock) as mock_get_verses,
            patch(
                "ai.views.cross_reference.stringify_cross_reference_results", new_callable=AsyncMock
            ) as mock_stringify_xref,
            patch("ai.views.cross_reference.render_to_string") as mock_render,
        ):
            request.state["milvus_db"].search = AsyncMock(return_value=[])
            mock_unify.return_value = []
            mock_stringify.return_value = ""
            mock_get_verses.return_value = []
            mock_stringify_xref.return_value = ""

            async def mock_read(path):
                if "system.md" in str(path):
                    return 123  # non-string: .strip() will raise
                elif "user.md" in str(path):
                    return (
                        "Selected text: {selected_text}\nContext: {vdb_context}\n"
                        "Cross-references: {cross_references_context}"
                    )
                return ""

            mock_read_file.side_effect = mock_read

            response = self._call_cross_reference(request, payload)

            self._assert_500_error(response, "Error stripping whitespace")
            mock_render.assert_not_called()

    def test_cross_reference_error_generating_llm_response(self):
        """Test that an LLM completions failure returns a 500 error."""
        request = self._build_request()
        payload = self._build_payload()

        with (
            patch("ai.views.cross_reference.async_read_file") as mock_read_file,
            patch("ai.views.cross_reference.unify_vdb_results") as mock_unify,
            patch("ai.views.cross_reference.stringify_vdb_results") as mock_stringify,
            patch("ai.views.cross_reference.get_verse_numbers", new_callable=AsyncMock) as mock_get_verses,
            patch(
                "ai.views.cross_reference.stringify_cross_reference_results", new_callable=AsyncMock
            ) as mock_stringify_xref,
            patch("ai.views.cross_reference.clean_llm_output") as mock_clean,
            patch("ai.views.cross_reference.render_to_string") as mock_render,
        ):
            request.state["milvus_db"].search = AsyncMock(return_value=[])
            mock_unify.return_value = []
            mock_stringify.return_value = ""
            mock_get_verses.return_value = []
            mock_stringify_xref.return_value = ""
            request.state["completions_obj"].completions = AsyncMock(side_effect=RuntimeError("LLM unavailable"))

            async def mock_read(path):
                return "Bible study prompt"

            mock_read_file.side_effect = mock_read

            response = self._call_cross_reference(request, payload)

            self._assert_500_error(response, "Error generating LLM response")
            mock_clean.assert_not_called()
            mock_render.assert_not_called()

    def test_cross_reference_error_cleaning_llm_output(self):
        """Test that a failure cleaning LLM output returns a 500 error."""
        request = self._build_request()
        payload = self._build_payload()

        with (
            patch("ai.views.cross_reference.async_read_file") as mock_read_file,
            patch("ai.views.cross_reference.unify_vdb_results") as mock_unify,
            patch("ai.views.cross_reference.stringify_vdb_results") as mock_stringify,
            patch("ai.views.cross_reference.get_verse_numbers", new_callable=AsyncMock) as mock_get_verses,
            patch(
                "ai.views.cross_reference.stringify_cross_reference_results", new_callable=AsyncMock
            ) as mock_stringify_xref,
            patch("ai.views.cross_reference.clean_llm_output") as mock_clean,
            patch("ai.views.cross_reference.render_to_string") as mock_render,
        ):
            request.state["milvus_db"].search = AsyncMock(return_value=[])
            mock_unify.return_value = []
            mock_stringify.return_value = ""
            mock_get_verses.return_value = []
            mock_stringify_xref.return_value = ""
            request.state["completions_obj"].completions = AsyncMock(return_value="raw markdown")
            mock_clean.side_effect = RuntimeError("cleaner failed")

            async def mock_read(path):
                return "Bible study prompt"

            mock_read_file.side_effect = mock_read

            response = self._call_cross_reference(request, payload)

            self._assert_500_error(response, "Error cleaning LLM output")
            mock_render.assert_not_called()

    def test_cross_reference_error_rendering_template(self):
        """Test that a template rendering failure returns a 500 error."""
        request = self._build_request()
        payload = self._build_payload()

        with (
            patch("ai.views.cross_reference.async_read_file") as mock_read_file,
            patch("ai.views.cross_reference.unify_vdb_results") as mock_unify,
            patch("ai.views.cross_reference.stringify_vdb_results") as mock_stringify,
            patch("ai.views.cross_reference.get_verse_numbers", new_callable=AsyncMock) as mock_get_verses,
            patch(
                "ai.views.cross_reference.stringify_cross_reference_results", new_callable=AsyncMock
            ) as mock_stringify_xref,
            patch("ai.views.cross_reference.clean_llm_output") as mock_clean,
            patch("ai.views.cross_reference.render_to_string") as mock_render,
            patch("ai.views.cross_reference.ServerTextResponseSerializer") as mock_serializer,
        ):
            request.state["milvus_db"].search = AsyncMock(return_value=[])
            mock_unify.return_value = []
            mock_stringify.return_value = ""
            mock_get_verses.return_value = []
            mock_stringify_xref.return_value = ""
            request.state["completions_obj"].completions = AsyncMock(return_value="raw markdown")
            mock_clean.return_value = "<p>Response</p>"
            mock_render.side_effect = RuntimeError("template missing")

            async def mock_read(path):
                return "Bible study prompt"

            mock_read_file.side_effect = mock_read

            response = self._call_cross_reference(request, payload)

            self._assert_500_error(response, "Error rendering template")
            mock_serializer.assert_not_called()

    def test_cross_reference_error_validating_output(self):
        """Test that a serializer validation failure returns a 500 error."""
        request = self._build_request()
        payload = self._build_payload()

        with (
            patch("ai.views.cross_reference.async_read_file") as mock_read_file,
            patch("ai.views.cross_reference.unify_vdb_results") as mock_unify,
            patch("ai.views.cross_reference.stringify_vdb_results") as mock_stringify,
            patch("ai.views.cross_reference.get_verse_numbers", new_callable=AsyncMock) as mock_get_verses,
            patch(
                "ai.views.cross_reference.stringify_cross_reference_results", new_callable=AsyncMock
            ) as mock_stringify_xref,
            patch("ai.views.cross_reference.clean_llm_output") as mock_clean,
            patch("ai.views.cross_reference.render_to_string") as mock_render,
            patch("ai.views.cross_reference.ServerTextResponseSerializer") as mock_serializer,
        ):
            request.state["milvus_db"].search = AsyncMock(return_value=[])
            mock_unify.return_value = []
            mock_stringify.return_value = ""
            mock_get_verses.return_value = []
            mock_stringify_xref.return_value = ""
            request.state["completions_obj"].completions = AsyncMock(return_value="raw markdown")
            mock_clean.return_value = "<p>Response</p>"
            mock_render.return_value = "<html>Response</html>"
            mock_serializer.side_effect = ValueError("invalid response_content")

            async def mock_read(path):
                return "Bible study prompt"

            mock_read_file.side_effect = mock_read

            response = self._call_cross_reference(request, payload)

            self._assert_500_error(response, "Error validating output")

    @pytest.mark.asyncio
    async def test_cross_reference_rejects_invalid_payload_with_422(self):
        """A request failing input serializer validation is rejected by ninja with 422.

        This exercises the full Form(...) binding pipeline through the router, proving
        that an invalid payload never reaches the view body (so request.state is never
        accessed and no downstream mocks are required).
        """
        client = TestAsyncClient(router)
        response = await client.post(
            "/cross_reference",
            data={
                "selected_text": "",  # empty -> fails validate_selected_text
                "verses_text": "16) For God so loved the world, that he gave his only begotten Son.",
                "book": "John",
                "chapter": "3",
                "collection_name": "bsb",
            },
        )

        assert response.status_code == 422
