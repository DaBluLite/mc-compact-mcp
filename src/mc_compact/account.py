"""Authenticated, fixed-route access to the Monsieur Cuisine account."""

import json
import os
from pathlib import Path
from uuid import uuid4

import httpx
from filelock import FileLock, Timeout
from monsieur_cuisine_cli.api import auth

from .recipes import COMPACT_ID, Locale, Recipe

RECIPES = "/api/v3/auth/user/recipes"
LOGIN = "Sign in with ./deploy.sh login on the Docker host or uv run monsieur-cuisine-cli auth login for local stdio."


def session_path() -> Path:
    return Path(os.getenv("MC_SESSION_FILE", auth._session_path())).expanduser().resolve()


def _token(path: Path) -> str:
    try:
        token = json.loads(path.read_text(encoding="utf-8"))["accessToken"]
        if isinstance(token, str) and token and token.isascii() and token.isprintable():
            return token
    except (OSError, KeyError, TypeError, ValueError):
        pass
    raise RuntimeError(LOGIN)


def _request(method: str, route: str, locale: Locale, *, body=None) -> dict:
    path = session_path()
    if not path.is_file():
        raise RuntimeError(LOGIN)
    # Refresh rotates the session. Serialize it across local MCP processes.
    try:
        with FileLock(str(path) + ".lock", timeout=10):
            for attempt in range(2):
                response = httpx.request(
                    method,
                    auth.API_BASE + route,
                    json=body,
                    headers={
                        "Authorization": "Bearer " + _token(path),
                        "Accept-Language": locale,
                        "Device-Type": "android",
                        "AppMinorVersion": auth.APP_VERSION_CODE,
                        "x-preprod-key": auth.PREPROD_KEY,
                        "X-Request-ID": str(uuid4()),
                    },
                    timeout=30,
                    follow_redirects=False,
                )
                try:
                    result = response.json()
                except ValueError:
                    result = {}
                if not isinstance(result, dict):
                    result = {}
                code = result.get("code")
                expired = (response.status_code == 401 or code not in (0, None)) and (
                    "token expired" in str(result.get("message", "")).lower()
                )
                if expired and not attempt:
                    try:
                        auth.renew(session_file=str(path), language=locale)
                    except (RuntimeError, ValueError, OSError, TypeError, AttributeError):
                        raise RuntimeError(LOGIN) from None
                    continue
                if response.status_code == 401 or expired:
                    raise RuntimeError(LOGIN)
                if not response.is_success or code != 0:
                    detail = f", API code {code}" if type(code) is int else ""
                    raise RuntimeError(
                        f"Monsieur Cuisine rejected the request or returned an "
                        f"unexpected response (HTTP {response.status_code}{detail})."
                    )
                data = result.get("data") or {}
                if not isinstance(data, dict):
                    raise TypeError("Unexpected account response.")
                return data
    except (httpx.HTTPError, OSError, Timeout):
        raise RuntimeError("Could not reach Monsieur Cuisine or lock the local session.") from None
    raise RuntimeError(LOGIN)


def _summary(item: dict) -> dict:
    return {
        "id": item.get("id"),
        "title": item.get("title") or item.get("name"),
        "status": item.get("status"),
        "locale": item.get("languageLocale"),
    }


def _get(recipe_id: int, locale: Locale) -> dict:
    item = _request("GET", f"{RECIPES}/{recipe_id}", locale).get("recipe")
    if not isinstance(item, dict) or item.get("id") != recipe_id:
        raise RuntimeError("Recipe not found in your account.")
    return item


def create(recipe: Recipe) -> dict:
    body = recipe.payload()
    try:
        item = _request("POST", RECIPES + "/", recipe.locale, body=body).get("recipe")
        if not isinstance(item, dict) or type(item.get("id")) is not int or item["id"] < 1:
            raise RuntimeError("No recipe ID returned.")
    except RuntimeError as error:
        raise RuntimeError(
            f"{error} Check My Recipes in the app before retrying to avoid duplicate drafts."
        ) from None
    return _summary(item)


def publish_private(recipe_id: int, locale: Locale) -> dict:
    item = _get(recipe_id, locale)
    if item.get("status") != "draft" or not any(
        d.get("id") == COMPACT_ID for d in item.get("deviceTypes") or [] if isinstance(d, dict)
    ):
        raise ValueError("Only your Compact drafts can be published privately.")
    _request("PATCH", f"{RECIPES}/{recipe_id}", locale, body={"status": "private-publish"})
    saved = _get(recipe_id, locale)
    if saved.get("status") != "private-publish":
        raise RuntimeError("Private publication unconfirmed. Check My Recipes in the app.")
    return _summary(saved)
