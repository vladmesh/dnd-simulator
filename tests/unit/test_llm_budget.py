"""The LLM budget refuses provider calls past its limits and NPCs then play by the rules."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import structlog

from dnd_simulator.adapters.api import app as app_module
from dnd_simulator.adapters.api.app import lifespan
from dnd_simulator.core.action import ActionType
from dnd_simulator.core.awareness import NearbyEntity, PeacefulAwareness
from dnd_simulator.core.brain import BrainType
from dnd_simulator.core.inner_self import BufferedPerceivedEvent, DigestBoundary, InnerSelf
from dnd_simulator.core.models import EventType
from dnd_simulator.core.reactions import ReactionOption, ReactionTrigger, TriggerType
from dnd_simulator.layers.entities.inner_self_digest import digest
from dnd_simulator.layers.entities.layer import EntitiesLayer
from dnd_simulator.layers.entities.models import Npc
from dnd_simulator.llm.budget import LlmBudget
from dnd_simulator.llm.client import LlmResponse, ToolCall
from dnd_simulator.round import Round
from dnd_simulator.rules.rule_brain import RuleBrain
from dnd_simulator.service.brain_factory import BrainFactory
from dnd_simulator.service.game_service import GameService
from dnd_simulator.service.session import GameSession
from dnd_simulator.storage.store import JsonFileStore

LLM_NPC_ID = "zara"


class FakeLlmClient:
    """Answers every decision with a tool call (or plain text) and every digest with *digest_reply*."""

    def __init__(self, tool_call: ToolCall | None = None, digest_reply: str = "") -> None:
        self.tool_call = tool_call
        self.digest_reply = digest_reply
        self.tool_calls = 0
        self.generate_calls = 0

    def generate_with_tools(self, messages: object, tools: object) -> LlmResponse:
        del messages, tools
        self.tool_calls += 1
        return LlmResponse(text="thinking", tool_call=self.tool_call, raw_message=object())

    def generate(self, messages: object, **options: object) -> str:
        del messages, options
        self.generate_calls += 1
        return self.digest_reply


def _say_client() -> FakeLlmClient:
    return FakeLlmClient(ToolCall("call-1", ActionType.SAY.value, {"text": "Well met."}))


def _service(tmp_path: Path, llm: FakeLlmClient | None, budget: LlmBudget) -> GameService:
    return GameService(store=JsonFileStore(tmp_path / "saves"), llm=llm, llm_budget=budget)  # type: ignore[arg-type]


def _llm_npc_turn(session: GameSession) -> list[ActionType]:
    world = session.world
    npc = world.get_layer(EntitiesLayer).get_entity(LLM_NPC_ID)
    assert isinstance(npc, Npc)
    actions = Round(world, world.creature_host).run_creature_turn(
        npc, world.time, world.make_query_fn("entities"), world.make_emit_fn("entities")
    )
    return [action.name for action in actions]


def _exhausted_limits(logs: list[dict[str, object]]) -> list[object]:
    return [entry["limit"] for entry in logs if entry["event"] == "llm_budget_exhausted"]


def test_llm_decides_turns_of_every_session_while_under_both_limits(tmp_path: Path) -> None:
    client = _say_client()
    service = _service(tmp_path, client, LlmBudget(session_limit=5, daily_limit=5))

    first = service.start_game("sword_vale")
    second = service.start_game("sword_vale")

    assert _llm_npc_turn(first) == [ActionType.SAY]
    assert _llm_npc_turn(second) == [ActionType.SAY]
    assert client.tool_calls == 2


def test_exhausted_session_limit_falls_back_to_rules_only_in_that_session(tmp_path: Path) -> None:
    client = _say_client()
    service = _service(tmp_path, client, LlmBudget(session_limit=1))
    exhausted = service.start_game("sword_vale")
    fresh = service.start_game("sword_vale")

    assert _llm_npc_turn(exhausted) == [ActionType.SAY]
    with structlog.testing.capture_logs() as logs:
        assert _llm_npc_turn(exhausted) == []
    assert _llm_npc_turn(fresh) == [ActionType.SAY]

    assert client.tool_calls == 2
    assert _exhausted_limits(logs) == ["session"]


def test_exhausted_daily_ceiling_falls_back_to_rules_in_every_session(tmp_path: Path) -> None:
    client = _say_client()
    service = _service(tmp_path, client, LlmBudget(daily_limit=1))
    first = service.start_game("sword_vale")
    second = service.start_game("sword_vale")

    assert _llm_npc_turn(first) == [ActionType.SAY]
    with structlog.testing.capture_logs() as logs:
        assert _llm_npc_turn(first) == []
        assert _llm_npc_turn(second) == []

    assert client.tool_calls == 1
    assert _exhausted_limits(logs) == ["daily", "daily"]


def test_without_api_key_llm_npc_is_rule_based_and_its_turn_completes(tmp_path: Path) -> None:
    session = _service(tmp_path, None, LlmBudget()).start_game("sword_vale")
    npc = session.world.get_layer(EntitiesLayer).get_entity(LLM_NPC_ID)

    assert isinstance(npc, Npc)
    assert npc.ai_type is BrainType.LLM
    assert isinstance(npc.brain, RuleBrain)
    assert _llm_npc_turn(session) == []


def test_daily_ceiling_resets_when_the_utc_date_changes() -> None:
    days = [date(2000, 1, 1)]
    client = _say_client()
    brain = BrainFactory(
        llm=client,  # type: ignore[arg-type]
        budget=LlmBudget(daily_limit=1, today=lambda: days[0]),
    ).create(BrainType.LLM, session_id="s1")
    npc = Npc(id="guard", name="Guard", location_id="square")

    assert brain.choose_action(npc, _hostile_in_sight(), []).name is ActionType.SAY
    assert brain.choose_action(npc, _hostile_in_sight(), []).name is ActionType.ATTACK
    days[0] = date(2000, 1, 2)
    assert brain.choose_action(npc, _hostile_in_sight(), []).name is ActionType.SAY


def _hostile_in_sight() -> PeacefulAwareness:
    return PeacefulAwareness(
        hour=10,
        day=1,
        month=1,
        year=1,
        weather={"condition": "clear", "temperature": 20},
        location_name="square",
        region_name="vale",
        settlements=[],
        territory_owner="",
        nation_info={},
        nearby=[NearbyEntity(id="bandit", description="A bandit", is_hostile=True)],
    )


def test_each_decision_retry_counts_and_a_refused_reaction_is_rule_based() -> None:
    client = FakeLlmClient(tool_call=None)
    brain = BrainFactory(llm=client, budget=LlmBudget(session_limit=3)).create(  # type: ignore[arg-type]
        BrainType.LLM, session_id="s1"
    )
    npc = Npc(id="guard", name="Guard", location_id="square")

    assert brain.choose_action(npc, _hostile_in_sight(), []).name is ActionType.IDLE
    reaction = brain.choose_reaction(
        npc,
        ReactionTrigger(TriggerType.LEAVING_REACH, "thief"),
        [ReactionOption(ActionType.OPPORTUNITY_ATTACK, "Strike", {"target_id": "thief"})],
    )

    assert client.tool_calls == 3
    assert reaction.name is ActionType.OPPORTUNITY_ATTACK


def test_each_digest_call_counts_and_a_refused_digest_keeps_the_rule_proposal() -> None:
    reply = json.dumps(
        {
            "relations": [],
            "mood": "happy",
            "goals": [],
            "journal": "Written by the model.",
            "alignment_evidence": {"law_chaos": 0, "good_evil": 0},
        }
    )
    client = FakeLlmClient(digest_reply=reply)
    brain = BrainFactory(llm=client, budget=LlmBudget(session_limit=1)).create(  # type: ignore[arg-type]
        BrainType.LLM, session_id="s1"
    )
    npc = Npc(id="witness", name="Witness", location_id="square", brain=brain)

    for _ in range(2):
        npc.inner_self = InnerSelf(
            journal="Before.",
            perceived_event_buffer=[
                BufferedPerceivedEvent(EventType.ENTITY_ATTACK, "rival", "witness", "Rival attacks Witness.", 1)
            ],
        )
        digest(npc, DigestBoundary.COMBAT_ENDED)

    assert client.generate_calls == 1
    assert npc.inner_self is not None
    assert npc.inner_self.journal == "Before."
    assert npc.inner_self.perceived_event_buffer == []
    assert brain.choose_action(npc, _hostile_in_sight(), []).name is ActionType.ATTACK
    assert client.tool_calls == 0


def _lifespan_budget(monkeypatch: pytest.MonkeyPatch) -> list[LlmBudget]:
    budgets: list[LlmBudget] = []

    class Service:
        def __init__(self, *, llm_budget: LlmBudget, **_: object) -> None:
            budgets.append(llm_budget)

        def autosave_all_sessions(self) -> None:
            pass

    monkeypatch.setattr(app_module, "load_dotenv", lambda: None)
    monkeypatch.setattr(app_module, "JsonFileStore", lambda path: path)
    monkeypatch.setattr(app_module, "GameService", Service)
    monkeypatch.setattr(app_module, "set_service", lambda service: None)
    monkeypatch.setattr(app_module, "configure_logging", lambda **_: None)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("DND_LLM_SESSION_LIMIT", raising=False)
    monkeypatch.delenv("DND_LLM_DAILY_LIMIT", raising=False)
    return budgets


async def test_startup_builds_the_budget_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    budgets = _lifespan_budget(monkeypatch)
    monkeypatch.setenv("DND_LLM_SESSION_LIMIT", "1")

    async with lifespan(MagicMock()):
        pass

    client = _say_client()
    brain = BrainFactory(llm=client, budget=budgets[0]).create(BrainType.LLM, session_id="s1")  # type: ignore[arg-type]
    npc = Npc(id="guard", name="Guard", location_id="square")
    assert brain.choose_action(npc, _hostile_in_sight(), []).name is ActionType.SAY
    assert brain.choose_action(npc, _hostile_in_sight(), []).name is ActionType.ATTACK


@pytest.mark.parametrize("variable", ["DND_LLM_SESSION_LIMIT", "DND_LLM_DAILY_LIMIT"])
@pytest.mark.parametrize("raw", ["many", "1.5", "-1", ""])
async def test_startup_fails_on_a_limit_that_is_not_a_non_negative_integer(
    monkeypatch: pytest.MonkeyPatch, variable: str, raw: str
) -> None:
    budgets = _lifespan_budget(monkeypatch)
    monkeypatch.setenv(variable, raw)

    with pytest.raises(ValueError, match=f"{variable} must be a non-negative integer"):
        async with lifespan(MagicMock()):
            pass

    assert budgets == []
