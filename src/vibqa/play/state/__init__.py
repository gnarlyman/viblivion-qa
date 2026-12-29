"""What the game says about itself at one moment, in types. Read `snapshot.WorldSnapshot`."""

from vibqa.play.state.catalog import ItemCatalog, ItemRecord
from vibqa.play.state.memory import WorldMemory, world_memory
from vibqa.play.state.snapshot import (
    CharState,
    DoorLockView,
    FurnitureView,
    PhysicsView,
    QuestProgressView,
    StackView,
    Support,
    WorldSnapshot,
)

__all__ = [
    "CharState",
    "DoorLockView",
    "FurnitureView",
    "ItemCatalog",
    "ItemRecord",
    "PhysicsView",
    "QuestProgressView",
    "StackView",
    "Support",
    "WorldMemory",
    "WorldSnapshot",
    "world_memory",
]
