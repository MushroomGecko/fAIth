import base64
import binascii
import json
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCMSIV
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from django.conf import settings

KEY_BYTES = 32
# RFC 5869 §3.1 recommends a random salt of length HashLen (64 bytes for SHA-512).
SALT_BYTES = 64
NONCE_BYTES = 12
TAG_BYTES = 16
TOKEN_VERSION = b"\x01"
MIN_TOKEN_BYTES = len(TOKEN_VERSION) + SALT_BYTES + NONCE_BYTES + TAG_BYTES

# Purpose labels bound into HKDF info and AES-GCM-SIV associated data so a token encrypted for one
# kind of secret can never decrypt as another, even if two settings accidentally share a key.
RECOVERY_CODE_PURPOSE = b"recovery_codes"
TOTP_PURPOSE = b"totp"
USERNAME_PURPOSE = b"username"
NOTE_PURPOSE = b"note"


class InvalidTokenError(Exception):
    """Raised when an encrypted token is malformed, tampered with, or made with a different key or purpose."""


def generate_encryption_key():
    """
    Generate a new 256-bit (32-byte) encryption key as a URL-safe base64 string.

    Returns:
        str: A 44-character URL-safe base64 key suitable for *_ENCRYPTION_KEY settings.
    """
    return base64.urlsafe_b64encode(os.urandom(KEY_BYTES)).decode("ascii")


def decode_encryption_key(key):
    """
    Decode and validate a 256-bit URL-safe base64 encryption key.

    Parameters:
        key (str | bytes): The base64url-encoded 32-byte key.

    Returns:
        bytes: The raw 32-byte key.

    Raises:
        ValueError: If the key is not valid canonical base64url or is not 32 bytes.
    """
    if isinstance(key, str):
        try:
            key_bytes = key.encode("ascii")
        except UnicodeEncodeError as error:
            raise ValueError("Encryption key must be ASCII base64url.") from error
    elif isinstance(key, bytes):
        key_bytes = key
    else:
        raise ValueError("Encryption key must be a str or bytes.")

    try:
        raw = base64.urlsafe_b64decode(key_bytes)
    except (binascii.Error, ValueError) as error:
        raise ValueError("Encryption key must be valid base64url.") from error

    if len(raw) != KEY_BYTES or base64.urlsafe_b64encode(raw) != key_bytes:
        raise ValueError("Encryption key must be 32 URL-safe base64-encoded bytes.")
    return raw


def _derive_key(master_key, salt, purpose):
    """
    Derive a one-time 256-bit AES key from master_key and a per-message salt using HKDF-SHA512.

    Parameters:
        master_key (bytes): The raw 32-byte master key.
        salt (bytes): The random per-message salt (64 bytes, matching SHA-512's HashLen).
        purpose (bytes): Domain-separation label passed as HKDF info.

    Returns:
        bytes: The derived 32-byte AES-256 key.
    """
    return HKDF(
        algorithm=hashes.SHA512(),
        length=KEY_BYTES,
        salt=salt,
        info=purpose,
    ).derive(master_key)


# Private helpers shared by every kind of encrypted value below. Each takes the name of the settings key
# and its purpose label, so a new kind of value only needs its key added to settings.py and a few wrappers.


def _encrypt_text(key_setting, purpose, text):
    """
    Encrypt a string with HKDF-SHA512 + AES-256-GCM-SIV using the key named in settings.

    Token layout (before base64url encoding):
        version (1 byte) || salt (64 bytes) || nonce (12 bytes) || ciphertext || tag (16 bytes)

    Parameters:
        key_setting (str): The name of the 256-bit key setting, e.g. "NOTE_ENCRYPTION_KEY".
        purpose (bytes): Domain-separation label bound into HKDF info and AEAD associated data.
        text (str): The plain text to encrypt.

    Returns:
        str: The encrypted token, as URL-safe base64 ASCII text.
    """
    master_key = decode_encryption_key(getattr(settings, key_setting))
    salt = os.urandom(SALT_BYTES)
    nonce = os.urandom(NONCE_BYTES)
    derived_key = _derive_key(master_key, salt, purpose)
    ciphertext = AESGCMSIV(derived_key).encrypt(nonce, text.encode("utf-8"), TOKEN_VERSION + salt + purpose)
    return base64.urlsafe_b64encode(TOKEN_VERSION + salt + nonce + ciphertext).decode("ascii")


def _decrypt_text(key_setting, purpose, token):
    """
    Decrypt a token with HKDF-SHA512 + AES-256-GCM-SIV using the key named in settings.

    Parameters:
        key_setting (str): The name of the 256-bit key setting.
        purpose (bytes): Domain-separation label that must match the one used during encryption.
        token (str): The encrypted token, as text.

    Returns:
        str: The plain text that was encrypted.

    Raises:
        InvalidTokenError: If the token is malformed, tampered with, or wasn't made with that key and purpose.
    """
    if not isinstance(token, str):
        raise InvalidTokenError("Token must be a string.")

    try:
        token_bytes = token.encode("ascii")
        raw = base64.urlsafe_b64decode(token_bytes)
    except (UnicodeEncodeError, binascii.Error, ValueError) as error:
        raise InvalidTokenError("Token is not valid base64url.") from error

    if len(raw) < MIN_TOKEN_BYTES or base64.urlsafe_b64encode(raw) != token_bytes:
        raise InvalidTokenError("Token is malformed.")

    version = raw[:1]
    if version != TOKEN_VERSION:
        raise InvalidTokenError("Unsupported token version.")

    salt_end = 1 + SALT_BYTES
    nonce_end = salt_end + NONCE_BYTES
    salt = raw[1:salt_end]
    nonce = raw[salt_end:nonce_end]
    ciphertext = raw[nonce_end:]

    master_key = decode_encryption_key(getattr(settings, key_setting))
    derived_key = _derive_key(master_key, salt, purpose)
    try:
        plaintext = AESGCMSIV(derived_key).decrypt(nonce, ciphertext, version + salt + purpose)
    except InvalidTag as error:
        raise InvalidTokenError("Token authentication failed.") from error

    try:
        return plaintext.decode("utf-8")
    except UnicodeDecodeError as error:
        raise InvalidTokenError("Decrypted payload is not valid UTF-8.") from error


# Recovery codes


async def encrypt_recovery_codes(codes):
    """
    Encrypt the recovery codes kept in the session during signup and recovery.

    Parameters:
        codes (list[str]): The plain-text recovery codes.

    Returns:
        str: The encrypted token, as text.
    """
    return _encrypt_text("RECOVERY_CODE_ENCRYPTION_KEY", RECOVERY_CODE_PURPOSE, json.dumps(codes))


async def decrypt_recovery_codes(token):
    """
    Decrypt the recovery codes kept in the session.

    Parameters:
        token (str): The encrypted token from the session.

    Returns:
        list[str]: The recovery codes.

    Raises:
        InvalidTokenError: If the token wasn't made with RECOVERY_CODE_ENCRYPTION_KEY.
    """
    return json.loads(_decrypt_text("RECOVERY_CODE_ENCRYPTION_KEY", RECOVERY_CODE_PURPOSE, token))


# TOTP (authenticator app) secrets


def encrypt_totp_key(hex_key):
    """
    Encrypt a hex-encoded TOTP secret for storage.

    Parameters:
        hex_key (str): The plain hex secret.

    Returns:
        str: The encrypted token, as text.
    """
    return _encrypt_text("TOTP_ENCRYPTION_KEY", TOTP_PURPOSE, hex_key)


def decrypt_totp_key(token):
    """
    Decrypt a stored TOTP secret.

    Parameters:
        token (str): The encrypted token from the database.

    Returns:
        str: The plain hex secret.

    Raises:
        InvalidTokenError: If the token wasn't made with TOTP_ENCRYPTION_KEY.
    """
    return _decrypt_text("TOTP_ENCRYPTION_KEY", TOTP_PURPOSE, token)


# Usernames


def encrypt_username(username):
    """
    Encrypt a username for storage in encrypted_username.

    Parameters:
        username (str): The username, already NFKC-normalized by User.set_username().

    Returns:
        str: The encrypted token, as text.
    """
    return _encrypt_text("USERNAME_ENCRYPTION_KEY", USERNAME_PURPOSE, username)


def decrypt_username(token):
    """
    Decrypt a username stored in encrypted_username.

    Parameters:
        token (str): The encrypted token from the database.

    Returns:
        str: The username as it was stored, which is the NFKC-normalized name.

    Raises:
        InvalidTokenError: If the token wasn't made with USERNAME_ENCRYPTION_KEY.
    """
    return _decrypt_text("USERNAME_ENCRYPTION_KEY", USERNAME_PURPOSE, token)


# Notes


def encrypt_note(note_text):
    """
    Encrypt the text of a note for storage in Note.encrypted_note.

    Parameters:
        note_text (str): The note as the user wrote it.

    Returns:
        str: The encrypted token, as text.
    """
    return _encrypt_text("NOTE_ENCRYPTION_KEY", NOTE_PURPOSE, note_text)


def decrypt_note(token):
    """
    Decrypt the text of a note stored in Note.encrypted_note.

    Parameters:
        token (str): The encrypted token from the database.

    Returns:
        str: The note as the user wrote it.

    Raises:
        InvalidTokenError: If the token wasn't made with NOTE_ENCRYPTION_KEY.
    """
    return _decrypt_text("NOTE_ENCRYPTION_KEY", NOTE_PURPOSE, token)
