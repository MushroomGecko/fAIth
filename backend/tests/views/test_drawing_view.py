"""Tests for the drawing endpoints in backend.views.actions.drawing."""

import json

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from backend.models.drawing import Drawing

User = get_user_model()
PASSWORD = "a-long-test-password-123"

SAMPLE_LAYER = {
    "attrs": {"y": -120},
    "className": "Layer",
    "children": [
        {
            "attrs": {
                "stroke": "#DC3545",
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

UPDATED_LAYER = {
    "attrs": {"y": 0},
    "className": "Layer",
    "children": [
        {
            "attrs": {
                "x": 165.0,
                "y": 60.0,
                "radiusX": 28.0,
                "radiusY": 14.0,
                "stroke": "#0D6EFD",
                "strokeWidth": 4,
                "drawAnchor": {
                    "kind": "ellipse",
                    "center": {"verseId": "1", "charOffset": 38, "dx": 0.0, "dy": 1.5},
                    "radiusX": 28.0,
                    "radiusY": 14.0,
                },
            },
            "className": "Ellipse",
        },
    ],
}

EMPTY_LAYER = {
    "attrs": {},
    "className": "Layer",
    "children": [],
}


def _make_drawing(user, data=None, **overrides):
    """Save a drawing for the user with default chapter metadata, and return it."""
    fields = {
        "collection_name": "bsb",
        "book": "Genesis",
        "chapter": 1,
    }
    fields.update(overrides)
    drawing = Drawing(user=user, **fields)
    drawing.set_drawing(SAMPLE_LAYER if data is None else data)
    drawing.save()
    return drawing


def _post_data(**overrides):
    """Form data for posting a drawing layer for Genesis 1 (bsb)."""
    data = {
        "collection_name": "bsb",
        "book": "Genesis",
        "chapter": "1",
        "drawing": json.dumps(SAMPLE_LAYER),
    }
    data.update(overrides)
    return data


def _delete_data(**overrides):
    """Form data for deleting a drawing for Genesis 1 (bsb)."""
    data = {
        "collection_name": "bsb",
        "book": "Genesis",
        "chapter": "1",
    }
    data.update(overrides)
    return data


class TestPostDrawing(TestCase):
    """Tests for POST /accounts/post_drawing."""

    def setUp(self):
        self.url = reverse("api:post_drawing")
        self.user = User.objects.create_user(username="drawing-post-user", password=PASSWORD)
        self.client.force_login(self.user)

    def test_saves_a_new_drawing_and_returns_hx_refresh(self):
        """A valid post creates the drawing for the chapter and returns 200 with HX-Refresh."""
        response = self.client.post(self.url, _post_data())

        assert response.status_code == 200
        assert response["HX-Refresh"] == "true"
        drawing = Drawing.objects.get(user=self.user)
        assert drawing.collection_name == "bsb"
        assert drawing.book == "Genesis"
        assert drawing.chapter == 1
        assert drawing.decrypted_drawing == SAMPLE_LAYER

    def test_drawing_json_is_stored_encrypted(self):
        """The drawing payload is never stored as plain JSON in encrypted_drawing."""
        self.client.post(self.url, _post_data())

        drawing = Drawing.objects.get(user=self.user)
        assert "drawAnchor" not in drawing.encrypted_drawing
        assert "#dc3545" not in drawing.encrypted_drawing

    def test_posting_again_updates_the_existing_chapter_drawing(self):
        """Posting a second time for the same chapter updates the existing row instead of duplicating it."""
        self.client.post(self.url, _post_data())

        response = self.client.post(self.url, _post_data(drawing=json.dumps(UPDATED_LAYER)))

        assert response.status_code == 200
        assert Drawing.objects.filter(user=self.user).count() == 1
        assert Drawing.objects.get(user=self.user).decrypted_drawing == UPDATED_LAYER

    def test_posting_an_empty_layer_deletes_the_existing_drawing(self):
        """Posting a Layer with no children removes the saved drawing for that chapter."""
        _make_drawing(self.user)

        response = self.client.post(self.url, _post_data(drawing=json.dumps(EMPTY_LAYER)))

        assert response.status_code == 200
        assert not Drawing.objects.filter(user=self.user).exists()

    def test_posting_an_empty_layer_when_none_exists_succeeds(self):
        """Posting an empty Layer when no drawing is saved yet succeeds without creating a row."""
        response = self.client.post(self.url, _post_data(drawing=json.dumps(EMPTY_LAYER)))

        assert response.status_code == 200
        assert Drawing.objects.count() == 0

    def test_different_users_can_save_drawings_for_the_same_chapter(self):
        """Saving a drawing does not overwrite another user's drawing for the same chapter."""
        other = User.objects.create_user(username="drawing-post-other", password=PASSWORD)
        other_drawing = _make_drawing(other, data=UPDATED_LAYER)

        response = self.client.post(self.url, _post_data())

        assert response.status_code == 200
        assert Drawing.objects.count() == 2
        other_drawing.refresh_from_db()
        assert other_drawing.decrypted_drawing == UPDATED_LAYER

    def test_invalid_drawing_json_is_rejected(self):
        """Malformed JSON is rejected with 422 and saves nothing."""
        response = self.client.post(self.url, _post_data(drawing="{not json"))

        assert response.status_code == 422
        assert not Drawing.objects.filter(user=self.user).exists()

    def test_invalid_drawing_schema_is_rejected(self):
        """An unsupported Konva node or extra attribute is rejected with 422 and saves nothing."""
        bad_layer = {"attrs": {}, "className": "Layer", "children": [{"className": "Rect", "attrs": {}}]}

        response = self.client.post(self.url, _post_data(drawing=json.dumps(bad_layer)))

        assert response.status_code == 422
        assert not Drawing.objects.filter(user=self.user).exists()

    def test_post_without_a_csrf_token_is_refused(self):
        """A post without a valid CSRF token gets a 403 and saves nothing."""
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)

        response = client.post(self.url, _post_data())

        assert response.status_code == 403
        assert not Drawing.objects.filter(user=self.user).exists()


class TestPostDrawingSignedOut(TestCase):
    """A signed-out visitor must not be able to save a drawing."""

    def test_anonymous_post_is_refused_and_saves_nothing(self):
        """A signed-out post gets a 401 and no drawing is written."""
        response = Client().post(reverse("api:post_drawing"), _post_data())

        assert response.status_code == 401
        assert Drawing.objects.count() == 0


class TestDeleteDrawing(TestCase):
    """Tests for POST /accounts/delete_drawing."""

    def setUp(self):
        self.url = reverse("api:delete_drawing")
        self.user = User.objects.create_user(username="drawing-delete-user", password=PASSWORD)
        self.client.force_login(self.user)
        self.drawing = _make_drawing(self.user)

    def test_deletes_the_users_drawing(self):
        """The owner can delete their drawing for the chapter, and gets 200 with HX-Refresh."""
        response = self.client.post(self.url, _delete_data())

        assert response.status_code == 200
        assert response["HX-Refresh"] == "true"
        assert not Drawing.objects.filter(pk=self.drawing.pk).exists()

    def test_deleting_a_missing_drawing_returns_404(self):
        """Deleting a chapter with no saved drawing returns 404."""
        response = self.client.post(self.url, _delete_data(chapter="2"))

        assert response.status_code == 404
        assert Drawing.objects.filter(pk=self.drawing.pk).exists()

    def test_another_users_drawing_is_not_found_and_kept(self):
        """A user can't delete someone else's drawing for a chapter they don't have a drawing on."""
        other = User.objects.create_user(username="drawing-delete-other", password=PASSWORD)
        other_drawing = _make_drawing(other, chapter=2)

        response = self.client.post(self.url, _delete_data(chapter="2"))

        assert response.status_code == 404
        assert Drawing.objects.filter(pk=other_drawing.pk).exists()

    def test_anonymous_user_is_refused(self):
        """A signed-out visitor gets a 401 and the drawing is kept."""
        self.client.logout()

        response = self.client.post(self.url, _delete_data())

        assert response.status_code == 401
        assert Drawing.objects.filter(pk=self.drawing.pk).exists()

    def test_delete_without_a_csrf_token_is_refused(self):
        """A delete without a valid CSRF token gets a 403 and the drawing is kept."""
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)

        response = client.post(self.url, _delete_data())

        assert response.status_code == 403
        assert Drawing.objects.filter(pk=self.drawing.pk).exists()
