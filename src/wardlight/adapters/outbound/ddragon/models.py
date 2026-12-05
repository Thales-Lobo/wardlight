"""Shapes of the Data Dragon files Wardlight reads. Unknown fields are ignored."""

from pydantic import BaseModel, ConfigDict, Field


class _Model(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)


class Image(_Model):
    """`image` block of champions, items and spells."""

    full: str = Field(min_length=1, max_length=128)


class ChampionData(_Model):
    """One entry of `champion.json`."""

    id: str = Field(min_length=1, max_length=64)
    key: int
    name: str = Field(max_length=128)
    image: Image


class ChampionFile(_Model):
    """`champion.json`."""

    data: dict[str, ChampionData]


class Gold(_Model):
    """Item prices."""

    total: int = Field(ge=0)
    purchasable: bool = True


class ItemData(_Model):
    """One entry of `item.json` (keyed by item id)."""

    name: str = Field(max_length=256)
    gold: Gold
    image: Image


class ItemFile(_Model):
    """`item.json`."""

    data: dict[int, ItemData]


class RuneData(_Model):
    """One rune of `runesReforged.json`."""

    id: int
    key: str = Field(max_length=64)
    name: str = Field(max_length=128)
    icon: str = Field(min_length=1, max_length=256)


class RuneSlot(_Model):
    """A row of runes."""

    runes: list[RuneData]


class RuneTreeData(_Model):
    """A rune path of `runesReforged.json` (the file is a list of these)."""

    id: int
    key: str = Field(max_length=64)
    name: str = Field(max_length=128)
    icon: str = Field(min_length=1, max_length=256)
    slots: list[RuneSlot]


class SpellData(_Model):
    """One entry of `summoner.json`."""

    id: str = Field(max_length=64)
    key: int
    name: str = Field(max_length=128)
    image: Image


class SpellFile(_Model):
    """`summoner.json`."""

    data: dict[str, SpellData]
