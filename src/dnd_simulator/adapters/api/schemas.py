from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from dnd_simulator.core.brain import BrainType
from dnd_simulator.core.character import Alignment
from dnd_simulator.core.inner_self import GoalStatus, GoalType, Mood, RelationshipType
from dnd_simulator.core.models import EntityKind, EventType
from dnd_simulator.core.triggers import GmActivationOverride

# -- Requests --


class CreateSessionRequest(BaseModel):
    world_name: str = "sword_vale"
    lang: str = "en"


class CreatePlayerRequest(BaseModel):
    name: str = "Adventurer"
    race: str = "human"
    char_class: str = "fighter"
    alignment: str = "true_neutral"
    appearance: str = ""
    start_location: str = ""
    ability_scores: dict[str, int]
    fighting_style: str | None = None
    combat_position: list[int] | None = None


class SpawnCreatureRequest(BaseModel):
    """Spawn a creature into a live session. entity_type determines the class created."""

    id: str
    name: str
    entity_type: EntityKind  # EntityKind.NPC or EntityKind.MONSTER
    # Location
    start_location: str
    # Creature stats
    hp: int = Field(ge=1, le=999)
    ac: int = Field(ge=0, le=30)
    speed: int = Field(ge=0)
    attacks: list[dict[str, object]] | None = None
    ability_scores: dict[str, int] | None = None
    # Battle-map cell [x, y] in feet; taken at once when a combat is running at start_location
    combat_position: list[int] | None = None
    # NPC-specific (ignored for monsters)
    role: str | None = None
    personality: str | None = None
    settlement_id: str | None = None
    ai: BrainType = BrainType.RULE_BASED
    # XP awarded to a Character that kills this creature (same bound as PatchCreatureRequest.xp_value)
    xp_value: int | None = Field(default=None, ge=0)


class PatchCreatureRequest(BaseModel):
    """Update mutable creature fields. Only applicable fields are applied."""

    current_hp: int | None = Field(default=None, ge=0, le=999)
    max_hp: int | None = Field(default=None, ge=1, le=999)
    ac: int | None = Field(default=None, ge=0, le=30)
    location_id: str | None = None
    conditions: list[str] | None = None  # D&D 5e condition names
    gold: int | None = Field(default=None, ge=0)
    # Character-level
    level: int | None = Field(default=None, ge=1, le=20)
    experience: int | None = Field(default=None, ge=0)
    # Creature-level XP award on kill (0 for most non-monster creatures)
    xp_value: int | None = Field(default=None, ge=0)
    # Resource pools (add/replace pools by id)
    resource_pools: list[dict[str, object]] | None = None
    # NPC-level
    personality: str | None = None


# Bounds for GM-authored items. Ranges cover the SRD catalog with headroom for homebrew magic items.
_ITEM_TEXT = 200
_ItemText = Annotated[str, Field(max_length=_ITEM_TEXT)]


class GiveItemRequest(BaseModel):
    name: str | None = Field(default=None, max_length=_ITEM_TEXT)
    type: str | None = Field(default=None, max_length=32)  # "potion", "weapon", "armor", "shield"
    ref: str | None = Field(default=None, max_length=_ITEM_TEXT)  # catalog reference (e.g. "flaming_longsword")
    price: int | None = Field(default=None, ge=0, le=1_000_000)  # gold pieces
    # Potion fields
    heal_dice: str | None = Field(default=None, max_length=32)
    # Weapon fields
    weapon_id: str | None = Field(default=None, max_length=_ITEM_TEXT)
    category: str | None = Field(default=None, max_length=32)
    attack_name: str | None = Field(default=None, max_length=_ITEM_TEXT)
    damage: list[dict[_ItemText, _ItemText]] | None = Field(default=None, max_length=8)
    ability: str | None = Field(default=None, max_length=32)
    reach: int | None = Field(default=None, ge=5, le=30)  # feet; SRD melee is 5, reach weapons 10
    is_magic: bool | None = None
    is_finesse: bool | None = None
    grant_actions: list[_ItemText] | None = Field(default=None, max_length=16)
    # Armor fields
    armor_id: str | None = Field(default=None, max_length=_ITEM_TEXT)
    base_ac: int | None = Field(default=None, ge=10, le=30)  # SRD armor: 11 (padded) .. 18 (plate)
    max_dex_bonus: int | None = Field(default=None, ge=0, le=10)  # omitted = no cap (light armor)
    strength_req: int | None = Field(default=None, ge=0, le=30)  # ability score
    # Shield fields
    shield_id: str | None = Field(default=None, max_length=_ITEM_TEXT)
    ac_bonus: int | None = Field(default=None, ge=0, le=10)  # SRD shield +2, magic up to +3 more


class SetBrainRequest(BaseModel):
    type: BrainType
    model: str = ""


class SetBrainResponse(BaseModel):
    message: str
    brain_type: BrainType
    warning: str | None = None


class SetActivationOverrideRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    override: GmActivationOverride


class SetActivationTriggerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    armed: bool


class InnerSelfRelationshipCoreRequest(BaseModel):
    """A relationship replacement value. Domain constructors enforce its rules."""

    model_config = ConfigDict(extra="forbid")

    target_id: str
    type: RelationshipType
    intensity: int = 50


class TypedGoalCoreRequest(BaseModel):
    """A structured goal; ``kind: typed`` selects this form."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["typed"]
    type: GoalType
    target_id: str
    status: GoalStatus = GoalStatus.ACTIVE


class FreeformGoalCoreRequest(BaseModel):
    """A prose goal; ``kind: freeform`` selects this form."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["freeform"]
    text: str
    status: GoalStatus = GoalStatus.ACTIVE


InnerSelfGoalCoreRequest = Annotated[
    TypedGoalCoreRequest | FreeformGoalCoreRequest,
    Field(discriminator="kind"),
]


class ReplaceInnerSelfCoreRequest(BaseModel):
    """Complete replacement of the GM-editable structured core only."""

    model_config = ConfigDict(extra="forbid")

    relations: list[InnerSelfRelationshipCoreRequest]
    mood: Mood
    goals: list[InnerSelfGoalCoreRequest]


class ActivationTriggerResponse(BaseModel):
    id: str
    armed: bool
    active: bool


class InnerSelfRelationshipResponse(BaseModel):
    target_id: str
    type: RelationshipType
    intensity: int


class TypedGoalResponse(BaseModel):
    kind: Literal["typed"]
    type: GoalType
    target_id: str
    status: GoalStatus


class FreeformGoalResponse(BaseModel):
    kind: Literal["freeform"]
    text: str
    status: GoalStatus


InnerSelfGoalResponse = Annotated[TypedGoalResponse | FreeformGoalResponse, Field(discriminator="kind")]


class AlignmentAccumulationResponse(BaseModel):
    law_chaos: int
    good_evil: int


class BufferedPerceivedEventResponse(BaseModel):
    event_type: EventType
    actor_id: str | None
    target_id: str | None
    description: str
    at_seconds: int
    heard: bool


class InnerSelfResponse(BaseModel):
    """Complete read-only view of a core-bearer's inner self."""

    relations: list[InnerSelfRelationshipResponse]
    mood: Mood
    goals: list[InnerSelfGoalResponse]
    character_alignment: Alignment | None
    alignment_accumulation: AlignmentAccumulationResponse
    journal: str
    thoughts: list[str]
    current_conversation: str
    perceived_event_buffer: list[BufferedPerceivedEventResponse]


class PatchNationRequest(BaseModel):
    wealth: float | None = Field(default=None, ge=0.0, le=100.0)
    military: float | None = Field(default=None, ge=0.0, le=100.0)
    stability: float | None = Field(default=None, ge=0.0, le=100.0)


class PatchSettlementRequest(BaseModel):
    population: int | None = Field(default=None, ge=0)
    prosperity: float | None = Field(default=None, ge=0.0, le=100.0)
    defenses: float | None = Field(default=None, ge=0.0, le=100.0)


class ForkWorldRequest(BaseModel):
    """Fork a world, optionally truncating layers."""

    new_id: str = Field(..., pattern=r"^[a-z0-9_]+$", min_length=1, max_length=64)
    from_layer: str | None = None


class CreateWorldRequest(BaseModel):
    """Create an empty world (no layers defined)."""

    id: str = Field(..., pattern=r"^[a-z0-9_]+$", min_length=1, max_length=64)
    name: str
    description: str = ""
    default_player_faction: str = ""


class AssembleWorldRequest(BaseModel):
    """Assemble a new world from library templates."""

    id: str = Field(..., pattern=r"^[a-z0-9_]+$", min_length=1, max_length=64)
    name: str
    description: str = ""
    layer_selections: dict[str, str]
    default_player_faction: str = ""


class AdvanceTimeRequest(BaseModel):
    hours: int = Field(default=1, ge=1, le=8760)


class SetLangRequest(BaseModel):
    lang: str


class LevelUpRequest(BaseModel):
    """Player level-up request. Class-specific options go here.

    ``fighting_style`` is required when a class gains a Fighting Style at the
    new level (Paladin L1→L2). For other classes/levels it must be omitted.
    """

    fighting_style: str | None = None


# -- Responses --


class SessionResponse(BaseModel):
    session_id: str
    player_name: str
    player_location: str
    time: str


class WorldListItem(BaseModel):
    id: str
    name: str
    description: str
    complete: bool
    editable: bool


class JourneyResponse(BaseModel):
    destination_id: str
    destination_name: str
    current_location_name: str
    next_location_name: str
    remaining_route: list[str]
    next_arrival_seconds: int


class PlayerStatusResponse(BaseModel):
    player_id: str
    name: str
    race: str
    char_class: str
    level: int
    experience: int
    level_up_available: bool
    xp_to_next_level: int
    alignment: str
    hp: int
    max_hp: int
    ac: int
    gold: int
    location_id: str
    appearance: str
    ability_scores: dict[str, int]
    journey: JourneyResponse | None = None
    resource_pools: list[dict[str, object]] = Field(default_factory=list)
    equipped: list[dict[str, object]] = Field(default_factory=list)
    inventory: list[dict[str, object]] = Field(default_factory=list)


class SetupConfigResponse(BaseModel):
    starting_gold: int
    point_buy_budget: int
    public_demo: bool


class WorldStateResponse(BaseModel):
    session_id: str
    time: str
    regions: list[dict[str, object]]
    nations: list[dict[str, object]]
    settlements: list[dict[str, object]]
    entities: list[dict[str, object]]


class CreatureResponse(BaseModel):
    """Any creature in the world — player, NPC, or monster."""

    id: str
    name: str
    location_id: str
    active: bool
    hp: int
    max_hp: int
    ac: int
    conditions: list[str] = Field(default_factory=list)
    entity_type: str = ""  # "player", "npc", or ""
    race: str = ""
    char_class: str = ""
    level: int = 0
    gold: int = 0
    # NPC-specific (optional)
    role: str = ""
    personality: str = ""
    ai_type: str = ""
    settlement_id: str = ""
    inner_self: dict[str, object] | None = None
    # Inventory & equipment
    inventory: list[dict[str, str]] = Field(default_factory=list)
    equipped_weapon: dict[str, str] | None = None
    resource_pools: list[dict[str, object]] = Field(default_factory=list)
    gm_activation_override: GmActivationOverride = GmActivationOverride.AUTOMATIC
    activation_triggers: list[ActivationTriggerResponse] = Field(default_factory=list)


class TemplateListItem(BaseModel):
    slug: str
    name: str
    layer_type: str
    version: str
    description: str
    tags: list[str]
    requires_geography: list[str]


class LayerInfo(BaseModel):
    layer_type: str
    source: str | None
    template: str | None
    version: str | None


class WorldManifestResponse(BaseModel):
    world_id: str
    name: str
    layers: list[LayerInfo]


class LayerFilesResponse(BaseModel):
    files: dict[str, str]


class LayerFileResponse(BaseModel):
    filename: str
    content: str


# The largest shipped layer file (library geography locations.yaml) is ~18 KiB; 1 MiB leaves ample room
# for hand-grown worlds while bounding what one request can write to disk.
MAX_LAYER_FILE_CHARS = 1024 * 1024


class UpdateLayerFileRequest(BaseModel):
    content: str = Field(max_length=MAX_LAYER_FILE_CHARS)


class FrontendErrorReport(BaseModel):
    """A browser-side error the SPA reports for server-side debugging (main.tsx, ErrorBoundary)."""

    message: str = Field(default="?", max_length=8 * 1024)
    stack: str | None = Field(default=None, max_length=64 * 1024)
    component: str | None = Field(default=None, max_length=64 * 1024)  # React component stack
    url: str | None = Field(default=None, max_length=2048)


class MessageResponse(BaseModel):
    message: str
