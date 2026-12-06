from __future__ import annotations

from fastapi import APIRouter, HTTPException

from dnd_simulator.adapters.api.deps import get_service
from dnd_simulator.adapters.api.public_demo import require_visible_world
from dnd_simulator.adapters.api.schemas import (
    ActivationTriggerResponse,
    AdvanceTimeRequest,
    CreateSessionRequest,
    CreatureResponse,
    GiveItemRequest,
    InnerSelfResponse,
    MessageResponse,
    PatchCreatureRequest,
    PatchNationRequest,
    PatchSettlementRequest,
    ReplaceInnerSelfCoreRequest,
    SessionResponse,
    SetActivationOverrideRequest,
    SetActivationTriggerRequest,
    SetBrainRequest,
    SetBrainResponse,
    SetLangRequest,
    SpawnCreatureRequest,
    WorldStateResponse,
)
from dnd_simulator.core.brain import BrainType
from dnd_simulator.core.models import EntityKind
from dnd_simulator.i18n import _
from dnd_simulator.service.errors import InnerSelfNotFoundError
from dnd_simulator.service.game_service import GameService
from dnd_simulator.service.session import GameSession

router = APIRouter(prefix="/api/master", tags=["session"])


# -- Sessions --


@router.get("/sessions")
def list_sessions() -> list[dict[str, str]]:
    """List all active sessions."""
    service = get_service()
    return service.list_sessions()


@router.post("/sessions", response_model=SessionResponse)
def create_session(body: CreateSessionRequest) -> SessionResponse:
    """Start a new game session from a world template."""
    return start_session(body)


def start_session(body: CreateSessionRequest) -> SessionResponse:
    """Start a session from a world template; shared by the master and player session routes."""
    require_visible_world(body.world_name)
    service = get_service()
    session = service.start_game(body.world_name, lang=body.lang)
    player = session.get_player()
    return SessionResponse(
        session_id=session.session_id,
        player_name=player.name if player else "",
        player_location=session.player_location,
        time=_format_time(session),
    )


@router.get("/sessions/{session_id}", response_model=WorldStateResponse)
def get_session_state(session_id: str) -> WorldStateResponse:
    """God-mode: full world state."""
    service = get_service()
    _get_session(service, session_id)  # validates session exists → 404 if not
    state = service.get_world_state(session_id)
    return WorldStateResponse.model_validate(state)


@router.delete("/sessions/{session_id}", response_model=MessageResponse)
def delete_session(session_id: str) -> MessageResponse:
    """Stop and remove a session."""
    service = get_service()
    try:
        service.delete_session(session_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return MessageResponse(message=_("Session {} deleted").format(session_id))


# -- Creatures --


@router.get("/sessions/{session_id}/creatures", response_model=list[CreatureResponse])
def list_creatures(
    session_id: str,
    entity_type: EntityKind | None = None,
    location_id: str | None = None,
    active: bool | None = None,
) -> list[CreatureResponse]:
    """List all creatures in a session with optional filters."""
    service = get_service()
    creatures = service.list_creatures(session_id, entity_type=entity_type, location_id=location_id, active=active)
    return [CreatureResponse.model_validate(c) for c in creatures]


@router.get("/sessions/{session_id}/creatures/{entity_id}", response_model=CreatureResponse)
def get_creature(session_id: str, entity_id: str) -> CreatureResponse:
    """Get creature details."""
    service = get_service()
    try:
        info = service.get_creature_info(session_id, entity_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return CreatureResponse.model_validate(info)


@router.get("/sessions/{session_id}/creatures/{entity_id}/inner-self", response_model=InnerSelfResponse)
def get_creature_inner_self(session_id: str, entity_id: str) -> InnerSelfResponse:
    """Read a core-bearer's complete inner self."""
    service = get_service()
    _get_session(service, session_id)
    try:
        return InnerSelfResponse.model_validate(service.get_creature_inner_self(session_id, entity_id))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.put("/sessions/{session_id}/creatures/{entity_id}/inner-self/core", response_model=InnerSelfResponse)
def replace_creature_inner_self_core(
    session_id: str,
    entity_id: str,
    body: ReplaceInnerSelfCoreRequest,
) -> InnerSelfResponse:
    """Completely replace the relations, mood, and goals of an inner-self core."""
    service = get_service()
    _get_session(service, session_id)
    try:
        result = service.replace_creature_inner_self_core(session_id, entity_id, body.model_dump())
    except InnerSelfNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return InnerSelfResponse.model_validate(result)


@router.put("/sessions/{session_id}/creatures/{entity_id}/activation", response_model=CreatureResponse)
def set_creature_activation(
    session_id: str,
    entity_id: str,
    body: SetActivationOverrideRequest,
) -> CreatureResponse:
    """Set a creature's persistent GM activation override."""
    service = get_service()
    try:
        info = service.set_creature_activation_override(session_id, entity_id, body.override)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return CreatureResponse.model_validate(info)


@router.put(
    "/sessions/{session_id}/creatures/{entity_id}/triggers/{trigger_id}",
    response_model=ActivationTriggerResponse,
)
def set_activation_trigger(
    session_id: str,
    entity_id: str,
    trigger_id: str,
    body: SetActivationTriggerRequest,
) -> ActivationTriggerResponse:
    """Arm or disarm an existing activation trigger."""
    service = get_service()
    try:
        state = service.set_activation_trigger_armed(session_id, entity_id, trigger_id, body.armed)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return ActivationTriggerResponse.model_validate(state)


@router.post("/sessions/{session_id}/creatures", response_model=CreatureResponse)
def spawn_creature(session_id: str, body: SpawnCreatureRequest) -> CreatureResponse:
    """Spawn a creature (NPC or monster) into a live session."""
    service = get_service()
    try:
        service.spawn_creature(session_id, body.model_dump(exclude_none=True))
        info = service.get_creature_info(session_id, body.id)
    except (ValueError, KeyError, RuntimeError) as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return CreatureResponse.model_validate(info)


@router.patch("/sessions/{session_id}/creatures/{entity_id}", response_model=MessageResponse)
def patch_creature(session_id: str, entity_id: str, body: PatchCreatureRequest) -> MessageResponse:
    """Update mutable creature fields."""
    service = get_service()
    updates = body.model_dump(exclude_none=True)
    if not updates:
        raise HTTPException(status_code=400, detail=_("No fields to update"))
    try:
        service.patch_creature(session_id, entity_id, updates)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return MessageResponse(message=_("Creature {} updated").format(entity_id))


@router.delete("/sessions/{session_id}/creatures/{entity_id}", response_model=MessageResponse)
def delete_creature(session_id: str, entity_id: str) -> MessageResponse:
    """Remove a creature from a live session."""
    service = get_service()
    try:
        service.remove_creature(session_id, entity_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return MessageResponse(message=_("Creature {} removed").format(entity_id))


@router.post("/sessions/{session_id}/creatures/{entity_id}/items")
def give_item(session_id: str, entity_id: str, body: GiveItemRequest) -> dict[str, str]:
    """Give an item (weapon, potion) to a creature."""
    service = get_service()
    item_data = {k: v for k, v in body.model_dump().items() if v is not None}
    try:
        return service.give_item(session_id, entity_id, item_data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.put("/sessions/{session_id}/creatures/{entity_id}/brain", response_model=SetBrainResponse)
def set_brain(session_id: str, entity_id: str, body: SetBrainRequest) -> SetBrainResponse:
    """Switch creature brain type."""
    service = get_service()
    try:
        actual_type = service.set_creature_brain(session_id, entity_id, body.type, body.model)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    warning = "no_llm_key" if body.type is BrainType.LLM and actual_type is not BrainType.LLM else None
    return SetBrainResponse(
        message=_("Creature {} brain set to {}").format(entity_id, actual_type),
        brain_type=actual_type,
        warning=warning,
    )


# -- Nation/Settlement hot controls --


@router.patch("/sessions/{session_id}/nations/{nation_id}", response_model=MessageResponse)
def patch_nation(session_id: str, nation_id: str, body: PatchNationRequest) -> MessageResponse:
    """Update mutable nation fields."""
    service = get_service()
    updates = body.model_dump(exclude_none=True)
    if not updates:
        raise HTTPException(status_code=400, detail=_("No fields to update"))
    try:
        service.patch_nation(session_id, nation_id, updates)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return MessageResponse(message=_("Nation {} updated").format(nation_id))


@router.patch("/sessions/{session_id}/settlements/{settlement_id}", response_model=MessageResponse)
def patch_settlement(session_id: str, settlement_id: str, body: PatchSettlementRequest) -> MessageResponse:
    """Update mutable settlement fields."""
    service = get_service()
    updates = body.model_dump(exclude_none=True)
    if not updates:
        raise HTTPException(status_code=400, detail=_("No fields to update"))
    try:
        service.patch_settlement(session_id, settlement_id, updates)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return MessageResponse(message=_("Settlement {} updated").format(settlement_id))


# -- Time --


@router.post("/sessions/{session_id}/time/advance", response_model=MessageResponse)
def advance_time(session_id: str, body: AdvanceTimeRequest) -> MessageResponse:
    """Advance game time."""
    service = get_service()
    try:
        events = service.advance_time(session_id, body.hours)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    msg = _("Advanced {}h.").format(body.hours)
    if events:
        msg += " " + _("Events:") + " " + "; ".join(events)
    return MessageResponse(message=msg)


# -- Language --


@router.put("/sessions/{session_id}/lang", response_model=MessageResponse)
def set_session_lang(session_id: str, body: SetLangRequest) -> MessageResponse:
    """Change session language (affects NPC LLM prompts and translated strings)."""
    return apply_session_lang(session_id, body)


def apply_session_lang(session_id: str, body: SetLangRequest) -> MessageResponse:
    """Set a session's language; shared by the master and player language routes."""
    session = _get_session(get_service(), session_id)
    session.lang = body.lang
    return MessageResponse(message=_("Language set to '{}'").format(body.lang))


# -- Saves --


@router.get("/sessions/{session_id}/saves")
def list_saves(session_id: str) -> dict[str, list[str]]:
    """List saves for this session."""
    service = get_service()
    _get_session(service, session_id)
    saves = service.list_saves(session_id)
    return {"saves": saves}


@router.post("/sessions/{session_id}/save", response_model=MessageResponse)
def save_game(session_id: str, name: str | None = None) -> MessageResponse:
    """Save current session state to disk."""
    service = get_service()
    try:
        save_name = service.save_game(session_id, name)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return MessageResponse(message=_("Saved as '{}'").format(save_name))


@router.post("/sessions/{session_id}/saves/{save_name}/load", response_model=MessageResponse)
def load_save(session_id: str, save_name: str) -> MessageResponse:
    """Load a save into the current session."""
    service = get_service()
    try:
        service.load_game(session_id, save_name)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return MessageResponse(message=_("Loaded '{}'").format(save_name))


@router.delete("/sessions/{session_id}/saves/{save_name}", response_model=MessageResponse)
def delete_save(session_id: str, save_name: str) -> MessageResponse:
    """Delete a save file."""
    service = get_service()
    try:
        service.delete_save(session_id, save_name)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return MessageResponse(message=_("Deleted '{}'").format(save_name))


# -- Helpers --


def _format_time(session: GameSession) -> str:
    t = session.world.time
    return f"Y{t.year} M{t.month} D{t.day} {t.hour:02d}:{t.minute:02d}"


def _get_session(service: GameService, session_id: str) -> GameSession:
    try:
        return service.get_session(session_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
