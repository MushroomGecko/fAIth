"""
Convert the OpenBible cross-reference file into per-chapter JSON files.

Reads `cross_references.txt` (tab-separated: From Verse, To Verse, Votes) and
writes one JSON file per chapter to `fAIth/bible_data/cross_references/`,
using the same `<Book>/<chapter>.json` layout as `fAIth/bible_data/bible_versions/bsb`.
Within each chapter file, keys are verse numbers and values are lists of
cross-references sorted by votes (highest first).
"""

import json
from collections import defaultdict
from pathlib import Path
from typing import Literal

# Directory containing this script, used to locate the input file.
SCRIPT_DIR = Path(__file__).resolve().parent


# Maps the book abbreviations used in cross_references.txt (e.g. "Gen", "1Sam")
# to the full book names used in bible_globals.IN_ORDER_BOOKS.
verse_translation_map = {
    "Gen": "Genesis",
    "Exod": "Exodus",
    "Lev": "Leviticus",
    "Num": "Numbers",
    "Deut": "Deuteronomy",
    "Josh": "Joshua",
    "Judg": "Judges",
    "Ruth": "Ruth",
    "1Sam": "1 Samuel",
    "2Sam": "2 Samuel",
    "1Kgs": "1 Kings",
    "2Kgs": "2 Kings",
    "1Chr": "1 Chronicles",
    "2Chr": "2 Chronicles",
    "Ezra": "Ezra",
    "Neh": "Nehemiah",
    "Esth": "Esther",
    "Job": "Job",
    "Ps": "Psalms",
    "Prov": "Proverbs",
    "Eccl": "Ecclesiastes",
    "Song": "Song of Solomon",
    "Isa": "Isaiah",
    "Jer": "Jeremiah",
    "Lam": "Lamentations",
    "Ezek": "Ezekiel",
    "Dan": "Daniel",
    "Hos": "Hosea",
    "Joel": "Joel",
    "Amos": "Amos",
    "Obad": "Obadiah",
    "Jonah": "Jonah",
    "Mic": "Micah",
    "Nah": "Nahum",
    "Hab": "Habakkuk",
    "Zeph": "Zephaniah",
    "Hag": "Haggai",
    "Zech": "Zechariah",
    "Mal": "Malachi",
    "Matt": "Matthew",
    "Mark": "Mark",
    "Luke": "Luke",
    "John": "John",
    "Acts": "Acts",
    "Rom": "Romans",
    "1Cor": "1 Corinthians",
    "2Cor": "2 Corinthians",
    "Gal": "Galatians",
    "Eph": "Ephesians",
    "Phil": "Philippians",
    "Col": "Colossians",
    "1Thess": "1 Thessalonians",
    "2Thess": "2 Thessalonians",
    "1Tim": "1 Timothy",
    "2Tim": "2 Timothy",
    "Titus": "Titus",
    "Phlm": "Philemon",
    "Heb": "Hebrews",
    "Jas": "James",
    "1Pet": "1 Peter",
    "2Pet": "2 Peter",
    "1John": "1 John",
    "2John": "2 John",
    "3John": "3 John",
    "Jude": "Jude",
    "Rev": "Revelation",
}


def extract_verses(verse: str, type: Literal["from", "to"] = "from") -> dict | list[dict] | None:
    """
    Parse a verse reference string from cross_references.txt into structured verse data.

    Verse references look like "Gen.1.1" (book.chapter.verse_number). A "to" field can
    also be a range such as "Col.1.16-Col.1.17", which is split on "-" into
    multiple verses. The "from" field is always a single verse.

    Args:
        verse: The verse reference string, e.g. "Gen.1.1" or "Gen.1.1-Gen.1.3".
        type: "from" to parse a single verse, or "to" to parse one or more verses.

    Returns:
        If type is "from", a dict with keys "book", "chapter", and "verse_number",
        or None if the reference is malformed.
        If type is "to", a list of such dicts (malformed parts are skipped).

    Raises:
        KeyError: If a book abbreviation is not in verse_translation_map.
        ValueError: If the chapter or verse number is not an integer.
    """

    def extract_verse(verse_part: str) -> dict | None:
        """
        Parse a single "Book.chapter.verse_number" reference.

        Args:
            verse_part: One verse reference, e.g. "Gen.1.1".

        Returns:
            A dict with keys "book", "chapter", and "verse_number",
            or None if the string does not have exactly three dot-separated parts.
        """
        # A valid reference has three dot-separated parts: book, chapter, verse_number.
        split_part = verse_part.split(".")
        if len(split_part) == 3:
            book = verse_translation_map[split_part[0]]
            chapter = int(split_part[1])
            verse_number = int(split_part[2])
            return {"book": book, "chapter": chapter, "verse_number": verse_number}
        return None

    # The "from" side is always a single verse, so return it directly.
    if type == "from":
        return extract_verse(verse)

    # The "to" side can be a range separated by "-", so parse each part.
    extracted_verses: list[dict] = []
    verse_data = verse.split("-")
    for verse_part in verse_data:
        extracted_verse = extract_verse(verse_part)
        if extracted_verse is not None:
            extracted_verses.append(extracted_verse)

    return extracted_verses


def extract_line(line: str) -> dict:
    """
    Parse one data line from cross_references.txt.

    Args:
        line: A tab-separated line with the From Verse, To Verse, and Votes columns.

    Returns:
        A dict with keys:
            "from_verses": the parsed From Verse (a single verse dict or None).
            "to_verses": the parsed To Verse (a list of verse dicts).
            "votes": the vote count as a string.

    Raises:
        ValueError: If the line has fewer than three columns.
    """
    # split() with no arguments handles tabs, repeated spaces, and the trailing newline in one pass.
    from_part, to_part, votes = line.split()[:3]
    from_verses = extract_verses(from_part, "from")
    to_verses = extract_verses(to_part, "to")
    return {"from_verses": from_verses, "to_verses": to_verses, "votes": votes}


def generate(input_file: str, output_dir: Path) -> None:
    """
    Generate per-chapter cross-reference JSON files from the input file.

    The first line of the input file is a header; the text after "#" in that line
    is saved as metadata. Every other line is grouped by its From Verse
    (book, chapter, verse_number). Each chapter is then written to
    `output_dir/<Book>/<chapter>.json`, with each verse's cross-references sorted
    by votes, highest first. The metadata is written to `output_dir/metadata.txt`.

    Args:
        input_file: Path to the cross_references.txt file.
        output_dir: Directory to write the per-chapter JSON files and metadata into.
            It is created if it does not exist.

    Returns:
        None

    Raises:
        FileNotFoundError: If input_file does not exist.
        StopIteration: If input_file is empty (there is no header line).
    """
    # Nested structure: all_data[book][chapter][verse_number] -> list of cross-references.
    all_data = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    with open(input_file, "r") as file:
        # The first line is the header; the metadata text is after the "#".
        metadata = next(file).split("#", 1)[1].strip()
        for line in file:
            # Skip blank lines, such as a trailing newline at the end of the file.
            if not line.strip():
                continue
            data = extract_line(line)
            # Group each cross-reference under its From Verse.
            from_verse = data["from_verses"]
            all_data[from_verse["book"]][from_verse["chapter"]][from_verse["verse_number"]].append(
                {"to_verses": data["to_verses"], "votes": data["votes"]}
            )

    # Write one JSON file per chapter: output_dir/<Book>/<chapter>.json.
    # Verse numbers are stored as string keys, matching the bsb layout.
    for book, chapters in all_data.items():
        for chapter, verses in chapters.items():
            chapter_path = output_dir / book / f"{chapter}.json"
            chapter_path.parent.mkdir(parents=True, exist_ok=True)
            # Sort each verse's cross-references by votes (highest first) so the most relevant come first.
            # Votes are strings in the file, so convert to int for a numeric sort.
            chapter_data = {
                str(verse_number): sorted(refs, key=lambda ref: int(ref["votes"]), reverse=True)
                for verse_number, refs in verses.items()
            }
            with open(chapter_path, "w") as file:
                json.dump(chapter_data, file, indent=4)

    # Write the header metadata to metadata.txt in the output directory.
    with open(output_dir / "metadata.txt", "w") as file:
        file.write(metadata)


if __name__ == "__main__":
    # Output goes to fAIth/bible_data/cross_references, relative to the repo root.
    output_dir = SCRIPT_DIR.parent.parent / "fAIth" / "bible_data" / "cross_references"
    generate(SCRIPT_DIR / "cross_references.txt", output_dir)
    print("Cross-references generated and saved to ", output_dir)
