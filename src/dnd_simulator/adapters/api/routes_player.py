from __future__ import annotations

import dataclasses
from http import HTTPStatus

from fastapi import APIRouter, HTTPException

from dnd_simulator.adapters.api.deps import get_service
from dnd_simulator.adapters.api.public_demo import public_demo_enabled
from dnd_simulator.adapters.api.routes_session import apply_session_lang, start_session
from dnd_simulator.adapters.api.schemas import (
    CreatePlayerRequest,
    CreateSessionRequest,
    LevelUpRequest,
    MessageResponse,
    PlayerStatusResponse,
    SessionResponse,
    SetLangRequest,
    SetupConfigResponse,
)
from dnd_simulator.core.class_features import FightingStyle
from dnd_simulator.rules.character_creation import POINT_BUY_BUDGET, STARTING_GOLD
from dnd_simulator.service.dto import PlayerStatusData
from dnd_simulator.service.errors import PlayerNotFoundError, SessionNotFoundError

router = APIRouter(prefix="/api/player", tags=["player"])


@router.get("/setup-config", response_model=SetupConfigResponse)
def get_setup_config() -> SetupConfigResponse:
    """Get character creation rules and limits."""
    return SetupConfigResponse(
        starting_gold=STARTING_GOLD,
        point_buy_budget=POINT_BUY_BUDGET,
        public_demo=public_demo_enabled(),
    )


@router.post("/sessions", response_model=SessionResponse)
def create_session(body: CreateSessionRequest) -> SessionResponse:
    """Start a new game session from a world template."""
    return start_session(body)


@router.put("/sessions/{session_id}/lang", response_model=MessageResponse)
def set_session_lang(session_id: str, body: SetLangRequest) -> MessageResponse:
    """Change the session language the player's UI follows."""
    return apply_session_lang(session_id, body)


@router.post("/sessions/{session_id}/character", response_model=PlayerStatusResponse)
def create_character(session_id: str, body: CreatePlayerRequest) -> PlayerStatusResponse:
    """Create a player character in a session."""
    service = get_service()
    data = body.model_dump(exclude_none=True)
    data["class"] = data.pop("char_class")
    try:
        player = service.create_player(session_id, data)
    except (SessionNotFoundError, PlayerNotFoundError):
        raise
    except ValueError as e:
        raise HTTPException(status_code=HTTPStatus.BAD_REQUEST, detail=str(e)) from e
    return _to_response(service.player_status(session_id, player_id=player.id))


@router.get("/sessions/{session_id}/status", response_model=PlayerStatusResponse)
def get_status(session_id: str) -> PlayerStatusResponse:
    """Player's own character info."""
    service = get_service()
    try:
        status = service.player_status(session_id)
    except (SessionNotFoundError, PlayerNotFoundError):
        raise
    except ValueError as e:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND, detail=str(e)) from e
    return _to_response(status)


@router.post("/sessions/{session_id}/level-up", response_model=PlayerStatusResponse)
def level_up(session_id: str, body: LevelUpRequest) -> PlayerStatusResponse:
    """Apply a pending level-up to the player character."""
    service = get_service()
    try:
        style = FightingStyle(body.fighting_style) if body.fighting_style is not None else None
    except ValueError as e:
        raise HTTPException(status_code=HTTPStatus.BAD_REQUEST, detail=str(e)) from e
    try:
        service.level_up_player(session_id, fighting_style=style)
    except (SessionNotFoundError, PlayerNotFoundError):
        raise
    except ValueError as e:
        raise HTTPException(status_code=HTTPStatus.BAD_REQUEST, detail=str(e)) from e
    return _to_response(service.player_status(session_id))


def _to_response(data: PlayerStatusData) -> PlayerStatusResponse:
    return PlayerStatusResponse.model_validate(dataclasses.asdict(data))
