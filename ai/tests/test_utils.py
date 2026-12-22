import json
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from django.test import SimpleTestCase

from ai.utils import (
    async_read_file,
    clean_llm_output,
    cross_reference_query,
    cross_references_query,
    definition_query,
    extract_verses_range,
    get_verse_numbers,
    ripgrep_bible,
    search_for_images,
    stringify_cross_reference_results,
    stringify_vdb_results,
    unify_vdb_results,
)


@pytest.mark.asyncio
class TestAsyncReadFile(SimpleTestCase):
    """Tests for async_read_file function."""

    def setUp(self):
        """Set up temporary test files."""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)

    def tearDown(self):
        """Clean up temporary files."""
        self.temp_dir.cleanup()

    async def test_async_read_file_success(self):
        """Test that async_read_file successfully reads a file."""
        test_content = "This is test file content"
        test_file = self.temp_path.joinpath("test.txt")
        with open(test_file, "w", encoding="utf-8") as file:
            file.write(test_content)

        result = await async_read_file(str(test_file))

        assert result == test_content

    async def test_async_read_file_with_utf8_encoding(self):
        """Test that async_read_file handles UTF-8 encoding correctly."""
        test_content = "Hello 世界 🌍"
        test_file = self.temp_path.joinpath("utf8.txt")
        with open(test_file, "w", encoding="utf-8") as file:
            file.write(test_content)

        result = await async_read_file(str(test_file), encoding="utf-8")

        assert result == test_content

    async def test_async_read_file_invalid_path(self):
        """Test that async_read_file returns None for invalid file path."""
        result = await async_read_file("./nonexistent/path/file.txt")

        assert result is None

    async def test_async_read_file_with_multiline_content(self):
        """Test that async_read_file preserves multiline content."""
        test_content = "Line 1\nLine 2\nLine 3"
        test_file = self.temp_path.joinpath("multiline.txt")
        with open(test_file, "w", encoding="utf-8") as file:
            file.write(test_content)

        result = await async_read_file(str(test_file))

        assert result == test_content
        assert result.count("\n") == 2

    async def test_async_read_file_with_empty_file(self):
        """Test that async_read_file handles empty files."""
        test_file = self.temp_path.joinpath("empty.txt")
        with open(test_file, "w", encoding="utf-8") as file:
            file.write("")

        result = await async_read_file(str(test_file))

        assert result == ""

    async def test_async_read_file_with_large_content(self):
        """Test that async_read_file handles large files."""
        test_content = "x" * 100000  # 100k characters
        test_file = self.temp_path.joinpath("large.txt")
        with open(test_file, "w", encoding="utf-8") as file:
            file.write(test_content)

        result = await async_read_file(str(test_file))

        assert result == test_content
        assert len(result) == 100000

    async def test_async_read_file_logging_on_error(self):
        """Test that async_read_file logs errors."""
        with patch("ai.utils.logger") as mock_logger:
            result = await async_read_file("/nonexistent/path.txt")

            assert mock_logger.error.called
            assert result is None


@pytest.mark.asyncio
class TestRipgrepBible(SimpleTestCase):
    """Tests for ripgrep_bible function."""

    def _make_process(self, returncode: int, stdout: bytes = b"", stderr: bytes = b""):
        """Build a mock asyncio subprocess with configured output and return code."""
        process = AsyncMock()
        process.returncode = returncode
        process.communicate.return_value = (stdout, stderr)
        return process

    async def test_ripgrep_bible_parses_matches_and_calls_rg(self):
        """Test parsing match events from ripgrep JSON output and ignoring non-match events."""
        lines = [
            json.dumps({"type": "begin", "data": {}}),
            json.dumps(
                {
                    "type": "match",
                    "data": {
                        "path": {"text": "/data/bsb/John/3.json"},
                        "lines": {"text": '    "16": "For God so loved the world.",\n'},
                    },
                }
            ),
            json.dumps({"type": "summary", "data": {}}),
        ]
        process = self._make_process(0, stdout="\n".join(lines).encode())

        with (
            patch("ai.utils.BIBLE_VERSIONS_ROOT", Path("/data")),
            patch("ai.utils.asyncio.create_subprocess_exec", new_callable=AsyncMock, return_value=process) as mock_exec,
        ):
            results = await ripgrep_bible("loved the world", "bsb")

        assert results == [
            {
                "book": "John",
                "chapter": 3,
                "verse_number": 16,
                "verse_text": "For God so loved the world.",
            }
        ]
        mock_exec.assert_awaited_once()
        args = mock_exec.call_args.args
        assert args[0] == "rg"
        assert "loved the world" in args
        assert str(Path("/data") / "bsb") in args

    async def test_ripgrep_bible_no_matches_returns_empty(self):
        """Test that ripgrep return code 1 (no matches) returns an empty list without error logging."""
        process = self._make_process(1, stdout=b"", stderr=b"")

        with (
            patch("ai.utils.BIBLE_VERSIONS_ROOT", Path("/data")),
            patch("ai.utils.asyncio.create_subprocess_exec", new_callable=AsyncMock, return_value=process),
            patch("ai.utils.logger") as mock_logger,
        ):
            results = await ripgrep_bible("nonexistent phrase", "bsb")

        assert results == []
        mock_logger.error.assert_not_called()

    async def test_ripgrep_bible_skips_non_verse_entries(self):
        """Test that non-numeric JSON entries (such as headings) are skipped."""
        lines = [
            json.dumps(
                {
                    "type": "match",
                    "data": {
                        "path": {"text": "/data/bsb/John/3.json"},
                        "lines": {"text": '    "heading": "Jesus and Nicodemus",\n'},
                    },
                }
            ),
            json.dumps(
                {
                    "type": "match",
                    "data": {
                        "path": {"text": "/data/bsb/John/3.json"},
                        "lines": {"text": '    "16": "For God so loved the world."\n'},
                    },
                }
            ),
        ]
        process = self._make_process(0, stdout="\n".join(lines).encode())

        with (
            patch("ai.utils.BIBLE_VERSIONS_ROOT", Path("/data")),
            patch("ai.utils.asyncio.create_subprocess_exec", new_callable=AsyncMock, return_value=process),
        ):
            results = await ripgrep_bible("John", "bsb")

        assert results == [
            {
                "book": "John",
                "chapter": 3,
                "verse_number": 16,
                "verse_text": "For God so loved the world.",
            }
        ]

    async def test_ripgrep_bible_error_return_code_logs_and_returns_empty(self):
        """Test that ripgrep return code 2 logs stderr and returns an empty list."""
        process = self._make_process(2, stdout=b"", stderr=b"No such file or directory")

        with (
            patch("ai.utils.BIBLE_VERSIONS_ROOT", Path("/data")),
            patch("ai.utils.asyncio.create_subprocess_exec", new_callable=AsyncMock, return_value=process),
            patch("ai.utils.logger") as mock_logger,
        ):
            results = await ripgrep_bible("love", "missing")

        assert results == []
        mock_logger.error.assert_called_once()

    async def test_ripgrep_bible_handles_exception_gracefully(self):
        """Test that unexpected exceptions log an error and return an empty list."""
        with (
            patch("ai.utils.BIBLE_VERSIONS_ROOT", Path("/data")),
            patch(
                "ai.utils.asyncio.create_subprocess_exec",
                new_callable=AsyncMock,
                side_effect=OSError("rg not found"),
            ),
            patch("ai.utils.logger") as mock_logger,
        ):
            results = await ripgrep_bible("love", "bsb")

        assert results == []
        mock_logger.error.assert_called_once()


def _build_fake_bible_globals():
    """Build minimal in-memory Bible globals for verse range and cross-reference tests."""
    ordered_verses = [
        ("Genesis", 1, 1, "In the beginning God created the heavens and the earth."),
        ("Genesis", 1, 2, "And the earth was without form and void."),
        ("John", 3, 16, "For God so loved the world."),
        ("John", 3, 17, "For God did not send his Son to condemn the world."),
        ("Romans", 5, 8, "God shows his love for us."),
    ]
    all_verses: dict = {"bsb": {}}
    indexed: dict = {"bsb": {}}
    reversed_index: dict = {"bsb": {}}
    for idx, (book, chapter, verse_num, text) in enumerate(ordered_verses):
        all_verses["bsb"].setdefault(book, {}).setdefault(chapter, {})[str(verse_num)] = text
        indexed["bsb"][(book, chapter, verse_num)] = idx
        reversed_index["bsb"][idx] = (book, chapter, verse_num)
    return all_verses, indexed, reversed_index


@pytest.mark.asyncio
class TestGetVerseNumbers(SimpleTestCase):
    """Tests for get_verse_numbers function."""

    async def test_get_verse_numbers_single_line(self):
        """Test extracting a single leading verse number."""
        result = await get_verse_numbers("16) For God so loved the world.")

        assert result == [16]

    async def test_get_verse_numbers_multiple_lines_with_whitespace(self):
        """Test extracting multiple verse numbers including leading whitespace."""
        text = "1) First verse.\n  2) Second verse.\n\t12) Twelfth verse."

        result = await get_verse_numbers(text)

        assert result == [1, 2, 12]

    async def test_get_verse_numbers_ignores_non_matching_lines(self):
        """Test that lines without a leading 'N)' prefix are ignored."""
        text = "Heading\n3) Matching line.\nNot a verse (4)\n5) Another match."

        result = await get_verse_numbers(text)

        assert result == [3, 5]

    async def test_get_verse_numbers_empty_string(self):
        """Test that empty input returns an empty list."""
        result = await get_verse_numbers("")

        assert result == []


@pytest.mark.asyncio
class TestExtractVersesRange(SimpleTestCase):
    """Tests for extract_verses_range function."""

    async def test_extract_verses_range_single_verse(self):
        """Test extracting a single-verse range where start equals end."""
        all_verses, indexed, reversed_index = _build_fake_bible_globals()
        with (
            patch("ai.utils.ALL_VERSES", all_verses),
            patch("ai.utils.ALL_VERSES_INDEXED", indexed),
            patch("ai.utils.ALL_VERSES_INDEXED_REVERSED", reversed_index),
        ):
            result = await extract_verses_range(
                "bsb",
                {"book": "John", "chapter": 3, "verse_number": 16},
                {"book": "John", "chapter": 3, "verse_number": 16},
            )

        assert result == [
            {
                "version": "bsb",
                "book": "John",
                "chapter": 3,
                "verse_number": 16,
                "verse_text": "For God so loved the world.",
            }
        ]

    async def test_extract_verses_range_multiple_verses_case_insensitive_and_string_keys(self):
        """Test multi-verse range with uppercase version and string chapter/verse numbers."""
        all_verses, indexed, reversed_index = _build_fake_bible_globals()
        with (
            patch("ai.utils.ALL_VERSES", all_verses),
            patch("ai.utils.ALL_VERSES_INDEXED", indexed),
            patch("ai.utils.ALL_VERSES_INDEXED_REVERSED", reversed_index),
        ):
            result = await extract_verses_range(
                "BSB",
                {"book": "John", "chapter": "3", "verse_number": "16"},
                {"book": "Romans", "chapter": "5", "verse_number": "8"},
            )

        assert [(v["book"], v["chapter"], v["verse_number"]) for v in result] == [
            ("John", 3, 16),
            ("John", 3, 17),
            ("Romans", 5, 8),
        ]
        assert all(v["version"] == "bsb" for v in result)

    async def test_extract_verses_range_wraps_around(self):
        """Test that a range ending before it starts wraps from end back to start."""
        all_verses, indexed, reversed_index = _build_fake_bible_globals()
        with (
            patch("ai.utils.ALL_VERSES", all_verses),
            patch("ai.utils.ALL_VERSES_INDEXED", indexed),
            patch("ai.utils.ALL_VERSES_INDEXED_REVERSED", reversed_index),
        ):
            result = await extract_verses_range(
                "bsb",
                {"book": "Romans", "chapter": 5, "verse_number": 8},
                {"book": "Genesis", "chapter": 1, "verse_number": 1},
            )

        assert [(v["book"], v["chapter"], v["verse_number"]) for v in result] == [
            ("Romans", 5, 8),
            ("Genesis", 1, 1),
        ]

    async def test_extract_verses_range_unknown_version_returns_empty(self):
        """Test that an unknown Bible version returns an empty list and logs a warning."""
        all_verses, indexed, reversed_index = _build_fake_bible_globals()
        with (
            patch("ai.utils.ALL_VERSES", all_verses),
            patch("ai.utils.ALL_VERSES_INDEXED", indexed),
            patch("ai.utils.ALL_VERSES_INDEXED_REVERSED", reversed_index),
            patch("ai.utils.logger") as mock_logger,
        ):
            result = await extract_verses_range(
                "xyz",
                {"book": "Genesis", "chapter": 1, "verse_number": 1},
                {"book": "Genesis", "chapter": 1, "verse_number": 2},
            )

        assert result == []
        mock_logger.warning.assert_called_once()

    async def test_extract_verses_range_missing_endpoint_returns_empty(self):
        """Test that missing start or end verses return an empty list and log a warning."""
        all_verses, indexed, reversed_index = _build_fake_bible_globals()
        with (
            patch("ai.utils.ALL_VERSES", all_verses),
            patch("ai.utils.ALL_VERSES_INDEXED", indexed),
            patch("ai.utils.ALL_VERSES_INDEXED_REVERSED", reversed_index),
            patch("ai.utils.logger") as mock_logger,
        ):
            result = await extract_verses_range(
                "bsb",
                {"book": "Genesis", "chapter": 1, "verse_number": 1},
                {"book": "Genesis", "chapter": 99, "verse_number": 1},
            )

        assert result == []
        mock_logger.warning.assert_called_once()


@pytest.mark.asyncio
class TestCrossReferenceQuery(SimpleTestCase):
    """Tests for cross_reference_query function."""

    async def test_cross_reference_query_single_and_range_targets(self):
        """Test resolving both single-verse and two-verse range cross-references."""
        all_verses, indexed, reversed_index = _build_fake_bible_globals()
        fake_xrefs = {
            "John": {
                3: {
                    "16": [
                        {
                            "to_verses": [{"book": "Romans", "chapter": 5, "verse_number": 8}],
                            "votes": "10",
                        },
                        {
                            "to_verses": [
                                {"book": "Genesis", "chapter": 1, "verse_number": 1},
                                {"book": "Genesis", "chapter": 1, "verse_number": 2},
                            ],
                            "votes": "5",
                        },
                    ]
                }
            }
        }
        with (
            patch("ai.utils.ALL_VERSES", all_verses),
            patch("ai.utils.ALL_VERSES_INDEXED", indexed),
            patch("ai.utils.ALL_VERSES_INDEXED_REVERSED", reversed_index),
            patch("ai.utils.CROSS_REFERENCES", fake_xrefs),
            patch("ai.utils.MAX_CROSS_REFERENCES", 10),
            patch("ai.utils.MIN_CROSS_REFERENCE_VOTES", 0),
        ):
            result = await cross_reference_query("BSB", "John", 3, 16)

        assert result["book"] == "John"
        assert result["chapter"] == 3
        assert result["verse_number"] == 16
        assert list(result["cross_references"].keys()) == [
            "Romans 5:8",
            "Genesis 1:1 to Genesis 1:2",
        ]
        assert len(result["cross_references"]["Romans 5:8"]) == 1
        assert len(result["cross_references"]["Genesis 1:1 to Genesis 1:2"]) == 2

    async def test_cross_reference_query_filters_by_min_votes_and_caps_max(self):
        """Test filtering out entries below MIN_CROSS_REFERENCE_VOTES before capping at MAX_CROSS_REFERENCES."""
        all_verses, indexed, reversed_index = _build_fake_bible_globals()
        fake_xrefs = {
            "John": {
                3: {
                    "16": [
                        {
                            "to_verses": [{"book": "Genesis", "chapter": 1, "verse_number": 1}],
                            "votes": "2",  # below min -> filtered out
                        },
                        {
                            "to_verses": [{"book": "Romans", "chapter": 5, "verse_number": 8}],
                            "votes": "5",  # equals min -> kept
                        },
                        {
                            "to_verses": [{"book": "Genesis", "chapter": 1, "verse_number": 2}],
                            "votes": "12",  # above min -> dropped by MAX_CROSS_REFERENCES=1
                        },
                        {
                            "to_verses": [{"book": "John", "chapter": 3, "verse_number": 17}],
                            # missing votes defaults to 0 -> filtered out
                        },
                    ]
                }
            }
        }
        with (
            patch("ai.utils.ALL_VERSES", all_verses),
            patch("ai.utils.ALL_VERSES_INDEXED", indexed),
            patch("ai.utils.ALL_VERSES_INDEXED_REVERSED", reversed_index),
            patch("ai.utils.CROSS_REFERENCES", fake_xrefs),
            patch("ai.utils.MAX_CROSS_REFERENCES", 1),
            patch("ai.utils.MIN_CROSS_REFERENCE_VOTES", 5),
        ):
            result = await cross_reference_query("bsb", "John", 3, 16)

        assert list(result["cross_references"].keys()) == ["Romans 5:8"]

    async def test_cross_reference_query_skips_empty_and_missing_targets(self):
        """Test that empty to_verses and targets absent from the version are skipped."""
        all_verses, indexed, reversed_index = _build_fake_bible_globals()
        fake_xrefs = {
            "John": {
                3: {
                    "16": [
                        {"to_verses": [], "votes": "10"},
                        {
                            "to_verses": [{"book": "Missing", "chapter": 1, "verse_number": 1}],
                            "votes": "10",
                        },
                        {
                            "to_verses": [
                                {"book": "Missing", "chapter": 1, "verse_number": 1},
                                {"book": "Genesis", "chapter": 1, "verse_number": 1},
                            ],
                            "votes": "10",
                        },
                        {
                            "to_verses": [
                                {"book": "Genesis", "chapter": 1, "verse_number": 1},
                                {"book": "Missing", "chapter": 1, "verse_number": 1},
                            ],
                            "votes": "10",
                        },
                        {
                            "to_verses": [{"book": "Romans", "chapter": 5, "verse_number": 8}],
                            "votes": "10",
                        },
                    ]
                }
            }
        }
        with (
            patch("ai.utils.ALL_VERSES", all_verses),
            patch("ai.utils.ALL_VERSES_INDEXED", indexed),
            patch("ai.utils.ALL_VERSES_INDEXED_REVERSED", reversed_index),
            patch("ai.utils.CROSS_REFERENCES", fake_xrefs),
            patch("ai.utils.MAX_CROSS_REFERENCES", 10),
            patch("ai.utils.MIN_CROSS_REFERENCE_VOTES", 0),
        ):
            result = await cross_reference_query("bsb", "John", 3, 16)

        assert list(result["cross_references"].keys()) == ["Romans 5:8"]

    async def test_cross_reference_query_unknown_version_or_missing_source_returns_empty_dict(self):
        """Test returning {} for unknown versions or verses without cross-reference entries."""
        all_verses, indexed, reversed_index = _build_fake_bible_globals()
        fake_xrefs = {"John": {3: {"16": []}}}
        with (
            patch("ai.utils.ALL_VERSES", all_verses),
            patch("ai.utils.ALL_VERSES_INDEXED", indexed),
            patch("ai.utils.ALL_VERSES_INDEXED_REVERSED", reversed_index),
            patch("ai.utils.CROSS_REFERENCES", fake_xrefs),
            patch("ai.utils.MAX_CROSS_REFERENCES", 10),
            patch("ai.utils.MIN_CROSS_REFERENCE_VOTES", 0),
        ):
            assert await cross_reference_query("unknown", "John", 3, 16) == {}
            assert await cross_reference_query("bsb", "Genesis", 1, 1) == {}
            assert await cross_reference_query("bsb", "John", 9, 1) == {}
            assert await cross_reference_query("bsb", "John", 3, 99) == {}


@pytest.mark.asyncio
class TestCrossReferencesQuery(SimpleTestCase):
    """Tests for cross_references_query function."""

    async def test_cross_references_query_returns_only_verses_with_results(self):
        """Test querying a range returns dicts only for verses that have cross-references."""
        all_verses, indexed, reversed_index = _build_fake_bible_globals()
        fake_xrefs = {
            "John": {
                3: {
                    "16": [
                        {
                            "to_verses": [{"book": "Romans", "chapter": 5, "verse_number": 8}],
                            "votes": "10",
                        }
                    ],
                    # 17 has no entry
                }
            },
            "Romans": {
                5: {
                    "8": [
                        {
                            "to_verses": [{"book": "John", "chapter": 3, "verse_number": 16}],
                            "votes": "10",
                        }
                    ]
                }
            },
        }
        with (
            patch("ai.utils.ALL_VERSES", all_verses),
            patch("ai.utils.ALL_VERSES_INDEXED", indexed),
            patch("ai.utils.ALL_VERSES_INDEXED_REVERSED", reversed_index),
            patch("ai.utils.CROSS_REFERENCES", fake_xrefs),
            patch("ai.utils.MAX_CROSS_REFERENCES", 10),
            patch("ai.utils.MIN_CROSS_REFERENCE_VOTES", 0),
        ):
            result = await cross_references_query(
                "bsb",
                {"book": "John", "chapter": 3, "verse_number": 16},
                {"book": "Romans", "chapter": 5, "verse_number": 8},
            )

        assert [(entry["book"], entry["chapter"], entry["verse_number"]) for entry in result] == [
            ("John", 3, 16),
            ("Romans", 5, 8),
        ]

    async def test_cross_references_query_invalid_range_returns_empty_list(self):
        """Test returning [] when the verse range cannot be resolved."""
        all_verses, indexed, reversed_index = _build_fake_bible_globals()
        with (
            patch("ai.utils.ALL_VERSES", all_verses),
            patch("ai.utils.ALL_VERSES_INDEXED", indexed),
            patch("ai.utils.ALL_VERSES_INDEXED_REVERSED", reversed_index),
        ):
            result = await cross_references_query(
                "unknown",
                {"book": "John", "chapter": 3, "verse_number": 16},
                {"book": "John", "chapter": 3, "verse_number": 17},
            )

        assert result == []


@pytest.mark.asyncio
class TestStringifyCrossReferenceResults(SimpleTestCase):
    """Tests for stringify_cross_reference_results function."""

    async def test_stringify_single_dict(self):
        """Test formatting a single cross_reference_query() result dict."""
        data = {
            "book": "John",
            "chapter": 3,
            "verse_number": 16,
            "cross_references": {
                "Romans 5:8": [
                    {
                        "version": "bsb",
                        "book": "Romans",
                        "chapter": 5,
                        "verse_number": 8,
                        "verse_text": "God shows his love for us.",
                    }
                ]
            },
        }

        result = await stringify_cross_reference_results(data)

        assert result == (
            "### Cross-references for John 3:16\n\n#### Romans 5:8\n\nGod shows his love for us. (Romans 5:8 bsb)"
        )

    async def test_stringify_list_with_range_and_skips_invalid_entries(self):
        """Test formatting a list of dicts including a multi-verse range and ignoring invalid entries."""
        data = [
            "not a dict",
            {"book": "John", "chapter": 3, "verse_number": 17, "cross_references": {}},
            {
                "book": "John",
                "chapter": 3,
                "verse_number": 16,
                "cross_references": {
                    "Genesis 1:1 to Genesis 1:2": [
                        {
                            "version": "bsb",
                            "book": "Genesis",
                            "chapter": 1,
                            "verse_number": 1,
                            "verse_text": "In the beginning.",
                        },
                        {
                            "version": "bsb",
                            "book": "Genesis",
                            "chapter": 1,
                            "verse_number": 2,
                            "verse_text": "The earth was formless.",
                        },
                    ]
                },
            },
        ]

        result = await stringify_cross_reference_results(data)

        assert result == (
            "### Cross-references for John 3:16\n\n"
            "#### Genesis 1:1 to Genesis 1:2\n\n"
            "In the beginning. (Genesis 1:1 bsb)\n"
            "The earth was formless. (Genesis 1:2 bsb)"
        )

    async def test_stringify_empty_or_invalid_returns_fallback(self):
        """Test returning fallback message for empty or invalid inputs."""
        with patch("ai.utils.logger") as mock_logger:
            assert await stringify_cross_reference_results({}) == "No cross-references found"
            assert await stringify_cross_reference_results([]) == "No cross-references found"
            assert await stringify_cross_reference_results("invalid") == "No cross-references found"
            mock_logger.error.assert_called_once()

    async def test_stringify_handles_exception_gracefully(self):
        """Test returning fallback message and logging error when formatting raises."""
        data = {
            "book": "John",
            "chapter": 3,
            "verse_number": 16,
            "cross_references": {"Romans 5:8": "not-a-list-of-dicts"},
        }
        with patch("ai.utils.logger") as mock_logger:
            result = await stringify_cross_reference_results(data)

        assert result == "No cross-references found"
        mock_logger.error.assert_called_once()


def _make_mock_request(wordnet_obj):
    """Build a mock request with state['wordnet_obj'] set."""
    request = MagicMock()
    request.state = {"wordnet_obj": wordnet_obj}
    return request


@pytest.mark.asyncio
class TestDefinitionQuery(SimpleTestCase):
    """Tests for definition_query function."""

    async def test_definition_query_uninitialized_wordnet_returns_empty(self):
        """Test returning empty string and logging warning when wordnet_obj is falsy."""
        request = _make_mock_request(None)
        with patch("ai.utils.logger") as mock_logger:
            result = await definition_query("love", request)

        assert result == ""
        mock_logger.warning.assert_called_once()

    async def test_definition_query_formats_synset_details(self):
        """Test formatting full synset info including examples and relationships."""
        hypernym = MagicMock()
        hypernym.lemmas.return_value = ["emotion"]
        hyponym = MagicMock()
        hyponym.lemmas.return_value = ["adoration"]
        meronym = MagicMock()
        meronym.lemmas.return_value = ["affection"]
        holonym = MagicMock()
        holonym.lemmas.return_value = ["humanity"]

        synset = MagicMock()
        synset.pos = "n"
        synset.lexfile.return_value = "noun.feeling"
        synset.definition.return_value = "a strong feeling of affection"
        synset.examples.return_value = ["love of family", "love for truth"]
        synset.lemmas.return_value = ["love"]
        synset.hypernyms.return_value = [hypernym]
        synset.hyponyms.return_value = [hyponym]
        synset.meronyms.return_value = [meronym]
        synset.holonyms.return_value = [holonym]

        word_entry = MagicMock()
        word_entry.synsets.return_value = [synset]
        wordnet_obj = MagicMock()
        wordnet_obj.words.return_value = [word_entry]

        result = await definition_query("love", _make_mock_request(wordnet_obj))

        assert "Word: love" in result
        assert "Part of speech: n (noun.feeling)" in result
        assert "Definition: a strong feeling of affection" in result
        assert " - love of family\n - love for truth" in result
        assert "Lemmas: love" in result
        assert "Hypernyms: emotion" in result
        assert "Hyponyms: adoration" in result
        assert "Meronyms: affection" in result
        assert "Holonyms: humanity" in result

    async def test_definition_query_handles_empty_examples_lemmas_and_unnamed_related(self):
        """Test '(none)' and '(unnamed)' fallbacks for missing synset fields."""
        unnamed_related = MagicMock()
        unnamed_related.lemmas.return_value = []

        synset = MagicMock()
        synset.pos = "v"
        synset.lexfile.return_value = "verb.emotion"
        synset.definition.return_value = "to care deeply"
        synset.examples.return_value = []
        synset.lemmas.return_value = []
        synset.hypernyms.return_value = [unnamed_related]
        synset.hyponyms.return_value = []
        synset.meronyms.return_value = []
        synset.holonyms.return_value = []

        word_entry = MagicMock()
        word_entry.synsets.return_value = [synset]
        wordnet_obj = MagicMock()
        wordnet_obj.words.return_value = [word_entry]

        result = await definition_query("love", _make_mock_request(wordnet_obj))

        assert "Examples: (none)" in result
        assert "Lemmas: (none)" in result
        assert "Hypernyms: (unnamed)" in result
        assert "Hyponyms: (none)" in result
        assert "Meronyms: (none)" in result
        assert "Holonyms: (none)" in result

    async def test_definition_query_no_word_entries_returns_empty(self):
        """Test returning empty string and logging warning when WordNet has no word entries."""
        wordnet_obj = MagicMock()
        wordnet_obj.words.return_value = []

        with patch("ai.utils.logger") as mock_logger:
            result = await definition_query("zzzzzz", _make_mock_request(wordnet_obj))

        assert result == ""
        mock_logger.warning.assert_called_once()

    async def test_definition_query_no_synsets_returns_empty(self):
        """Test returning empty string and logging warning when word entry has no synsets."""
        word_entry = MagicMock()
        word_entry.synsets.return_value = []
        wordnet_obj = MagicMock()
        wordnet_obj.words.return_value = [word_entry]

        with patch("ai.utils.logger") as mock_logger:
            result = await definition_query("obscure", _make_mock_request(wordnet_obj))

        assert result == ""
        mock_logger.warning.assert_called_once()

    async def test_definition_query_handles_exception_gracefully(self):
        """Test returning empty string and logging error when WordNet raises an exception."""
        wordnet_obj = MagicMock()
        wordnet_obj.words.side_effect = RuntimeError("WordNet failure")

        with patch("ai.utils.logger") as mock_logger:
            result = await definition_query("love", _make_mock_request(wordnet_obj))

        assert result == ""
        mock_logger.error.assert_called_once()


@pytest.mark.asyncio
class TestUnifyVdbResults(SimpleTestCase):
    """Tests for unify_vdb_results function."""

    async def test_unify_vdb_results_deduplicates_preserving_first(self):
        """Test removing duplicate verse_text entries while preserving the first occurrence."""
        results = [
            {"entity": {"verse_text": "In the beginning", "version": "BSB"}},
            {"entity": {"verse_text": "In the beginning", "version": "WEB"}},
            {"entity": {"verse_text": "And God said", "version": "BSB"}},
        ]

        unified = await unify_vdb_results(results)

        assert unified == [
            {"entity": {"verse_text": "In the beginning", "version": "BSB"}},
            {"entity": {"verse_text": "And God said", "version": "BSB"}},
        ]

    async def test_unify_vdb_results_skips_empty_entity_and_empty_text(self):
        """Test skipping results with empty entity dicts or empty verse_text."""
        results = [
            {"entity": {}},
            {"entity": {"verse_text": ""}},
            {"entity": {"verse_text": "Valid verse"}},
        ]

        unified = await unify_vdb_results(results)

        assert unified == [{"entity": {"verse_text": "Valid verse"}}]

    async def test_unify_vdb_results_empty_list(self):
        """Test unifying an empty list returns an empty list."""
        assert await unify_vdb_results([]) == []

    async def test_unify_vdb_results_invalid_type_returns_empty(self):
        """Test non-list input logs an error and returns an empty list."""
        with patch("ai.utils.logger") as mock_logger:
            result = await unify_vdb_results("not a list")

        assert result == []
        mock_logger.error.assert_called_once()

    async def test_unify_vdb_results_handles_exception_gracefully(self):
        """Test malformed list items trigger error logging and return an empty list."""
        with patch("ai.utils.logger") as mock_logger:
            result = await unify_vdb_results(["not-a-dict"])

        assert result == []
        mock_logger.error.assert_called_once()


@pytest.mark.asyncio
class TestStringifyVdbResults(SimpleTestCase):
    """Tests for stringify_vdb_results function."""

    async def test_stringify_vdb_results_single_result(self):
        """Test stringifying a single vector database result."""
        vdb_results = [
            {
                "entity": {
                    "verse_text": "In the beginning",
                    "book": "Genesis",
                    "chapter": "1",
                    "verse_number": "1",
                    "version": "KJV",
                }
            }
        ]

        result = await stringify_vdb_results(vdb_results)

        assert result == "In the beginning (Genesis 1:1 KJV)"

    async def test_stringify_vdb_results_multiple_results(self):
        """Test stringifying multiple vector database results."""
        vdb_results = [
            {
                "entity": {
                    "verse_text": "In the beginning God created the heavens and the earth.",
                    "book": "Genesis",
                    "chapter": "1",
                    "verse_number": "1",
                    "version": "BSB",
                }
            },
            {
                "entity": {
                    "verse_text": "The earth was formless and empty.",
                    "book": "Genesis",
                    "chapter": "1",
                    "verse_number": "2",
                    "version": "WEB",
                }
            },
        ]

        result = await stringify_vdb_results(vdb_results)

        assert "In the beginning God created the heavens and the earth. (Genesis 1:1 BSB)" in result
        assert "The earth was formless and empty. (Genesis 1:2 WEB)" in result
        assert result.count("\n") == 1  # Results separated by newline

    async def test_stringify_vdb_results_with_missing_fields(self):
        """Test stringifying results with missing optional fields."""
        vdb_results = [
            {"entity": {"verse_text": "Test verse", "book": "", "chapter": "", "verse_number": "", "version": ""}}
        ]

        result = await stringify_vdb_results(vdb_results)

        assert "Test verse ( : )" in result

    async def test_stringify_vdb_results_with_empty_entity(self):
        """Test stringifying results with empty entity."""
        vdb_results = [{"entity": {}}]

        result = await stringify_vdb_results(vdb_results)

        # Should skip empty entities and return empty string or handle gracefully
        assert isinstance(result, str)
        assert result == ""

    async def test_stringify_vdb_results_invalid_type_returns_error_message(self):
        """Test that non-list results return error message."""
        vdb_results = "not a list"

        result = await stringify_vdb_results(vdb_results)

        assert result == "No results found"

    async def test_stringify_vdb_results_dict_returns_error_message(self):
        """Test that dict results return error message."""
        vdb_results = {"entity": {}}

        result = await stringify_vdb_results(vdb_results)

        assert result == "No results found"

    async def test_stringify_vdb_results_empty_list(self):
        """Test stringifying empty list of results."""
        vdb_results = []

        result = await stringify_vdb_results(vdb_results)

        assert result == ""

    async def test_stringify_vdb_results_with_special_characters(self):
        """Test stringifying results with special characters."""
        vdb_results = [
            {
                "entity": {
                    "verse_text": "In the beginning, God created the heavens and the earth. The earth was formless and empty. (Genesis 1:1-2)",
                    "book": "Genesis",
                    "chapter": "1",
                    "verse_number": "1-2",
                    "version": "WEB",
                }
            }
        ]

        result = await stringify_vdb_results(vdb_results)

        assert "In the beginning, God created the heavens and the earth. The earth was formless and empty." in result
        assert "Genesis 1:1-2" in result
        assert (
            result
            == "In the beginning, God created the heavens and the earth. The earth was formless and empty. (Genesis 1:1-2) (Genesis 1:1-2 WEB)"
        )


@pytest.mark.asyncio
class TestCleanLLMOutput(SimpleTestCase):
    """Tests for clean_llm_output function."""

    async def test_clean_llm_output_basic_text(self):
        """Test cleaning basic text without markdown."""
        text = "This is plain text"

        result = await clean_llm_output(text)

        assert isinstance(result, str)
        assert "This is plain text" in result

    async def test_clean_llm_output_with_markdown_bold(self):
        """Test cleaning text with markdown bold formatting."""
        text = "This is **bold** text"

        result = await clean_llm_output(text)

        assert isinstance(result, str)
        assert "<strong>" in result or "bold" in result.lower()

    async def test_clean_llm_output_with_markdown_italic(self):
        """Test cleaning text with markdown italic formatting."""
        text = "This is *italic* text"

        result = await clean_llm_output(text)

        assert isinstance(result, str)
        assert "<em>" in result or "italic" in result.lower()

    async def test_clean_llm_output_removes_newlines(self):
        """Test that clean_llm_output removes newlines."""
        text = "Line 1\nLine 2\nLine 3"

        result = await clean_llm_output(text)

        assert "\n" not in result

    async def test_clean_llm_output_with_markdown_links(self):
        """Test cleaning text with markdown links."""
        text = "[Click here](https://example.com)"

        result = await clean_llm_output(text)

        assert isinstance(result, str)
        assert "href" in result or "example.com" in result

    async def test_clean_llm_output_with_markdown_headers(self):
        """Test cleaning text with markdown headers."""
        text = "# Header 1\n## Header 2\n### Header 3"

        result = await clean_llm_output(text)

        assert isinstance(result, str)
        assert "<h1>" in result or "Header 1" in result.lower()
        assert "<h2>" in result or "Header 2" in result.lower()
        assert "<h3>" in result or "Header 3" in result.lower()
        assert "\n" not in result

    async def test_clean_llm_output_with_markdown_lists(self):
        """Test cleaning text with markdown lists."""
        text = "- Item 1\n- Item 2\n- Item 3"

        result = await clean_llm_output(text)

        assert isinstance(result, str)
        assert "<ul>" in result or "Item 1" in result.lower()
        assert "<ul>" in result or "Item 2" in result.lower()
        assert "<ul>" in result or "Item 3" in result.lower()
        assert "\n" not in result

    async def test_clean_llm_output_with_code_blocks(self):
        """Test cleaning text with code blocks."""
        text = "```python\nprint('hello')\n```"

        result = await clean_llm_output(text)

        assert isinstance(result, str)
        assert "<pre>" in result or "print('hello')" in result.lower()
        assert "\n" not in result

    async def test_clean_llm_output_empty_string(self):
        """Test cleaning empty string."""
        text = ""

        result = await clean_llm_output(text)

        assert isinstance(result, str)
        assert result == ""

    async def test_clean_llm_output_with_special_characters(self):
        """Test cleaning text with special characters."""
        text = "Special chars: & < > \" '"

        result = await clean_llm_output(text)

        assert isinstance(result, str)
        assert "&" in result or "<" in result or ">" in result or '"' in result or "'" in result

    async def test_clean_llm_output_non_string_input(self):
        """Test cleaning non-string input (should be converted)."""
        text = 123

        result = await clean_llm_output(text)

        assert isinstance(result, str)
        assert "123" in result

    async def test_clean_llm_output_with_complex_markdown(self):
        """Test cleaning text with complex markdown."""
        text = "# Title\n\nThis is **bold** and *italic*.\n\n- Item 1\n- Item 2\n\n[Link](url)"

        result = await clean_llm_output(text)

        assert isinstance(result, str)
        assert "<h1>" in result or "title" in result.lower()
        assert "<strong>" in result or "bold" in result.lower()
        assert "<em>" in result or "italic" in result.lower()
        assert "<li>" in result or "item 1" in result.lower()
        assert "<li>" in result or "item 2" in result.lower()
        assert "<a" in result or "link" in result.lower()
        assert "url" in result.lower()
        assert "\n" not in result


@pytest.mark.asyncio
class TestSearchForImages(SimpleTestCase):
    """Tests for search_for_images function."""

    async def test_search_for_images_filters_and_limits_results(self):
        """Test querying SearXNG, skipping entries without img_src, and applying the limit."""
        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_response.json.return_value = {
            "results": [
                {"img_src": "https://example.com/1.jpg"},
                {"title": "no image url"},
                {"img_src": ""},
                {"img_src": "https://example.com/2.jpg"},
                {"img_src": "https://example.com/3.jpg"},
            ]
        }

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None

        with patch("ai.utils.httpx.AsyncClient", return_value=mock_client):
            result = await search_for_images("jerusalem", searxng_image_limit=2)

        assert result == ["https://example.com/1.jpg", "https://example.com/2.jpg"]
        mock_client.get.assert_awaited_once_with(
            "http://search-engine-core:8080/search",
            params={"q": "jerusalem", "categories": "images", "format": "json"},
        )
        mock_response.raise_for_status.assert_called_once()

    async def test_search_for_images_empty_results(self):
        """Test returning an empty list when SearXNG returns no results."""
        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_response.json.return_value = {}

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None

        with patch("ai.utils.httpx.AsyncClient", return_value=mock_client):
            result = await search_for_images("jerusalem")

        assert result == []

    async def test_search_for_images_raises_on_http_error(self):
        """Test that HTTP errors from SearXNG propagate via raise_for_status."""
        mock_response = MagicMock()
        mock_response.raise_for_status.side_effect = RuntimeError("500 Server Error")

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None

        with patch("ai.utils.httpx.AsyncClient", return_value=mock_client):
            with pytest.raises(RuntimeError, match="500 Server Error"):
                await search_for_images("jerusalem")
