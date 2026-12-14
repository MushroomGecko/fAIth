"""Tests for the HKDF-SHA512 + AES-256-GCM-SIV encryption helpers in backend.utils.encryption."""

import base64

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCMSIV
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from django.conf import settings
from django.test import TestCase, override_settings

from backend.utils.encryption import (
    KEY_BYTES,
    NONCE_BYTES,
    PURPOSES,
    SALT_BYTES,
    TOKEN_VERSION,
    InvalidTokenError,
    decode_encryption_key,
    decrypt,
    encrypt,
    generate_encryption_key,
)

# A 256-bit key that differs from the test settings, used to check that data encrypted with one key can't be read
# with another.
OTHER_KEY = generate_encryption_key()
HEX_SECRET = "3fa2c9d107b4e8a56c1d0f93b2e75a4823ab91fc"
# Recovery codes in the format new_recovery_code() produces: 32 lowercase hex characters in four dash-separated groups.
RECOVERY_CODES = ["3fa2c9d1-07b4e8a5-6c1d0f93-b2e75a48", "9e4b07c2-1a6d3f85-d0c4e72b-58f1a9e6"]


class TestKeyHelpers(TestCase):
    """Tests for generate_encryption_key and decode_encryption_key."""

    def test_generated_key_decodes_to_32_bytes(self):
        """A generated key is a 32-byte (256-bit) URL-safe base64 string."""
        key = generate_encryption_key()

        assert isinstance(key, str)
        assert len(decode_encryption_key(key)) == KEY_BYTES

    def test_decode_rejects_wrong_length_or_non_base64(self):
        """Keys that aren't 32 canonical base64url bytes raise ValueError."""
        for bad in ("", "not-a-key", base64.urlsafe_b64encode(b"short").decode(), "!" * 44):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                decode_encryption_key(bad)


class TestTokenFormat(TestCase):
    """Tests for the HKDF-SHA512 + AES-256-GCM-SIV token format and domain separation."""

    def test_token_decrypts_with_hkdf_sha512_and_aes_256_gcm_siv(self):
        """The token layout is version || salt (64B) || nonce (12B) || AES-256-GCM-SIV ciphertext+tag."""
        token = encrypt("A private thought", "note")
        raw = base64.urlsafe_b64decode(token.encode("ascii"))

        version = raw[:1]
        salt = raw[1 : 1 + SALT_BYTES]
        nonce = raw[1 + SALT_BYTES : 1 + SALT_BYTES + NONCE_BYTES]
        ciphertext = raw[1 + SALT_BYTES + NONCE_BYTES :]
        note_purpose = PURPOSES["note"].encode("utf-8")

        assert version == TOKEN_VERSION
        assert len(salt) == 64
        derived_key = HKDF(
            algorithm=hashes.SHA512(),
            length=KEY_BYTES,
            salt=salt,
            info=note_purpose,
        ).derive(decode_encryption_key(settings.NOTE_ENCRYPTION_KEY))
        plaintext = AESGCMSIV(derived_key).decrypt(nonce, ciphertext, version + salt + note_purpose)

        assert plaintext.decode("utf-8") == "A private thought"

    def test_empty_string_round_trip(self):
        """An empty plaintext (minimum token size) encrypts and decrypts cleanly."""
        assert decrypt(encrypt("", "note"), "note") == ""

    def test_tampered_salt_is_refused(self):
        """Flipping a bit in the salt causes decryption to raise InvalidTokenError."""
        raw = bytearray(base64.urlsafe_b64decode(encrypt("hello", "note").encode("ascii")))
        raw[1] ^= 0x01
        tampered = base64.urlsafe_b64encode(bytes(raw)).decode("ascii")

        with self.assertRaises(InvalidTokenError):
            decrypt(tampered, "note")

    def test_purpose_prevents_swapping_even_with_identical_keys(self):
        """Even if two settings share the same master key, domain separation rejects cross-purpose decryption."""
        shared_key = generate_encryption_key()
        with override_settings(NOTE_ENCRYPTION_KEY=shared_key, USERNAME_ENCRYPTION_KEY=shared_key):
            note_token = encrypt("secret", "note")
            with self.assertRaises(InvalidTokenError):
                decrypt(note_token, "username")

    def test_unsupported_version_is_refused(self):
        """A token with an unknown version byte raises InvalidTokenError."""
        raw = bytearray(base64.urlsafe_b64decode(encrypt("hello", "note").encode("ascii")))
        raw[0] = 0x99
        bad_version_token = base64.urlsafe_b64encode(bytes(raw)).decode("ascii")

        with self.assertRaises(InvalidTokenError):
            decrypt(bad_version_token, "note")

    def test_invalid_purpose_is_refused(self):
        """Unknown purposes raise ValueError on both encrypt and decrypt."""
        with self.assertRaises(ValueError):
            encrypt("hello", "unknown")
        with self.assertRaises(ValueError):
            decrypt("token", "unknown")

    def test_invalid_text_type_is_refused(self):
        """Unsupported text types raise ValueError on both encrypt and decrypt."""
        with self.assertRaises(ValueError):
            encrypt("hello", "note", text_type="xml")
        with self.assertRaises(ValueError):
            decrypt("token", "note", text_type="xml")


class TestTotpKeyEncryption(TestCase):
    """Tests for encrypt and decrypt with purpose='totp'."""

    def test_round_trip_returns_original_secret(self):
        """Decrypting an encrypted secret gives back the same hex string."""
        token = encrypt(HEX_SECRET, "totp")

        assert decrypt(token, "totp") == HEX_SECRET

    def test_encrypted_value_is_text_and_hides_secret(self):
        """The stored value is a str and doesn't contain the plain secret."""
        token = encrypt(HEX_SECRET, "totp")

        assert isinstance(token, str)
        assert HEX_SECRET not in token

    def test_same_secret_gives_different_tokens(self):
        """Each encryption uses a fresh salt and nonce, so encrypting twice gives two different tokens."""
        assert encrypt(HEX_SECRET, "totp") != encrypt(HEX_SECRET, "totp")

    def test_wrong_key_is_refused(self):
        """A token made with one TOTP key raises InvalidTokenError under another key, so it can't be used silently."""
        token = encrypt(HEX_SECRET, "totp")

        with override_settings(TOTP_ENCRYPTION_KEY=OTHER_KEY):
            with self.assertRaises(InvalidTokenError):
                decrypt(token, "totp")

    def test_tampered_token_is_refused(self):
        """Changing one character of a valid token makes decryption fail, so the secret can't be altered unnoticed."""
        token = encrypt(HEX_SECRET, "totp")
        flipped = "A" if token[-2] != "A" else "B"
        tampered = token[:-2] + flipped + token[-1]

        with self.assertRaises(InvalidTokenError):
            decrypt(tampered, "totp")

    def test_garbage_token_is_refused(self):
        """A value that isn't a valid encrypted token raises InvalidTokenError."""
        with self.assertRaises(InvalidTokenError):
            decrypt("not-a-valid-token", "totp")


class TestUsernameEncryption(TestCase):
    """Tests for encrypt and decrypt with purpose='username', which uses USERNAME_ENCRYPTION_KEY."""

    def test_round_trip_keeps_letter_case(self):
        """Decrypting gives back the username exactly as typed, including its letter case."""
        token = encrypt("MixedCase-Name", "username")

        assert decrypt(token, "username") == "MixedCase-Name"

    def test_encrypted_value_is_text_and_hides_name(self):
        """The stored value is a str and doesn't contain the plain username."""
        token = encrypt("plain-name", "username")

        assert isinstance(token, str)
        assert "plain-name" not in token

    def test_same_name_gives_different_tokens(self):
        """Each encryption uses a fresh salt and nonce, so two tokens for the same name don't match each other."""
        assert encrypt("same-name", "username") != encrypt("same-name", "username")

    def test_wrong_key_is_refused(self):
        """A token made with one username key raises InvalidTokenError under another."""
        token = encrypt("plain-name", "username")

        with override_settings(USERNAME_ENCRYPTION_KEY=OTHER_KEY):
            with self.assertRaises(InvalidTokenError):
                decrypt(token, "username")

    def test_totp_key_token_is_refused(self):
        """A token made with the TOTP key is refused, so the two kinds of value can't be swapped."""
        token = encrypt(HEX_SECRET, "totp")

        with self.assertRaises(InvalidTokenError):
            decrypt(token, "username")

    def test_garbage_token_is_refused(self):
        """A value that isn't a valid encrypted token raises InvalidTokenError."""
        with self.assertRaises(InvalidTokenError):
            decrypt("not-a-valid-token", "username")


class TestNoteEncryption(TestCase):
    """Tests for encrypt and decrypt with purpose='note', which uses NOTE_ENCRYPTION_KEY."""

    def test_round_trip_returns_original_text(self):
        """Decrypting gives back the note exactly, including unicode and punctuation."""
        text = "Grace & peace — “amen”"

        assert decrypt(encrypt(text, "note"), "note") == text

    def test_encrypted_value_is_text_and_hides_the_note(self):
        """The stored value is a str and doesn't contain the note as typed."""
        token = encrypt("A private thought", "note")

        assert isinstance(token, str)
        assert "A private thought" not in token

    def test_same_note_gives_different_tokens(self):
        """Each encryption uses a fresh salt and nonce, so encrypting the same note twice gives two different tokens."""
        assert encrypt("A private thought", "note") != encrypt("A private thought", "note")

    def test_wrong_key_is_refused(self):
        """A note encrypted with one note key raises InvalidTokenError under another."""
        token = encrypt("A private thought", "note")

        with override_settings(NOTE_ENCRYPTION_KEY=OTHER_KEY):
            with self.assertRaises(InvalidTokenError):
                decrypt(token, "note")

    def test_tampered_token_is_refused(self):
        """Changing one character of a valid token makes decryption fail, so the note can't be altered unnoticed."""
        token = encrypt("A private thought", "note")
        flipped = "A" if token[-2] != "A" else "B"
        tampered = token[:-2] + flipped + token[-1]

        with self.assertRaises(InvalidTokenError):
            decrypt(tampered, "note")

    def test_note_token_is_refused_by_the_username_key(self):
        """A note token is refused by the username decryptor, so the two kinds of secret can't be swapped."""
        token = encrypt("A private thought", "note")

        with self.assertRaises(InvalidTokenError):
            decrypt(token, "username")

    def test_garbage_token_is_refused(self):
        """A value that isn't a valid encrypted token raises InvalidTokenError."""
        with self.assertRaises(InvalidTokenError):
            decrypt("not-a-valid-token", "note")


class TestRecoveryCodesEncryption(TestCase):
    """Tests for encrypt and decrypt with purpose='recovery_codes' and text_type='json'."""

    def test_round_trip_returns_original_codes(self):
        """Decrypting the encrypted codes gives back the same list, in the same order."""
        token = encrypt(RECOVERY_CODES, "recovery_codes", text_type="json")

        assert decrypt(token, "recovery_codes", text_type="json") == RECOVERY_CODES

    def test_encrypted_value_is_text_and_hides_codes(self):
        """The stored value is a str and doesn't contain any plain recovery code."""
        token = encrypt(RECOVERY_CODES, "recovery_codes", text_type="json")

        assert isinstance(token, str)
        for code in RECOVERY_CODES:
            assert code not in token

    def test_same_codes_give_different_tokens(self):
        """Each encryption uses a fresh salt and nonce, so encrypting the same codes twice gives two different tokens."""
        first = encrypt(RECOVERY_CODES, "recovery_codes", text_type="json")
        second = encrypt(RECOVERY_CODES, "recovery_codes", text_type="json")

        assert first != second

    def test_wrong_key_is_refused(self):
        """Codes encrypted with one recovery key raise InvalidTokenError under another, so they can't be read silently."""
        token = encrypt(RECOVERY_CODES, "recovery_codes", text_type="json")

        with override_settings(RECOVERY_CODES_ENCRYPTION_KEY=OTHER_KEY):
            with self.assertRaises(InvalidTokenError):
                decrypt(token, "recovery_codes", text_type="json")

    def test_tampered_token_is_refused(self):
        """Changing one character of a valid token makes decryption fail, so the codes can't be altered unnoticed."""
        token = encrypt(RECOVERY_CODES, "recovery_codes", text_type="json")
        flipped = "A" if token[-2] != "A" else "B"
        tampered = token[:-2] + flipped + token[-1]

        with self.assertRaises(InvalidTokenError):
            decrypt(tampered, "recovery_codes", text_type="json")

    def test_totp_key_token_is_refused(self):
        """A token made with the TOTP key is refused, so the two kinds of secret can't be swapped."""
        token = encrypt(HEX_SECRET, "totp")

        with self.assertRaises(InvalidTokenError):
            decrypt(token, "recovery_codes", text_type="json")

    def test_garbage_token_is_refused(self):
        """A value that isn't a valid encrypted token raises InvalidTokenError."""
        with self.assertRaises(InvalidTokenError):
            decrypt("not-a-valid-token", "recovery_codes", text_type="json")
