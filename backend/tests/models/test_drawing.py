"""Tests for the Drawing model in backend.models.drawing.

Most classes here don't touch the database. SimpleTestCase blocks database access, so a test there can't save a
drawing by accident. TestDrawingDatabase saves and reloads drawings in the in-memory SQLite test database, which
checks that the fields, encryption, and uniqueness constraint round-trip through the database.
"""

from django.db import IntegrityError, models
from django.test import SimpleTestCase, TestCase

from backend.models.drawing import Drawing
from backend.models.user import User
from backend.utils.encryption import InvalidTokenError

SAMPLE_DRAWING = {
    "attrs": {"y": -120},
    "className": "Layer",
    "children": [
        {
            "attrs": {
                "stroke": "#dc3545",
                "strokeWidth": 3,
                "lineCap": "round",
                "lineJoin": "round",
                "points": [140.5, 82.0, 145.0, 83.5],
                "drawAnchor": {
                    "kind": "freehand",
                    "origin": {"verseId": "1", "charOffset": 18, "dx": 1.2, "dy": 6.0},
                    "offsets": [0, 0, 4.5, 1.5],
                },
            },
            "className": "Line",
        },
    ],
}


def _make_drawing(**overrides):
    fields = {
        "user": User(username="drawing-model-user"),
        "collection_name": "bsb",
        "book": "Genesis",
        "chapter": 1,
    }
    fields.update(overrides)
    return Drawing(**fields)


class TestDrawingEncryptedData(SimpleTestCase):
    """The drawing JSON is stored encrypted in encrypted_drawing and read back with decrypted_drawing."""

    def test_set_drawing_stores_encrypted_text_not_plain_json(self):
        """Test that the drawing JSON is stored encrypted, not as plain JSON."""
        drawing = _make_drawing()

        drawing.set_drawing(SAMPLE_DRAWING)

        assert drawing.encrypted_drawing != ""
        assert "drawAnchor" not in drawing.encrypted_drawing
        assert "#dc3545" not in drawing.encrypted_drawing

    def test_decrypted_drawing_returns_the_layer_dict_unchanged(self):
        """Test that decrypted_drawing returns the exact dict that was passed to set_drawing."""
        drawing = _make_drawing()

        drawing.set_drawing(SAMPLE_DRAWING)

        assert drawing.decrypted_drawing == SAMPLE_DRAWING

    def test_set_drawing_twice_keeps_only_the_latest_data(self):
        """Test that setting the drawing again replaces the previous layer."""
        drawing = _make_drawing()
        drawing.set_drawing(SAMPLE_DRAWING)
        updated = {"attrs": {}, "className": "Layer", "children": []}
        drawing.set_drawing(updated)

        assert drawing.decrypted_drawing == updated

    def test_decrypting_a_garbage_token_raises_invalid_token(self):
        """Test that a value that isn't a valid encrypted token can't be decrypted silently."""
        drawing = _make_drawing(encrypted_drawing="not-a-valid-token")

        with self.assertRaises(InvalidTokenError):
            _ = drawing.decrypted_drawing

    def test_encrypted_drawing_is_not_editable(self):
        """Test that encrypted_drawing is marked non-editable, so forms and admin can't write it directly."""
        field = Drawing._meta.get_field("encrypted_drawing")

        assert field.editable is False


class TestDrawingFieldDefinitions(SimpleTestCase):
    """The database columns and constraints for Drawing, as Django defines them."""

    def test_user_foreign_key_cascades_on_delete(self):
        """Test that deleting a user also deletes their drawings."""
        field = Drawing._meta.get_field("user")

        assert isinstance(field, models.ForeignKey)
        assert field.remote_field.on_delete is models.CASCADE

    def test_drawing_id_is_a_non_editable_uuid(self):
        """Test that the primary key is a UUID generated automatically."""
        field = Drawing._meta.get_field("id")

        assert field.primary_key is True
        assert field.editable is False
        assert callable(field.default)

    def test_chapter_lookup_fields_match_expected_types(self):
        """Test that collection_name, book, and chapter have the expected field types and lengths."""
        collection_field = Drawing._meta.get_field("collection_name")
        book_field = Drawing._meta.get_field("book")
        chapter_field = Drawing._meta.get_field("chapter")

        assert isinstance(collection_field, models.CharField)
        assert collection_field.max_length == 4
        assert isinstance(book_field, models.CharField)
        assert book_field.max_length == 32
        assert isinstance(chapter_field, models.IntegerField)

    def test_unique_user_chapter_drawing_constraint_is_defined(self):
        """Test that the model enforces one drawing per user per chapter."""
        constraints = {c.name: c for c in Drawing._meta.constraints}

        assert "unique_user_chapter_drawing" in constraints
        assert tuple(constraints["unique_user_chapter_drawing"].fields) == (
            "user",
            "collection_name",
            "book",
            "chapter",
        )


class TestDrawingDatabase(TestCase):
    """Saves drawings to the SQLite test database and reads them back."""

    def setUp(self):
        self.user = User.objects.create_user(username="drawing-db-user", password="unused-test-password-123")

    def _save_drawing(self, data=None, **overrides):
        drawing = _make_drawing(user=self.user, **overrides)
        drawing.set_drawing(SAMPLE_DRAWING if data is None else data)
        drawing.save()
        return drawing

    def test_encrypted_drawing_is_decrypted_after_reload(self):
        """Test that the drawing JSON can be read back from the database."""
        drawing = self._save_drawing()

        reloaded = Drawing.objects.get(pk=drawing.pk)

        assert reloaded.decrypted_drawing == SAMPLE_DRAWING

    def test_updating_drawing_overwrites_previous_data(self):
        """Test that updating an existing drawing persists the new encrypted payload."""
        drawing = self._save_drawing()
        updated = {**SAMPLE_DRAWING, "attrs": {"y": -42}}

        drawing.set_drawing(updated)
        drawing.save()
        reloaded = Drawing.objects.get(pk=drawing.pk)

        assert reloaded.decrypted_drawing == updated

    def test_duplicate_user_and_chapter_raises_integrity_error(self):
        """Test that a user cannot have two drawings for the same collection, book, and chapter."""
        self._save_drawing()

        with self.assertRaises(IntegrityError):
            self._save_drawing()

    def test_different_users_can_have_drawings_for_same_chapter(self):
        """Test that two different users can each have a drawing for the same chapter."""
        other = User.objects.create_user(username="drawing-db-other", password="unused-test-password-123")
        self._save_drawing()

        other_drawing = _make_drawing(user=other)
        other_drawing.set_drawing(SAMPLE_DRAWING)
        other_drawing.save()

        assert Drawing.objects.count() == 2

    def test_same_user_can_have_drawings_for_different_chapters(self):
        """Test that the same user can save drawings for different chapters or translations."""
        self._save_drawing(chapter=1)
        self._save_drawing(chapter=2)
        self._save_drawing(collection_name="kjv", chapter=1)

        assert Drawing.objects.filter(user=self.user).count() == 3

    def test_deleting_the_user_deletes_their_drawings(self):
        """Test that the cascade removes the user's drawings from the database."""
        drawing = self._save_drawing()

        self.user.delete()

        assert not Drawing.objects.filter(pk=drawing.pk).exists()
