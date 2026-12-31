"""Streaming, account-bound or passphrase-protected authenticated archive. Never emit a plaintext ZIP.

The random per-archive AES key is wrapped by the existing OS secretstore.
Portable recovery derives a separate AES key with PBKDF2-HMAC-SHA256.
The complete header is authenticated as GCM AAD.
Decryption is isolated in a bounded spool until authentication succeeds.
"""
from __future__ import annotations

import base64
import hashlib
import os
import struct
import tempfile
from contextlib import contextmanager
from pathlib import Path

MAGIC = b"AYATBAK1"
PORTABLE_MAGIC = b"AYATBAK2"
PORTABLE_SUFFIX = ".ayatportable"
PORTABLE_ITERATIONS = 600_000
SUFFIX = ".ayatbak"
KEY_NAME = "personal_backup_archive_v1"
MAX_ARCHIVE = 514 * 1024 * 1024
MAX_WRAPPED = 16384
CHUNK = 65536
TAG_SIZE = 16


def _cipher(key, nonce, tag=None):
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    return Cipher(algorithms.AES(key), modes.GCM(nonce, tag))


def _exact(stream, size):
    value = stream.read(size)
    if len(value) != size:
        raise ValueError("Truncated protected backup")
    return value


def _unwrap(stored):
    from core import secretstore
    if not secretstore.is_protected(stored):
        raise ValueError("Backup key is not protected")
    plain = secretstore.reveal(stored, KEY_NAME, cache=False)
    try:
        key = base64.b64decode(plain, validate=True)
    except Exception as exc:
        raise ValueError("Backup key unavailable on this account") from exc
    if len(key) != 32:
        raise ValueError("Backup key unavailable on this account")
    return key


def _portable_key(passphrase, salt):
    if not isinstance(passphrase, str) or not 12 <= len(passphrase) <= 256:
        raise ValueError("Portable recovery requires a unique passphrase of 12–256 characters")
    return hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt,
                              PORTABLE_ITERATIONS, dklen=32)


class _EncryptedWriter:
    def __init__(self, stream, *, passphrase=None):
        nonce = os.urandom(12)
        if passphrase is not None:
            salt = os.urandom(16)
            key = _portable_key(passphrase, salt)
            header = PORTABLE_MAGIC + salt + nonce
        else:
            from core import secretstore
            key = os.urandom(32)
            stored = secretstore.protect(base64.b64encode(key).decode("ascii"), KEY_NAME)
            if _unwrap(stored) != key:
                raise ValueError("Backup key protection failed")
            wrapped = stored.encode("ascii")
            if not 1 <= len(wrapped) <= MAX_WRAPPED:
                raise ValueError("Invalid protected backup key length")
            header = MAGIC + struct.pack(">I", len(wrapped)) + wrapped + nonce
        self.stream = stream
        self.encryptor = _cipher(key, nonce).encryptor()
        self.encryptor.authenticate_additional_data(header)
        self.stream.write(header)
        self.count = 0

    def write(self, data):
        size = len(data)
        if self.count + size > MAX_ARCHIVE:
            raise ValueError("Protected backup exceeds safety limit")
        self.stream.write(self.encryptor.update(data))
        self.count += size
        return size

    def tell(self):
        return self.count

    def flush(self):
        self.stream.flush()

    def finish(self):
        self.stream.write(self.encryptor.finalize())
        self.stream.write(self.encryptor.tag)
        self.stream.flush()


@contextmanager
def encrypted_writer(path: Path, *, passphrase=None):
    """A write-only, non-seekable stream suitable for zipfile.ZipFile."""
    with Path(path).open("xb") as stream:
        sink = _EncryptedWriter(stream, passphrase=passphrase)
        yield sink
        sink.finish()
        os.fsync(stream.fileno())


@contextmanager
def decrypted_archive(path: Path, *, passphrase=None):
    """Yield a seekable ZIP stream only after the full archive authenticates."""
    with Path(path).open("rb") as source:
        magic = _exact(source, len(MAGIC))
        if magic == PORTABLE_MAGIC:
            salt = _exact(source, 16)
            nonce = _exact(source, 12)
            key = _portable_key(passphrase, salt)
            header = magic + salt + nonce
        elif magic == MAGIC and passphrase is None:
            packed = _exact(source, 4)
            size = struct.unpack(">I", packed)[0]
            if not 1 <= size <= MAX_WRAPPED:
                raise ValueError("Invalid protected backup key length")
            wrapped = _exact(source, size)
            nonce = _exact(source, 12)
            key = _unwrap(wrapped.decode("ascii"))
            header = magic + packed + wrapped + nonce
        else:
            raise ValueError("Invalid protected backup header or recovery mode")
        offset = source.tell()
        source.seek(0, os.SEEK_END)
        body = source.tell() - offset - TAG_SIZE
        if not 0 < body <= MAX_ARCHIVE:
            raise ValueError("Invalid protected backup size")
        source.seek(-TAG_SIZE, os.SEEK_END)
        tag = _exact(source, TAG_SIZE)
        source.seek(offset)
        decryptor = _cipher(key, nonce, tag).decryptor()
        decryptor.authenticate_additional_data(header)
        # Keep ordinary small backups in RAM; large ones spill to an OS
        # temporary file deleted on close. Never parse or restore before tag check.
        with tempfile.SpooledTemporaryFile(max_size=4 * 1024 * 1024, mode="w+b") as plain:
            remaining = body
            while remaining:
                part = _exact(source, min(CHUNK, remaining))
                plain.write(decryptor.update(part))
                remaining -= len(part)
            try:
                plain.write(decryptor.finalize())
            except Exception as exc:
                raise ValueError("Protected backup authentication failed") from exc
            plain.seek(0)
            yield plain
