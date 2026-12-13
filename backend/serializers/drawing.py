import json
import logging
import math
import re
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt, field_validator, model_validator
from pydantic.alias_generators import to_camel

# Set up logging
logger = logging.getLogger(__name__)

HEX_COLOR_PATTERN = re.compile(r"^#[0-9A-Fa-f]{6}$")
MIN_STROKE_WIDTH = 1
MAX_STROKE_WIDTH = 64

Number = StrictInt | StrictFloat

# Konva's JSON uses camelCase keys (e.g. strokeWidth, className), while Python fields stay snake_case for PEP 8 / Ruff.
KONVA_MODEL_CONFIG = ConfigDict(extra="forbid", alias_generator=to_camel, populate_by_name=True)


def _validate_finite_number(value: Number, field_name: str) -> Number:
    """Reject NaN and Infinity, which are not valid JSON numbers."""
    if not math.isfinite(value):
        raise ValueError(f"{field_name} must be a finite number")
    return value


def _validate_coordinate_list(values: list[Number], field_name: str, exact_length: int | None = None) -> list[Number]:
    """Ensure a flat [x0, y0, ...] list has finite numbers and an even (or exact) number of entries."""
    if exact_length is not None and len(values) != exact_length:
        raise ValueError(f"{field_name} must contain exactly {exact_length} numbers")
    if len(values) < 2 or len(values) % 2 != 0:
        raise ValueError(f"{field_name} must contain an even number of at least 2 numbers")
    for number in values:
        _validate_finite_number(number, field_name)
    return values


def validate_hex_color(value: str) -> str:
    """
    Validate a drawing color as a #RRGGBB hex string.

    Parameters:
        value (str): The color string from Konva, e.g. "#dc3545".

    Returns:
        str: The color in uppercase, e.g. "#DC3545".

    Raises:
        ValueError: If the value is not a hex color like #RRGGBB.
    """
    value = value.strip()
    if not HEX_COLOR_PATTERN.match(value):
        logger.error("color must be a hex color like #DC3545")
        raise ValueError("color must be a hex color like #DC3545")
    return value.upper()


class AnchorPoint(BaseModel):
    """A character-anchored point { verseId, charOffset, dx, dy } inside #versesScroll."""

    model_config = KONVA_MODEL_CONFIG

    verse_id: str
    char_offset: StrictInt = Field(ge=0)
    dx: Number
    dy: Number

    @field_validator("verse_id")
    @classmethod
    def validate_verse_id(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("verseId cannot be empty")
        return value

    @field_validator("dx", "dy")
    @classmethod
    def validate_offsets(cls, value: Number) -> Number:
        return _validate_finite_number(value, "anchor offset")


class FreehandAnchor(BaseModel):
    """Anchor metadata for a pen stroke."""

    model_config = KONVA_MODEL_CONFIG

    kind: Literal["freehand"]
    origin: AnchorPoint
    offsets: list[Number]

    @field_validator("offsets")
    @classmethod
    def validate_offsets(cls, value: list[Number]) -> list[Number]:
        return _validate_coordinate_list(value, "offsets")


class TwoPointAnchor(BaseModel):
    """Anchor metadata for a straight line or arrow."""

    model_config = KONVA_MODEL_CONFIG

    kind: Literal["twoPoint"]
    start: AnchorPoint
    end: AnchorPoint


class EllipseAnchor(BaseModel):
    """Anchor metadata for an ellipse."""

    model_config = KONVA_MODEL_CONFIG

    kind: Literal["ellipse"]
    center: AnchorPoint
    radius_x: Number = Field(ge=0)
    radius_y: Number = Field(ge=0)

    @field_validator("radius_x", "radius_y")
    @classmethod
    def validate_radii(cls, value: Number) -> Number:
        return _validate_finite_number(value, "radius")


LineAnchor = Annotated[FreehandAnchor | TwoPointAnchor, Field(discriminator="kind")]


class LineAttrs(BaseModel):
    """Konva attrs for a Pen or straight Line shape."""

    model_config = KONVA_MODEL_CONFIG

    stroke: str
    stroke_width: StrictInt = Field(ge=MIN_STROKE_WIDTH, le=MAX_STROKE_WIDTH)
    line_cap: Literal["round"]
    line_join: Literal["round"]
    points: list[Number]
    draw_anchor: LineAnchor

    @field_validator("stroke")
    @classmethod
    def validate_stroke(cls, value: str) -> str:
        return validate_hex_color(value)

    @field_validator("points")
    @classmethod
    def validate_points(cls, value: list[Number]) -> list[Number]:
        return _validate_coordinate_list(value, "points")

    @model_validator(mode="after")
    def validate_points_match_anchor(self) -> "LineAttrs":
        if isinstance(self.draw_anchor, FreehandAnchor) and len(self.points) != len(self.draw_anchor.offsets):
            raise ValueError("freehand points and offsets must have the same length")
        if isinstance(self.draw_anchor, TwoPointAnchor) and len(self.points) != 4:
            raise ValueError("twoPoint line points must have exactly 4 coordinates")
        return self


class ArrowAttrs(BaseModel):
    """Konva attrs for an Arrow shape."""

    model_config = KONVA_MODEL_CONFIG

    stroke: str
    fill: str
    stroke_width: StrictInt = Field(ge=MIN_STROKE_WIDTH, le=MAX_STROKE_WIDTH)
    pointer_length: Number = Field(gt=0)
    pointer_width: Number = Field(gt=0)
    line_cap: Literal["round"]
    line_join: Literal["round"]
    points: list[Number]
    draw_anchor: TwoPointAnchor

    @field_validator("stroke", "fill")
    @classmethod
    def validate_colors(cls, value: str) -> str:
        return validate_hex_color(value)

    @field_validator("pointer_length", "pointer_width")
    @classmethod
    def validate_pointer(cls, value: Number) -> Number:
        return _validate_finite_number(value, "pointer dimension")

    @field_validator("points")
    @classmethod
    def validate_points(cls, value: list[Number]) -> list[Number]:
        return _validate_coordinate_list(value, "points", exact_length=4)


class EllipseAttrs(BaseModel):
    """Konva attrs for an Ellipse shape."""

    model_config = KONVA_MODEL_CONFIG

    x: Number
    y: Number
    radius_x: Number = Field(ge=0)
    radius_y: Number = Field(ge=0)
    stroke: str
    stroke_width: StrictInt = Field(ge=MIN_STROKE_WIDTH, le=MAX_STROKE_WIDTH)
    draw_anchor: EllipseAnchor

    @field_validator("stroke")
    @classmethod
    def validate_stroke(cls, value: str) -> str:
        return validate_hex_color(value)

    @field_validator("x", "y", "radius_x", "radius_y")
    @classmethod
    def validate_geometry(cls, value: Number) -> Number:
        return _validate_finite_number(value, "ellipse geometry")


class LineNode(BaseModel):
    model_config = KONVA_MODEL_CONFIG

    class_name: Literal["Line"]
    attrs: LineAttrs


class ArrowNode(BaseModel):
    model_config = KONVA_MODEL_CONFIG

    class_name: Literal["Arrow"]
    attrs: ArrowAttrs


class EllipseNode(BaseModel):
    model_config = KONVA_MODEL_CONFIG

    class_name: Literal["Ellipse"]
    attrs: EllipseAttrs


DrawingChild = Annotated[LineNode | ArrowNode | EllipseNode, Field(discriminator="class_name")]


class LayerAttrs(BaseModel):
    """Optional scroll offset attrs exported on the top-level Konva Layer."""

    model_config = KONVA_MODEL_CONFIG

    x: Number | None = None
    y: Number | None = None

    @field_validator("x", "y")
    @classmethod
    def validate_scroll_offset(cls, value: Number | None) -> Number | None:
        if value is None:
            return None
        return _validate_finite_number(value, "layer offset")


class DrawingLayer(BaseModel):
    """Top-level Konva Layer payload exported by drawLayer.toJSON() / toObject()."""

    model_config = KONVA_MODEL_CONFIG

    class_name: Literal["Layer"]
    attrs: LayerAttrs
    children: list[DrawingChild]


class DrawingInputSerializer(BaseModel):
    """
    Validates and deserializes drawing API requests for a single Bible chapter.

    Fields:
        collection_name (str): Name of the collection the drawing belongs to (max 3 chars).
        book (str): The book from the user.
        chapter (str): The chapter from the user.
        drawing (DrawingLayer | None): Validated Konva Layer payload, or None if the canvas has no shapes.
    """

    collection_name: str
    book: str
    chapter: str
    drawing: str | dict[str, Any] | None = None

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

    @field_validator("drawing", mode="before")
    @classmethod
    def validate_drawing(cls, value: Any) -> dict[str, Any] | None:
        """Parse and validate a Konva Layer (JSON string or dict), returning a camelCase dict or None if empty."""
        if value is None:
            return None
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return None
            try:
                value = json.loads(stripped)
            except json.JSONDecodeError as error:
                logger.error("drawing must be valid JSON")
                raise ValueError("drawing must be valid JSON") from error

        layer = DrawingLayer.model_validate(value)
        if not layer.children:
            return None
        return layer.model_dump(by_alias=True, exclude_none=True)


class DeleteDrawingInputSerializer(BaseModel):
    """
    Validates and deserializes delete drawing API requests for a single Bible chapter.

    Fields:
        collection_name (str): Name of the collection the drawing belongs to (max 3 chars).
        book (str): The book from the user.
        chapter (str): The chapter from the user.
    """

    collection_name: str
    book: str
    chapter: str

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
