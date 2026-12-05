"""Static game data from Data Dragon: the only source of champion, item, rune and spell names.

Everything that names a game object (UI, LLM allow-lists, metrics) looks it up here. Names come from
an external source and are untrusted text: escaped in the UI and delimited in prompts.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum


class IconKind(StrEnum):
    """Kinds of Data Dragon images. Rune icons are not versioned; the others are."""

    CHAMPION = "champion"
    ITEM = "item"
    SPELL = "spell"
    RUNE = "rune"


@dataclass(frozen=True, slots=True)
class Champion:
    """A champion; `id` is the numeric key used by the game APIs, `key` the Data Dragon id."""

    id: int
    key: str
    name: str
    icon: str


@dataclass(frozen=True, slots=True)
class Item:
    """A purchasable item."""

    id: int
    name: str
    gold: int
    icon: str


@dataclass(frozen=True, slots=True)
class Rune:
    """A rune (keystones are the runes of a tree's first slot)."""

    id: int
    key: str
    name: str
    icon: str


@dataclass(frozen=True, slots=True)
class RuneTree:
    """A rune path such as Domination, with its slots of runes."""

    id: int
    key: str
    name: str
    icon: str
    slots: tuple[tuple[Rune, ...], ...]

    @property
    def keystones(self) -> tuple[Rune, ...]:
        """The first slot."""
        return self.slots[0] if self.slots else ()


@dataclass(frozen=True, slots=True)
class SummonerSpell:
    """A summoner spell; `id` is the numeric key used by the game APIs."""

    id: int
    key: str
    name: str
    icon: str


@dataclass(frozen=True, slots=True)
class Catalog:
    """One Data Dragon version in one locale."""

    version: str
    locale: str
    champions: Mapping[int, Champion]
    items: Mapping[int, Item]
    rune_trees: Mapping[int, RuneTree]
    spells: Mapping[int, SummonerSpell]

    @property
    def patch(self) -> str:
        """`major.minor` of the Data Dragon version (`16.23.1` → `16.23`)."""
        return ".".join(self.version.split(".")[:2])

    def runes(self) -> dict[int, Rune]:
        """Every rune of every tree, by id."""
        return {
            rune.id: rune
            for tree in self.rune_trees.values()
            for slot in tree.slots
            for rune in slot
        }

    def allowed_ids(self) -> dict[IconKind, frozenset[int]]:
        """IDs an LLM may mention, per kind (docs/SECURITY_MODEL.md, LLM)."""
        return {
            IconKind.CHAMPION: frozenset(self.champions),
            IconKind.ITEM: frozenset(self.items),
            IconKind.RUNE: frozenset(self.runes()) | frozenset(self.rune_trees),
            IconKind.SPELL: frozenset(self.spells),
        }
