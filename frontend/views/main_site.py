import asyncio
import logging
import os
from collections import defaultdict

from backend.models.drawing import Drawing
from backend.models.note import Note
from fAIth.bible_globals import (
    ALL_VERSES,
    BIBLE_VERSIONS_ROOT,
    CHAPTER_SELECTION,
    DEFAULT_BOOK,
    DEFAULT_CHAPTER,
    DEFAULT_VERSION,
    IN_ORDER_BOOKS,
    VERSION_SELECTION,
)
from fAIth.function_globals import derive_boolean_from_string
from fAIth.settings import WORDNET_ENABLED
from frontend.utils.highlight import apply_highlights
from frontend.utils.render import async_redirect, async_render

# Set up logging
logger = logging.getLogger(__name__)

# Frontend global variables
SEARXNG_ENABLED = derive_boolean_from_string(os.getenv("SEARXNG_ENABLED", "False"))

CONTROL_VARIABLES = {
    "SEARXNG_ENABLED": SEARXNG_ENABLED,
    "WORDNET_ENABLED": WORDNET_ENABLED,
}


async def full_view(request, book, chapter, version):
    """
    Render the full Bible view for the given book, chapter, and version.

    Parameters:
        request: The HTTP request object.
        book (str): The name of the Bible book.
        chapter (int): The chapter number.
        version (str): The Bible version (e.g., 'kjv', 'niv').

    Returns:
        HttpResponse: Rendered HTML response with Bible verses and navigation context.
    """
    # Try to get the verses for the book and chapter
    try:
        # Validate book
        if book is None or book not in IN_ORDER_BOOKS or book not in CHAPTER_SELECTION:
            logger.warning(f"Invalid book: {book}. Redirecting to default.")
            # Return a redirect to the default book, chapter, and version
            return await async_redirect("full_view", args=[DEFAULT_BOOK, DEFAULT_CHAPTER, DEFAULT_VERSION])

        # Validate chapter
        try:
            chapter = int(chapter)
            if chapter < 1 or chapter > CHAPTER_SELECTION[book]:
                logger.warning(f"Invalid chapter: {chapter} in book: {book}. Redirecting to first chapter.")
                # Return a redirect to the full view with the given book, chapter 1, and default version
                return await async_redirect("full_view", args=[book, 1, DEFAULT_VERSION])
        except ValueError, TypeError:
            logger.warning(
                f"Invalid chapter format: {chapter} in book: {book}. Expected integer. Redirecting to first chapter."
            )
            # Return a redirect to the full view with the given book, chapter 1, and default version
            return await async_redirect("full_view", args=[book, 1, DEFAULT_VERSION])

        # Validate version
        processed_version = version.lower()
        if processed_version is None or processed_version not in VERSION_SELECTION:
            logger.warning(f"Invalid version: {processed_version}. Redirecting to default.")
            # Return a redirect to the full view with the given book, chapter, and default version
            return await async_redirect("full_view", args=[book, chapter, DEFAULT_VERSION])

        # Get the file path
        file_path = BIBLE_VERSIONS_ROOT.joinpath(processed_version, book, f"{chapter}.json")

        # Check if the file exists
        file_exists = await asyncio.to_thread(file_path.exists)
        if not file_exists:
            logger.error(f"Error: Bible data file not found at {file_path}")
            # Return a redirect to the default book, chapter, and version
            return await async_redirect("full_view", args=[DEFAULT_BOOK, DEFAULT_CHAPTER, DEFAULT_VERSION])

        # Get the verses for the book and chapter
        verses = ALL_VERSES[processed_version][book][chapter]

        # Get previous chapter and book
        if chapter - 1 <= 0 and book == IN_ORDER_BOOKS[0]:
            # Wrap around to end of Bible
            previous_book = IN_ORDER_BOOKS[-1]
            previous_chapter = CHAPTER_SELECTION[previous_book]
        elif chapter - 1 <= 0:
            # Move to last chapter of previous book
            previous_book = IN_ORDER_BOOKS[IN_ORDER_BOOKS.index(book) - 1]
            previous_chapter = CHAPTER_SELECTION[previous_book]
        else:
            # Previous chapter in same book
            previous_book = book
            previous_chapter = chapter - 1

        # Get next chapter and book
        if chapter + 1 > CHAPTER_SELECTION[book] and book == IN_ORDER_BOOKS[-1]:
            # Wrap around to start of Bible
            next_book = IN_ORDER_BOOKS[0]
            next_chapter = 1
        elif chapter + 1 > CHAPTER_SELECTION[book]:
            # Move to first chapter of next book
            next_book = IN_ORDER_BOOKS[IN_ORDER_BOOKS.index(book) + 1]
            next_chapter = 1
        else:
            # Next chapter in same book
            next_book = book
            next_chapter = chapter + 1

        # Load the signed-in user's notes for this version, book, and chapter
        user = await request.auser()
        notes = []
        if user.is_authenticated:
            notes = [
                note
                async for note in Note.objects.filter(
                    user=user,
                    collection_name=processed_version,
                    book=book,
                    chapter=chapter,
                )
            ]
            # Sort in Python by verse numbers, element by element
            notes.sort(key=lambda note: note.verses_numbers)

        # Group each note's highlights by verse, then wrap them in <mark>. This builds a new dict,
        # so the shared ALL_VERSES cache is never changed and other users never see these highlights.
        highlights_by_verse = defaultdict(list)
        # Oldest first, so a newer highlight on top of an older one is the one shown
        for note in sorted(notes, key=lambda note: note.created_at):
            if note.highlight_coordinates and note.highlight_color:
                for verse_number, offsets in note.highlight_coordinates.items():
                    highlights_by_verse[verse_number].append(
                        (offsets["beginning"], offsets["end"], note.highlight_color)
                    )
        # Only verses with highlights are changed. With no highlights, the shared dict is used as-is.
        if highlights_by_verse:
            verses = dict(verses)
            for verse_number, highlights in highlights_by_verse.items():
                if verse_number in verses:
                    verses[verse_number] = apply_highlights(verses[verse_number], highlights)

        # Load the signed-in user's drawing for this version, book, and chapter
        user = await request.auser()
        drawing = None
        if user.is_authenticated:
            drawing = await Drawing.objects.filter(
                user=user,
                collection_name=processed_version,
                book=book,
                chapter=chapter,
            ).afirst()

        # Pass the context to the template
        context = {
            # Current book, chapter, and version information
            "book": book,
            "chapter": chapter,
            "version": processed_version,
            "verses": verses,
            "current_book_chapters": range(1, CHAPTER_SELECTION[book] + 1),
            # Previous and next book and chapter information
            "previous_book": previous_book,
            "previous_chapter": previous_chapter,
            "next_book": next_book,
            "next_chapter": next_chapter,
            # All books, chapters, and versions information
            "in_order": IN_ORDER_BOOKS,
            "chapter_selection": CHAPTER_SELECTION,
            "version_selection": VERSION_SELECTION,
            # Current URL for navigation state
            "current_url": request.path_info,
            # Control variables
            "control_variables": CONTROL_VARIABLES,
            # The signed-in user's notes for this chapter, rendered by notes.html
            "notes": notes,
            # The signed-in user's drawings for this chapter, rendered by Konva
            "drawing": drawing,
        }

        # Render the full view with the given context
        return await async_render(request, "index.html", context, 200)

    except Exception as e:
        logger.error(f"Unexpected error in full_view for {book} {chapter} ({processed_version}): {e}")
        # Return a redirect to the default book, chapter, and version
        return await async_redirect("full_view", args=[DEFAULT_BOOK, DEFAULT_CHAPTER, DEFAULT_VERSION])


async def book_chapter_view(request, book, chapter):
    """
    Redirect to the full view for the given book and chapter.

    Parameters:
        request: The HTTP request object.
        book (str): The name of the Bible book.
        chapter (int): The chapter number.

    Returns:
        HttpResponseRedirect: Redirect to full_view with default version.
    """
    try:
        # Validate book exists before redirecting
        if book not in IN_ORDER_BOOKS:
            logger.warning(f"Invalid book in book_chapter_view: {book}")
            # Return a redirect to the default book, chapter, and version
            return await async_redirect("full_view", args=[DEFAULT_BOOK, DEFAULT_CHAPTER, DEFAULT_VERSION])

        # Validate chapter format
        try:
            chapter = int(chapter)
            if chapter < 1 or chapter > CHAPTER_SELECTION[book]:
                logger.warning(f"Invalid chapter: {chapter} in book: {book}. Redirecting to first chapter.")
                # Return a redirect to the full view with the given book, chapter 1, and default version
                return await async_redirect("full_view", args=[book, 1, DEFAULT_VERSION])
        except ValueError, TypeError:
            logger.warning(
                f"Invalid chapter format: {chapter} in book: {book}. Expected integer. Redirecting to first chapter."
            )
            # Return a redirect to the full view with the given book, chapter 1, and default version
            return await async_redirect("full_view", args=[book, 1, DEFAULT_VERSION])

        # Return a redirect to the full view with the given book, chapter, and default version
        return await async_redirect("full_view", args=[book, chapter, DEFAULT_VERSION])
    except Exception as e:
        logger.warning(f"Unexpected error in book_chapter_view for {book} {chapter}: {e}")
        # Return a redirect to the default book, chapter, and version
        return await async_redirect("full_view", args=[DEFAULT_BOOK, DEFAULT_CHAPTER, DEFAULT_VERSION])


async def book_view(request, book):
    """
    Redirect to the full view for the given book at chapter 1.

    Parameters:
        request: The HTTP request object.
        book (str): The name of the Bible book.

    Returns:
        HttpResponseRedirect: Redirect to full_view with chapter 1 and default version.
    """
    try:
        # Validate book exists before redirecting
        if book not in IN_ORDER_BOOKS:
            logger.warning(f"Invalid book in book_view: {book}")
            # Return a redirect to the default book, chapter, and version
            return await async_redirect("full_view", args=[DEFAULT_BOOK, DEFAULT_CHAPTER, DEFAULT_VERSION])

        # Return a redirect to the full view with the given book, chapter 1, and default version
        return await async_redirect("full_view", args=[book, 1, DEFAULT_VERSION])
    except Exception as e:
        logger.error(f"Unexpected error in book_view for {book}: {e}")
        # Return a redirect to the default book, chapter, and version
        return await async_redirect("full_view", args=[DEFAULT_BOOK, DEFAULT_CHAPTER, DEFAULT_VERSION])


async def default_view(request):
    """
    Redirect to the default Bible view.

    Parameters:
        request: The HTTP request object.

    Returns:
        HttpResponseRedirect: Redirect to full_view with default book, chapter, and version.
    """
    # Return a redirect to the default book, chapter, and version
    return await async_redirect("full_view", args=[DEFAULT_BOOK, DEFAULT_CHAPTER, DEFAULT_VERSION])
