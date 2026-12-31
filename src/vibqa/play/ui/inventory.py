"""What is each thing in the pack for? One role per observed stack, and nobody else decides it.

Menu actions may only narrow these decisions: where to sell, how much has to go now, what fits on her back.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field, replace
from types import MappingProxyType

from vibqa.play.state import ItemCatalog, ItemRecord, StackView, WorldSnapshot
from vibqa.play.state.catalog import blow_rate, strikes_left

Skills = Mapping[str, float]
_UNKNOWN: Skills = MappingProxyType({})
_NOTHING: Mapping = MappingProxyType({})
_SUPPLIES = frozenset(
    {"hammer", "lockpick", "soul_gem", "ammo", "potion", "ingredient", "scroll", "sigil_stone", "light"}
)
MELEE = ("Blade", "Blunt")
SECOND = 0.6  # of what her weapon does, for one that is worth taking along as a second
LIGHT_ARM = 20.0  # the most a weapon may weigh that is carried for practice or as a second one
MASTERED = 100  # a skill that no blow raises any more
RINGS = 2  # one for each hand, whichever slot a ring names
SCRIPTED = "a script nobody has read"


@dataclass(frozen=True, slots=True)
class Wants:
    """What this character can use, as far as the pack does not say it. The default knows nothing of it."""

    arm: str = ""  # the weapon skill it fights with. "": whichever serves best
    trains: frozenset[str] | None = None  # weapon skills worth a weak weapon, None: all below 100
    armor: str = ""  # the skill of the armor it wears
    clumsy: frozenset[str] = frozenset()  # weapons that leave no hand for a shield
    restricted: frozenset[str] = frozenset()  # form IDs the game refuses to equip right now
    bonus: Mapping[str, float] | None = None  # what an enchantment is worth on her, in points of armor
    staffs: frozenset[str] | None = None  # those with enough shots left, None: the best one with a charge
    to_fill: frozenset[str] = frozenset()  # empty ones that a soul is worth
    useless: Mapping[str, str] = field(default_factory=lambda: _NOTHING)  # supplies, and why
    stays: Mapping[str, str] = field(default_factory=lambda: _NOTHING)  # what is no gear of hers, and why
    mends: frozenset[bool] = frozenset()  # whether her own hammers mend plain (False), magic (True) things


NOBODY = Wants()


def _fraction(current: float | None, maximum: int) -> float:
    if current is None:
        return 1.0
    if current <= 0:
        return 0.0
    return min(1.25, current / maximum) if maximum else 1.0


def value_for_me(
    stack: StackView,
    record: ItemRecord,
    skills: Skills,
    *,
    bonus: float | None = None,
    dull_weapons: Collection[str] = (),
) -> float:
    """Relative gear utility. Missing rank is neutral, missing extras assume base condition.

    `bonus`: what the enchantment of a thing to wear does, in points of armor."""
    rank = min(100, max(0, skills.get(record.skill, 50)))
    skill_mult = 0.5 + rank / 100
    condition = _fraction(stack.health, record.max_health)
    if bonus is not None:  # a cracked helmet still protects from magic
        return (record.rating * condition + bonus * (condition > 0)) * skill_mult
    dull = stack.form in dull_weapons
    cur_charge = 0.0 if dull else (record.max_charge if stack.charge is None else max(0.0, stack.charge))
    if record.enchanted and record.form_type == "WEAP":
        left = strikes_left(stack, record, dull_weapons)
        physical = record.damage if record.damage > 0 else record.rating
        if cur_charge <= 0 or left <= 0:
            if physical <= 0:
                return 0.0
            return blow_rate(physical, record.speed) * skill_mult * condition
        if record.enchant_cost > 0:
            taper = min(1.0, left / 8.0)
            if record.enchant_damage > 0:
                magic = record.enchant_damage * taper
            elif record.enchant_utility:
                magic = max(2.0, 0.2 * physical) * taper if physical > 0 else taper
            else:
                magic = 0.0
            return blow_rate(physical + magic, record.speed) * skill_mult * condition
    power = 0.0 if dull else (_fraction(stack.charge, record.max_charge) if record.enchanted else 0.0)
    # Pure enchantments (staves, clothing) have no physical base rating.
    base = record.rating or float(bool(power))
    return base * skill_mult * condition * (1 + 0.5 * power)


@dataclass(frozen=True, slots=True)
class EvaluatedStack:
    stack: StackView
    record: ItemRecord | None
    value: float
    role: str
    extra: int = 0  # how many of the stack go beyond what the role asks for
    why: str = ""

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
    def leaving(self) -> int:
        """How many of them she will never use."""
        return self.stack.count if self.role in ("sell", "drop") else self.extra

    @property
    def to_store(self) -> bool:
        """Gear for nothing she knows of, and not to be given away."""
        return bool(
            self.role == "quest" and self.why == SCRIPTED and self.record and self.record.slot
        )

    @property
    def is_best(self) -> bool:
        return self.role.startswith("best(")

    @property
    def _maintain(self) -> bool:
        return self.role in ("worn", "ghosts", "practice", "spare_part") or self.is_best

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


def hits_ghosts(stack: StackView, record: ItemRecord, dull_weapons: Collection[str] = ()) -> bool:
    if not record.ghost_capable:
        return False
    if record.ignores_resistance or not record.enchanted:
        return True
    if stack.form in dull_weapons:
        return False
    if record.enchant_cost > 0:
        return strikes_left(stack, record, dull_weapons) >= 1
    return stack.charge is None or stack.charge > 0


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


def _places(record: ItemRecord) -> list[str]:
    """Where on her body it goes."""
    return list(dict.fromkeys("ring" if s.endswith("_ring") else s for s in record.slot.split("+")))


def _worth_a_trip(record: ItemRecord) -> bool:
    return bool(record.gold_value) and record.gold_value >= 2 * record.weight


class _Pack:
    """One look at everything she carries, to give each stack its role."""

    def __init__(self, stacks, records, skills, wants, incoming):
        self.stacks, self.records, self.skills, self.wants = stacks, records, skills, wants
        self.incoming = incoming
        self.roles: dict[int, str] = {}
        self.why: dict[int, str] = {}
        self.now = [self._value(i) for i in range(len(stacks))]

    def _value(self, i: int, as_new: bool = False) -> float:
        s, r, wants = self.stacks[i], self.records[i], self.wants
        if r is None:
            return 0.0
        worn = r.form_type in ("ARMO", "CLOT")
        bonus = None if wants.bonus is None or not worn else wants.bonus.get(s.form, 0.0)
        if as_new or r.enchanted in wants.mends:  # her hammers see to it before it is needed
            worse = s.health is not None and s.health < r.max_health
            if worse or as_new and s.charge is not None:
                s = replace(s, health=None if worse else s.health, charge=None if as_new else s.charge)
        return value_for_me(s, r, self.skills, bonus=bonus)

    def _order(self, values):
        """The better one first. Of two as good, the one that is on, whole and hers already."""

        def key(i):
            s, r = self.stacks[i], self.records[i]
            return (-values[i], -_fraction(s.health, r.max_health), not s.worn, i == self.incoming,
                    s.form, s.index)

        return key

    def give(self, i: int, role: str) -> None:
        self.roles.setdefault(i, role)

    def fixed(self) -> None:
        """What no comparison decides."""
        wants = self.wants
        for i, (s, r) in enumerate(zip(self.stacks, self.records, strict=True)):
            if s.worn:
                self.roles[i] = "worn"
            elif (
                not r or r.quest_item or r.kind in ("azuras_star", "gold", "key")
                or s.form in wants.stays and not r.slot
            ):
                self.roles[i], self.why[i] = "quest", wants.stays.get(s.form, "")
            elif r.kind in _SUPPLIES:
                if s.form in wants.useless:
                    self.why[i] = wants.useless[s.form]
                else:
                    self.roles[i] = f"consumable({max(0, s.count)})"

    def compete(self, values, label) -> None:
        """The best of everything that takes the same place."""
        order = self._order(values)
        rows = [
            i for i, r in enumerate(self.records)
            if r and r.slot and values[i] > 0 and self.stacks[i].form not in self.wants.restricted
        ]
        arms = sorted((i for i in rows if self.records[i].form_type == "WEAP"), key=order)
        fists = [i for i in arms if self.records[i].slot == "melee"]
        if fists:
            hers = [i for i in fists if self.records[i].skill == self.wants.arm] or fists
            i = next((i for i in hers if self.stacks[i].form not in self.wants.clumsy), None)
            i = i if i is not None else next(
                (i for i in fists if self.stacks[i].form not in self.wants.clumsy), fists[0])
            self.give(i, label(self.records[i].skill or "melee"))
        if not self.wants.arm:  # who fights with one skill has no use for a bow
            for slot in dict.fromkeys(self.records[i].slot for i in arms):
                if slot != "melee" and (slot != "Staff" or self.wants.staffs is None):
                    self.give(next(i for i in arms if self.records[i].slot == slot), label(slot))
        for slot in dict.fromkeys(self.records[i].slot for i in rows if self.records[i].form_type == "APPA"):
            self.give(min((i for i in rows if self.records[i].slot == slot), key=order), label(slot))
        self.dress([i for i in rows if self.records[i].form_type in ("ARMO", "CLOT")], order, label)

    def dress(self, rows, order, label) -> None:
        mine = self.wants.armor
        rows = [i for i in rows if self.stacks[i].form not in self.wants.restricted]

        def kind(i):  # her kind of armor first, any other where she has none of it, a robe last
            r = self.records[i]
            return (r.skill != mine) + (r.form_type == "CLOT") if mine else 0

        for others in (False, True):
            taken = Counter()
            for i in sorted(rows, key=lambda i: (kind(i), order(i))):
                r = self.records[i]
                if others and not (r.form_type == "ARMO" and r.skill != mine):
                    continue
                places = _places(r)
                if all(taken[p] < (RINGS if p == "ring" else 1) for p in places):
                    taken.update(places)
                    self.give(i, "practice" if others else label(r.slot))
            # While hers still advances, a set of the other kind is worn where blows on hers would raise it.
            if not mine or not self.skills.get(mine, MASTERED) < MASTERED:
                return

    def reserve(self) -> None:
        """Special uses, from what no place on her has taken."""
        wants, order = self.wants, self._order(self.now)
        arms = [
            i for i, r in enumerate(self.records)
            if r and r.form_type == "WEAP" and self.now[i] > 0
            and self.stacks[i].form not in wants.clumsy
            and self.stacks[i].form not in wants.restricted
            and (not wants.arm or r.skill in MELEE)
        ]
        for i, s in enumerate(self.stacks):
            if s.form in (wants.staffs or ()):
                self.give(i, "best(Staff)")
            elif s.form in wants.to_fill:
                self.give(i, "spare_part")
        fists = sorted((i for i in arms if self.records[i].slot == "melee"), key=order)
        main = next((i for i in fists if self.roles.get(i, "").startswith("best(")), None)
        main = next((i for i in fists if self.stacks[i].worn), None) if main is None else main
        if arms and not (main is not None and hits_ghosts(self.stacks[main], self.records[main])):
            ghosts = [i for i in arms if hits_ghosts(self.stacks[i], self.records[i])]
            if ghosts:
                self.give(min(ghosts, key=order), "ghosts")
        # One light trainer for each skill that is still worth it: the weakest, for each blow counts the same.
        light = [i for i in arms if self.records[i].weight <= LIGHT_ARM and self.records[i].skill != "Staff"]
        for skill in dict.fromkeys(self.records[i].skill for i in light):
            worth_it = wants.trains is None or skill in wants.trains
            if worth_it and self.skills.get(skill, MASTERED) < MASTERED:
                self.give(min((i for i in light if self.records[i].skill == skill), key=lambda i: (
                    self.records[i].rating, self.records[i].weight, order(i))), "practice")
        # Hers can break in the middle of a fight.
        if wants.arm and sum(i in self.roles for i in fists) == 1:
            second = next((i for i in fists if i in light and i not in self.roles), None)
            if second is not None and (second != self.incoming or self.now[second] >= SECOND * max(
                    self.now[i] for i in fists if i in self.roles)):
                self.give(second, "best(second)")

    def rows(self) -> Iterable[EvaluatedStack]:
        for i, (s, r) in enumerate(zip(self.stacks, self.records, strict=True)):
            role, why, extra = self.roles.get(i), self.why.get(i, ""), 0
            if role is None and s.form in self.wants.stays:  # gear that lost against what she has
                role, why = "quest", self.wants.stays[s.form]
            elif role is None:
                role = "sell" if _worth_a_trip(r) else "drop"
                why = why or (
                    "goods" if not r.slot else "clothes" if r.kind == "clothing" and not r.enchanted
                    else "a better one is carried")
            elif r and r.slot and s.count > 1 and role != "quest" and s.form not in self.wants.stays:
                keep = RINGS if role != "worn" and _places(r) == ["ring"] else 1
                extra = max(0, s.count - keep)
            yield EvaluatedStack(s, r, self.now[i], role, extra, why)


class InventoryModel:
    @staticmethod
    def view(
        snapshot: WorldSnapshot,
        *,
        catalog: ItemCatalog,
        skills: Skills = _UNKNOWN,
        protected_forms: frozenset[str] = frozenset(),
        wants: Wants = NOBODY,
        incoming: int | None = None,
    ) -> tuple[EvaluatedStack, ...]:
        """Rank serviceable equipment once, then reserve special uses from the remainder.

        A slot winner already worn or protected keeps that higher-priority role. Unidentified
        forms (including player-made gear) stay protected pending instance metadata. `incoming`: the stack
        that is not hers yet, and has to be better than what is.
        """
        stacks = snapshot.stacks or ()
        if protected_forms:
            wants = replace(wants, stays={**dict.fromkeys(protected_forms, ""), **wants.stays})
        pack = _Pack(stacks, [_resolve(s, catalog) for s in stacks], skills, wants, incoming)
        pack.fixed()
        pack.compete(pack.now, "best({})".format)
        # What would be the best once it is mended or filled waits for that.
        whole = [pack._value(i, True) if i != incoming else 0.0 for i in range(len(stacks))]
        if whole != pack.now:
            pack.compete(whole, lambda place: "spare_part")
        pack.reserve()
        return tuple(pack.rows())
