from __future__ import annotations

from typing import TYPE_CHECKING, Any

from dnd_simulator.core.brain import BrainType
from dnd_simulator.core.conditions import Condition
from dnd_simulator.core.models import EntityKind
from dnd_simulator.core.queries import query_all_creatures, query_entity_info
from dnd_simulator.core.triggers import GmActivationOverride
from dnd_simulator.service.base import GameServiceProtocol
from dnd_simulator.service.errors import InnerSelfNotFoundError

if TYPE_CHECKING:
    from dnd_simulator.core.character import Entity


class CreatureCommands(GameServiceProtocol):
    """Mixin: creature management commands (master hot controls)."""

    # -- List / Get --

    def list_creatures(
        self,
        session_id: str,
        entity_type: EntityKind | None = None,
        location_id: str | None = None,
        active: bool | None = None,
    ) -> list[dict[str, object]]:
        """List all creatures in a session with optional filters."""
        session = self._get_session(session_id)
        return query_all_creatures(
            session.world.query_layer, entity_type=entity_type, location_id=location_id, active=active
        )

    def get_creature_info(self, session_id: str, entity_id: str) -> dict[str, object]:
        """Get a single creature's detail; a container or unknown id is not a creature (``ValueError``)."""
        from dnd_simulator.core.character import Creature

        session = self._get_session(session_id)
        if not isinstance(self._get_entities_layer(session).get_entity(entity_id), Creature):
            raise ValueError(f"Creature '{entity_id}' not found")
        return query_entity_info(session.world.query_layer, entity_id)

    def get_creature_inner_self(self, session_id: str, entity_id: str) -> dict[str, object]:
        """Read a core-bearer's complete inner self under the session state gate."""
        from dnd_simulator.core.character import Creature

        session = self._get_session(session_id)
        with session.read_world():
            entity = self._get_entities_layer(session).get_entity(entity_id)
            if not isinstance(entity, Creature):
                raise InnerSelfNotFoundError(f"Creature '{entity_id}' not found")
            if entity.temporary:
                raise InnerSelfNotFoundError(f"Creature '{entity_id}' does not have an inner self")
            if entity.inner_self is None:
                raise InnerSelfNotFoundError(f"Creature '{entity_id}' does not have an inner self")
            return _inner_self_response(entity, entity.inner_self)

    def replace_creature_inner_self_core(
        self,
        session_id: str,
        entity_id: str,
        core: dict[str, object],
    ) -> dict[str, object]:
        """Replace only an inner self's structured core in one world-state mutation.

        The candidate is constructed and fully validated before it replaces the
        bearer value, retaining the current free layer and digest state.
        """
        from dnd_simulator.core.character import Creature
        from dnd_simulator.core.inner_self import (
            AlignmentAccumulation,
            FreeformGoal,
            GoalStatus,
            GoalType,
            InnerSelf,
            Mood,
            Relationship,
            RelationshipType,
            TypedGoal,
        )

        session = self._get_session(session_id)
        with session.mutate_world():
            entity = self._get_entities_layer(session).get_entity(entity_id)
            if not isinstance(entity, Creature):
                raise InnerSelfNotFoundError(f"Creature '{entity_id}' not found")
            if entity.temporary:
                raise InnerSelfNotFoundError(f"Creature '{entity_id}' does not have an inner self")
            previous = entity.inner_self
            if previous is None:
                raise InnerSelfNotFoundError(f"Creature '{entity_id}' does not have an inner self")

            raw_relations = core["relations"]
            raw_goals = core["goals"]
            if not isinstance(raw_relations, list) or not isinstance(raw_goals, list):
                raise ValueError("inner self core fields must be lists")
            relations = [
                Relationship(
                    target_id=str(item["target_id"]),
                    type=RelationshipType(str(item["type"])),
                    intensity=int(item.get("intensity", 50)),
                )
                for item in raw_relations
                if isinstance(item, dict)
            ]
            if len(relations) != len(raw_relations):
                raise ValueError("relationship must be an object")
            # Like the LLM digest, a relation may only name a known target: a creature in
            # this world, or a target the current core already holds (it may since have left).
            known_targets = {relation.target_id for relation in previous.relations}
            layer = self._get_entities_layer(session)
            for relation in relations:
                if relation.target_id not in known_targets and not isinstance(
                    layer.get_entity(relation.target_id), Creature
                ):
                    raise ValueError(f"unknown relationship target '{relation.target_id}'")
            goals: list[TypedGoal | FreeformGoal] = []
            for item in raw_goals:
                if not isinstance(item, dict):
                    raise ValueError("goal must be an object")
                status = GoalStatus(str(item.get("status", GoalStatus.ACTIVE)))
                if item["kind"] == "typed":
                    goals.append(TypedGoal(GoalType(str(item["type"])), str(item["target_id"]), status))
                else:
                    goals.append(FreeformGoal(str(item["text"]), status))

            replacement = InnerSelf(
                relations=relations,
                mood=Mood(str(core["mood"])),
                goals=goals,
                alignment=AlignmentAccumulation(
                    law_chaos=previous.alignment.law_chaos,
                    good_evil=previous.alignment.good_evil,
                ),
                journal=previous.journal,
                thoughts=list(previous.thoughts),
                current_conversation=previous.current_conversation,
                perceived_event_buffer=list(previous.perceived_event_buffer),
            )
            replacement.validate_for_creature(entity.id)
            entity.inner_self = replacement
            return _inner_self_response(entity, replacement)

    def set_creature_activation_override(
        self,
        session_id: str,
        entity_id: str,
        override: GmActivationOverride,
    ) -> dict[str, object]:
        """Set the persistent GM activation override and apply it immediately."""
        from dnd_simulator.core.character import Creature

        session = self._get_session(session_id)
        with session.mutate_world():
            layer = self._get_entities_layer(session)
            entity = layer.get_entity(entity_id)
            if not isinstance(entity, Creature):
                raise ValueError(f"Creature '{entity_id}' not found")
            entity.gm_activation_override = override
            layer.update_activation(session.world.time, location_graph=session.world.location_graph)
            return query_entity_info(session.world.query_layer, entity_id)

    def set_activation_trigger_armed(
        self,
        session_id: str,
        entity_id: str,
        trigger_id: str,
        armed: bool,
    ) -> dict[str, object]:
        """Arm or disarm one existing activation trigger without changing its definition or state."""
        from dnd_simulator.core.character import Creature

        session = self._get_session(session_id)
        with session.mutate_world():
            layer = self._get_entities_layer(session)
            entity = layer.get_entity(entity_id)
            if not isinstance(entity, Creature):
                raise ValueError(f"Creature '{entity_id}' not found")
            trigger = next((item for item in entity.triggers if item.definition.id == trigger_id), None)
            if trigger is None:
                raise ValueError(f"Activation trigger '{trigger_id}' not found on creature '{entity_id}'")
            trigger.armed = armed
            layer.update_activation(session.world.time, location_graph=session.world.location_graph)
            return {"id": trigger.definition.id, "armed": trigger.armed, "active": trigger.active}

    # -- Spawn --

    def spawn_creature(self, session_id: str, data: dict[str, Any]) -> Entity:
        """Spawn a creature into a live session.

        entity_type in data determines what gets created:
        - "npc" → Npc (with role, personality, schedule, inner self)
        - "monster" → Creature (bare creature with attacks)

        A creature spawned where a combat is running joins that fight, on its
        ``combat_position`` cell when given (``ValueError`` if that cell is off the map
        or taken, and then nothing is spawned).
        """
        session = self._get_session(session_id)
        known_locations = set(session.world.location_graph.all_ids())
        entity = _parse_spawn(data, known_locations=known_locations)
        # Assign brain via factory
        from dnd_simulator.core.character import Creature
        from dnd_simulator.core.inner_self import InnerSelf
        from dnd_simulator.core.player import PlayerCharacter
        from dnd_simulator.layers.entities.models import Npc

        if isinstance(entity, Npc):
            entity.brain = self._brain_factory.create(entity.ai_type, session_id=session_id)
        elif isinstance(entity, Creature):
            entity.brain = self._brain_factory.create(
                BrainType(data.get("ai", BrainType.RULE_BASED.value)), session_id=session_id
            )
            if not isinstance(entity, PlayerCharacter) and not entity.temporary:
                entity.inner_self = entity.inner_self or InnerSelf()
        with session.mutate_world():
            layer = self._get_entities_layer(session)
            if layer.get_entity(entity.id) is not None:
                raise ValueError(f"Entity '{entity.id}' already exists")
            if isinstance(entity, Creature):
                layer.join_combat(entity, session.world.make_query_fn("entities"))
            layer.add_entity(entity)
        return entity

    # -- Patch --

    def patch_creature(self, session_id: str, entity_id: str, updates: dict[str, Any]) -> None:
        """Update mutable creature fields. Applies only fields that exist on the entity type."""
        from dnd_simulator.core.character import Character, Creature
        from dnd_simulator.layers.entities.models import Npc

        session = self._get_session(session_id)
        entity = self._get_entities_layer(session).get_entity(entity_id)
        if entity is None:
            raise ValueError(f"Creature '{entity_id}' not found")
        if not isinstance(entity, Creature):
            raise ValueError(f"Entity '{entity_id}' is not a creature")

        # Creature-level fields
        if "current_hp" in updates:
            from dnd_simulator.core.events import EntityDiedPayload
            from dnd_simulator.core.models import Event, EventType

            with session.mutate_world():
                was_alive = entity.is_alive
                entity.current_hp = int(updates["current_hp"])
                if was_alive and not entity.is_alive:
                    session.world.handle_event(
                        Event(
                            event_type=EventType.ENTITY_DIED,
                            source_layer="master",
                            data=EntityDiedPayload(entity.id, entity.location_id, lair_origin=entity.lair_origin),
                        )
                    )
        if "max_hp" in updates:
            entity.max_hp = int(updates["max_hp"])
        if "ac" in updates:
            entity.ac = int(updates["ac"])
        if "location_id" in updates:
            entity.location_id = str(updates["location_id"])
        if "xp_value" in updates:
            entity.xp_value = int(updates["xp_value"])
        if "conditions" in updates:
            raw = updates["conditions"]
            if isinstance(raw, dict):
                entity.conditions = {Condition(str(k)): int(v) if v is not None else None for k, v in raw.items()}
            else:
                entity.conditions = {Condition(str(c)): None for c in raw}

        # Resource pools — add or replace by id
        if "resource_pools" in updates:
            from dnd_simulator.core.resource import ResourcePool, RestType

            for pool_data in updates["resource_pools"]:
                pool = ResourcePool(
                    id=str(pool_data["id"]),
                    max_uses=int(pool_data["max_uses"]),
                    current_uses=int(pool_data["current_uses"]),
                    reset_on=RestType(str(pool_data["reset_on"])),
                )
                # Replace existing pool with same id, or append
                entity.resource_pools = [p for p in entity.resource_pools if p.id != pool.id]
                entity.resource_pools.append(pool)

        if "gold" in updates:
            entity.gold = int(updates["gold"])

        # Character-level fields
        if isinstance(entity, Character):
            if "level" in updates:
                entity.level = int(updates["level"])
            if "experience" in updates:
                from dnd_simulator.rules.leveling import can_level_up

                entity.experience = int(updates["experience"])
                entity.level_up_available = can_level_up(entity.experience, entity.level)

        # NPC-level fields
        if isinstance(entity, Npc) and "personality" in updates:
            entity.personality = str(updates["personality"])

    # -- Delete --

    def remove_creature(self, session_id: str, entity_id: str) -> None:
        """Remove a creature from a live session, taking it out of its combat first."""
        session = self._get_session(session_id)
        with session.mutate_world():
            layer = self._get_entities_layer(session)
            entity = layer.get_entity(entity_id)
            if entity is None:
                raise ValueError(f"Creature '{entity_id}' not found")
            layer.remove_from_combat(entity_id)
            layer.remove_entity(entity_id)

    # -- Items --

    def give_item(self, session_id: str, entity_id: str, item_data: dict[str, Any]) -> dict[str, str]:
        """Give an item to a creature. Auto-equips weapon if creature has none equipped."""
        from dnd_simulator.content_loader import load_catalog, parse_equipped_weapon, parse_items
        from dnd_simulator.content_loader.schemas import ItemContent
        from dnd_simulator.core.character import Creature

        session = self._get_session(session_id)
        entity = self._get_entities_layer(session).get_entity(entity_id)
        if entity is None or not isinstance(entity, Creature):
            raise ValueError(f"Creature '{entity_id}' not found")

        item_catalog_dir = self._content_dir / "catalogs" / "items"
        item_catalog = load_catalog(item_catalog_dir, ItemContent) if item_catalog_dir.exists() else {}
        items = parse_items([item_data], item_catalog=item_catalog)
        item = items[0]
        entity.inventory.append(item)

        # Auto-equip first weapon if nothing equipped
        if entity.equipped_weapon is None:
            weapon = parse_equipped_weapon(entity.inventory)
            if weapon:
                entity.equipped_weapon = weapon
                entity.inventory = [i for i in entity.inventory if i.id != weapon.id]

        return {"item_id": item.id, "name": item.name}

    # -- Brain --

    def set_creature_brain(self, session_id: str, entity_id: str, brain_type: BrainType, model: str = "") -> BrainType:
        """Switch creature brain (rule_based or llm). Returns actual brain type set."""
        from dnd_simulator.core.character import Creature
        from dnd_simulator.core.inner_self import InnerSelf
        from dnd_simulator.core.player import PlayerCharacter
        from dnd_simulator.layers.entities.models import Npc
        from dnd_simulator.llm.brain import LlmBrain

        session = self._get_session(session_id)
        entity = self._get_entities_layer(session).get_entity(entity_id)
        if entity is None or not isinstance(entity, Creature):
            raise ValueError(f"Creature '{entity_id}' not found")
        entity.brain = self._brain_factory.create(brain_type, session_id=session_id)
        if not isinstance(entity, PlayerCharacter) and not entity.temporary:
            entity.inner_self = entity.inner_self or InnerSelf()
        actual_type = BrainType.LLM if isinstance(entity.brain, LlmBrain) else BrainType.RULE_BASED
        if isinstance(entity, Npc):
            entity.ai_type = actual_type
        return actual_type


def _inner_self_response(entity: object, inner_self: object) -> dict[str, object]:
    """Translate domain data into the explicit GM API representation."""
    from dnd_simulator.core.character import Character
    from dnd_simulator.core.inner_self import InnerSelf, TypedGoal

    assert isinstance(inner_self, InnerSelf)
    return {
        "relations": [
            {"target_id": relation.target_id, "type": relation.type, "intensity": relation.intensity}
            for relation in inner_self.relations
        ],
        "mood": inner_self.mood,
        "goals": [
            (
                {"kind": "typed", "type": goal.type, "target_id": goal.target_id, "status": goal.status}
                if isinstance(goal, TypedGoal)
                else {"kind": "freeform", "text": goal.text, "status": goal.status}
            )
            for goal in inner_self.goals
        ],
        "character_alignment": entity.alignment if isinstance(entity, Character) else None,
        "alignment_accumulation": {
            "law_chaos": inner_self.alignment.law_chaos,
            "good_evil": inner_self.alignment.good_evil,
        },
        "journal": inner_self.journal,
        "thoughts": list(inner_self.thoughts),
        "current_conversation": inner_self.current_conversation,
        "perceived_event_buffer": [
            {
                "event_type": event.event_type,
                "actor_id": event.actor_id,
                "target_id": event.target_id,
                "description": event.description,
                "at_seconds": event.at_seconds,
                "heard": event.heard,
            }
            for event in inner_self.perceived_event_buffer
        ],
    }


def _parse_spawn(data: dict[str, Any], known_locations: set[str] | None = None) -> Entity:
    """Create the right entity type based on entity_type field."""
    entity_kind = EntityKind(data.get("entity_type", EntityKind.NPC.value))

    if entity_kind is EntityKind.NPC:
        from dnd_simulator.content_loader import parse_npc

        return parse_npc(str(data["id"]), data, known_locations=known_locations)

    # Monster / generic creature
    from dnd_simulator.content_loader import parse_ability_scores, parse_attacks
    from dnd_simulator.content_loader.schemas import _validate_combat_position
    from dnd_simulator.core.character import Creature

    max_hp = int(data["hp"])
    attacks = parse_attacks(data.get("attacks") or [])
    location_id = str(data["start_location"])
    position = _validate_combat_position(data.get("combat_position"))

    return Creature(
        id=str(data["id"]),
        name=str(data["name"]),
        location_id=location_id,
        max_hp=max_hp,
        current_hp=max_hp,
        ac=int(data["ac"]),
        speed=int(data["speed"]),
        attacks=attacks,
        ability_scores=parse_ability_scores(data),
        combat_position=(position[0], position[1]) if position else None,
        xp_value=int(data.get("xp_value", 0)),
    )
