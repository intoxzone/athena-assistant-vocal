"""Coffre de Windows (DPAPI) : chiffre de petites données pour que SEUL ton compte Windows, sur CE PC, puisse les relire.

Utilisé pour le contenu privé de l'historique (mails, agenda, documents joints, quand [historique] garder_prive est vrai).
Rien à installer : c'est une fonction de Windows (crypt32.dll), appelée avec ctypes.

- Une copie de athena.db emportée sur un autre PC, ou lue par un autre compte Windows, ne donne qu'un bloc illisible.
- Limite : un programme qui tourne déjà sous TON compte peut déchiffrer comme Athena (c'est le principe du coffre de session).
- Après une réinstallation de Windows (ou un mot de passe réinitialisé par un administrateur), l'ancien contenu peut devenir
  illisible : Athena l'affiche alors comme « échange privé non disponible », sans erreur.

Sous Linux, même principe avec le trousseau du bureau (GNOME Keyring, via la bibliothèque `keyring`) : il garde une clé principale
tirée au hasard, et les données sont chiffrées avec elle (AES-GCM, bibliothèque `cryptography`). Sans trousseau qui réponde, la clé
principale va dans un fichier lisible par ton seul compte (~/.local/share/athena/cle-coffre) : `etat()` le dit, pour le diagnostic.
"""
import base64
import ctypes
import os
import sys

ENTROPY = b"Athena-historique-v1"      # « sel » propre à Athena : un autre programme qui utilise DPAPI ne peut pas confondre ses données
_UI_FORBIDDEN = 0x01                   # jamais de fenêtre de Windows


class CoffreError(Exception):
    pass


if sys.platform == "win32":
    from ctypes import wintypes

    class _Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    _crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _P = ctypes.POINTER(_Blob)
    _crypt32.CryptProtectData.argtypes = [_P, wintypes.LPCWSTR, _P, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, _P]
    _crypt32.CryptProtectData.restype = wintypes.BOOL
    _crypt32.CryptUnprotectData.argtypes = [_P, ctypes.c_void_p, _P, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, _P]
    _crypt32.CryptUnprotectData.restype = wintypes.BOOL
    _kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    _kernel32.LocalFree.restype = ctypes.c_void_p


def available():
    if sys.platform == "win32": return True
    try:
        _linux_key()
        return True
    except CoffreError:
        return False


# ------------------------------------------------------------------ Linux : trousseau du bureau + AES-GCM
_SERVICE, _USER = "Athena", "cle-coffre"
_MAGIC = b"ATL1"                         # début d'un bloc chiffré sous Linux (un bloc de Windows ne commence jamais ainsi)
_key_cache = None


def _data_dir():
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "athena")


def _key_file():
    return os.path.join(_data_dir(), "cle-coffre")          # clé principale quand aucun trousseau ne répond (droits 600)


def _keyring_flag():
    return os.path.join(_data_dir(), "coffre-trousseau")     # « la clé est dans le trousseau » (aucun secret dedans)


def _write_private(path, data):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f: f.write(data)


def _linux_key():
    """Clé principale (32 octets). Ordre : fichier déjà créé, sinon trousseau, sinon création (trousseau, à défaut fichier).
    Si la clé a été mise dans le trousseau et qu'il ne répond pas aujourd'hui : erreur (surtout PAS de nouvelle clé, qui rendrait
    illisible tout ce qui a été chiffré avant)."""
    global _key_cache
    if _key_cache: return _key_cache
    try:
        if os.path.isfile(_key_file()):
            with open(_key_file(), "rb") as f: raw = f.read()
            key = base64.b64decode(raw.strip())
            if len(key) != 32: raise CoffreError("clé du coffre abîmée")
            _key_cache = key
            return key
    except (OSError, ValueError) as e:
        raise CoffreError(f"clé du coffre illisible ({e})") from e
    keyring_error = None
    try:
        import keyring
        stored = keyring.get_password(_SERVICE, _USER)
        if stored:
            key = base64.b64decode(stored)
            if len(key) != 32: raise CoffreError("clé du coffre abîmée dans le trousseau")
            _key_cache = key
            return key
        if os.path.isfile(_keyring_flag()):
            raise CoffreError("la clé du coffre a disparu du trousseau")
        key = os.urandom(32)
        text = base64.b64encode(key).decode("ascii")
        keyring.set_password(_SERVICE, _USER, text)
        if keyring.get_password(_SERVICE, _USER) != text: raise CoffreError("le trousseau n'a pas gardé la clé")
        try: _write_private(_keyring_flag(), b"cle dans le trousseau du bureau\n")
        except OSError: pass
        _key_cache = key
        return key
    except CoffreError:
        raise
    except Exception as e:                                   # pas de trousseau (ou verrouillé, ou refusé)
        keyring_error = e
    if os.path.isfile(_keyring_flag()):
        raise CoffreError(f"trousseau du bureau injoignable ({type(keyring_error).__name__})")
    key = os.urandom(32)
    try:
        _write_private(_key_file(), base64.b64encode(key) + b"\n")
    except OSError as e:
        raise CoffreError(f"coffre indisponible : ni trousseau ({type(keyring_error).__name__}), ni fichier ({e})") from e
    _key_cache = key
    return key


def etat():
    """Où est la clé du coffre, SANS rien créer ni déchiffrer (pour le diagnostic) : « windows », « trousseau », « fichier » ou « aucune »."""
    if sys.platform == "win32": return "windows"
    if os.path.isfile(_key_file()): return "fichier"
    if os.path.isfile(_keyring_flag()): return "trousseau"
    return "aucune"


def _linux_protect(data):
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError as e:
        raise CoffreError("bibliothèque cryptography absente : relance install.sh") from e
    nonce = os.urandom(12)
    return _MAGIC + nonce + AESGCM(_linux_key()).encrypt(nonce, bytes(data), ENTROPY)


def _linux_unprotect(data):
    data = bytes(data)
    if not data.startswith(_MAGIC) or len(data) < len(_MAGIC) + 12 + 16:
        raise CoffreError("bloc chiffré ailleurs (autre système ou autre PC)")
    try:
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError as e:
        raise CoffreError("bibliothèque cryptography absente : relance install.sh") from e
    nonce, body = data[len(_MAGIC):len(_MAGIC) + 12], data[len(_MAGIC) + 12:]
    try:
        return AESGCM(_linux_key()).decrypt(nonce, body, ENTROPY)
    except InvalidTag as e:
        raise CoffreError("bloc illisible avec la clé de ce compte") from e


def _blob(data):
    buf = ctypes.create_string_buffer(data, len(data))
    return _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf      # buf gardé en vie par l'appelant


def _call(func, data, *middle):
    if not available(): raise CoffreError("coffre de Windows indisponible sur ce système")
    if not isinstance(data, (bytes, bytearray)): raise CoffreError("données attendues en octets")
    inp, keep1 = _blob(bytes(data))
    ent, keep2 = _blob(ENTROPY)
    out = _Blob()
    if not func(ctypes.byref(inp), *middle, ctypes.byref(ent), None, None, _UI_FORBIDDEN, ctypes.byref(out)):
        raise CoffreError(f"refusé par Windows (erreur {ctypes.get_last_error()})")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        _kernel32.LocalFree(ctypes.cast(out.pbData, ctypes.c_void_p))


def protect(data):
    """Chiffre `data` (octets) pour ton compte (Windows : DPAPI ; Linux : trousseau + AES-GCM). Lève CoffreError."""
    if not isinstance(data, (bytes, bytearray)): raise CoffreError("données attendues en octets")
    if sys.platform != "win32": return _linux_protect(data)
    return _call(_crypt32.CryptProtectData if available() else None, data, "Athena")


def unprotect(data):
    """Déchiffre ce que protect() a produit, sur ce PC et sous ce compte seulement. Lève CoffreError."""
    if not isinstance(data, (bytes, bytearray)): raise CoffreError("données attendues en octets")
    if sys.platform != "win32": return _linux_unprotect(data)
    return _call(_crypt32.CryptUnprotectData if available() else None, data, None)
