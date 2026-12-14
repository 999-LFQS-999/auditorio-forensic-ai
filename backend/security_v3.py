"""Autenticación JWT HS256, hashing PBKDF2-SHA256 y dependencias RBAC sin dependencias externas."""

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Any, Callable, Dict, Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

ROLES = ("admin", "operador", "secretario", "auditor")
ROLE_LABELS = {
    "admin": "Director Forense",
    "operador": "Operador de Sala",
    "secretario": "Secretario / Editor de Actas",
    "auditor": "Auditor / Fiscal (Solo Lectura + RAG)",
}

_JWT_SECRET = os.getenv("AUDITORIO_JWT_SECRET", "auditorio-forensic-dev-secret-change-in-prod")
_JWT_TTL_SECONDS = int(os.getenv("AUDITORIO_JWT_TTL_SECONDS", "43200"))
_PBKDF2_ITERATIONS = 120_000
_bearer_scheme = HTTPBearer(auto_error=False)


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def hash_password(password: str, salt_hex: Optional[str] = None) -> str:
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algo, iters_str, salt_hex, expected_hex = encoded.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(iters_str),
        )
        return hmac.compare_digest(dk.hex(), expected_hex)
    except Exception:
        return False


def create_access_token(
    subject: str,
    role: str,
    user_id: int,
    full_name: str = "",
    ttl_seconds: int = _JWT_TTL_SECONDS,
    secret: str = _JWT_SECRET,
) -> str:
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": subject,
        "role": role,
        "uid": user_id,
        "name": full_name,
        "iat": now,
        "exp": now + ttl_seconds,
    }
    h_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{h_b64}.{p_b64}".encode("ascii")
    sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{h_b64}.{p_b64}.{_b64url_encode(sig)}"


def verify_access_token(token: str, secret: str = _JWT_SECRET) -> Dict[str, Any]:
    try:
        parts = token.split(".")
        if len(parts) != 3:
            raise ValueError("Token malformado")
        h_b64, p_b64, s_b64 = parts
        signing_input = f"{h_b64}.{p_b64}".encode("ascii")
        expected_sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
        provided_sig = _b64url_decode(s_b64)
        if not hmac.compare_digest(expected_sig, provided_sig):
            raise ValueError("Firma inválida")
        payload = json.loads(_b64url_decode(p_b64).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            raise ValueError("Token expirado")
        if payload.get("role") not in ROLES:
            raise ValueError("Rol inválido")
        return payload
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Token inválido") from exc


def make_auth_dependencies(get_user_by_email: Callable[[str], Optional[Dict[str, Any]]]):
    """Construye dependencias get_current_user y require_roles ligadas a un CustodyStore concreto."""

    async def get_current_user(
        credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    ) -> Dict[str, Any]:
        if credentials is None or credentials.scheme.lower() != "bearer":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Autenticación requerida (Bearer JWT)",
            )
        try:
            payload = verify_access_token(credentials.credentials)
        except ValueError as err:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=str(err),
            ) from err

        user = get_user_by_email(str(payload.get("sub", "")))
        if not user or not user.get("is_active"):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Usuario inactivo o inexistente",
            )
        return {
            "id": user["id"],
            "email": user["email"],
            "full_name": user["full_name"],
            "role": user["role"],
            "role_label": ROLE_LABELS.get(user["role"], user["role"]),
        }

    def require_roles(*allowed_roles: str):
        async def _guard(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
            if current_user["role"] not in allowed_roles:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Permiso denegado para rol '{current_user['role']}'. Requerido: {', '.join(allowed_roles)}",
                )
            return current_user

        return _guard

    return get_current_user, require_roles
