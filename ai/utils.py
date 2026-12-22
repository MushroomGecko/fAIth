import asyncio
import json
import logging
import re
from pathlib import Path
from typing import Any

import httpx
import markdown
import wn
from django.conf import settings
from django.http import HttpRequest

from fAIth.bible_globals import (
    ALL_VERSES,
    ALL_VERSES_INDEXED,
    ALL_VERSES_INDEXED_REVERSED,
    BIBLE_VERSIONS_ROOT,
    CROSS_REFERENCES,
)

# Set up logging
logger = logging.getLogger(__name__)

# The maximum number of cross-references to return for each verse, from MAX_CROSS_REFERENCES in settings.py.
MAX_CROSS_REFERENCES = settings.MAX_CROSS_REFERENCES
# The minimum score (votes) a cross-reference must have to be returned, from MIN_CROSS_REFERENCE_VOTES in settings.py.
MIN_CROSS_REFERENCE_VOTES = settings.MIN_CROSS_REFERENCE_VOTES


async def async_read_file(file_path: str | Path, encoding: str = "utf-8") -> str | None:
    """
    Asynchronously read a file without blocking the event loop.

    Parameters:
        file_path (str | Path): Path to the file to read.
        encoding (str): File encoding (default: 'utf-8').

    Returns:
        str | None: File contents, or None if an error occurs.
    """
    try:

        def read_sync():
            with Path(file_path).open("r", encoding=encoding) as file:
                return file.read()

        return await asyncio.to_thread(read_sync)
    except Exception as e:
        logger.error(f"Error reading file {file_path}: {e}")
        return None


async def ripgrep_bible(query: str, collection_name: str) -> list[dict[str, Any]]:
    """
    Search the Bible using ripgrep.

    Parameters:
        query (str): The search query.
        collection_name (str): The name of the collection to search.

    Returns:
        list[dict[str, Any]]: Ripgrep's matching output, or an empty list if no matches/error.
    """
    try:
        # Restrict the search to the selected Bible translation directory.
        search_path = BIBLE_VERSIONS_ROOT / collection_name

        # Run ripgrep asynchronously so the search does not block the event loop.
        process = await asyncio.create_subprocess_exec(
            "rg",
            "--no-heading",
            "--line-number",
            "--smart-case",
            "--fixed-strings",
            "--json",
            "--",
            query,
            str(search_path),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        # Wait for ripgrep to finish and collect both output streams.
        stdout, stderr = await process.communicate()

        # ripgrep returns 1 when no matches are found and 2 for an error.
        if process.returncode not in (0, 1):
            logger.error("ripgrep failed: %s", stderr.decode().strip())
            return []

        # Each line in ripgrep's JSON output represents an event or a match.
        response = stdout.decode().splitlines()
        results = []
        for line in response:
            record = json.loads(line)

            # Ignore summaries and other non-match events from ripgrep.
            if record.get("type") != "match":
                continue

            data = record["data"]
            path = Path(data["path"]["text"])
            content = data["lines"]["text"].strip().rstrip(",")

            # Convert: '"15": "Verse text"' into a one-item dictionary
            verse_data = json.loads("{" + content + "}")
            verse_number, verse_text = next(iter(verse_data.items()))

            # Skip non-verse JSON entries, such as chapter headings.
            try:
                results.append(
                    {
                        "book": path.parent.name,
                        "chapter": int(path.stem),
                        "verse_number": int(verse_number),
                        "verse_text": verse_text,
                    }
                )
            except ValueError:
                continue

        return results
    except Exception as e:
        logger.error(f"Error searching Bible: {e}")
        return []


async def get_verse_numbers(verses_text: str) -> list[int]:
    """
    Extract leading verse numbers (e.g. "1) ...") from verses text.

    Parameters:
        verses_text (str): Newline-separated verse lines from the selection.

    Returns:
        list[int]: The verse numbers found at the start of matching lines.
    """
    return [int(match.group(1)) for line in verses_text.splitlines() if (match := re.match(r"^\s*(\d+)\)", line))]


async def extract_verses_range(
    version: str,
    starting_verse: dict[str, Any],
    ending_verse: dict[str, Any],
) -> list[dict[str, Any]]:
    """
    Extract all verses from a starting verse through an ending verse, inclusive.

    If the ending verse comes before the starting verse, the range wraps past Revelation back to Genesis.

    Parameters:
        version (str): The Bible version to read from (case-insensitive).
        starting_verse (dict[str, Any]): The address of the first verse, with keys "book", "chapter", and "verse_number".
        ending_verse (dict[str, Any]): The address of the last verse, with keys "book", "chapter", and "verse_number".

    Returns:
        list[dict[str, Any]]: One dict per verse with keys "version", "book", "chapter", "verse_number", and "verse_text".
            Empty if the version is unknown or either endpoint verse does not exist in that version.
    """
    # Normalize the version name so it matches the keys in ALL_VERSES_INDEXED.
    version = version.lower()
    if version not in ALL_VERSES_INDEXED:
        logger.warning(f"Unknown Bible version: {version}.")
        return []

    # Each version has its own verse index, because some versions omit verses.
    version_index = ALL_VERSES_INDEXED[version]

    # Build the (book, chapter, verse_number) keys for both endpoints. Chapter and verse number are cast to int in case they arrive as strings.
    starting_key = (starting_verse["book"], int(starting_verse["chapter"]), int(starting_verse["verse_number"]))
    ending_key = (ending_verse["book"], int(ending_verse["chapter"]), int(ending_verse["verse_number"]))

    # Both endpoints must exist in this version. Otherwise there is no valid range to return.
    if starting_key not in version_index or ending_key not in version_index:
        logger.warning(f"Verse range {starting_key} to {ending_key} includes a verse that does not exist in {version}.")
        return []

    # Look up each endpoint's position in the verse order for this version.
    starting_index = version_index[starting_key]
    ending_index = version_index[ending_key]
    total_verses = len(version_index)

    # Number of steps from the starting index to the ending index. The modulo wraps past the last verse back to 0.
    steps = (ending_index - starting_index) % total_verses
    verses = []

    # Walk forward from the starting index, one verse at a time, through the ending index.
    for offset in range(steps + 1):
        # Convert the current position back to (book, chapter, verse_number). The modulo wraps past Revelation to Genesis.
        book, chapter, verse_number = ALL_VERSES_INDEXED_REVERSED[version][(starting_index + offset) % total_verses]
        verses.append(
            {
                "version": version,
                "book": book,
                "chapter": chapter,
                "verse_number": verse_number,
                "verse_text": ALL_VERSES[version][book][chapter][str(verse_number)],
            }
        )
    return verses


async def cross_reference_query(
    version: str,
    book: str,
    chapter: int,
    verse_number: int,
) -> dict[str, Any]:
    """
    Search the cross-references for a book, chapter, and verse number.

    Parameters:
        version (str): The Bible version to read verse text from (case-insensitive).
        book (str): The book of the verse to look up.
        chapter (int): The chapter of the verse to look up.
        verse_number (int): The verse number to look up.

    Returns:
        dict[str, Any]: A dict with keys "book", "chapter", "verse_number", and "cross_references".
            "cross_references" maps each cross-reference's name (e.g. "John 3:16" or
            "Genesis 1:1 to Genesis 1:3") to a list of verse dicts with keys "version", "book", "chapter",
            "verse_number", and "verse_text" (a single-element list for a single verse, or multiple dicts from
            extract_verses_range() for a range). Empty dict if the version is unknown or the verse has no
            cross-references.
    """
    # Normalize the version name so it matches the keys in ALL_VERSES_INDEXED.
    version = version.lower()
    if version not in ALL_VERSES_INDEXED:
        logger.warning(f"Unknown Bible version: {version}.")
        return {}

    # CROSS_REFERENCES verse keys are strings, matching the JSON files. Return early if the verse has no entry.
    if book not in CROSS_REFERENCES or chapter not in CROSS_REFERENCES[book]:
        return {}
    if str(verse_number) not in CROSS_REFERENCES[book][chapter]:
        return {}

    # Keep only cross-references meeting the minimum vote score, then cap the count so one verse cannot return an unbounded amount of text.
    cross_references = [
        cross_reference
        for cross_reference in CROSS_REFERENCES[book][chapter][str(verse_number)]
        if int(cross_reference.get("votes", 0)) >= MIN_CROSS_REFERENCE_VOTES
    ]
    if len(cross_references) > MAX_CROSS_REFERENCES:
        cross_references = cross_references[:MAX_CROSS_REFERENCES]

    # Used below to check whether each cross-referenced verse exists in this version.
    version_index = ALL_VERSES_INDEXED[version]
    cross_references_dict = {"book": book, "chapter": chapter, "verse_number": verse_number, "cross_references": {}}
    for cross_reference in cross_references:
        # Each entry's to_verses is either one verse or a two-verse range. Skip entries with no target.
        to_verses = cross_reference["to_verses"]
        if not to_verses:
            continue

        if len(to_verses) == 1:
            # A single verse. Skip it if this version does not have it.
            # The JSON stores each verse address as book, chapter, and verse_number.
            verse = to_verses[0]
            verse_key = (verse["book"], verse["chapter"], verse["verse_number"])
            if verse_key not in version_index:
                logger.warning(f"Verse {verse_key} does not exist in {version}.")
                continue

            verse_name = f"{verse['book']} {verse['chapter']}:{verse['verse_number']}"
            cross_references_dict["cross_references"][verse_name] = [
                {
                    "version": version,
                    "book": verse["book"],
                    "chapter": verse["chapter"],
                    "verse_number": verse["verse_number"],
                    "verse_text": ALL_VERSES[version][verse["book"]][verse["chapter"]][str(verse["verse_number"])],
                }
            ]
        else:
            # A range of two verses. Unpack the start and end. Skip it if either end is missing from this version.
            first_verse, last_verse = to_verses
            first_key = (first_verse["book"], first_verse["chapter"], first_verse["verse_number"])
            last_key = (last_verse["book"], last_verse["chapter"], last_verse["verse_number"])
            if first_key not in version_index:
                logger.warning(f"Verse {first_key} does not exist in {version}.")
                continue
            if last_key not in version_index:
                logger.warning(f"Verse {last_key} does not exist in {version}.")
                continue

            first_name = f"{first_verse['book']} {first_verse['chapter']}:{first_verse['verse_number']}"
            last_name = f"{last_verse['book']} {last_verse['chapter']}:{last_verse['verse_number']}"
            # Expand the range into its verses. extract_verses_range() handles wrapping past Revelation.
            cross_references_dict["cross_references"][f"{first_name} to {last_name}"] = await extract_verses_range(
                version,
                first_verse,
                last_verse,
            )

    return cross_references_dict


async def cross_references_query(
    version: str,
    starting_verse: dict[str, Any],
    ending_verse: dict[str, Any],
) -> list[dict[str, Any]]:
    """
    Search the cross-references for all verses from a starting verse through an ending verse, inclusive.

    If the ending verse comes before the starting verse, the range wraps past Revelation back to Genesis.

    Parameters:
        version (str): The Bible version to read verse text from (case-insensitive).
        starting_verse (dict[str, Any]): The address of the first verse, with keys "book", "chapter", and "verse_number".
        ending_verse (dict[str, Any]): The address of the last verse, with keys "book", "chapter", and "verse_number".

    Returns:
        list[dict[str, Any]]: One dict per verse in the range that has cross-references, each returned by
            cross_reference_query() with keys "book", "chapter", "verse_number", and "cross_references".
            Empty if the version is unknown, either endpoint verse does not exist in that version, or none
            of the verses have cross-references.
    """
    # Expand the requested range into individual verses. extract_verses_range() validates the version and endpoints
    # and handles wrapping past Revelation back to Genesis.
    verses = await extract_verses_range(version, starting_verse, ending_verse)
    if not verses:
        return []

    cross_references_list: list[dict[str, Any]] = []
    for verse in verses:
        verse_cross_references = await cross_reference_query(
            version,
            verse["book"],
            verse["chapter"],
            verse["verse_number"],
        )
        if verse_cross_references and verse_cross_references["cross_references"]:
            cross_references_list.append(verse_cross_references)

    return cross_references_list


async def stringify_cross_reference_results(cross_references: dict[str, Any] | list[dict[str, Any]]) -> str:
    """
    Format cross-reference query results into a human-readable string.

    Accepts either a single dict from cross_reference_query() or a list of dicts from
    cross_references_query(). Each entry is formatted with its source verse heading,
    followed by each reference label and its verse text(s).

    Parameters:
        cross_references (dict[str, Any] | list[dict[str, Any]]): A single cross-reference
            result dict or a list of them, each containing "book", "chapter", "verse_number",
            and "cross_references".

    Returns:
        str: Formatted cross-references string, or "No cross-references found" if invalid or empty.
    """
    if isinstance(cross_references, dict):
        entries = [cross_references]
    elif isinstance(cross_references, list):
        entries = cross_references
    else:
        logger.error(f"Invalid cross-reference results: {cross_references}")
        return "No cross-references found"

    try:
        blocks = []
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            refs = entry.get("cross_references", {})
            if not refs:
                continue

            book = entry.get("book", "")
            chapter = entry.get("chapter", "")
            verse_number = entry.get("verse_number", "")
            sections = [f"### Cross-references for {book} {chapter}:{verse_number}"]

            for reference_name, reference_verses in refs.items():
                verse_lines = [
                    f"{reference_verse.get('verse_text', '')} "
                    f"({reference_verse.get('book', '')} {reference_verse.get('chapter', '')}:{reference_verse.get('verse_number', '')} {reference_verse.get('version', '')})"
                    for reference_verse in reference_verses
                ]
                sections.append(f"#### {reference_name}\n\n" + "\n".join(verse_lines))

            blocks.append("\n\n".join(sections))

        return "\n\n".join(blocks) if blocks else "No cross-references found"
    except Exception as e:
        logger.error(f"Error stringifying cross-reference results: {e}")
        return "No cross-references found"


async def definition_query(word: str, request: HttpRequest) -> str:
    """
    Search WordNet for synsets defining a word.

    Parameters:
        word (str): The word to search for.
        request (HttpRequest): The HTTP request object.
    Returns:
        str: Formatted definitions and related synset words.
    """

    # Get the Wordnet object from the request state.
    wordnet_obj = request.state["wordnet_obj"]
    if not wordnet_obj:
        logger.warning("Wordnet object not initialized: WORDNET_ENABLED is False")
        return ""

    def format_all_definitions(word: str, wordnet_obj: wn.Wordnet) -> str:
        """
        Look up and format all WordNet definitions for a word.

        Parameters:
            word (str): The word to search for.

        Returns:
            str: Formatted definitions and related synset words.
        """

        def format_output(word: str, synset: wn.Synset) -> str:
            """
            Format the definition and relationships for a WordNet synset.

            Parameters:
                word (str): The word associated with the synset.
                synset (wn.Synset): The WordNet synset to format.

            Returns:
                str: Formatted synset information.
            """

            def format_examples(examples: list[str]) -> str:
                """
                Format a list of WordNet example sentences.

                Parameters:
                    examples (list[str]): Example sentences for a synset.

                Returns:
                    str: Formatted example sentences, or "(none)".
                """
                if not examples:
                    return "(none)"

                result_string = ""
                for example in examples:
                    result_string += f" - {example}\n"
                return "\n" + result_string.rstrip()

            def format_synset_words(synsets: list[wn.Synset]) -> str:
                """
                Format the lemma words for related WordNet synsets.

                Parameters:
                    synsets (list[wn.Synset]): Related synsets to format.

                Returns:
                    str: Comma-separated lemma words, or "(none)".
                """
                if not synsets:
                    return "(none)"

                result_string = ""
                for synset in synsets:
                    if not synset.lemmas():
                        result_string += "(unnamed)"
                    else:
                        result_string += ", ".join(synset.lemmas()) + " "

                return result_string.strip()

            return (
                f"Word: {word}\n"
                f"Part of speech: {synset.pos} ({synset.lexfile()})\n"
                f"Definition: {synset.definition()}\n"
                f"Examples: {format_examples(synset.examples())}\n"
                f"Lemmas: {', '.join(synset.lemmas()) or '(none)'}\n"
                f"Hypernyms: {format_synset_words(synset.hypernyms())}\n"
                f"Hyponyms: {format_synset_words(synset.hyponyms())}\n"
                f"Meronyms: {format_synset_words(synset.meronyms())}\n"
                f"Holonyms: {format_synset_words(synset.holonyms())}\n\n"
            )

        result_string = ""
        word_entries = wordnet_obj.words(word)
        if word_entries:
            for word_entry in word_entries:
                synsets = word_entry.synsets()
                if synsets:
                    for synset in synsets:
                        result_string += format_output(word, synset)
                else:
                    logger.warning(f"No synsets found for word: {word}")
                    return ""
        else:
            logger.warning(f"No synsets found for word: {word}")
            return ""
        return result_string

    try:
        return await asyncio.to_thread(
            format_all_definitions,
            word,
            wordnet_obj,
        )
    except Exception as error:
        logger.error(f"Error searching WordNet: {error}")
        return ""


async def unify_vdb_results(vdb_results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Unify vector database search results by deduplicating entries with identical verse text.

    Removes duplicate results that contain the same verse text, preserving the first occurrence
    of each unique verse text. This is useful when combining results from multiple searches
    where the same passage may be retrieved multiple times.

    Parameters:
        vdb_results (list[dict[str, Any]]): Search results from Milvus vector database.
            Expected format: [{"entity": {"verse_text": "...", "book": "...", ...}}, ...]

    Returns:
        list[dict[str, Any]]: Unified search results with duplicates removed, or empty list if invalid or error occurs.
    """

    if isinstance(vdb_results, list):
        try:
            seen_verse_texts = set()
            unified_results = []
            for result in vdb_results:
                entity = result.get("entity", {})
                if entity:
                    verse_text = entity.get("verse_text", "")
                    # Only add results with unique verse text
                    if verse_text and verse_text not in seen_verse_texts:
                        seen_verse_texts.add(verse_text)
                        unified_results.append(result)
            return unified_results
        except Exception as e:
            logger.error(f"Error unifying vector database results: {e}")
            return []
    else:
        logger.error(f"Invalid vector database results: {vdb_results}")
        return []


async def stringify_vdb_results(vdb_results: list[dict[str, Any]]) -> str:
    """
    Format vector database search results into a human-readable string.

    Extracts verse text and metadata from each result and formats them as:
    "{verse_text} ({book} {chapter}:{verse_number} {version})"

    Each result is joined with newlines for readability.

    Parameters:
        vdb_results (list[dict[str, Any]]): Search results from Milvus vector database.
            Expected format: [{"entity": {"verse_text": "...", "book": "...", ...}}, ...]

    Returns:
        str: Formatted result string, or "No results found" if invalid or empty.
    """
    if isinstance(vdb_results, list):
        try:
            result_strings = []
            for result in vdb_results:
                entity = result.get("entity", {})
                if entity:
                    # Extract metadata from result
                    verse_text = entity.get("verse_text", "")
                    book = entity.get("book", "")
                    chapter = entity.get("chapter", "")
                    verse_number = entity.get("verse_number", "")
                    version = entity.get("version", "")
                    # Format as "verse_text (book chapter:verse_number version)"
                    result_string = f"{verse_text} ({book} {chapter}:{verse_number} {version})"
                    result_strings.append(result_string)
            return "\n".join(result_strings)
        except Exception as e:
            logger.error(f"Error stringifying vector database results: {e}")
            return "No results found"
    else:
        logger.error(f"Invalid vector database results: {vdb_results}")
        return "No results found"


async def clean_llm_output(text: str) -> str:
    """
    Clean and format LLM output for HTML display.

    Processes the text by:
    1. Converting markdown syntax to HTML
    2. Removing newlines for cleaner HTML rendering

    Parameters:
        text (str): Raw LLM output text (may contain markdown).

    Returns:
        str: HTML-formatted string ready for display.
    """
    cleaned_text = str(text)

    # Convert markdown syntax to HTML
    cleaned_text = await asyncio.to_thread(markdown.markdown, cleaned_text)

    # Remove newlines for better HTML rendering (newlines don't matter in HTML)
    cleaned_text = cleaned_text.replace("\n", "")

    return cleaned_text


async def search_for_images(selected_text: str, searxng_image_limit: int = 10) -> list[str]:
    """
    Search for images via the local SearXNG instance.

    Queries SearXNG's JSON API over the internal Docker network.
    Not accessible from outside the container network. Results are deduplicated
    and ranked by SearXNG across multiple image engines (Bing, DuckDuckGo,
    Google Images, etc.).

    Parameters:
        selected_text (str): The search query to find images for.
        searxng_image_limit (int): The maximum number of images to return.

    Returns:
        list[str]: Direct image URLs (img_src) from the search results.
            Empty strings are included where a result had no img_src.
    """
    # SearXNG is only reachable via Docker service name — not localhost
    url = "http://search-engine-core:8080/search"
    params = {
        "q": selected_text,
        "categories": "images",
        "format": "json",
    }

    async with httpx.AsyncClient() as client:
        response = await client.get(url, params=params)
        response.raise_for_status()
        data = response.json()

    # Extract direct image URLs from each result
    image_results = data.get("results", [])
    image_urls = []
    for result in image_results:
        img_src = result.get("img_src", "")
        if img_src:
            image_urls.append(img_src)

    return image_urls[:searxng_image_limit]
