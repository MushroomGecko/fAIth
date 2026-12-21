"""
Global configuration module for the Bible data application.

This module initializes and manages global variables that store Bible metadata and content.
All global variables must be initialized in the correct order, as they have dependencies.

Global Variables:
    BIBLE_DATA_ROOT (Path): Root directory containing all Bible data files (fAIth/bible_data).
    BIBLE_VERSIONS_ROOT (Path): Folder of Bible versions (bible_data/bible_versions).
    CROSS_REFERENCES_ROOT (Path): Folder of cross-reference files (bible_data/cross_references).
    DEFAULT_VERSION (str): Default Bible version to display.
    DEFAULT_BOOK (str): Default book to display.
    DEFAULT_CHAPTER (int): Default chapter to display.
    VERSION_SELECTION (list): Available Bible versions.
    IN_ORDER_BOOKS (list): All 66 Bible books in canonical order.
    CHAPTER_SELECTION (dict): Maps book names to chapter counts.
    ALL_VERSES (dict): Complete nested dict of all verses: {version: {book: {chapter: {verse_number: verse_text}}}}.
"""

import json
import logging
import os

from django.conf import settings

# Set up logging
logger = logging.getLogger(__name__)

# Global configuration variables - must be initialized in order

# Path to the root directory containing all Bible data files. Set by set_bible_data_root().
# Format: pathlib.Path object pointing to {Django BASE_DIR}/fAIth/bible_data
BIBLE_DATA_ROOT = None

# Path to the folder of Bible versions (bsb, web, ...). Set by set_bible_versions_root().
# Format: pathlib.Path object pointing to {BIBLE_DATA_ROOT}/bible_versions
BIBLE_VERSIONS_ROOT = None

# Path to the folder of cross-reference files. Set by set_cross_references_root().
# Format: pathlib.Path object pointing to {BIBLE_DATA_ROOT}/cross_references
CROSS_REFERENCES_ROOT = None

# The default Bible version to display. Set by set_default_version().
# Format: str (e.g., "bsb", "kjv") - must exist in VERSION_SELECTION
DEFAULT_VERSION = ""

# The default book to display. Set by set_default_book().
# Format: str (e.g., "Genesis", "John") - must exist in IN_ORDER_BOOKS
DEFAULT_BOOK = ""

# The default chapter to display. Set by set_default_chapter().
# Format: int (e.g., 1, 28) - must be valid for the DEFAULT_BOOK
DEFAULT_CHAPTER = ""

# Available Bible versions from filesystem and ENABLED_VERSIONS env var. Set by set_version_selection().
# Format: list of str (e.g., ["bsb", "kjv", "niv"]) - filtered by environment and filesystem
VERSION_SELECTION = []

# All 66 Bible books in canonical order (OT: 39, NT: 27). Set by set_in_order_books().
# Format: list of str (e.g., ["Genesis", "Exodus", ..., "Revelation"])
IN_ORDER_BOOKS = []
# Maps each book name to its position in IN_ORDER_BOOKS (0-based). Set by set_in_order_books().
# Format: dict[str, int] (e.g., {"Genesis": 0, "Exodus": 1, "Revelation": 65})
IN_ORDER_BOOKS_INDEXED = {}
# Reverse of IN_ORDER_BOOKS_INDEXED: maps each position back to its book name. Built in the same loop as the forward dict.
# Format: dict[int, str] (e.g., {0: "Genesis", 1: "Exodus", 65: "Revelation"})
IN_ORDER_BOOKS_INDEXED_REVERSED = {}

# Maps book names to their chapter counts by scanning DEFAULT_VERSION directory. Set by set_chapter_selection().
# Format: dict[str, int] (e.g., {"Genesis": 50, "Exodus": 40, "Matthew": 28})
CHAPTER_SELECTION = {}
# Maps each (book, chapter) to that chapter's position in reading order across the whole Bible (0-based).
# Set by set_chapter_selection(), alongside CHAPTER_SELECTION.
# Format: dict[tuple[str, int], int] (e.g., {("Genesis", 1): 0, ("Genesis", 50): 49, ("Exodus", 1): 50})
CHAPTER_SELECTION_INDEXED = {}
# Reverse of CHAPTER_SELECTION_INDEXED: maps each chapter position back to its (book, chapter). Built in the same loop as the forward dict.
# Format: dict[int, tuple[str, int]] (e.g., {0: ("Genesis", 1), 49: ("Genesis", 50), 50: ("Exodus", 1)})
CHAPTER_SELECTION_INDEXED_REVERSED = {}

# Nested structure of all Bible verses by version, book, chapter, and verse number. Set by set_all_verses().
# Format: dict[version][book][chapter][verse_number] = verse_text
# Verse formatting: numeric keys become "{verse_number}) {verse_text}", non-numeric keys (headers) become '<span class="header">{verse_text}</span>'
# Example: ALL_VERSES["bsb"]["Genesis"][1]["1"] = "1) In the beginning God created the heavens and the earth."
ALL_VERSES = {}
# Maps each version's (book, chapter, verse_number) to that verse's position in reading order for that version.
# Indexes start at 0 for each version, since versions can omit different verses. Set by set_all_verses().
# Format: dict[version][(book, chapter, verse_number)] = index (e.g., ALL_VERSES_INDEXED["bsb"][("Genesis", 1, 1)] = 0)
ALL_VERSES_INDEXED = {}
# Reverse of ALL_VERSES_INDEXED: maps each version's position back to its (book, chapter, verse_number). Built in the same loop as the forward dict.
# Format: dict[version][index] = (book, chapter, verse_number) (e.g., ALL_VERSES_INDEXED_REVERSED["bsb"][0] = ("Genesis", 1, 1))
ALL_VERSES_INDEXED_REVERSED = {}

# Cross-references by book, chapter, and verse number (shared by all versions). Set by set_cross_references().
# Format: dict[book][chapter][verse_number] = list of cross-references
CROSS_REFERENCES = {}


def set_bible_data_root():
    """
    Set the root directory for Bible data files.

    This is the first function that must be called during initialization.
    It sets BIBLE_DATA_ROOT to {Django BASE_DIR}/fAIth/bible_data.
    The versions and cross-references roots are derived from it by
    set_bible_versions_root() and set_cross_references_root().

    Raises:
        ValueError: If the directory cannot be set.
    """
    global BIBLE_DATA_ROOT
    try:
        BIBLE_DATA_ROOT = settings.BASE_DIR.joinpath("fAIth", "bible_data")
    except Exception as e:
        logger.error(f"Error: {e}. 'BIBLE_DATA_ROOT' cannot be set.")
        raise ValueError(f"Error: {e}. 'BIBLE_DATA_ROOT' cannot be set.")


def set_bible_versions_root():
    """
    Set the root directory for the Bible version folders (bsb, web, ...).

    Sets BIBLE_VERSIONS_ROOT to {BIBLE_DATA_ROOT}/bible_versions.

    Dependencies:
        BIBLE_DATA_ROOT must be set first (see set_bible_data_root()).

    Raises:
        ValueError: If BIBLE_DATA_ROOT is not set or the directory cannot be set.
    """
    global BIBLE_VERSIONS_ROOT
    try:
        if not BIBLE_DATA_ROOT:
            raise ValueError("'BIBLE_DATA_ROOT' is not set. Cannot set 'BIBLE_VERSIONS_ROOT'.")
        BIBLE_VERSIONS_ROOT = BIBLE_DATA_ROOT.joinpath("bible_versions")
    except Exception as e:
        logger.error(f"Error: {e}. 'BIBLE_VERSIONS_ROOT' cannot be set.")
        raise ValueError(f"Error: {e}. 'BIBLE_VERSIONS_ROOT' cannot be set.")
    logger.info(f"Bible versions root successfully set to {BIBLE_VERSIONS_ROOT}.")


def set_cross_references_root():
    """
    Set the root directory for the cross-reference files.

    Sets CROSS_REFERENCES_ROOT to {BIBLE_DATA_ROOT}/cross_references.

    Dependencies:
        BIBLE_DATA_ROOT must be set first (see set_bible_data_root()).

    Raises:
        ValueError: If BIBLE_DATA_ROOT is not set or the directory cannot be set.
    """
    global CROSS_REFERENCES_ROOT
    try:
        if not BIBLE_DATA_ROOT:
            raise ValueError("'BIBLE_DATA_ROOT' is not set. Cannot set 'CROSS_REFERENCES_ROOT'.")
        CROSS_REFERENCES_ROOT = BIBLE_DATA_ROOT.joinpath("cross_references")
    except Exception as e:
        logger.error(f"Error: {e}. 'CROSS_REFERENCES_ROOT' cannot be set.")
        raise ValueError(f"Error: {e}. 'CROSS_REFERENCES_ROOT' cannot be set.")
    logger.info(f"Cross-references root successfully set to {CROSS_REFERENCES_ROOT}.")


def set_version_selection():
    """
    Set available Bible versions from the filesystem and ENABLED_VERSIONS env var.

    Reads the ENABLED_VERSIONS environment variable (JSON array) and filters it
    against actual directories in BIBLE_DATA_ROOT. If ENABLED_VERSIONS is empty or
    contains invalid versions, all versions in the filesystem are used.

    Dependencies:
        BIBLE_DATA_ROOT must be set first.

    Raises:
        ValueError: If dependencies are not met or no versions are available.
    """
    global VERSION_SELECTION
    logger.info("Setting available versions.")
    try:
        # Check that BIBLE_VERSIONS_ROOT was initialized
        if not BIBLE_VERSIONS_ROOT or not BIBLE_VERSIONS_ROOT.exists():
            logger.error("'BIBLE_VERSIONS_ROOT' is not set or does not exist. Cannot set 'VERSION_SELECTION'.")
            raise ValueError("'BIBLE_VERSIONS_ROOT' is not set or does not exist. Cannot set 'VERSION_SELECTION'.")

        # Get enabled versions from environment or use empty list
        enabled_versions = json.loads(str(os.getenv("ENABLED_VERSIONS", "[]")).strip())
        available_versions = [item.name for item in BIBLE_VERSIONS_ROOT.iterdir()]

        # Filter to only versions that exist in filesystem
        valid_versions = []
        for version in enabled_versions:
            if version in available_versions:
                valid_versions.append(version)
            else:
                logger.warning(
                    f"Version {version} not found in the filesystem. Not including in the list of valid versions."
                )

        # If no enabled versions are valid, use all available versions
        if not valid_versions:
            logger.warning(
                "No valid versions found in `ENABLED_VERSIONS` environment variable. Including all versions in the filesystem."
            )
            valid_versions = available_versions
        VERSION_SELECTION = valid_versions
    except Exception as e:
        logger.error(f"Error: {e}. Global variable 'VERSION_SELECTION' cannot be set.")
        raise ValueError(f"Error: {e}. Global variable 'VERSION_SELECTION' cannot be set.")
    logger.info(f"Available versions successfully set to {VERSION_SELECTION}.")


def set_default_version():
    """
    Set the default Bible version from the DEFAULT_VERSION env var.

    Validates that the configured default version exists in VERSION_SELECTION.
    If the configured version doesn't exist, defaults to the first available version.

    Dependencies:
        VERSION_SELECTION must be set first.

    Raises:
        ValueError: If dependencies are not met.
    """
    global DEFAULT_VERSION
    logger.info("Setting default version.")
    try:
        # Ensure VERSION_SELECTION has been initialized
        if not VERSION_SELECTION:
            logger.error("'VERSION_SELECTION' is not set. Cannot set 'DEFAULT_VERSION'.")
            raise ValueError("'VERSION_SELECTION' is not set. Cannot set 'DEFAULT_VERSION'.")

        # Get default version from environment or use 'bsb' as fallback
        DEFAULT_VERSION = str(os.getenv("DEFAULT_VERSION", "bsb")).strip()
        if DEFAULT_VERSION not in VERSION_SELECTION:
            logger.warning(
                f"Default version {DEFAULT_VERSION} is not in the list of available versions. Defaulting to first version in the list."
            )
            DEFAULT_VERSION = VERSION_SELECTION[0]
    except Exception as e:
        logger.error(f"Error: {e}. 'DEFAULT_VERSION' cannot be set.")
        raise ValueError(f"Error: {e}. 'DEFAULT_VERSION' cannot be set.")
    logger.info(f"Default version successfully set to {DEFAULT_VERSION}.")


def set_in_order_books():
    """
    Set the canonical list of 66 Bible books in order.

    This is a static list hardcoded in order: Old Testament (39 books) followed
    by New Testament (27 books). This list is used as the source of truth for
    book order throughout the application.

    Raises:
        None: This function always succeeds.
    """
    global IN_ORDER_BOOKS, IN_ORDER_BOOKS_INDEXED, IN_ORDER_BOOKS_INDEXED_REVERSED
    logger.info("Setting Bible books in order.")
    IN_ORDER_BOOKS = [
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
    IN_ORDER_BOOKS_INDEXED = {}
    IN_ORDER_BOOKS_INDEXED_REVERSED = {}
    for index, book in enumerate(IN_ORDER_BOOKS):
        IN_ORDER_BOOKS_INDEXED[book] = index
        IN_ORDER_BOOKS_INDEXED_REVERSED[index] = book
    logger.info("Bible books successfully set in order.")


def set_default_book():
    """
    Set the default book from the DEFAULT_BOOK env var.

    Validates that the configured default book exists in IN_ORDER_BOOKS.
    If the configured book doesn't exist, defaults to the first book (Genesis).

    Dependencies:
        IN_ORDER_BOOKS must be set first.

    Raises:
        ValueError: If dependencies are not met.
    """
    global DEFAULT_BOOK
    logger.info("Setting default book.")
    try:
        # Ensure IN_ORDER_BOOKS has been initialized
        if not IN_ORDER_BOOKS:
            logger.error("'IN_ORDER_BOOKS' is not set. Cannot set 'DEFAULT_BOOK'.")
            raise ValueError("'IN_ORDER_BOOKS' is not set. Cannot set 'DEFAULT_BOOK'.")

        # Get default book from environment or use 'Genesis' as fallback
        DEFAULT_BOOK = str(os.getenv("DEFAULT_BOOK", "Genesis")).strip()
        if DEFAULT_BOOK not in IN_ORDER_BOOKS:
            logger.warning(
                f"Default book {DEFAULT_BOOK} is not in the list of available books. Defaulting to first book in the list."
            )
            DEFAULT_BOOK = IN_ORDER_BOOKS[0]
    except Exception as e:
        logger.error(f"Error: {e}. 'DEFAULT_BOOK' cannot be set.")
        raise ValueError(f"Error: {e}. 'DEFAULT_BOOK' cannot be set.")
    logger.info(f"Default book successfully set to {DEFAULT_BOOK}.")


def set_chapter_selection():
    """
    Build a mapping of book names to chapter counts by scanning the filesystem.

    Iterates through each book in IN_ORDER_BOOKS and counts the JSON chapter files
    in the DEFAULT_VERSION directory. Only numeric filenames (e.g., "1.json", "2.json")
    are counted as valid chapters.

    Dependencies:
        BIBLE_DATA_ROOT, DEFAULT_VERSION, and IN_ORDER_BOOKS must be set first.

    Raises:
        ValueError: If dependencies are not met or files are missing.
    """
    global CHAPTER_SELECTION, CHAPTER_SELECTION_INDEXED, CHAPTER_SELECTION_INDEXED_REVERSED
    logger.info("Setting number of chapters in each book.")
    try:
        # Verify all dependencies are initialized
        if not BIBLE_VERSIONS_ROOT or not BIBLE_VERSIONS_ROOT.exists():
            logger.error("'BIBLE_VERSIONS_ROOT' is not set or does not exist. Cannot set 'CHAPTER_SELECTION'.")
            raise ValueError("'BIBLE_VERSIONS_ROOT' is not set or does not exist. Cannot set 'CHAPTER_SELECTION'.")
        if not DEFAULT_VERSION:
            logger.error("'DEFAULT_VERSION' is not set. Cannot set 'CHAPTER_SELECTION'.")
            raise ValueError("'DEFAULT_VERSION' is not set. Cannot set 'CHAPTER_SELECTION'.")
        if not IN_ORDER_BOOKS:
            logger.error("'IN_ORDER_BOOKS' is not set. Cannot set 'CHAPTER_SELECTION'.")
            raise ValueError("'IN_ORDER_BOOKS' is not set. Cannot set 'CHAPTER_SELECTION'.")

        # Verify the default version directory exists
        default_version_path = BIBLE_VERSIONS_ROOT.joinpath(DEFAULT_VERSION)
        if not default_version_path.exists():
            logger.error(
                f"Default version directory not found at {default_version_path}. 'CHAPTER_SELECTION' cannot be set."
            )
            raise ValueError(
                f"Default version directory not found at {default_version_path}. 'CHAPTER_SELECTION' cannot be set."
            )

        # Scan each book directory and count chapters
        for book_title in IN_ORDER_BOOKS:
            book_path = BIBLE_VERSIONS_ROOT.joinpath(DEFAULT_VERSION, book_title)
            if book_path.exists() and book_path.is_dir():
                # Count JSON files with numeric names (chapters)
                json_files = [file for file in book_path.iterdir() if file.suffix == ".json" and file.stem.isdigit()]
                CHAPTER_SELECTION[book_title] = len(json_files)
            else:
                logger.error(f"Book directory not found at {book_path}. 'CHAPTER_SELECTION' cannot be set.")
                raise ValueError(f"Book directory not found at {book_path}. 'CHAPTER_SELECTION' cannot be set.")

        # Index every chapter in reading order: (book, chapter) -> index, counting from 0 across all books.
        CHAPTER_SELECTION_INDEXED = {}
        CHAPTER_SELECTION_INDEXED_REVERSED = {}
        index = 0
        for book in IN_ORDER_BOOKS:
            for chapter in range(1, CHAPTER_SELECTION[book] + 1):
                CHAPTER_SELECTION_INDEXED[(book, chapter)] = index
                CHAPTER_SELECTION_INDEXED_REVERSED[index] = (book, chapter)
                index += 1
    except ValueError:
        raise
    except Exception as e:
        logger.error(f"Error: {e}. 'CHAPTER_SELECTION' cannot be set.")
        raise ValueError(f"Error: {e}. 'CHAPTER_SELECTION' cannot be set.")
    logger.info("Number of chapters in each book successfully set.")


def set_default_chapter():
    """
    Set the default chapter from the DEFAULT_CHAPTER env var.

    Validates that the configured default chapter is within the valid chapter range
    for DEFAULT_BOOK. If the configured chapter is invalid, an error is raised
    (no automatic fallback for chapter).

    Dependencies:
        CHAPTER_SELECTION and DEFAULT_BOOK must be set first.

    Raises:
        ValueError: If dependencies are not met or chapter is out of range.
    """
    global DEFAULT_CHAPTER
    logger.info("Setting default chapter.")
    try:
        # Ensure dependencies have been initialized
        if not CHAPTER_SELECTION:
            logger.error("'CHAPTER_SELECTION' is not set. Cannot set 'DEFAULT_CHAPTER'.")
            raise ValueError("'CHAPTER_SELECTION' is not set. Cannot set 'DEFAULT_CHAPTER'.")
        if not DEFAULT_BOOK:
            logger.error("'DEFAULT_BOOK' is not set. Cannot set 'DEFAULT_CHAPTER'.")
            raise ValueError("'DEFAULT_BOOK' is not set. Cannot set 'DEFAULT_CHAPTER'.")

        # Get default chapter from environment or use 1 as fallback
        DEFAULT_CHAPTER = int(str(os.getenv("DEFAULT_CHAPTER", "1")).strip())
        if DEFAULT_BOOK not in CHAPTER_SELECTION:
            logger.error(
                f"'DEFAULT_BOOK' {DEFAULT_BOOK} is not in the list of available books. 'DEFAULT_CHAPTER' cannot be set."
            )
            raise ValueError(
                f"'DEFAULT_BOOK' {DEFAULT_BOOK} is not in the list of available books. 'DEFAULT_CHAPTER' cannot be set."
            )
        if DEFAULT_CHAPTER not in range(1, CHAPTER_SELECTION[DEFAULT_BOOK] + 1):
            logger.error(
                f"'DEFAULT_CHAPTER' {DEFAULT_CHAPTER} is not in the range of chapters for {DEFAULT_BOOK}. 'DEFAULT_CHAPTER' cannot be set."
            )
            raise ValueError(
                f"'DEFAULT_CHAPTER' {DEFAULT_CHAPTER} is not in the range of chapters for {DEFAULT_BOOK}. 'DEFAULT_CHAPTER' cannot be set."
            )
    except Exception as e:
        logger.error(f"Error: {e}. 'DEFAULT_CHAPTER' cannot be set.")
        raise ValueError(f"Error: {e}. 'DEFAULT_CHAPTER' cannot be set.")
    logger.info(f"Default chapter successfully set to {DEFAULT_CHAPTER} for {DEFAULT_BOOK}.")


def set_all_verses():
    """
    Load all Bible verses from JSON files into memory.

    Builds a nested dictionary structure: ALL_VERSES[version][book][chapter][verse_number] = verse_text
    For each chapter file, numeric keys are formatted as verse numbers ("1) verse_text"),
    while non-numeric keys (headers) are wrapped in HTML span tags.

    Also builds ALL_VERSES_INDEXED[version][(book, chapter, verse_number)] = index, where index is the verse's
    position in reading order for that version.

    Dependencies:
        BIBLE_DATA_ROOT, VERSION_SELECTION, IN_ORDER_BOOKS, and CHAPTER_SELECTION must be set first.

    Raises:
        ValueError: If dependencies are not met or files are missing.
    """
    global ALL_VERSES, ALL_VERSES_INDEXED, ALL_VERSES_INDEXED_REVERSED
    logger.info("Setting verses for each version, book, and chapter.")
    try:
        # Verify all dependencies are initialized
        if not BIBLE_VERSIONS_ROOT or not BIBLE_VERSIONS_ROOT.exists():
            logger.error("'BIBLE_VERSIONS_ROOT' is not set or does not exist. Cannot set 'ALL_VERSES'.")
            raise ValueError("'BIBLE_VERSIONS_ROOT' is not set or does not exist. Cannot set 'ALL_VERSES'.")
        if not VERSION_SELECTION:
            logger.error("'VERSION_SELECTION' is not set. Cannot set 'ALL_VERSES'.")
            raise ValueError("'VERSION_SELECTION' is not set. Cannot set 'ALL_VERSES'.")
        if not IN_ORDER_BOOKS:
            logger.error("'IN_ORDER_BOOKS' is not set. Cannot set 'ALL_VERSES'.")
            raise ValueError("'IN_ORDER_BOOKS' is not set. Cannot set 'ALL_VERSES'.")
        if not CHAPTER_SELECTION:
            logger.error("'CHAPTER_SELECTION' is not set. Cannot set 'ALL_VERSES'.")
            raise ValueError("'CHAPTER_SELECTION' is not set. Cannot set 'ALL_VERSES'.")

        # Load verses for each version, book, and chapter
        for version in VERSION_SELECTION:
            version = version.lower()
            ALL_VERSES[version] = {}
            for book in IN_ORDER_BOOKS:
                ALL_VERSES[version][book] = {}
                for chapter in range(1, CHAPTER_SELECTION[book] + 1):
                    ALL_VERSES[version][book][chapter] = {}
                    file_path = BIBLE_VERSIONS_ROOT.joinpath(version, book, f"{chapter}.json")
                    if file_path.exists():
                        with file_path.open("r", encoding="utf-8") as file:
                            json_data = json.load(file)
                            for verse_number, verse_text in json_data.items():
                                try:
                                    # Numeric keys are verse numbers; format as "1) verse_text"
                                    ALL_VERSES[version][book][chapter][verse_number] = (
                                        f"{int(verse_number)}) {verse_text}"
                                    )
                                except Exception:
                                    # Non-numeric keys (e.g., header_1, header_2) are section headers
                                    ALL_VERSES[version][book][chapter][verse_number] = (
                                        f'<span class="header">{verse_text}</span>'
                                    )
                    else:
                        logger.error(
                            f"File not found at {file_path}. 'ALL_VERSES' cannot be set for {book} {chapter} in the {version} version."
                        )
                        raise ValueError(
                            f"File not found at {file_path}. 'ALL_VERSES' cannot be set for {book} {chapter} in the {version} version."
                        )

            # Index every verse this version has in reading order: (book, chapter, verse_number) -> index.
            # Indexes start at 0 for each version, since versions can omit different verses.
            ALL_VERSES_INDEXED[version] = {}
            ALL_VERSES_INDEXED_REVERSED[version] = {}
            index = 0
            for book in IN_ORDER_BOOKS:
                for chapter in range(1, CHAPTER_SELECTION[book] + 1):
                    for verse_number in sorted(int(key) for key in ALL_VERSES[version][book][chapter] if key.isdigit()):
                        ALL_VERSES_INDEXED[version][(book, chapter, verse_number)] = index
                        ALL_VERSES_INDEXED_REVERSED[version][index] = (book, chapter, verse_number)
                        index += 1
    except ValueError:
        raise
    except Exception as e:
        logger.error(f"Error: {e}. 'ALL_VERSES' cannot be set.")
        raise ValueError(f"Error: {e}. 'ALL_VERSES' cannot be set.")
    logger.info("Verses for each version, book, and chapter successfully set.")


def set_cross_references():
    """
    Load all cross-references from JSON files into memory.

    Builds a nested dictionary structure: CROSS_REFERENCES[book][chapter][verse_number] = list of cross-references.
    Cross-references are the same for every Bible version (only the translations differ), so they are stored
    once, read from {CROSS_REFERENCES_ROOT}/{book}/{chapter}.json. Chapters with no cross-references have no file
    and are loaded as an empty dict.

    Dependencies:
        CROSS_REFERENCES_ROOT, IN_ORDER_BOOKS, and CHAPTER_SELECTION must be set first.

    Raises:
        ValueError: If dependencies are not met or a file cannot be read.
    """
    global CROSS_REFERENCES
    logger.info("Setting cross-references for each book and chapter.")
    try:
        # Verify all dependencies are initialized
        if not CROSS_REFERENCES_ROOT or not CROSS_REFERENCES_ROOT.exists():
            logger.error("'CROSS_REFERENCES_ROOT' is not set or does not exist. Cannot set 'CROSS_REFERENCES'.")
            raise ValueError("'CROSS_REFERENCES_ROOT' is not set or does not exist. Cannot set 'CROSS_REFERENCES'.")
        if not IN_ORDER_BOOKS:
            logger.error("'IN_ORDER_BOOKS' is not set. Cannot set 'CROSS_REFERENCES'.")
            raise ValueError("'IN_ORDER_BOOKS' is not set. Cannot set 'CROSS_REFERENCES'.")
        if not CHAPTER_SELECTION:
            logger.error("'CHAPTER_SELECTION' is not set. Cannot set 'CROSS_REFERENCES'.")
            raise ValueError("'CHAPTER_SELECTION' is not set. Cannot set 'CROSS_REFERENCES'.")

        # Load the shared data once: shared[book][chapter][verse_number] = list of cross-references
        shared_cross_references = {}
        for book in IN_ORDER_BOOKS:
            shared_cross_references[book] = {}
            for chapter in range(1, CHAPTER_SELECTION[book] + 1):
                file_path = CROSS_REFERENCES_ROOT.joinpath(book, f"{chapter}.json")
                if file_path.exists():
                    with file_path.open("r", encoding="utf-8") as file:
                        shared_cross_references[book][chapter] = json.load(file)
                else:
                    # Not every chapter has cross-references, so a missing file is not an error.
                    shared_cross_references[book][chapter] = {}

        # Cross-references are shared by all versions (only the translations differ), so store them once.
        CROSS_REFERENCES = shared_cross_references
    except ValueError:
        raise
    except Exception as e:
        logger.error(f"Error: {e}. 'CROSS_REFERENCES' cannot be set.")
        raise ValueError(f"Error: {e}. 'CROSS_REFERENCES' cannot be set.")
    logger.info("Cross-references for each book and chapter successfully set.")


def check_globals():
    """
    Verify all global variables have been properly initialized.

    Checks that all 9 critical globals are set:
    BIBLE_DATA_ROOT, VERSION_SELECTION, DEFAULT_VERSION, IN_ORDER_BOOKS,
    DEFAULT_BOOK, CHAPTER_SELECTION, DEFAULT_CHAPTER, and ALL_VERSES.

    Raises:
        ValueError: If any global is not initialized or is invalid.
    """
    logger.info("Checking if the globals are set.")
    try:
        # Verify each global variable
        if not BIBLE_DATA_ROOT or not BIBLE_DATA_ROOT.exists():
            logger.error("'BIBLE_DATA_ROOT' is not set or does not exist. Cannot verify globals.")
            raise ValueError("'BIBLE_DATA_ROOT' is not set or does not exist. Cannot verify globals.")
        if not VERSION_SELECTION:
            logger.error("'VERSION_SELECTION' is not set. Cannot verify globals.")
            raise ValueError("'VERSION_SELECTION' is not set. Cannot verify globals.")
        if not DEFAULT_VERSION:
            logger.error("'DEFAULT_VERSION' is not set. Cannot verify globals.")
            raise ValueError("'DEFAULT_VERSION' is not set. Cannot verify globals.")
        if not IN_ORDER_BOOKS:
            logger.error("'IN_ORDER_BOOKS' is not set. Cannot verify globals.")
            raise ValueError("'IN_ORDER_BOOKS' is not set. Cannot verify globals.")
        if not DEFAULT_BOOK:
            logger.error("'DEFAULT_BOOK' is not set. Cannot verify globals.")
            raise ValueError("'DEFAULT_BOOK' is not set. Cannot verify globals.")
        if not CHAPTER_SELECTION:
            logger.error("'CHAPTER_SELECTION' is not set. Cannot verify globals.")
            raise ValueError("'CHAPTER_SELECTION' is not set. Cannot verify globals.")
        if DEFAULT_CHAPTER == "":
            logger.error("'DEFAULT_CHAPTER' is not set. Cannot verify globals.")
            raise ValueError("'DEFAULT_CHAPTER' is not set. Cannot verify globals.")
        if not ALL_VERSES:
            logger.error("'ALL_VERSES' is not set. Cannot verify globals.")
            raise ValueError("'ALL_VERSES' is not set. Cannot verify globals.")
        if not CROSS_REFERENCES:
            logger.error("'CROSS_REFERENCES' is not set. Cannot verify globals.")
            raise ValueError("'CROSS_REFERENCES' is not set. Cannot verify globals.")
        logger.info("All globals successfully verified.")
    except ValueError:
        raise
    except Exception as e:
        logger.error(f"Error: {e}. Globals cannot be verified.")
        raise ValueError(f"Error: {e}. Globals cannot be verified.")
