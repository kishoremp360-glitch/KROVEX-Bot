"""Shared /game command group for KROVEX."""

from __future__ import annotations

import discord
from discord import app_commands


# The main /game group - defined once and shared between minigames and arcade_actions cogs
game = app_commands.Group(name="game", description="KROVEX Game Arcade & Action Platform")

# Subgroup for minigames cog
minigames = app_commands.Group(name="minigames", description="Interactive minigames & puzzles", parent=game)

# Subgroups for arcade_actions cog
interactive = app_commands.Group(name="interactive", description="Interactive member actions", parent=game)
arcade = app_commands.Group(name="arcade", description="Arcade & competitive games", parent=game)
serverevent = app_commands.Group(name="serverevent", description="Server-wide action events", parent=game)
chaos = app_commands.Group(name="chaos", description="Chaos & random interactions", parent=game)
virtualworld = app_commands.Group(name="virtualworld", description="Virtual world & pet actions", parent=game)
party = app_commands.Group(name="party", description="Social & party actions", parent=game)
event = app_commands.Group(name="event", description="Event management & launcher", parent=game)

# All subgroups for easy iteration
SUBGROUPS = {
    "minigames": minigames,
    "interactive": interactive,
    "arcade": arcade,
    "serverevent": serverevent,
    "chaos": chaos,
    "virtualworld": virtualworld,
    "party": party,
    "event": event,
}