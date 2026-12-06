"""Public demo mode: master write gate, player session creation and the setup-config flag."""

from __future__ import annotations

import re
from http import HTTPStatus
from pathlib import Path

import pytest
from fastapi.routing import APIRoute
from test_api import _make_client
from test_api_deps import _restore_state as _restore_state

from dnd_simulator.adapters.api.app import app

TOKEN = "demo-master-secret"
_MUTATING = {"POST", "PUT", "PATCH", "DELETE"}


def _mutating_master_routes() -> list[tuple[str, str]]:
    routes: list[tuple[str, str]] = []
    for route in app.routes:
        if isinstance(route, APIRoute) and route.path.startswith("/api/master/"):
            path = re.sub(r"\{[^}]+\}", "x", route.path)
            routes.extend((method, path) for method in sorted(route.methods & _MUTATING))
    return routes


MUTATING_MASTER_ROUTES = _mutating_master_routes()


@pytest.fixture(autouse=True)
def _seed_rngs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DND_WORLD_SEED", "42")
    monkeypatch.setenv("DND_DICE_SEED", "42")


@pytest.fixture
def public_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DND_PUBLIC_DEMO", "1")
    monkeypatch.setenv("DND_MASTER_TOKEN", TOKEN)


def test_route_enumeration_finds_every_master_router() -> None:
    assert ("POST", "/api/master/sessions") in MUTATING_MASTER_ROUTES
    assert ("DELETE", "/api/master/worlds/x") in MUTATING_MASTER_ROUTES
    assert ("PUT", "/api/master/worlds/x/entities/x/x") in MUTATING_MASTER_ROUTES


@pytest.mark.usefixtures("public_mode")
@pytest.mark.parametrize(("method", "path"), MUTATING_MASTER_ROUTES)
def test_public_mode_refuses_mutating_master_route_without_token(tmp_path: Path, method: str, path: str) -> None:
    client, service = _make_client(tmp_path)

    response = client.request(method, path, json={})

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert service.list_sessions() == []


@pytest.mark.usefixtures("public_mode")
@pytest.mark.parametrize(("method", "path"), MUTATING_MASTER_ROUTES)
def test_public_mode_refuses_mutating_master_route_with_wrong_token(tmp_path: Path, method: str, path: str) -> None:
    client, service = _make_client(tmp_path)

    response = client.request(method, path, json={}, headers={"Authorization": "Bearer wrong-token"})

    assert response.status_code == HTTPStatus.FORBIDDEN
    assert service.list_sessions() == []


@pytest.mark.usefixtures("public_mode")
@pytest.mark.parametrize("authorization", ["Basic ZGVtbzpkZW1v", "Bearer", TOKEN])
def test_public_mode_treats_non_bearer_authorization_as_missing(tmp_path: Path, authorization: str) -> None:
    client, _ = _make_client(tmp_path)

    response = client.post("/api/master/sessions", json={}, headers={"Authorization": authorization})

    assert response.status_code == HTTPStatus.UNAUTHORIZED


@pytest.mark.usefixtures("public_mode")
def test_public_mode_right_token_creates_and_deletes_session(tmp_path: Path) -> None:
    client, service = _make_client(tmp_path)
    auth = {"Authorization": f"Bearer {TOKEN}"}

    created = client.post("/api/master/sessions", json={"lang": "ru"}, headers=auth)
    assert created.status_code == HTTPStatus.OK
    sid = created.json()["session_id"]
    assert service.get_session(sid).lang == "ru"

    deleted = client.delete(f"/api/master/sessions/{sid}", headers=auth)
    assert deleted.status_code == HTTPStatus.OK
    assert service.list_sessions() == []


@pytest.mark.usefixtures("public_mode")
def test_public_mode_keeps_master_reads_open(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path)

    response = client.get("/api/master/worlds")

    assert response.status_code == HTTPStatus.OK
    assert any(world["id"] == "sword_vale" for world in response.json())


@pytest.mark.parametrize("authorization", [None, f"Bearer {TOKEN}"])
def test_public_mode_without_master_token_refuses_every_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, authorization: str | None
) -> None:
    monkeypatch.setenv("DND_PUBLIC_DEMO", "1")
    monkeypatch.delenv("DND_MASTER_TOKEN", raising=False)
    client, service = _make_client(tmp_path)
    headers = {"Authorization": authorization} if authorization else {}

    response = client.post("/api/master/sessions", json={}, headers=headers)

    assert response.status_code == (HTTPStatus.UNAUTHORIZED if authorization is None else HTTPStatus.FORBIDDEN)
    assert service.list_sessions() == []


@pytest.mark.parametrize("flag", [None, "0", "true", "yes"])
def test_master_writes_need_no_token_outside_public_mode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, flag: str | None
) -> None:
    if flag is None:
        monkeypatch.delenv("DND_PUBLIC_DEMO", raising=False)
    else:
        monkeypatch.setenv("DND_PUBLIC_DEMO", flag)
    monkeypatch.setenv("DND_MASTER_TOKEN", TOKEN)
    client, _ = _make_client(tmp_path)

    created = client.post("/api/master/sessions", json={})
    assert created.status_code == HTTPStatus.OK

    deleted = client.delete(f"/api/master/sessions/{created.json()['session_id']}")
    assert deleted.status_code == HTTPStatus.OK


@pytest.mark.usefixtures("public_mode")
def test_player_session_route_starts_session_without_token(tmp_path: Path) -> None:
    client, service = _make_client(tmp_path)

    response = client.post("/api/player/sessions", json={"world_name": "sword_vale", "lang": "ru"})

    assert response.status_code == HTTPStatus.OK
    body = response.json()
    session = service.get_session(body["session_id"])
    assert session.lang == "ru"
    assert set(body) == {"session_id", "player_name", "player_location", "time"}


def test_player_and_master_session_routes_answer_the_same_shape(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("DND_PUBLIC_DEMO", raising=False)
    client, _ = _make_client(tmp_path)

    player = client.post("/api/player/sessions", json={"world_name": "sword_vale", "lang": "en"}).json()
    master = client.post("/api/master/sessions", json={"world_name": "sword_vale", "lang": "en"}).json()

    assert player["session_id"] != master["session_id"]
    assert {k: v for k, v in player.items() if k != "session_id"} == {
        k: v for k, v in master.items() if k != "session_id"
    }


@pytest.mark.parametrize(("flag", "expected"), [(None, False), ("0", False), ("1", True)])
def test_setup_config_reports_public_demo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, flag: str | None, expected: bool
) -> None:
    if flag is None:
        monkeypatch.delenv("DND_PUBLIC_DEMO", raising=False)
    else:
        monkeypatch.setenv("DND_PUBLIC_DEMO", flag)
    client, _ = _make_client(tmp_path)

    response = client.get("/api/player/setup-config")

    assert response.status_code == HTTPStatus.OK
    assert response.json()["public_demo"] is expected


def _world_read_routes() -> list[str]:
    prefix = "/api/master/worlds/{world_id}"
    paths: list[str] = []
    for route in app.routes:
        if isinstance(route, APIRoute) and "GET" in route.methods and route.path.startswith(prefix):
            rest = route.path.removeprefix(prefix)
            paths.append("/api/master/worlds/test_vale" + re.sub(r"\{[^}]+\}", "x", rest))
    return paths


WORLD_READ_ROUTES = _world_read_routes()


def test_world_read_enumeration_finds_every_world_router() -> None:
    assert "/api/master/worlds/test_vale" in WORLD_READ_ROUTES
    assert "/api/master/worlds/test_vale/manifest" in WORLD_READ_ROUTES
    assert "/api/master/worlds/test_vale/layers/x/files/x" in WORLD_READ_ROUTES
    assert "/api/master/worlds/test_vale/entities/x/x" in WORLD_READ_ROUTES
    assert "/api/master/worlds/test_vale/refs/x" in WORLD_READ_ROUTES


@pytest.mark.usefixtures("public_mode")
@pytest.mark.parametrize("authorization", [None, f"Bearer {TOKEN}"])
@pytest.mark.parametrize("path", WORLD_READ_ROUTES)
def test_public_mode_hides_every_world_read_outside_allowlist(
    tmp_path: Path, path: str, authorization: str | None
) -> None:
    client, _ = _make_client(tmp_path)
    headers = {"Authorization": authorization} if authorization else {}

    response = client.get(path, headers=headers)

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert "'test_vale'" in response.json()["detail"]


@pytest.mark.usefixtures("public_mode")
@pytest.mark.parametrize("path", ["/api/master/worlds/sword_vale", "/api/master/worlds/sword_vale/manifest"])
def test_public_mode_serves_allowlisted_world_reads(tmp_path: Path, path: str) -> None:
    client, _ = _make_client(tmp_path)

    assert client.get(path).status_code == HTTPStatus.OK


@pytest.mark.usefixtures("public_mode")
def test_public_mode_lists_only_default_allowlisted_world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DND_WORLD_ALLOWLIST", raising=False)
    client, _ = _make_client(tmp_path)

    response = client.get("/api/master/worlds")

    assert [world["id"] for world in response.json()] == ["sword_vale"]


@pytest.mark.usefixtures("public_mode")
def test_public_mode_lists_allowlist_in_its_order_with_whitespace_trimmed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DND_WORLD_ALLOWLIST", " test_vale , no_such_world,sword_vale ")
    client, _ = _make_client(tmp_path)

    worlds = client.get("/api/master/worlds").json()
    manifest = client.get("/api/master/worlds/test_vale/manifest")

    assert [world["id"] for world in worlds] == ["test_vale", "sword_vale"]
    assert manifest.status_code == HTTPStatus.OK


@pytest.mark.usefixtures("public_mode")
def test_public_mode_with_empty_allowlist_is_a_configuration_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DND_WORLD_ALLOWLIST", " , ")
    client, _ = _make_client(tmp_path)

    with pytest.raises(ValueError, match="DND_WORLD_ALLOWLIST names no world"):
        client.get("/api/master/worlds")


@pytest.mark.usefixtures("public_mode")
@pytest.mark.parametrize(
    ("path", "headers"),
    [
        ("/api/player/sessions", {}),
        ("/api/master/sessions", {"Authorization": f"Bearer {TOKEN}"}),
    ],
)
def test_public_mode_refuses_session_start_outside_allowlist(
    tmp_path: Path, path: str, headers: dict[str, str]
) -> None:
    client, service = _make_client(tmp_path)

    response = client.post(path, json={"world_name": "test_vale"}, headers=headers)

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert "'test_vale'" in response.json()["detail"]
    assert service.list_sessions() == []


def test_world_allowlist_does_not_apply_outside_public_mode(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DND_PUBLIC_DEMO", raising=False)
    monkeypatch.setenv("DND_WORLD_ALLOWLIST", "sword_vale")
    client, service = _make_client(tmp_path)

    worlds = client.get("/api/master/worlds").json()
    world = client.get("/api/master/worlds/test_vale")
    manifest = client.get("/api/master/worlds/test_vale/manifest")
    started = client.post("/api/player/sessions", json={"world_name": "test_vale"})

    assert {"sword_vale", "test_vale", "level_up_test"} <= {w["id"] for w in worlds}
    assert world.status_code == HTTPStatus.OK
    assert manifest.status_code == HTTPStatus.OK
    assert started.status_code == HTTPStatus.OK
    assert service.get_session(started.json()["session_id"]).world_name == "test_vale"


@pytest.mark.usefixtures("public_mode")
def test_player_lang_route_sets_session_language_without_token(tmp_path: Path) -> None:
    client, service = _make_client(tmp_path)
    sid = client.post("/api/player/sessions", json={"world_name": "sword_vale", "lang": "en"}).json()["session_id"]

    response = client.put(f"/api/player/sessions/{sid}/lang", json={"lang": "ru"})

    assert response.status_code == HTTPStatus.OK
    assert service.get_session(sid).lang == "ru"


def test_player_and_master_lang_routes_answer_the_same(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DND_PUBLIC_DEMO", raising=False)
    client, service = _make_client(tmp_path)
    english = {"world_name": "sword_vale", "lang": "en"}
    player_sid = client.post("/api/player/sessions", json=english).json()["session_id"]
    master_sid = client.post("/api/player/sessions", json=english).json()["session_id"]

    player = client.put(f"/api/player/sessions/{player_sid}/lang", json={"lang": "ru"})
    master = client.put(f"/api/master/sessions/{master_sid}/lang", json={"lang": "ru"})
    missing = client.put("/api/player/sessions/no-such-session/lang", json={"lang": "ru"})
    invalid = client.put(f"/api/player/sessions/{player_sid}/lang", json={})

    assert (player.status_code, player.json()) == (master.status_code, master.json())
    assert service.get_session(player_sid).lang == service.get_session(master_sid).lang == "ru"
    assert missing.status_code == HTTPStatus.NOT_FOUND
    assert invalid.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
