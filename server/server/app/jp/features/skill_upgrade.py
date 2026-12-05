"""Skill evolution serves both regions now (Global got it with Grand Masters):
app/skill_upgrade.py. JP's pipeline keeps calling it through this name."""

from ...skill_upgrade import HANDLERS, after, before, unparsed, upgrade_info  # noqa: F401
