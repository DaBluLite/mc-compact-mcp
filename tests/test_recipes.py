import json
from typing import get_args

import httpx
import pytest
from pydantic import ValidationError

from mc_compact import account
from mc_compact.recipes import Locale, Recipe, Step, options


@pytest.fixture
def recipe():
    return Recipe(
        title="Dill yoghurt",
        servings=2,
        preparation_minutes=2,
        total_minutes=3,
        ingredients=[{"name": "yoghurt", "amount": "150", "unit": "g"}, {"name": "dill"}],
        steps=[
            {"instruction": "Weigh yoghurt.", "settings": {"weight_g": 150}},
            {"instruction": "Add dill."},
            {"instruction": "Mix.", "settings": {"seconds": 12, "speed": 2, "reverse": True}},
        ],
    )


@pytest.mark.parametrize("locale", get_args(Locale))
def test_locale_options(locale):
    assert ("γρ." if locale == "el-GR" else "g") in options(locale)["ingredient_units"]
    assert options(locale)["serving_units"]


@pytest.mark.parametrize(
    "settings",
    [
        {"weight_g": 3001},
        {"weight_g": -1},
        {"seconds": 1, "speed": 0},
        {"seconds": 601, "speed": 7},
        {"seconds": 5401, "speed": 2},
        {"seconds": 1, "speed": True},
        {"seconds": 1, "speed": 4, "temperature_c": 37},
        {"seconds": 1, "speed": 4, "reverse": True},
        {"seconds": 1, "speed": 1, "temperature_c": 43},
        {"seconds": 1, "speed": 2, "weight_g": 25},
        {"speed": 1, "seconds": 2, "start": True},
    ],
)
def test_bad_machine_step(settings):
    with pytest.raises(ValidationError):
        Step(instruction="Blend", settings=settings)


@pytest.fixture
def session(monkeypatch, tmp_path):
    path = tmp_path / "session.json"
    path.write_text(json.dumps({"accessToken": "private-token"}))
    monkeypatch.setenv("MC_SESSION_FILE", str(path))
    return path


def test_create_draft(monkeypatch, session, recipe):
    def post(method, url, **kwargs):
        assert (method, url) == ("POST", "https://mc-api.tecpal.com/api/v3/auth/user/recipes/")
        assert kwargs["headers"]["Authorization"] == "Bearer private-token"
        assert not kwargs["follow_redirects"]
        payload = kwargs["json"]
        assert payload["deviceTypeIds"] == [776]
        assert payload["status"] == "draft" and not payload["allowSocialSharing"]
        size = payload["servingSizes"][0]
        assert size["unit"] == "servings"
        assert size["ingredientGroups"][0]["ingredients"][0]["amount"] == "150"
        weigh, manual, mix = size["steps"]
        assert weigh["mode"]["deviceSettings"] == [{"order": 0, "weight": 150}]
        assert "mode" not in manual
        assert mix["mode"] == {
            "type": "customized",
            "modeSetting": None,
            "deviceSettings": [
                {"order": 0, "speed": 2, "temperature": 0, "time": 12, "clockwise": False}
            ],
        }
        return httpx.Response(
            200, json={"code": 0, "data": {"recipe": {"id": 42, **payload, "author": "private"}}}
        )

    monkeypatch.setattr(httpx, "request", post)
    assert account.create(recipe) == {
        "id": 42,
        "status": "draft",
        "title": recipe.title,
        "locale": "en-US",
    }


def test_incomplete_response_and_redaction(monkeypatch, session, recipe):
    calls = []

    def reject(*args, **kwargs):
        calls.append(args)
        return httpx.Response(200, json={"code": 40004, "message": "private-token"})

    monkeypatch.setattr(httpx, "request", reject)
    with pytest.raises(RuntimeError, match="40004") as error:
        account.create(recipe)
    assert "private-token" not in str(error.value)
    assert len(calls) == 1


def test_refresh_rotates_session(monkeypatch, session):
    def get(method, url, **kwargs):
        if kwargs["headers"]["Authorization"] == "Bearer private-token":
            return httpx.Response(401, json={"code": 10009, "message": "Token expired"})
        assert kwargs["headers"]["Authorization"] == "Bearer fresh"
        return httpx.Response(
            200, json={"code": 0, "data": {"recipe": {"id": 1, "title": "Token expired"}}}
        )

    def renew(**kwargs):
        assert kwargs["session_file"] == str(session)
        session.write_text(json.dumps({"accessToken": "fresh"}))

    monkeypatch.setattr(account.auth, "renew", renew)
    monkeypatch.setattr(httpx, "request", get)
    assert account._get(1, "en-US")["id"] == 1


def test_publish_owned_compact_only(monkeypatch):
    draft = {"id": 1, "title": "Example", "status": "draft", "deviceTypes": [{"id": 13}]}
    calls = []

    def request(method, route, locale, body=None):
        calls.append(method)
        assert route == "/api/v3/auth/user/recipes/1"
        if method == "PATCH":
            assert body == {"status": "private-publish"}
            draft.update(body)
            return {}
        return {"recipe": draft.copy()}

    monkeypatch.setattr(account, "_request", request)
    with pytest.raises(ValueError):
        account.publish_private(1, "en-US")
    assert calls == ["GET"]
    draft["deviceTypes"] = [{"id": 776}]
    assert account.publish_private(1, "en-US")["status"] == "private-publish"
    assert calls[1:] == ["GET", "PATCH", "GET"]


def test_no_write_on_invalid_units(monkeypatch, recipe):
    monkeypatch.setattr(account, "_request", lambda *a, **kw: pytest.fail("unexpected write"))
    recipe.ingredients[0].unit = "unknown"
    with pytest.raises(RuntimeError, match="not available"):
        account.create(recipe)
