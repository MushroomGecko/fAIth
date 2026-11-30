import json
import logging
import re
from typing import Any
from uuid import UUID

from pydantic import BaseModel, field_validator, model_validator

from fAIth.function_globals import remove_newlines_whitespace

# Set up logging
logger = logging.getLogger(__name__)

HEX_COLOR_PATTERN = re.compile(r"^#[0-9A-Fa-f]{6}$")


def validate_hex_color(value: str | None) -> str | None:
    """
    Validate a highlight color. An empty value means there is no highlight.

    Parameters:
        value (str | None): The highlight color from the request, e.g. "#ffff00".

    Returns:
        str | None: The color in uppercase (e.g. "#FFFF00"), or None if there is no highlight.

    Raises:
        ValueError: If the value is not a hex color like #RRGGBB.
    """
    if value is None or value.strip() == "":
        return None
    value = value.strip()
    if not HEX_COLOR_PATTERN.match(value):
        logger.error("highlight_color must be a hex color like #FFFF00")
        raise ValueError("highlight_color must be a hex color like #FFFF00")
    return value.upper()


class NoteInputSerializer(BaseModel):
    """
    Validates and deserializes note API requests, for both notes about selected verses and general notes.

    Ensures required fields are present and properly formatted before processing. Validators run in the same order
    as the fields: the text fields first, then the highlight fields, then the checks that depend on more than one
    field.

    Fields:
        collection_name (str): Name of the collection the note belongs to (max 3 chars).
        book (str): The book from the user.
        chapter (str): The chapter from the user.
        selected_html (str): The selected verse HTML from the user. Empty for a general note about the chapter.
        verses_text (str): The verses text from the user. Empty for a general note about the chapter.
        note (str): User's note, trimmed. Required unless the note has a highlight, in which case it may be blank.
        highlight_coordinates (dict[str, dict[str, int]]): Highlight offsets keyed by verse number. Empty for no highlight.
        highlight_color (str | None): Highlight color as #RRGGBB, or None for no highlight.
    """

    collection_name: str
    book: str
    chapter: str
    selected_html: str = ""
    verses_text: str = ""
    note: str = ""
    highlight_coordinates: dict[str, dict[str, int]] = {}
    highlight_color: str | None = None

    @field_validator("collection_name")
    @classmethod
    def validate_collection_name(cls, value: str) -> str:
        """
        Validate that the collection_name field is within the maximum length.

        Parameters:
            value (str): The collection_name string from the request.

        Returns:
            str: The validated collection_name string.

        Raises:
            ValueError: If the collection_name exceeds 3 characters.
        """
        if len(value) > 3:
            raise ValueError("collection_name must be max 3 chars")
        return value

    @field_validator("book")
    @classmethod
    def validate_book(cls, value: str) -> str:
        """
        Validate that the book field is not empty after whitespace trimming.

        Parameters:
            value (str): The book string from the request.

        Returns:
            str: Trimmed book string.

        Raises:
            ValueError: If the book is empty after stripping whitespace.
        """
        value = value.strip()
        if not value:
            logger.error("book cannot be empty")
            raise ValueError("book cannot be empty")
        return value

    @field_validator("chapter")
    @classmethod
    def validate_chapter(cls, value: str) -> str:
        """
        Validate that the chapter field is not empty after whitespace trimming.

        Parameters:
            value (str): The chapter string from the request.

        Returns:
            str: Trimmed chapter string.

        Raises:
            ValueError: If the chapter is empty after stripping whitespace.
        """
        value = value.strip()
        if not value:
            logger.error("chapter cannot be empty")
            raise ValueError("chapter cannot be empty")
        return value

    @field_validator("selected_html")
    @classmethod
    def validate_selected_html(cls, value: str) -> str:
        """
        Clean the selected_html field. It may be empty, for a general note about the chapter.

        Parameters:
            value (str): The selected_html string from the request.

        Returns:
            str: Cleaned selected HTML, or an empty string for a general note.
        """
        return remove_newlines_whitespace(value)

    @field_validator("verses_text")
    @classmethod
    def validate_verses_text(cls, value: str) -> str:
        """
        Trim the verses_text field. It may be empty, for a general note about the chapter.

        Parameters:
            value (str): The verses_text string from the request.

        Returns:
            str: Trimmed verses_text string, or an empty string for a general note.
        """
        return value.strip()

    @field_validator("note", mode="before")
    @classmethod
    def treat_null_note_as_blank(cls, value: Any) -> Any:
        """
        Treat a null note the same as a blank one, so a note with a highlight can have no text.

        Parameters:
            value (Any): The note value from the request.

        Returns:
            Any: An empty string if the value is None, otherwise the value unchanged.
        """
        return "" if value is None else value

    @field_validator("note")
    @classmethod
    def validate_note(cls, value: str) -> str:
        """
        Trim the note field. It may be blank here; the model validator decides whether that is allowed.

        Parameters:
            value (str): The note string from the request.

        Returns:
            str: Trimmed note string.
        """
        return value.strip()

    @field_validator("highlight_coordinates", mode="before")
    @classmethod
    def parse_highlight_coordinates(cls, value: Any) -> Any:
        """
        Parse highlight_coordinates from a JSON string (form posts) and treat blank input as no highlight.

        Parameters:
            value (Any): The highlight_coordinates value from the request.

        Returns:
            Any: A dict, or an empty dict if there is no highlight.

        Raises:
            ValueError: If the string is not valid JSON.
        """
        if value is None or (isinstance(value, str) and value.strip() == ""):
            return {}
        if isinstance(value, str):
            try:
                return json.loads(value)
            except json.JSONDecodeError as error:
                logger.error("highlight_coordinates must be valid JSON")
                raise ValueError("highlight_coordinates must be valid JSON") from error
        return value

    @field_validator("highlight_coordinates")
    @classmethod
    def validate_highlight_coordinates(cls, value: dict[str, dict[str, int]]) -> dict[str, dict[str, int]]:
        """
        Validate that each verse key is a positive verse number and each value has exactly "beginning" and "end"
        as non-negative integers, with beginning before end.

        Parameters:
            value (dict[str, dict[str, int]]): The highlight coordinates, keyed by verse number.

        Returns:
            dict[str, dict[str, int]]: The validated highlight coordinates.

        Raises:
            ValueError: If a verse key or offset is invalid.
        """
        for verse_number, offsets in value.items():
            if not verse_number.isdigit() or int(verse_number) < 1:
                logger.error("highlight_coordinates keys must be positive verse numbers")
                raise ValueError("highlight_coordinates keys must be positive verse numbers")
            if set(offsets.keys()) != {"beginning", "end"}:
                logger.error("highlight_coordinates values must have exactly 'beginning' and 'end' keys")
                raise ValueError("highlight_coordinates values must have exactly 'beginning' and 'end' keys")
            if offsets["beginning"] < 0 or offsets["end"] <= offsets["beginning"]:
                logger.error("highlight 'beginning' must be non-negative and less than 'end'")
                raise ValueError("highlight 'beginning' must be non-negative and less than 'end'")
        return value

    @field_validator("highlight_color")
    @classmethod
    def validate_highlight_color(cls, value: str | None) -> str | None:
        """
        Validate the highlight_color field. It may be empty, for a note with no highlight.

        Parameters:
            value (str | None): The highlight_color string from the request.

        Returns:
            str | None: The uppercase hex color, or None if there is no highlight.
        """
        return validate_hex_color(value)

    @model_validator(mode="after")
    def validate_highlight_fields_together(self) -> "NoteInputSerializer":
        """
        Check the rules that depend on more than one field.

        Selected text and highlight_coordinates must be set together or both left empty. A highlight color is optional,
        so a selection can be saved without one and highlighted later, but a color needs a selection to highlight. A
        note needs either text or a highlight color (or both).

        Returns:
            NoteInputSerializer: The validated serializer.

        Raises:
            ValueError: If the selection and coordinates don't match, a color has no selection, or there is neither
                note text nor a highlight color.
        """
        has_selection = bool(self.selected_html)
        has_coordinates = bool(self.highlight_coordinates)
        has_color = self.highlight_color is not None
        if has_selection != has_coordinates:
            logger.error("selected text and highlight_coordinates must both be set or both be empty")
            raise ValueError("selected text and highlight_coordinates must both be set or both be empty")
        if has_color and not has_coordinates:
            logger.error("highlight_color needs selected text to highlight")
            raise ValueError("highlight_color needs selected text to highlight")
        if not self.note and not has_color:
            logger.error("note cannot be empty unless the note has a highlight color")
            raise ValueError("note cannot be empty unless the note has a highlight color")
        return self


class UpdateNoteInputSerializer(BaseModel):
    """
    Validates and deserializes update note API requests.

    Fields:
        note_id (UUID): The ID of the note to update.
        note (str): The new note text, trimmed. May be blank only if the note keeps a highlight color.
        highlight_color (str | None): The new highlight color, or None to remove the color.
    """

    note_id: UUID
    note: str = ""
    highlight_color: str | None = None

    @field_validator("note")
    @classmethod
    def validate_update_note(cls, value: str) -> str:
        """
        Trim the note field. It may be blank here; the model validator decides whether that is allowed.

        Parameters:
            value (str): The note string from the request.

        Returns:
            str: Trimmed note string.
        """
        return value.strip()

    @field_validator("highlight_color")
    @classmethod
    def validate_update_highlight_color(cls, value: str | None) -> str | None:
        """
        Validate the highlight_color field. Updates only change the color, never the coordinates.

        Parameters:
            value (str | None): The highlight_color string from the request.

        Returns:
            str | None: The uppercase hex color, or None if there is no highlight.
        """
        return validate_hex_color(value)

    @model_validator(mode="after")
    def validate_blank_note_has_highlight(self) -> "UpdateNoteInputSerializer":
        """
        Ensure a blank note is only sent when the note keeps a highlight color. The view also checks that the note
        already has highlight coordinates.

        Returns:
            UpdateNoteInputSerializer: The validated serializer.

        Raises:
            ValueError: If the note is blank and no highlight color is sent.
        """
        if not self.note and self.highlight_color is None:
            logger.error("note cannot be empty unless the note has a highlight")
            raise ValueError("note cannot be empty unless the note has a highlight")
        return self


class DeleteNoteInputSerializer(BaseModel):
    """
    Validates and deserializes delete note API requests.

    Fields:
        note_id (UUID): The ID of the note to delete.
    """

    note_id: UUID
