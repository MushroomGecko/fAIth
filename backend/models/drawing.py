import uuid

from django.db import models

from backend.models.user import User
from backend.utils.encryption import decrypt, encrypt


class Drawing(models.Model):
    """
    A user's drawing layer for a single Bible chapter.

    The drawing JSON (from Konva's drawLayer.toJSON() / toObject(), including each shape's character-anchored
    drawAnchor attrs) is encrypted with HKDF-SHA512 + AES-256-GCM-SIV (see backend/utils/encryption.py) before it is
    stored in encrypted_drawing. Use set_drawing() to write it and decrypted_drawing to read it back. Don't assign to
    encrypted_drawing directly.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    collection_name = models.CharField(max_length=4)
    book = models.CharField(max_length=32)
    chapter = models.IntegerField()
    encrypted_drawing = models.TextField(editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Ensure each user can only have one drawing per chapter.
    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "collection_name", "book", "chapter"],
                name="unique_user_chapter_drawing",
            ),
        ]

    def set_drawing(self, drawing_data):
        """
        Set the drawing data. Stores it encrypted in encrypted_drawing.

        Parameters:
            drawing_data (dict): The parsed Konva layer JSON object.
        """
        self.encrypted_drawing = encrypt(drawing_data, "drawing", text_type="json")

    @property
    def decrypted_drawing(self):
        """
        The drawing data, decrypted from encrypted_drawing.

        Returns:
            dict: The parsed Konva layer JSON object.

        Raises:
            backend.utils.encryption.InvalidTokenError: If encrypted_drawing wasn't made with DRAWING_ENCRYPTION_KEY.
        """
        return decrypt(self.encrypted_drawing, "drawing", text_type="json")
