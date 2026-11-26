"""Posta kutusu şifreleri için simetrik şifreleme (Fernet + HKDF/SHA-256)."""

import base64
import binascii
import logging

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

log = logging.getLogger("flowpilot.crypto")

_HKDF_SALT = b"flowpilot-mailbox-encryption-v1"
_HKDF_INFO = b"fernet-key"


class SecretDecryptError(Exception):
    """Şifrelenmiş değer çözülemedi (anahtar değişmiş veya veri bozuk)."""


def _derive_fernet_key(raw: str) -> bytes:
    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=_HKDF_SALT,
        info=_HKDF_INFO,
    )
    return base64.urlsafe_b64encode(hkdf.derive(raw.encode("utf-8")))


def _build_fernet(encryption_key: str, secret_key: str) -> Fernet:
    key = encryption_key.strip()
    if key:
        key_bytes = key.encode("utf-8")
        try:
            decoded = base64.urlsafe_b64decode(key_bytes)
            if len(decoded) == 32:
                return Fernet(key_bytes)
        except (ValueError, binascii.Error):
            pass
        return Fernet(_derive_fernet_key(key))
    return Fernet(_derive_fernet_key(secret_key))


def encrypt_secret(plaintext: str, *, encryption_key: str, secret_key: str) -> str:
    """Düz metin şifreyi Fernet ile şifreler."""
    fernet = _build_fernet(encryption_key, secret_key)
    return fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_secret(ciphertext: str, *, encryption_key: str, secret_key: str) -> str:
    """Şifrelenmiş metni çözer; anahtar uyuşmazsa `SecretDecryptError` yükseltir."""
    fernet = _build_fernet(encryption_key, secret_key)
    try:
        return fernet.decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError) as exc:
        raise SecretDecryptError("Şifre okunamadı, yeniden girin.") from exc


def warn_if_default_encryption_key(*, env: str, encryption_key: str) -> None:
    """Geliştirme dışında `FLOWPILOT_ENCRYPTION_KEY` boşsa açılışta uyarır."""
    if env != "development" and not encryption_key.strip():
        log.warning(
            "FLOWPILOT_ENCRYPTION_KEY ayarlı değil; posta kutusu şifreleri "
            "FLOWPILOT_SECRET_KEY değerinden türetilen anahtarla şifrelenecek."
        )
