"""Tests for the drawing request serializers."""

import copy
import json

import pytest
from pydantic import ValidationError

from backend.serializers.drawing import (
    DeleteDrawingInputSerializer,
    DrawingInputSerializer,
)


def _anchor(verse_id="1", char_offset=18, dx=1.2, dy=6.0):
    return {"verseId": verse_id, "charOffset": char_offset, "dx": dx, "dy": dy}


def _freehand_line_node(**attr_overrides):
    attrs = {
        "stroke": "#dc3545",
        "strokeWidth": 3,
        "lineCap": "round",
        "lineJoin": "round",
        "points": [140.5, 82.0, 145.0, 83.5, 151.2, 82.8],
        "drawAnchor": {
            "kind": "freehand",
            "origin": _anchor(),
            "offsets": [0, 0, 4.5, 1.5, 10.7, 0.8],
        },
    }
    attrs.update(attr_overrides)
    return {"className": "Line", "attrs": attrs}


def _two_point_line_node(**attr_overrides):
    attrs = {
        "stroke": "#198754",
        "strokeWidth": 4,
        "lineCap": "round",
        "lineJoin": "round",
        "points": [10.0, 20.0, 50.0, 60.0],
        "drawAnchor": {
            "kind": "twoPoint",
            "start": _anchor(verse_id="1", char_offset=5),
            "end": _anchor(verse_id="2", char_offset=10),
        },
    }
    attrs.update(attr_overrides)
    return {"className": "Line", "attrs": attrs}


def _arrow_node(**attr_overrides):
    attrs = {
        "points": [210.0, 140.0, 180.0, 220.0],
        "stroke": "#0d6efd",
        "fill": "#0d6efd",
        "strokeWidth": 3,
        "pointerLength": 9,
        "pointerWidth": 7.5,
        "lineCap": "round",
        "lineJoin": "round",
        "drawAnchor": {
            "kind": "twoPoint",
            "start": _anchor(verse_id="2", char_offset=25),
            "end": _anchor(verse_id="4", char_offset=12),
        },
    }
    attrs.update(attr_overrides)
    return {"className": "Arrow", "attrs": attrs}


def _ellipse_node(**attr_overrides):
    attrs = {
        "x": 165.0,
        "y": 60.0,
        "radiusX": 28.0,
        "radiusY": 14.0,
        "stroke": "#dc3545",
        "strokeWidth": 3,
        "drawAnchor": {
            "kind": "ellipse",
            "center": _anchor(verse_id="1", char_offset=38),
            "radiusX": 28.0,
            "radiusY": 14.0,
        },
    }
    attrs.update(attr_overrides)
    return {"className": "Ellipse", "attrs": attrs}


def _layer(children=None, attrs=None):
    return {
        "attrs": {"y": -120} if attrs is None else attrs,
        "className": "Layer",
        "children": [_freehand_line_node()] if children is None else children,
    }


def _drawing_data(**overrides):
    data = {
        "collection_name": "bsb",
        "book": "Genesis",
        "chapter": "1",
        "drawing": _layer(),
    }
    data.update(overrides)
    return data


class TestDrawingInputSerializerRequiredFields:
    """Required text fields must be present, non-empty, and within limits."""

    def test_collection_name_of_three_chars_is_accepted(self):
        """Test that a collection name of exactly 3 characters is allowed."""
        assert DrawingInputSerializer(**_drawing_data(collection_name="bsb")).collection_name == "bsb"

    def test_collection_name_longer_than_three_chars_is_rejected(self):
        """Test that a collection name over 3 characters is rejected."""
        with pytest.raises(ValidationError, match="collection_name must be max 3 chars"):
            DrawingInputSerializer(**_drawing_data(collection_name="bsbx"))

    @pytest.mark.parametrize("field", ["book", "chapter"])
    def test_blank_required_field_is_rejected(self, field):
        """Test that a required field that is only whitespace is rejected."""
        with pytest.raises(ValidationError):
            DrawingInputSerializer(**_drawing_data(**{field: "   "}))

    def test_book_and_chapter_are_trimmed(self):
        """Test that surrounding whitespace is removed from book and chapter."""
        serializer = DrawingInputSerializer(**_drawing_data(book="  Genesis ", chapter=" 1 "))

        assert serializer.book == "Genesis"
        assert serializer.chapter == "1"


class TestDrawingInputSerializerLayerAndJson:
    """Layer parsing, empty-layer normalization, and camelCase serialization."""

    def test_json_string_from_konva_is_parsed(self):
        """Test that a JSON string from drawLayer.toJSON() is parsed, validated, and normalized."""
        layer = _layer(children=[_freehand_line_node(), _two_point_line_node(), _arrow_node(), _ellipse_node()])

        serializer = DrawingInputSerializer(**_drawing_data(drawing=json.dumps(layer)))

        assert serializer.drawing is not None
        assert serializer.drawing["className"] == "Layer"
        assert len(serializer.drawing["children"]) == 4
        assert serializer.drawing["children"][0]["attrs"]["stroke"] == "#DC3545"
        assert serializer.drawing["children"][2]["attrs"]["fill"] == "#0D6EFD"

    def test_invalid_json_string_is_rejected(self):
        """Test that malformed JSON in the drawing field is rejected."""
        with pytest.raises(ValidationError, match="drawing must be valid JSON"):
            DrawingInputSerializer(**_drawing_data(drawing="{not json"))

    def test_empty_children_list_normalizes_drawing_to_none(self):
        """Test that a valid Layer with no shapes normalizes to None."""
        serializer = DrawingInputSerializer(**_drawing_data(drawing=json.dumps(_layer(children=[]))))

        assert serializer.drawing is None

    def test_none_drawing_is_accepted_as_none(self):
        """Test that drawing=None is accepted and stays None."""
        serializer = DrawingInputSerializer(**_drawing_data(drawing=None))

        assert serializer.drawing is None

    def test_layer_with_empty_attrs_is_accepted(self):
        """Test that a Layer with no y offset in attrs is accepted."""
        serializer = DrawingInputSerializer(**_drawing_data(drawing=_layer(attrs={})))

        assert serializer.drawing is not None
        assert serializer.drawing["attrs"] == {}

    def test_wrong_root_class_name_is_rejected(self):
        """Test that a Konva node other than Layer is rejected at the root."""
        bad = {**_layer(), "className": "Stage"}

        with pytest.raises(ValidationError):
            DrawingInputSerializer(**_drawing_data(drawing=bad))

    def test_extra_keys_on_layer_or_layer_attrs_are_rejected(self):
        """Test that unexpected fields on the Layer or its attrs are forbidden."""
        with pytest.raises(ValidationError):
            DrawingInputSerializer(**_drawing_data(drawing={**_layer(), "extra": 1}))

        with pytest.raises(ValidationError):
            DrawingInputSerializer(**_drawing_data(drawing=_layer(attrs={"y": 0, "opacity": 0.5})))

    @pytest.mark.parametrize("bad_y", [float("nan"), float("inf"), float("-inf"), True])
    def test_non_finite_or_bool_layer_y_is_rejected(self, bad_y):
        """Test that LayerAttrs.y rejects NaN, Infinity, and booleans."""
        with pytest.raises(ValidationError):
            DrawingInputSerializer(**_drawing_data(drawing=_layer(attrs={"y": bad_y})))


class TestDrawingInputSerializerShapes:
    """Validation of Konva Line, Arrow, Ellipse nodes and their character anchors."""

    def test_unknown_shape_class_name_is_rejected(self):
        """Test that unsupported Konva shape classes (like Rect or Text) are rejected."""
        rect = {"className": "Rect", "attrs": {"x": 0, "y": 0, "width": 10, "height": 10}}

        with pytest.raises(ValidationError):
            DrawingInputSerializer(**_drawing_data(drawing=_layer(children=[rect])))

    @pytest.mark.parametrize("bad_color", ["#FFF", "red", "dc3545", "#GGGGGG", "#dc354500", ""])
    def test_invalid_hex_color_is_rejected(self, bad_color):
        """Test that stroke and fill must be #RRGGBB hex colors."""
        with pytest.raises(ValidationError, match="hex color"):
            DrawingInputSerializer(**_drawing_data(drawing=_layer(children=[_freehand_line_node(stroke=bad_color)])))

        with pytest.raises(ValidationError, match="hex color"):
            DrawingInputSerializer(**_drawing_data(drawing=_layer(children=[_arrow_node(fill=bad_color)])))

    @pytest.mark.parametrize("bad_width", [0, -1, 65, 3.5, True])
    def test_invalid_stroke_width_is_rejected(self, bad_width):
        """Test that strokeWidth must be an integer between 1 and 64."""
        with pytest.raises(ValidationError):
            DrawingInputSerializer(
                **_drawing_data(drawing=_layer(children=[_freehand_line_node(strokeWidth=bad_width)]))
            )

    def test_freehand_points_and_offsets_must_have_matching_even_lengths(self):
        """Test that freehand Line points and offsets must be even-length and match each other."""
        mismatched = _freehand_line_node(points=[1.0, 2.0, 3.0, 4.0])
        with pytest.raises(ValidationError, match="same length"):
            DrawingInputSerializer(**_drawing_data(drawing=_layer(children=[mismatched])))

        odd = _freehand_line_node()
        odd["attrs"]["points"] = [1.0, 2.0, 3.0]
        odd["attrs"]["drawAnchor"]["offsets"] = [0.0, 0.0, 1.0]
        with pytest.raises(ValidationError, match="even number"):
            DrawingInputSerializer(**_drawing_data(drawing=_layer(children=[odd])))

    def test_two_point_line_and_arrow_require_exactly_four_points(self):
        """Test that twoPoint Line and Arrow nodes require exactly 4 coordinates [x1, y1, x2, y2]."""
        bad_line = _two_point_line_node(points=[1.0, 2.0, 3.0, 4.0, 5.0, 6.0])
        with pytest.raises(ValidationError, match="exactly 4 coordinates"):
            DrawingInputSerializer(**_drawing_data(drawing=_layer(children=[bad_line])))

        bad_arrow = _arrow_node(points=[1.0, 2.0])
        with pytest.raises(ValidationError, match="exactly 4 numbers"):
            DrawingInputSerializer(**_drawing_data(drawing=_layer(children=[bad_arrow])))

    @pytest.mark.parametrize("bad_verse_id", ["", "   "])
    def test_blank_anchor_verse_id_is_rejected(self, bad_verse_id):
        """Test that AnchorPoint.verseId cannot be empty or whitespace-only."""
        node = _freehand_line_node()
        node["attrs"]["drawAnchor"]["origin"]["verseId"] = bad_verse_id

        with pytest.raises(ValidationError, match="verseId cannot be empty"):
            DrawingInputSerializer(**_drawing_data(drawing=_layer(children=[node])))

    def test_negative_char_offset_is_rejected(self):
        """Test that AnchorPoint.charOffset must be >= 0."""
        node = _freehand_line_node()
        node["attrs"]["drawAnchor"]["origin"]["charOffset"] = -1

        with pytest.raises(ValidationError):
            DrawingInputSerializer(**_drawing_data(drawing=_layer(children=[node])))

    @pytest.mark.parametrize("bad_num", [float("nan"), float("inf"), float("-inf"), False])
    def test_non_finite_or_bool_coordinates_are_rejected(self, bad_num):
        """Test that NaN, Infinity, and booleans are rejected in coordinates."""
        node = _ellipse_node(x=bad_num)

        with pytest.raises(ValidationError):
            DrawingInputSerializer(**_drawing_data(drawing=_layer(children=[node])))

    def test_negative_ellipse_radius_or_non_positive_arrow_pointer_is_rejected(self):
        """Test that ellipse radii must be >= 0 and arrow pointer dimensions must be > 0."""
        with pytest.raises(ValidationError):
            DrawingInputSerializer(**_drawing_data(drawing=_layer(children=[_ellipse_node(radiusX=-1)])))

        with pytest.raises(ValidationError):
            DrawingInputSerializer(**_drawing_data(drawing=_layer(children=[_arrow_node(pointerLength=0)])))

    def test_extra_keys_on_shape_attrs_or_anchor_are_rejected(self):
        """Test that arbitrary extra attributes (e.g. onclick or unknown Konva props) are forbidden."""
        bad_shape = copy.deepcopy(_freehand_line_node())
        bad_shape["attrs"]["onclick"] = "alert(1)"

        with pytest.raises(ValidationError):
            DrawingInputSerializer(**_drawing_data(drawing=_layer(children=[bad_shape])))

        bad_anchor = copy.deepcopy(_freehand_line_node())
        bad_anchor["attrs"]["drawAnchor"]["origin"]["extra"] = 123

        with pytest.raises(ValidationError):
            DrawingInputSerializer(**_drawing_data(drawing=_layer(children=[bad_anchor])))


class TestDeleteDrawingInputSerializer:
    """Delete requests need a valid collection_name, book, and chapter."""

    def test_valid_delete_request_is_accepted(self):
        """Test that valid chapter fields are accepted and book is trimmed."""
        serializer = DeleteDrawingInputSerializer(collection_name="bsb", book="  Genesis ", chapter="1")

        assert serializer.collection_name == "bsb"
        assert serializer.book == "Genesis"
        assert serializer.chapter == "1"

    def test_collection_name_longer_than_three_chars_is_rejected(self):
        """Test that a collection name over 3 characters is rejected."""
        with pytest.raises(ValidationError, match="collection_name must be max 3 chars"):
            DeleteDrawingInputSerializer(collection_name="bsbx", book="Genesis", chapter="1")

    def test_blank_book_is_rejected(self):
        """Test that a whitespace-only book name is rejected."""
        with pytest.raises(ValidationError, match="book cannot be empty"):
            DeleteDrawingInputSerializer(collection_name="bsb", book="   ", chapter="1")
