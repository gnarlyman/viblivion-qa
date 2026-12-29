"""One decision per observed stack. Menu actions may only narrow those decisions."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from vibqa.play.state import ItemCatalog, ItemRecord, StackView, WorldSnapshot

Skills = Mapping[str, float]
_UNKNOWN: Skills = MappingProxyType({})
_SUPPLIES = frozenset(
    {"hammer", "lockpick", "soul_gem", "ammo", "potion", "ingredient", "scroll", "sigil_stone", "light"}
)


def _fraction(current: float | None, maximum: int) -> float:
    if current is None:
        return 1.0
    if current <= 0:
        return 0.0
    return min(1.25, current / maximum) if maximum else 1.0


def value_for_me(stack: StackView, record: ItemRecord, skills: Skills) -> float:
    """Relative gear utility. Missing rank is neutral, missing extras assume base condition."""
    rank = min(100, max(0, skills.get(record.skill, 50)))
    condition = _fraction(stack.health, record.max_health)
    power = _fraction(stack.charge, record.max_charge) if record.enchanted else 0.0
    # Pure enchantments (staves, clothing) have no physical base rating.
    base = record.rating or float(bool(power))
    return base * (0.5 + rank / 100) * condition * (1 + 0.5 * power)


@dataclass(frozen=True, slots=True)
class EvaluatedStack:
    stack: StackView
    record: ItemRecord | None
    value: float
    role: str

    @property
    def form_id(self) -> str:
        return self.stack.form

    @property
    def stack_index(self) -> int:
        return self.stack.index

    @property
    def to_sell(self) -> bool:
        return self.role == "sell"

    @property
    def to_drop(self) -> bool:
        return self.role == "drop"

    @property
    def to_store(self) -> bool:
        return self.role == "spare_part"

    @property
    def _maintain(self) -> bool:
        return self.role in ("worn", "ghosts", "practice") or self.role.startswith("best(")

    @property
    def to_repair(self) -> bool:
        return bool(
            self._maintain
            and self.record
            and self.stack.health is not None
            and self.stack.health < self.record.max_health
        )

    @property
    def to_recharge(self) -> bool:
        return bool(
            self._maintain
            and self.record
            and self.stack.charge is not None
            and self.stack.charge < self.record.max_charge
        )


def _hits_ghosts(stack: StackView, record: ItemRecord) -> bool:
    return record.ghost_capable and (
        record.ignores_resistance or not record.enchanted or stack.charge is None or stack.charge > 0
    )


def _resolve(stack: StackView, catalog: ItemCatalog) -> ItemRecord | None:
    """Runtime equipment facts belong to this observation, never to a shared form cache."""
    record = catalog.resolve(stack)
    if record or not stack.form.startswith("FF"):
        return record
    if not stack.slot or stack.rating is None or stack.weight is None or stack.gold_value is None:
        return None
    slot = stack.slot
    skill = stack.skill or ""
    weapon = stack.form_type == 33 or (
        stack.form_type is None and slot.lower() in ("weapon", "melee", "marksman", "bow", "staff")
    )
    if weapon:
        tag, kind = "WEAP", "weapon"
        if skill in ("Marksman", "Staff"):
            slot = skill
        elif slot.lower() in ("bow", "marksman", "staff"):
            slot = "Staff" if slot.lower() == "staff" else "Marksman"
        else:
            slot = "melee"
    elif stack.form_type in (20, None):
        tag, kind = "ARMO", "armor"
    elif stack.form_type == 22:
        tag, kind = "CLOT", "clothing"
    else:
        return None
    return ItemRecord(
        stack.form,
        stack.name or "",
        tag,
        kind=kind,
        weight=stack.weight,
        gold_value=stack.gold_value,
        rating=stack.rating,
        slot=slot,
        skill=skill,
        quest_item=bool(stack.quest_item),
        enchanted=bool(stack.enchanted),
        ghost_capable=weapon and bool(stack.enchanted),
        max_health=stack.max_health or 0,
        max_charge=stack.max_charge or 0,
    )


class InventoryModel:
    @staticmethod
    def view(
        snapshot: WorldSnapshot,
        *,
        catalog: ItemCatalog,
        skills: Skills = _UNKNOWN,
        protected_forms: frozenset[str] = frozenset(),
    ) -> tuple[EvaluatedStack, ...]:
        """Rank serviceable equipment once, then reserve special uses from the remainder.

        A slot winner already worn or protected keeps that higher-priority role. Unidentified
        forms (including player-made gear) stay protected pending instance metadata.
        """
        stacks = snapshot.stacks or ()
        records = [_resolve(s, catalog) for s in stacks]
        values = [value_for_me(s, r, skills) if r else 0.0 for s, r in zip(stacks, records, strict=True)]
        roles: dict[int, str] = {}
        groups: dict[str, list[int]] = {}
        weapons = []
        for i, (s, r) in enumerate(zip(stacks, records, strict=True)):
            if s.worn:
                roles[i] = "worn"
            elif (
                not r or r.quest_item or s.form in protected_forms or r.kind in ("azuras_star", "gold", "key")
            ):
                roles[i] = "quest"
            elif r.kind in _SUPPLIES:
                roles[i] = f"consumable({max(0, s.count)})"
            if r and r.slot and values[i] > 0:
                groups.setdefault(r.slot, []).append(i)
                if r.form_type == "WEAP":
                    weapons.append(i)

        def priority(i):
            s = stacks[i]
            return -values[i], not s.worn, s.form, s.index

        for slot, choices in groups.items():
            winner = min(choices, key=priority)
            label = (records[winner].skill or slot) if slot == "melee" else slot
            roles.setdefault(winner, f"best({label})")
        if weapons:
            primary = min(groups.get("melee", weapons), key=priority)
            if not _hits_ghosts(stacks[primary], records[primary]):
                ghosts = [i for i in weapons if _hits_ghosts(stacks[i], records[i])]
                if ghosts:
                    roles.setdefault(min(ghosts, key=priority), "ghosts")
            # Reserve at most one light trainer per advancing skill with no usable keeper.
            covered = {records[i].skill for i in weapons if i in roles}
            for i in sorted(weapons, key=lambda i: (records[i].weight, priority(i))):
                skill = records[i].skill
                if skill != "Staff" and skill not in covered and skill in skills and skills[skill] < 100:
                    roles[i] = "practice"
                    covered.add(skill)

        result = []
        for i, (s, r) in enumerate(zip(stacks, records, strict=True)):
            role = roles.get(i)
            if role is None:
                if (r.max_health and s.health == 0) or (r.skill == "Staff" and s.charge == 0):
                    role = "spare_part"
                elif r.gold_value and (not r.weight or r.gold_value >= 2 * r.weight):
                    role = "sell"
                else:
                    role = "drop"
            result.append(EvaluatedStack(s, r, values[i], role))
        return tuple(result)
