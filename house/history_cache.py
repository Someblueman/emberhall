"""Integrity receipts for publisher-owned state, separate from the Git journal."""
import hashlib
import hmac
import os
import re
import stat


KEY_NAME = "history-cache-integrity.key"
TEMP_NAME = re.compile(r"\.portion-[a-z0-9_]{8}\Z")


def cache_key(private):
    """Use a separate local key so rewriting a cached digest does not reseal it."""
    private.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = private / KEY_NAME
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        key = b""
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as stream:
                modes = os.fstat(stream.fileno())
                if stat.S_ISREG(modes.st_mode) and not modes.st_mode & 0o077 and modes.st_uid == os.getuid():
                    key = stream.read(33)
        except OSError:
            pass
        if len(key) == 32:
            return key
        # A stop can leave an incomplete key. Replace the directory entry
        # without following it, invalidating the publisher's old receipts.
        from .history_portion_publish import atomic_write
        key = os.urandom(32)
        atomic_write(path, key)
        return key
    with os.fdopen(fd, "wb") as stream:
        key = os.urandom(32)
        stream.write(key)
        stream.flush()
        os.fsync(stream.fileno())
    return key


def seal(body, key=None, purpose=b""):
    if key is None:
        return hashlib.sha256(body).digest()
    digest = hmac.new(key, purpose+b"\0", hashlib.sha256)
    digest.update(body)
    return digest.digest()


def valid(body, digest, key=None, purpose=b""):
    return isinstance(digest, bytes) and hmac.compare_digest(seal(body, key, purpose), digest)


def git_blob_oid(body):
    digest = hashlib.sha1(b"blob "+str(len(body)).encode()+b"\0")
    digest.update(body)
    return digest.hexdigest()


def clean_temps(folder):
    """Called under the publisher lock for its own cache directories."""
    try:
        for path in folder.iterdir():
            if TEMP_NAME.fullmatch(path.name):
                path.unlink(missing_ok=True)
    except OSError:
        pass
