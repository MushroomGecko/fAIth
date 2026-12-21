import os
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from django.conf import settings
from django.test import SimpleTestCase

# Import the global functions
import fAIth.bible_globals as bible_globals


def reset_bible_globals():
    """Reset the bible globals to their default values."""

    # Reset the globals to their default values
    bible_globals.BIBLE_DATA_ROOT = None
    bible_globals.BIBLE_VERSIONS_ROOT = None
    bible_globals.CROSS_REFERENCES_ROOT = None
    bible_globals.DEFAULT_VERSION = ""
    bible_globals.DEFAULT_BOOK = ""
    bible_globals.DEFAULT_CHAPTER = ""
    bible_globals.VERSION_SELECTION = []
    bible_globals.IN_ORDER_BOOKS = []
    bible_globals.IN_ORDER_BOOKS_INDEXED = {}
    bible_globals.IN_ORDER_BOOKS_INDEXED_REVERSED = {}
    bible_globals.CHAPTER_SELECTION = {}
    bible_globals.CHAPTER_SELECTION_INDEXED = {}
    bible_globals.CHAPTER_SELECTION_INDEXED_REVERSED = {}
    bible_globals.ALL_VERSES = {}
    bible_globals.ALL_VERSES_INDEXED = {}
    bible_globals.ALL_VERSES_INDEXED_REVERSED = {}
    bible_globals.CROSS_REFERENCES = {}


class FailingObject:
    """Create an object that raises an exception on any operation."""

    def __getattr__(self, name):
        raise RuntimeError("Something went wrong")


class TestSetBibleDataRoot(SimpleTestCase):
    """Tests for set_bible_data_root function."""

    ROOT_DIR = Path(__file__).resolve().parents[2]

    # Success tests
    def test_set_bible_data_success(self):
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        expected_path = self.ROOT_DIR.joinpath("fAIth", "bible_data")
        # Should set the global variable to the expected path
        assert bible_globals.BIBLE_DATA_ROOT == expected_path

    def test_set_bible_data_wrong_endpoint(self):
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        wrong_path = self.ROOT_DIR.joinpath("fAIth", "this_is_wrong")
        # Should not set the global variable to the wrong endpoint
        assert bible_globals.BIBLE_DATA_ROOT != wrong_path

    # Error tests
    def test_set_bible_data_no_endpoint(self):
        reset_bible_globals()
        # Should raise an error if there is no endpoint
        with patch.object(settings, "BASE_DIR", self.ROOT_DIR):
            with patch.object(Path, "joinpath", side_effect=Exception("Invalid endpoint")):
                with pytest.raises(ValueError):
                    bible_globals.set_bible_data_root()

    def test_set_bible_data_wrong_root_dir(self):
        reset_bible_globals()
        # Should raise an error if the root directory is wrong
        with patch.object(settings, "BASE_DIR", "this_is_wrong"):
            with pytest.raises(ValueError):
                bible_globals.set_bible_data_root()

    def test_set_bible_data_no_root_dir(self):
        reset_bible_globals()
        # Should raise an error if the root directory is not set
        with patch.object(settings, "BASE_DIR", None):
            with pytest.raises(ValueError):
                bible_globals.set_bible_data_root()


class TestSetCrossReferencesRoot(SimpleTestCase):
    """Tests for set_cross_references_root function."""

    ROOT_DIR = Path(__file__).resolve().parents[2]

    # Success tests
    def test_set_cross_references_root_success(self):
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_cross_references_root()
        expected_path = self.ROOT_DIR.joinpath("fAIth", "bible_data", "cross_references")
        # Should set the global variable to the expected path
        assert bible_globals.CROSS_REFERENCES_ROOT == expected_path

    def test_set_cross_references_root_wrong_endpoint(self):
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_cross_references_root()
        wrong_path = self.ROOT_DIR.joinpath("fAIth", "bible_data", "this_is_wrong")
        # Should not set the global variable to the wrong endpoint
        assert bible_globals.CROSS_REFERENCES_ROOT != wrong_path

    # Error tests
    def test_set_cross_references_root_dependency_bible_data_root_not_set(self):
        """Test that set_cross_references_root fails when BIBLE_DATA_ROOT is not set."""
        reset_bible_globals()
        # BIBLE_DATA_ROOT is empty by default after reset_bible_globals()
        with pytest.raises(ValueError):
            bible_globals.set_cross_references_root()

    def test_set_cross_references_root_error_thrown(self):
        """Test that set_cross_references_root raises ValueError when an error occurs."""
        reset_bible_globals()
        bible_globals.BIBLE_DATA_ROOT = FailingObject()
        with pytest.raises(ValueError):
            bible_globals.set_cross_references_root()


class TestSetVersionSelection(SimpleTestCase):
    """Tests for set_version_selection function."""

    @staticmethod
    def create_mock_version(version_name):
        """Create a mock version object with proper name attribute."""
        mock = MagicMock()
        mock.name = version_name
        return mock

    # Success tests
    @patch.dict(os.environ, {"ENABLED_VERSIONS": '["bsb", "web"]'})
    def test_set_version_selection_all_versions_found(self):
        reset_bible_globals()
        mock_versions = [self.create_mock_version("bsb"), self.create_mock_version("web")]
        with patch.object(bible_globals, "BIBLE_VERSIONS_ROOT") as mock_root:
            mock_root.iterdir.return_value = mock_versions
            bible_globals.set_version_selection()
            # Should include all versions
            assert len(bible_globals.VERSION_SELECTION) == 2
            assert "bsb" in bible_globals.VERSION_SELECTION
            assert "web" in bible_globals.VERSION_SELECTION

    @patch.dict(os.environ, {"ENABLED_VERSIONS": '["bsb"]'})
    def test_set_version_selection_one_version_only(self):
        reset_bible_globals()
        mock_versions = [self.create_mock_version("bsb"), self.create_mock_version("web")]
        with patch.object(bible_globals, "BIBLE_VERSIONS_ROOT") as mock_root:
            mock_root.iterdir.return_value = mock_versions
            bible_globals.set_version_selection()
            # Should include only the version that is found
            assert len(bible_globals.VERSION_SELECTION) == 1
            assert bible_globals.VERSION_SELECTION == ["bsb"]
            assert "web" not in bible_globals.VERSION_SELECTION

    @patch.dict(os.environ, {"ENABLED_VERSIONS": '["bsb", "not_a_version"]'})
    def test_set_version_selection_one_version_not_found(self):
        reset_bible_globals()
        mock_versions = [self.create_mock_version("bsb"), self.create_mock_version("web")]
        with patch.object(bible_globals, "BIBLE_VERSIONS_ROOT") as mock_root:
            mock_root.iterdir.return_value = mock_versions
            bible_globals.set_version_selection()
            # Should include only the version that is found
            assert len(bible_globals.VERSION_SELECTION) == 1
            assert "bsb" in bible_globals.VERSION_SELECTION
            assert "not_a_version" not in bible_globals.VERSION_SELECTION

    @patch.dict(os.environ, {"ENABLED_VERSIONS": '["not_a_version_1", "not_a_version_2"]'})
    def test_set_version_selection_no_versions_found(self):
        reset_bible_globals()
        mock_versions = [self.create_mock_version("bsb"), self.create_mock_version("web")]
        with patch.object(bible_globals, "BIBLE_VERSIONS_ROOT") as mock_root:
            mock_root.iterdir.return_value = mock_versions
            bible_globals.set_version_selection()
            # Should fallback to all available versions
            assert len(bible_globals.VERSION_SELECTION) == 2
            assert "bsb" in bible_globals.VERSION_SELECTION
            assert "web" in bible_globals.VERSION_SELECTION

    @patch.dict(os.environ, {"ENABLED_VERSIONS": "[]"})
    def test_set_version_selection_no_selected_versions(self):
        reset_bible_globals()
        mock_versions = [self.create_mock_version("bsb"), self.create_mock_version("web")]
        with patch.object(bible_globals, "BIBLE_VERSIONS_ROOT") as mock_root:
            mock_root.iterdir.return_value = mock_versions
            bible_globals.set_version_selection()
            # Should include all available versions
            assert len(bible_globals.VERSION_SELECTION) == 2
            assert "bsb" in bible_globals.VERSION_SELECTION
            assert "web" in bible_globals.VERSION_SELECTION

    # Error tests
    def test_set_version_selection_error_thrown(self):
        """Test that set_version_selection raises ValueError when an error occurs."""
        reset_bible_globals()
        bible_globals.BIBLE_VERSIONS_ROOT = FailingObject()
        # Should catch and throw an error
        with pytest.raises(ValueError):
            bible_globals.set_version_selection()

    def test_set_version_selection_dependency_bible_versions_root_not_set(self):
        """Test that set_version_selection fails when BIBLE_VERSIONS_ROOT is not set."""
        reset_bible_globals()
        # BIBLE_VERSIONS_ROOT is empty by default after reset_bible_globals()
        with pytest.raises(ValueError):
            bible_globals.set_version_selection()


class TestSetDefaultVersion(SimpleTestCase):
    """Tests for set_default_version function."""

    # Success tests
    @patch.dict(os.environ, {"DEFAULT_VERSION": "web"})
    def test_set_default_version_in_selection(self):
        """Test that set_default_version sets the global variable to the default version."""
        reset_bible_globals()
        bible_globals.VERSION_SELECTION = ["bsb", "web"]
        bible_globals.set_default_version()
        # Should set DEFAULT_VERSION to the global variable
        assert bible_globals.DEFAULT_VERSION == "web"

    @patch.dict(os.environ, {"DEFAULT_VERSION": "not_a_version"})
    def test_set_default_version_not_in_selection(self):
        """Test that set_default_version throws an error when the default version is not in the selection."""
        reset_bible_globals()
        bible_globals.VERSION_SELECTION = ["bsb", "web"]
        bible_globals.set_default_version()
        # Should set DEFAULT_VERSION to the first version in the selection
        assert bible_globals.DEFAULT_VERSION == "bsb"

    # Error tests
    def test_set_default_version_error_thrown(self):
        """Test that set_default_version raises ValueError when an error occurs."""
        reset_bible_globals()
        bible_globals.VERSION_SELECTION = FailingObject()
        # Should catch and throw an error
        with pytest.raises(ValueError):
            bible_globals.set_default_version()

    def test_set_default_version_dependency_version_selection_not_set(self):
        """Test that set_default_version fails when VERSION_SELECTION is empty."""
        reset_bible_globals()
        # VERSION_SELECTION is empty by default after reset_bible_globals()
        with pytest.raises(ValueError):
            bible_globals.set_default_version()


class TestSetInOrderBooks(SimpleTestCase):
    """Tests for set_in_order_books function."""

    in_order_books = [
        "Genesis",
        "Exodus",
        "Leviticus",
        "Numbers",
        "Deuteronomy",
        "Joshua",
        "Judges",
        "Ruth",
        "1 Samuel",
        "2 Samuel",
        "1 Kings",
        "2 Kings",
        "1 Chronicles",
        "2 Chronicles",
        "Ezra",
        "Nehemiah",
        "Esther",
        "Job",
        "Psalms",
        "Proverbs",
        "Ecclesiastes",
        "Song of Solomon",
        "Isaiah",
        "Jeremiah",
        "Lamentations",
        "Ezekiel",
        "Daniel",
        "Hosea",
        "Joel",
        "Amos",
        "Obadiah",
        "Jonah",
        "Micah",
        "Nahum",
        "Habakkuk",
        "Zephaniah",
        "Haggai",
        "Zechariah",
        "Malachi",
        "Matthew",
        "Mark",
        "Luke",
        "John",
        "Acts",
        "Romans",
        "1 Corinthians",
        "2 Corinthians",
        "Galatians",
        "Ephesians",
        "Philippians",
        "Colossians",
        "1 Thessalonians",
        "2 Thessalonians",
        "1 Timothy",
        "2 Timothy",
        "Titus",
        "Philemon",
        "Hebrews",
        "James",
        "1 Peter",
        "2 Peter",
        "1 John",
        "2 John",
        "3 John",
        "Jude",
        "Revelation",
    ]

    # Success tests
    def test_set_in_order_books_in_order(self):
        """Test that set_in_order_books sets the global variable to the in order books."""
        reset_bible_globals()
        bible_globals.set_in_order_books()
        # Should succeed because books are in order
        assert bible_globals.IN_ORDER_BOOKS == self.in_order_books

    def test_set_in_order_books_all_66_books(self):
        """Test that set_in_order_books succeeds if there are 66 books."""
        reset_bible_globals()
        bible_globals.set_in_order_books()
        # Should succeed because there are 66 books
        assert len(bible_globals.IN_ORDER_BOOKS) == 66

    def test_set_in_order_books_not_in_order(self):
        """Test that set_in_order_books fails if books are not in order."""
        reset_bible_globals()
        reversed_books = self.in_order_books.copy().reverse()
        bible_globals.set_in_order_books()
        # Should fail because books are reversed
        assert bible_globals.IN_ORDER_BOOKS != reversed_books

    def test_set_in_order_books_missing_book(self):
        """Test that set_in_order_books fails if a book is missing."""
        reset_bible_globals()
        missing_book = self.in_order_books.copy().remove("Genesis")
        bible_globals.set_in_order_books()
        # Should fail because Genesis is missing
        assert bible_globals.IN_ORDER_BOOKS != missing_book

    def test_set_in_order_books_empty(self):
        """Test that set_in_order_books fails if there are no books."""
        reset_bible_globals()
        empty_books = []
        bible_globals.set_in_order_books()
        # Should fail because there are no books
        assert bible_globals.IN_ORDER_BOOKS != empty_books

    def test_set_in_order_books_populates_indexed_mapping(self):
        """Test that each book maps to its zero-based canonical position."""
        reset_bible_globals()

        bible_globals.set_in_order_books()

        assert len(bible_globals.IN_ORDER_BOOKS_INDEXED) == 66
        assert bible_globals.IN_ORDER_BOOKS_INDEXED["Genesis"] == 0
        assert bible_globals.IN_ORDER_BOOKS_INDEXED["Exodus"] == 1
        assert bible_globals.IN_ORDER_BOOKS_INDEXED["Matthew"] == 39
        assert bible_globals.IN_ORDER_BOOKS_INDEXED["John"] == 42
        assert bible_globals.IN_ORDER_BOOKS_INDEXED["Revelation"] == 65
        assert list(bible_globals.IN_ORDER_BOOKS_INDEXED) == bible_globals.IN_ORDER_BOOKS

    def test_set_in_order_books_populates_reversed_indexed_mapping(self):
        """Test that each zero-based canonical position maps back to its book name."""
        reset_bible_globals()

        bible_globals.set_in_order_books()

        assert len(bible_globals.IN_ORDER_BOOKS_INDEXED_REVERSED) == 66
        assert bible_globals.IN_ORDER_BOOKS_INDEXED_REVERSED[0] == "Genesis"
        assert bible_globals.IN_ORDER_BOOKS_INDEXED_REVERSED[1] == "Exodus"
        assert bible_globals.IN_ORDER_BOOKS_INDEXED_REVERSED[39] == "Matthew"
        assert bible_globals.IN_ORDER_BOOKS_INDEXED_REVERSED[42] == "John"
        assert bible_globals.IN_ORDER_BOOKS_INDEXED_REVERSED[65] == "Revelation"
        assert bible_globals.IN_ORDER_BOOKS_INDEXED_REVERSED == {
            index: book for book, index in bible_globals.IN_ORDER_BOOKS_INDEXED.items()
        }


class TestSetDefaultBook(SimpleTestCase):
    """Tests for set_default_book function."""

    # Success tests
    @patch.dict(os.environ, {"DEFAULT_BOOK": "Genesis"})
    def test_set_default_book_in_selection(self):
        """Test that set_default_book sets the global variable to the default book."""
        reset_bible_globals()
        bible_globals.set_in_order_books()
        bible_globals.set_default_book()
        # Should set DEFAULT_BOOK to the global variable
        assert bible_globals.DEFAULT_BOOK == "Genesis"

    @patch.dict(os.environ, {"DEFAULT_BOOK": "not_a_book"})
    def test_set_default_book_not_in_selection(self):
        """Test that set_default_book throws an error when the default book is not in the selection."""
        reset_bible_globals()
        bible_globals.set_in_order_books()
        bible_globals.set_default_book()
        # Should set DEFAULT_BOOK to the first book in the selection
        assert bible_globals.DEFAULT_BOOK == "Genesis"

    # Error tests
    def test_set_default_book_error_thrown(self):
        """Test that set_default_book raises ValueError when an error occurs."""
        reset_bible_globals()
        bible_globals.IN_ORDER_BOOKS = FailingObject()
        # Should catch and throw an error
        with pytest.raises(ValueError):
            bible_globals.set_default_book()

    def test_set_default_book_dependency_in_order_books_not_set(self):
        """Test that set_default_book fails when IN_ORDER_BOOKS is empty."""
        reset_bible_globals()
        # IN_ORDER_BOOKS is empty by default after reset_bible_globals()
        with pytest.raises(ValueError):
            bible_globals.set_default_book()


class TestSetChapterSelection(SimpleTestCase):
    """Tests for set_chapter_selection function."""

    books_with_chapters = {
        "Genesis": 50,
        "Exodus": 40,
        "Leviticus": 27,
        "Numbers": 36,
        "Deuteronomy": 34,
        "Joshua": 24,
        "Judges": 21,
        "Ruth": 4,
        "1 Samuel": 31,
        "2 Samuel": 24,
        "1 Kings": 22,
        "2 Kings": 25,
        "1 Chronicles": 29,
        "2 Chronicles": 36,
        "Ezra": 10,
        "Nehemiah": 13,
        "Esther": 10,
        "Job": 42,
        "Psalms": 150,
        "Proverbs": 31,
        "Ecclesiastes": 12,
        "Song of Solomon": 8,
        "Isaiah": 66,
        "Jeremiah": 52,
        "Lamentations": 5,
        "Ezekiel": 48,
        "Daniel": 12,
        "Hosea": 14,
        "Joel": 3,
        "Amos": 9,
        "Obadiah": 1,
        "Jonah": 4,
        "Micah": 7,
        "Nahum": 3,
        "Habakkuk": 3,
        "Zephaniah": 3,
        "Haggai": 2,
        "Zechariah": 14,
        "Malachi": 4,
        "Matthew": 28,
        "Mark": 16,
        "Luke": 24,
        "John": 21,
        "Acts": 28,
        "Romans": 16,
        "1 Corinthians": 16,
        "2 Corinthians": 13,
        "Galatians": 6,
        "Ephesians": 6,
        "Philippians": 4,
        "Colossians": 4,
        "1 Thessalonians": 5,
        "2 Thessalonians": 3,
        "1 Timothy": 6,
        "2 Timothy": 4,
        "Titus": 3,
        "Philemon": 1,
        "Hebrews": 13,
        "James": 5,
        "1 Peter": 5,
        "2 Peter": 3,
        "1 John": 5,
        "2 John": 1,
        "3 John": 1,
        "Jude": 1,
        "Revelation": 22,
    }

    # BSB tests
    def test_set_chapter_selection_bsb_success(self):
        """Test that set_chapter_selection sets the global variable to the chapter selection."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        bible_globals.set_version_selection()
        bible_globals.set_default_version()
        bible_globals.set_in_order_books()
        bible_globals.set_chapter_selection()
        # Should succeed because bsb should have all the designated chapters per book
        for book in self.books_with_chapters:
            assert bible_globals.CHAPTER_SELECTION[book] == self.books_with_chapters[book]

    def test_set_chapter_selection_bsb_chapters_off_by_one(self):
        """Test that set_chapter_selection fails if the chapters are off by one."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        bible_globals.set_version_selection()
        bible_globals.set_default_version()
        bible_globals.set_in_order_books()
        bible_globals.set_chapter_selection()
        # Should fail because the chapters are off by one
        for book in self.books_with_chapters:
            assert bible_globals.CHAPTER_SELECTION[book] != self.books_with_chapters[book] - 1

    # WEB tests
    def test_set_chapter_selection_web_success(self):
        """Test that set_chapter_selection sets the global variable to the chapter selection."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        bible_globals.set_version_selection()
        bible_globals.set_default_version()
        bible_globals.set_in_order_books()
        # Change DEFAULT_VERSION to 'web' for this test
        bible_globals.DEFAULT_VERSION = "web"
        bible_globals.set_chapter_selection()
        # Should succeed because web should have all the designated chapters per book
        for book in self.books_with_chapters:
            assert bible_globals.CHAPTER_SELECTION[book] == self.books_with_chapters[book]

    def test_set_chapter_selection_web_chapters_off_by_one(self):
        """Test that set_chapter_selection fails if the chapters are off by one."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        bible_globals.set_version_selection()
        bible_globals.set_default_version()
        bible_globals.set_in_order_books()
        # Change DEFAULT_VERSION to 'web' for this test
        bible_globals.DEFAULT_VERSION = "web"
        bible_globals.set_chapter_selection()
        # Should fail because the chapters are off by one
        for book in self.books_with_chapters:
            assert bible_globals.CHAPTER_SELECTION[book] != self.books_with_chapters[book] - 1

    def test_set_chapter_selection_populates_indexed_mapping(self):
        """Test that each (book, chapter) maps to its zero-based reading-order position."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        bible_globals.set_version_selection()
        bible_globals.set_default_version()
        bible_globals.set_in_order_books()
        bible_globals.set_chapter_selection()

        total_chapters = sum(self.books_with_chapters.values())
        assert len(bible_globals.CHAPTER_SELECTION_INDEXED) == total_chapters
        assert bible_globals.CHAPTER_SELECTION_INDEXED[("Genesis", 1)] == 0
        assert bible_globals.CHAPTER_SELECTION_INDEXED[("Genesis", 50)] == 49
        assert bible_globals.CHAPTER_SELECTION_INDEXED[("Exodus", 1)] == 50
        assert bible_globals.CHAPTER_SELECTION_INDEXED[("Revelation", 22)] == total_chapters - 1
        assert list(bible_globals.CHAPTER_SELECTION_INDEXED.values()) == list(range(total_chapters))

    def test_set_chapter_selection_populates_reversed_indexed_mapping(self):
        """Test that each zero-based chapter position maps back to its (book, chapter)."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        bible_globals.set_version_selection()
        bible_globals.set_default_version()
        bible_globals.set_in_order_books()
        bible_globals.set_chapter_selection()

        total_chapters = sum(self.books_with_chapters.values())
        assert len(bible_globals.CHAPTER_SELECTION_INDEXED_REVERSED) == total_chapters
        assert bible_globals.CHAPTER_SELECTION_INDEXED_REVERSED[0] == ("Genesis", 1)
        assert bible_globals.CHAPTER_SELECTION_INDEXED_REVERSED[49] == ("Genesis", 50)
        assert bible_globals.CHAPTER_SELECTION_INDEXED_REVERSED[50] == ("Exodus", 1)
        assert bible_globals.CHAPTER_SELECTION_INDEXED_REVERSED[total_chapters - 1] == ("Revelation", 22)
        assert bible_globals.CHAPTER_SELECTION_INDEXED_REVERSED == {
            index: key for key, index in bible_globals.CHAPTER_SELECTION_INDEXED.items()
        }

    # Dependency tests
    def test_set_chapter_selection_dependency_bible_data_root_not_set(self):
        """Test that set_chapter_selection fails when BIBLE_DATA_ROOT is not set."""
        reset_bible_globals()
        # BIBLE_DATA_ROOT is empty by default after reset_bible_globals()
        with pytest.raises(ValueError):
            bible_globals.set_chapter_selection()

    def test_set_chapter_selection_dependency_default_version_not_set(self):
        """Test that set_chapter_selection fails when DEFAULT_VERSION is not set."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        # DEFAULT_VERSION is empty by default after reset_bible_globals()
        with pytest.raises(ValueError):
            bible_globals.set_chapter_selection()

    def test_set_chapter_selection_dependency_in_order_books_not_set(self):
        """Test that set_chapter_selection fails when IN_ORDER_BOOKS is not set."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        bible_globals.set_version_selection()
        bible_globals.set_default_version()
        # IN_ORDER_BOOKS is empty by default after reset_bible_globals()
        with pytest.raises(ValueError):
            bible_globals.set_chapter_selection()

    # Error tests
    def test_set_chapter_selection_error_thrown(self):
        """Test that set_chapter_selection throws an error when an error occurs."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        bible_globals.set_version_selection()
        bible_globals.set_default_version()
        bible_globals.set_in_order_books()
        # Make BIBLE_VERSIONS_ROOT raise an error when accessed
        bible_globals.BIBLE_VERSIONS_ROOT = FailingObject()
        with pytest.raises(ValueError):
            bible_globals.set_chapter_selection()

    def test_set_chapter_selection_dependency_version_not_found(self):
        """Test that set_chapter_selection fails when the version directory doesn't exist."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        bible_globals.set_version_selection()
        bible_globals.set_default_version()
        bible_globals.set_in_order_books()
        # Manually set DEFAULT_VERSION to a non-existent version
        bible_globals.DEFAULT_VERSION = "not_a_real_version"
        with pytest.raises(ValueError):
            bible_globals.set_chapter_selection()


class TestSetDefaultChapter(SimpleTestCase):
    """Tests for set_default_chapter function."""

    books_with_chapters = {
        "Genesis": 50,
        "Exodus": 40,
        "Leviticus": 27,
        "Numbers": 36,
        "Deuteronomy": 34,
        "Joshua": 24,
        "Judges": 21,
        "Ruth": 4,
        "1 Samuel": 31,
        "2 Samuel": 24,
        "1 Kings": 22,
        "2 Kings": 25,
        "1 Chronicles": 29,
        "2 Chronicles": 36,
        "Ezra": 10,
        "Nehemiah": 13,
        "Esther": 10,
        "Job": 42,
        "Psalms": 150,
        "Proverbs": 31,
        "Ecclesiastes": 12,
        "Song of Solomon": 8,
        "Isaiah": 66,
        "Jeremiah": 52,
        "Lamentations": 5,
        "Ezekiel": 48,
        "Daniel": 12,
        "Hosea": 14,
        "Joel": 3,
        "Amos": 9,
        "Obadiah": 1,
        "Jonah": 4,
        "Micah": 7,
        "Nahum": 3,
        "Habakkuk": 3,
        "Zephaniah": 3,
        "Haggai": 2,
        "Zechariah": 14,
        "Malachi": 4,
        "Matthew": 28,
        "Mark": 16,
        "Luke": 24,
        "John": 21,
        "Acts": 28,
        "Romans": 16,
        "1 Corinthians": 16,
        "2 Corinthians": 13,
        "Galatians": 6,
        "Ephesians": 6,
        "Philippians": 4,
        "Colossians": 4,
        "1 Thessalonians": 5,
        "2 Thessalonians": 3,
        "1 Timothy": 6,
        "2 Timothy": 4,
        "Titus": 3,
        "Philemon": 1,
        "Hebrews": 13,
        "James": 5,
        "1 Peter": 5,
        "2 Peter": 3,
        "1 John": 5,
        "2 John": 1,
        "3 John": 1,
        "Jude": 1,
        "Revelation": 22,
    }

    # BSB tests
    @patch.dict(os.environ, {"DEFAULT_CHAPTER": "1"})
    def test_set_default_chapter_bsb_first_chapter_success(self):
        """Test that set_default_chapter sets the global variable to the first chapter."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        bible_globals.set_version_selection()
        bible_globals.DEFAULT_VERSION = "bsb"
        bible_globals.set_in_order_books()
        bible_globals.set_chapter_selection()
        for book in self.books_with_chapters:
            bible_globals.DEFAULT_BOOK = book
            bible_globals.set_default_chapter()
            assert bible_globals.DEFAULT_CHAPTER == 1

    def test_set_default_chapter_bsb_last_chapter_success(self):
        """Test that set_default_chapter sets the global variable to the last chapter."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        bible_globals.set_version_selection()
        bible_globals.DEFAULT_VERSION = "bsb"
        bible_globals.set_in_order_books()
        bible_globals.set_chapter_selection()
        for book in self.books_with_chapters:
            bible_globals.DEFAULT_BOOK = book
            with patch.dict(os.environ, {"DEFAULT_CHAPTER": str(self.books_with_chapters[book])}):
                bible_globals.set_default_chapter()
                assert bible_globals.DEFAULT_CHAPTER == self.books_with_chapters[book]

    @patch.dict(os.environ, {"DEFAULT_CHAPTER": "999"})
    def test_set_default_chapter_bsb_chapter_not_in_range(self):
        """Test that set_default_chapter fails if the chapter is not in the range."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        bible_globals.set_version_selection()
        bible_globals.DEFAULT_VERSION = "bsb"
        bible_globals.set_in_order_books()
        bible_globals.set_chapter_selection()
        for book in self.books_with_chapters:
            bible_globals.DEFAULT_BOOK = book
            with pytest.raises(ValueError):
                bible_globals.set_default_chapter()

    # WEB tests
    @patch.dict(os.environ, {"DEFAULT_CHAPTER": "1"})
    def test_set_default_chapter_web_first_chapter_success(self):
        """Test that set_default_chapter sets the global variable to the first chapter."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        bible_globals.set_version_selection()
        bible_globals.DEFAULT_VERSION = "web"
        bible_globals.set_in_order_books()
        bible_globals.set_chapter_selection()
        for book in self.books_with_chapters:
            bible_globals.DEFAULT_BOOK = book
            bible_globals.set_default_chapter()
            assert bible_globals.DEFAULT_CHAPTER == 1

    def test_set_default_chapter_web_last_chapter_success(self):
        """Test that set_default_chapter sets the global variable to the last chapter."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        bible_globals.set_version_selection()
        bible_globals.DEFAULT_VERSION = "web"
        bible_globals.set_in_order_books()
        bible_globals.set_chapter_selection()
        for book in self.books_with_chapters:
            bible_globals.DEFAULT_BOOK = book
            with patch.dict(os.environ, {"DEFAULT_CHAPTER": str(self.books_with_chapters[book])}):
                bible_globals.set_default_chapter()
                assert bible_globals.DEFAULT_CHAPTER == self.books_with_chapters[book]

    @patch.dict(os.environ, {"DEFAULT_CHAPTER": "999"})
    def test_set_default_chapter_web_chapter_not_in_range(self):
        """Test that set_default_chapter fails if the chapter is not in the range."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        bible_globals.set_version_selection()
        bible_globals.DEFAULT_VERSION = "web"
        bible_globals.set_in_order_books()
        bible_globals.set_chapter_selection()
        for book in self.books_with_chapters:
            bible_globals.DEFAULT_BOOK = book
            with pytest.raises(ValueError):
                bible_globals.set_default_chapter()

    # Error tests
    @patch.dict(os.environ, {"DEFAULT_CHAPTER": "1"})
    def test_set_default_chapter_book_error_thrown(self):
        """Test that set_default_chapter throws an error when an error occurs."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        bible_globals.set_version_selection()
        bible_globals.set_default_version()
        bible_globals.set_in_order_books()
        bible_globals.set_chapter_selection()
        bible_globals.DEFAULT_BOOK = "Genesis"
        # Make CHAPTER_SELECTION raise an error when accessed
        bible_globals.CHAPTER_SELECTION = FailingObject()
        with pytest.raises(ValueError):
            bible_globals.set_default_chapter()

    @patch.dict(os.environ, {"DEFAULT_CHAPTER": "1"})
    def test_set_default_chapter_book_not_in_selection(self):
        """Test that set_default_chapter fails if the book is not in CHAPTER_SELECTION."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        bible_globals.set_version_selection()
        bible_globals.DEFAULT_VERSION = "bsb"
        bible_globals.set_in_order_books()
        bible_globals.set_chapter_selection()
        # Set DEFAULT_BOOK to something not in CHAPTER_SELECTION
        bible_globals.DEFAULT_BOOK = "not_a_book"
        with pytest.raises(ValueError):
            bible_globals.set_default_chapter()


class TestSetAllVerses(SimpleTestCase):
    """Tests for set_all_verses function."""

    # Success tests
    def test_set_all_verses_success(self):
        """Test that set_all_verses loads all verses correctly."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        bible_globals.set_version_selection()
        bible_globals.set_default_version()
        bible_globals.set_in_order_books()
        bible_globals.set_chapter_selection()
        bible_globals.set_all_verses()

        # Verify structure is populated, not just empty dicts
        assert len(bible_globals.ALL_VERSES) > 0
        for version in bible_globals.ALL_VERSES:
            assert len(bible_globals.ALL_VERSES[version]) > 0, f"No books found for version {version}"
            for book in bible_globals.ALL_VERSES[version]:
                assert len(bible_globals.ALL_VERSES[version][book]) > 0, f"No chapters found for {version}/{book}"
                for chapter in bible_globals.ALL_VERSES[version][book]:
                    assert len(bible_globals.ALL_VERSES[version][book][chapter]) > 0, (
                        f"No verses found for {version}/{book}/{chapter}"
                    )
                    assert isinstance(bible_globals.ALL_VERSES[version][book][chapter], dict)

    def test_set_all_verses_populates_indexed_mapping(self):
        """Test that each version's (book, chapter, verse_number) maps to its zero-based reading-order position."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        bible_globals.set_version_selection()
        bible_globals.set_default_version()
        bible_globals.set_in_order_books()
        bible_globals.set_chapter_selection()
        bible_globals.set_all_verses()

        assert set(bible_globals.ALL_VERSES_INDEXED.keys()) == set(bible_globals.VERSION_SELECTION)
        for version in bible_globals.VERSION_SELECTION:
            version_index = bible_globals.ALL_VERSES_INDEXED[version]
            expected_count = sum(
                1
                for book in bible_globals.IN_ORDER_BOOKS
                for chapter in range(1, bible_globals.CHAPTER_SELECTION[book] + 1)
                for key in bible_globals.ALL_VERSES[version][book][chapter]
                if key.isdigit()
            )
            assert len(version_index) == expected_count
            assert version_index[("Genesis", 1, 1)] == 0
            assert version_index[("Genesis", 1, 2)] == 1
            assert version_index[("Revelation", 22, 21)] == expected_count - 1
            assert list(version_index.values()) == list(range(expected_count))

    def test_set_all_verses_populates_reversed_indexed_mapping(self):
        """Test that each version's zero-based verse position maps back to its (book, chapter, verse_number)."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        bible_globals.set_version_selection()
        bible_globals.set_default_version()
        bible_globals.set_in_order_books()
        bible_globals.set_chapter_selection()
        bible_globals.set_all_verses()

        assert set(bible_globals.ALL_VERSES_INDEXED_REVERSED.keys()) == set(bible_globals.VERSION_SELECTION)
        for version in bible_globals.VERSION_SELECTION:
            version_index = bible_globals.ALL_VERSES_INDEXED[version]
            reversed_index = bible_globals.ALL_VERSES_INDEXED_REVERSED[version]
            assert len(reversed_index) == len(version_index)
            assert reversed_index[0] == ("Genesis", 1, 1)
            assert reversed_index[1] == ("Genesis", 1, 2)
            assert reversed_index[len(version_index) - 1] == ("Revelation", 22, 21)
            assert reversed_index == {index: key for key, index in version_index.items()}

    # Error tests
    def test_set_all_verses_error_thrown(self):
        """Test that set_all_verses raises ValueError when an error occurs."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        bible_globals.set_version_selection()
        bible_globals.set_default_version()
        bible_globals.set_in_order_books()
        bible_globals.set_chapter_selection()
        # Make BIBLE_VERSIONS_ROOT raise an error when accessed
        bible_globals.BIBLE_VERSIONS_ROOT = FailingObject()
        with pytest.raises(ValueError):
            bible_globals.set_all_verses()

    def test_set_all_verses_dependency_bible_versions_root_not_set(self):
        """Test that set_all_verses fails when BIBLE_VERSIONS_ROOT is not set."""
        reset_bible_globals()
        bible_globals.VERSION_SELECTION = ["bsb", "web"]
        bible_globals.set_in_order_books()
        bible_globals.CHAPTER_SELECTION = {"Genesis": 50}
        # BIBLE_VERSIONS_ROOT is empty by default after reset_bible_globals()
        with pytest.raises(ValueError):
            bible_globals.set_all_verses()

    def test_set_all_verses_dependency_version_selection_not_set(self):
        """Test that set_all_verses fails when VERSION_SELECTION is not set."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        bible_globals.set_in_order_books()
        bible_globals.CHAPTER_SELECTION = {"Genesis": 50}
        # VERSION_SELECTION is empty by default after reset_bible_globals()
        with pytest.raises(ValueError):
            bible_globals.set_all_verses()

    def test_set_all_verses_dependency_in_order_books_not_set(self):
        """Test that set_all_verses fails when IN_ORDER_BOOKS is not set."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        bible_globals.VERSION_SELECTION = ["bsb", "web"]
        bible_globals.CHAPTER_SELECTION = {"Genesis": 50}
        # IN_ORDER_BOOKS is empty by default after reset_bible_globals()
        with pytest.raises(ValueError):
            bible_globals.set_all_verses()

    def test_set_all_verses_dependency_chapter_selection_not_set(self):
        """Test that set_all_verses fails when CHAPTER_SELECTION is not set."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        bible_globals.VERSION_SELECTION = ["bsb", "web"]
        bible_globals.set_in_order_books()
        # CHAPTER_SELECTION is empty by default after reset_bible_globals()
        with pytest.raises(ValueError):
            bible_globals.set_all_verses()


class TestSetCrossReferences(SimpleTestCase):
    """Tests for set_cross_references function."""

    # Success tests
    def test_set_cross_references_success(self):
        """Test that set_cross_references loads all cross-references correctly."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        bible_globals.set_cross_references_root()
        bible_globals.set_version_selection()
        bible_globals.set_default_version()
        bible_globals.set_in_order_books()
        bible_globals.set_chapter_selection()
        bible_globals.set_cross_references()

        # Verify every canonical book and chapter is present with a dict
        assert len(bible_globals.CROSS_REFERENCES) == len(bible_globals.IN_ORDER_BOOKS)
        total_populated_chapters = 0
        for book in bible_globals.IN_ORDER_BOOKS:
            assert book in bible_globals.CROSS_REFERENCES, f"Missing book {book}"
            assert len(bible_globals.CROSS_REFERENCES[book]) == bible_globals.CHAPTER_SELECTION[book], (
                f"Unexpected chapter count for {book}"
            )
            for chapter in range(1, bible_globals.CHAPTER_SELECTION[book] + 1):
                chapter_refs = bible_globals.CROSS_REFERENCES[book][chapter]
                assert isinstance(chapter_refs, dict)
                if chapter_refs:
                    total_populated_chapters += 1

        assert total_populated_chapters > 0
        # Verify the loaded structure for a known verse (Genesis 1:1)
        genesis_1_1_refs = bible_globals.CROSS_REFERENCES["Genesis"][1]["1"]
        assert isinstance(genesis_1_1_refs, list)
        assert len(genesis_1_1_refs) > 0
        first_ref = genesis_1_1_refs[0]
        assert "to_verses" in first_ref
        assert "votes" in first_ref
        assert len(first_ref["to_verses"]) > 0
        assert set(first_ref["to_verses"][0].keys()) == {"book", "chapter", "verse_number"}

    def test_set_cross_references_missing_chapter_file_loads_empty_dict(self):
        """Test that chapters without a cross-reference JSON file are loaded as empty dicts."""
        reset_bible_globals()
        with tempfile.TemporaryDirectory() as temp_dir:
            bible_globals.CROSS_REFERENCES_ROOT = Path(temp_dir)
            bible_globals.IN_ORDER_BOOKS = ["Genesis"]
            bible_globals.CHAPTER_SELECTION = {"Genesis": 1}
            bible_globals.set_cross_references()
            assert bible_globals.CROSS_REFERENCES == {"Genesis": {1: {}}}

    # Error tests
    def test_set_cross_references_error_thrown(self):
        """Test that set_cross_references raises ValueError when an error occurs."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        bible_globals.set_cross_references_root()
        bible_globals.set_version_selection()
        bible_globals.set_default_version()
        bible_globals.set_in_order_books()
        bible_globals.set_chapter_selection()
        # Make CROSS_REFERENCES_ROOT raise an error when accessed
        bible_globals.CROSS_REFERENCES_ROOT = FailingObject()
        with pytest.raises(ValueError):
            bible_globals.set_cross_references()

    def test_set_cross_references_dependency_cross_references_root_not_set(self):
        """Test that set_cross_references fails when CROSS_REFERENCES_ROOT is not set."""
        reset_bible_globals()
        bible_globals.set_in_order_books()
        bible_globals.CHAPTER_SELECTION = {"Genesis": 50}
        # CROSS_REFERENCES_ROOT is empty by default after reset_bible_globals()
        with pytest.raises(ValueError):
            bible_globals.set_cross_references()

    def test_set_cross_references_dependency_cross_references_root_does_not_exist(self):
        """Test that set_cross_references fails when CROSS_REFERENCES_ROOT does not exist."""
        reset_bible_globals()
        bible_globals.CROSS_REFERENCES_ROOT = Path("/nonexistent/path/to/cross_references")
        bible_globals.set_in_order_books()
        bible_globals.CHAPTER_SELECTION = {"Genesis": 50}
        with pytest.raises(ValueError):
            bible_globals.set_cross_references()

    def test_set_cross_references_dependency_in_order_books_not_set(self):
        """Test that set_cross_references fails when IN_ORDER_BOOKS is not set."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_cross_references_root()
        bible_globals.CHAPTER_SELECTION = {"Genesis": 50}
        # IN_ORDER_BOOKS is empty by default after reset_bible_globals()
        with pytest.raises(ValueError):
            bible_globals.set_cross_references()

    def test_set_cross_references_dependency_chapter_selection_not_set(self):
        """Test that set_cross_references fails when CHAPTER_SELECTION is not set."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_cross_references_root()
        bible_globals.set_in_order_books()
        # CHAPTER_SELECTION is empty by default after reset_bible_globals()
        with pytest.raises(ValueError):
            bible_globals.set_cross_references()


class TestCheckGlobals(SimpleTestCase):
    """Tests for check_globals function."""

    # Success tests
    def test_check_globals_success(self):
        """Test that check_globals succeeds when all globals are set."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        bible_globals.set_cross_references_root()
        bible_globals.set_version_selection()
        bible_globals.set_default_version()
        bible_globals.set_in_order_books()
        bible_globals.set_default_book()
        bible_globals.set_chapter_selection()
        bible_globals.set_default_chapter()
        bible_globals.set_all_verses()
        bible_globals.set_cross_references()
        bible_globals.check_globals()

    # Error tests
    def test_check_globals_error_thrown(self):
        """Test that check_globals raises ValueError when an error occurs."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        bible_globals.set_cross_references_root()
        bible_globals.set_version_selection()
        bible_globals.set_default_version()
        bible_globals.set_in_order_books()
        bible_globals.set_default_book()
        bible_globals.set_chapter_selection()
        bible_globals.set_default_chapter()
        bible_globals.set_all_verses()
        bible_globals.set_cross_references()
        # Make BIBLE_DATA_ROOT raise an error when accessed
        bible_globals.BIBLE_DATA_ROOT = FailingObject()
        with pytest.raises(ValueError):
            bible_globals.check_globals()

    def test_check_globals_dependency_bible_data_root_not_set(self):
        """Test that check_globals fails when BIBLE_DATA_ROOT is not set."""
        reset_bible_globals()
        # BIBLE_DATA_ROOT is empty by default after reset_bible_globals()
        with pytest.raises(ValueError):
            bible_globals.check_globals()

    def test_check_globals_dependency_version_selection_not_set(self):
        """Test that check_globals fails when VERSION_SELECTION is not set."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        # VERSION_SELECTION is empty by default after reset_bible_globals()
        with pytest.raises(ValueError):
            bible_globals.check_globals()

    def test_check_globals_dependency_default_version_not_set(self):
        """Test that check_globals fails when DEFAULT_VERSION is not set."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.VERSION_SELECTION = ["bsb", "web"]
        # DEFAULT_VERSION is empty by default after reset_bible_globals()
        with pytest.raises(ValueError):
            bible_globals.check_globals()

    def test_check_globals_dependency_in_order_books_not_set(self):
        """Test that check_globals fails when IN_ORDER_BOOKS is not set."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.VERSION_SELECTION = ["bsb", "web"]
        bible_globals.DEFAULT_VERSION = "bsb"
        # IN_ORDER_BOOKS is empty by default after reset_bible_globals()
        with pytest.raises(ValueError):
            bible_globals.check_globals()

    def test_check_globals_dependency_default_book_not_set(self):
        """Test that check_globals fails when DEFAULT_BOOK is not set."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.VERSION_SELECTION = ["bsb", "web"]
        bible_globals.DEFAULT_VERSION = "bsb"
        bible_globals.set_in_order_books()
        # DEFAULT_BOOK is empty by default after reset_bible_globals()
        with pytest.raises(ValueError):
            bible_globals.check_globals()

    def test_check_globals_dependency_chapter_selection_not_set(self):
        """Test that check_globals fails when CHAPTER_SELECTION is not set."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.VERSION_SELECTION = ["bsb", "web"]
        bible_globals.DEFAULT_VERSION = "bsb"
        bible_globals.set_in_order_books()
        bible_globals.DEFAULT_BOOK = "Genesis"
        # CHAPTER_SELECTION is empty by default after reset_bible_globals()
        with pytest.raises(ValueError):
            bible_globals.check_globals()

    def test_check_globals_dependency_default_chapter_not_set(self):
        """Test that check_globals fails when DEFAULT_CHAPTER is not set."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.VERSION_SELECTION = ["bsb", "web"]
        bible_globals.DEFAULT_VERSION = "bsb"
        bible_globals.set_in_order_books()
        bible_globals.DEFAULT_BOOK = "Genesis"
        bible_globals.CHAPTER_SELECTION = {"Genesis": 50}
        # DEFAULT_CHAPTER is empty by default after reset_bible_globals()
        with pytest.raises(ValueError):
            bible_globals.check_globals()

    def test_check_globals_dependency_all_verses_not_set(self):
        """Test that check_globals fails when ALL_VERSES is not set."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.VERSION_SELECTION = ["bsb", "web"]
        bible_globals.DEFAULT_VERSION = "bsb"
        bible_globals.set_in_order_books()
        bible_globals.DEFAULT_BOOK = "Genesis"
        bible_globals.CHAPTER_SELECTION = {"Genesis": 50}
        bible_globals.DEFAULT_CHAPTER = 1
        # ALL_VERSES is empty by default after reset_bible_globals()
        with pytest.raises(ValueError):
            bible_globals.check_globals()

    def test_check_globals_dependency_cross_references_not_set(self):
        """Test that check_globals fails when CROSS_REFERENCES is not set."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.VERSION_SELECTION = ["bsb", "web"]
        bible_globals.DEFAULT_VERSION = "bsb"
        bible_globals.set_in_order_books()
        bible_globals.DEFAULT_BOOK = "Genesis"
        bible_globals.CHAPTER_SELECTION = {"Genesis": 50}
        bible_globals.DEFAULT_CHAPTER = 1
        bible_globals.ALL_VERSES = {"bsb": {"Genesis": {1: {"1": "1) In the beginning"}}}}
        # CROSS_REFERENCES is empty by default after reset_bible_globals()
        with pytest.raises(ValueError):
            bible_globals.check_globals()

    def test_check_globals_dependency_all_required(self):
        """Test that check_globals succeeds when all dependencies are met."""
        reset_bible_globals()
        bible_globals.set_bible_data_root()
        bible_globals.set_bible_versions_root()
        bible_globals.set_cross_references_root()
        bible_globals.set_version_selection()
        bible_globals.set_default_version()
        bible_globals.set_in_order_books()
        bible_globals.set_default_book()
        bible_globals.set_chapter_selection()
        bible_globals.set_default_chapter()
        bible_globals.set_all_verses()
        bible_globals.set_cross_references()
        # Should succeed with all dependencies set
        bible_globals.check_globals()
