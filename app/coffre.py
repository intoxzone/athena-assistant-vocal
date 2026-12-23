"""Coffre de Windows (DPAPI) : chiffre de petites données pour que SEUL ton compte Windows, sur CE PC, puisse les relire.

Utilisé pour le contenu privé de l'historique (mails, agenda, documents joints, quand [historique] garder_prive est vrai).
Rien à installer : c'est une fonction de Windows (crypt32.dll), appelée avec ctypes.

- Une copie de athena.db emportée sur un autre PC, ou lue par un autre compte Windows, ne donne qu'un bloc illisible.
- Limite : un programme qui tourne déjà sous TON compte peut déchiffrer comme Athena (c'est le principe du coffre de session).
- Après une réinstallation de Windows (ou un mot de passe réinitialisé par un administrateur), l'ancien contenu peut devenir
  illisible : Athena l'affiche alors comme « échange privé non disponible », sans erreur.
"""
import ctypes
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
    return sys.platform == "win32"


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
    """Chiffre `data` (octets) pour ton compte Windows. Lève CoffreError."""
    return _call(_crypt32.CryptProtectData if available() else None, data, "Athena")


def unprotect(data):
    """Déchiffre ce que protect() a produit, sur ce PC et sous ce compte seulement. Lève CoffreError."""
    return _call(_crypt32.CryptUnprotectData if available() else None, data, None)
