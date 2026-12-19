"""Script to rewrite welcome cog with manual command registration."""
import re

with open('bot/cogs/welcome/cog.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Replace the class definition and cog_load method
old_class = '''class Welcome(commands.Cog, name="Welcome"):
    """Automated member greetings, farewells, auto-roles, and welcome verification."""

    def __init__(self, bot: "DeathBot") -> None:
        self.bot = bot
        self._welcome_group = app_commands.Group(name="welcome", description="Welcome greetings, farewells, and autoroles")

    async def cog_load(self) -> None:
        """Register the welcome group to the command tree."""
        # Register all commands to the group first
        self._register_commands()
        # Then add the group to the tree
        self.bot.tree.add_command(self._welcome_group)

    def _register_commands(self) -> None:
        """Register all slash commands to the welcome group."""
        # This method will be called during cog_load to register commands
        # The @welcome.command decorators don't work with dynamic groups,
        # so we register commands manually
        pass'''

new_class = '''class Welcome(commands.Cog, name="Welcome"):
    """Automated member greetings, farewells, auto-roles, and welcome verification."""

    def __init__(self, bot: "DeathBot") -> None:
        self.bot = bot
        self._welcome_group = app_commands.Group(name="welcome", description="Welcome greetings, farewells, and autoroles")

    async def cog_load(self) -> None:
        """Register the welcome group to the command tree."""
        self._register_commands()
        self.bot.tree.add_command(self._welcome_group)

    def _register_commands(self) -> None:
        """Register all slash commands to the welcome group."""
        # welcomestatus
        @self._welcome_group.command(name="welcomestatus", description="View current server welcome system settings.")
        async def welcomestatus_slash(interaction: discord.Interaction) -> None:
            await self._execute_welcomestatus(UnifiedContext.from_interaction(interaction))

        # welcometest
        @self._welcome_group.command(name="welcometest", description="Simulate a welcome greeting preview to test formatting.")
        @app_commands.default_permissions(manage_guild=True)
        async def welcometest_slash(interaction: discord.Interaction) -> None:
            await self._execute_welcometest(UnifiedContext.from_interaction(interaction))

        # welcomesetup
        @self._welcome_group.command(name="welcomesetup", description="Configure welcome announcement channel.")
        @app_commands.describe(channel="Text channel for welcome cards")
        @app_commands.default_permissions(manage_guild=True)
        async def welcomesetup_slash(interaction: discord.Interaction, channel: discord.TextChannel) -> None:
            await self._execute_welcomesetup(UnifiedContext.from_interaction(interaction), channel)

        # welcomemessage
        @self._welcome_group.command(name="welcomemessage", description="Set custom message template for welcomes.")
        @app_commands.describe(template="Template with {user}, {user_name}, {server}, {member_count}")
        @app_commands.default_permissions(manage_guild=True)
        async def welcomemessage_slash(interaction: discord.Interaction, template: str) -> None:
            await self._execute_welcomemessage(UnifiedContext.from_interaction(interaction), template)

        # welcomeembed
        @self._welcome_group.command(name="welcomeembed", description="Toggle embed styling for welcome greetings.")
        @app_commands.default_permissions(manage_guild=True)
        async def welcomeembed_slash(interaction: discord.Interaction) -> None:
            await self._execute_welcomeembed(UnifiedContext.from_interaction(interaction))

        # welcomecolor
        @self._welcome_group.command(name="welcomecolor", description="Set accent color for welcome embeds.")
        @app_commands.describe(color="Hex color code (e.g., #5865F2 or 5865F2)")
        @app_commands.default_permissions(manage_guild=True)
        async def welcomecolor_slash(interaction: discord.Interaction, color: str) -> None:
            await self._execute_welcomecolor(UnifiedContext.from_interaction(interaction), color)

        # welcomeimage
        @self._welcome_group.command(name="welcomeimage", description="Set or remove custom welcome banner image.")
        @app_commands.describe(image_url="Direct image URL (png, jpg, webp, gif) or 'remove' to clear")
        @app_commands.default_permissions(manage_guild=True)
        async def welcomeimage_slash(interaction: discord.Interaction, image_url: str) -> None:
            await self._execute_welcomeimage(UnifiedContext.from_interaction(interaction), image_url)

        # welcomedm
        @self._welcome_group.command(name="welcomedm", description="Configure direct message greeting.")
        @app_commands.describe(enabled="Enable or disable DM greetings", template="DM template with {user}, {server}, {member_count}")
        @app_commands.default_permissions(manage_guild=True)
        async def welcomedm_slash(interaction: discord.Interaction, enabled: bool, template: str = "") -> None:
            await self._execute_welcomedm(UnifiedContext.from_interaction(interaction), enabled, template)

        # welcomeautorole
        @self._welcome_group.command(name="welcomeautorole", description="Add or remove automatic onboarding role.")
        @app_commands.describe(action="add or remove", role="Role to assign on join")
        @app_commands.default_permissions(manage_guild=True)
        async def welcomeautorole_slash(interaction: discord.Interaction, action: str, role: discord.Role) -> None:
            await self._execute_welcomeautorole(UnifiedContext.from_interaction(interaction), action, role)

        # goodbyesetup
        @self._welcome_group.command(name="goodbyesetup", description="Configure farewell announcement channel.")
        @app_commands.describe(channel="Text channel for goodbye cards")
        @app_commands.default_permissions(manage_guild=True)
        async def goodbyesetup_slash(interaction: discord.Interaction, channel: discord.TextChannel) -> None:
            await self._execute_goodbyesetup(UnifiedContext.from_interaction(interaction), channel)

        # goodbyemessage
        @self._welcome_group.command(name="goodbyemessage", description="Set custom farewell template.")
        @app_commands.describe(template="Template with {user}, {user_name}, {server}, {member_count}")
        @app_commands.default_permissions(manage_guild=True)
        async def goodbyemessage_slash(interaction: discord.Interaction, template: str) -> None:
            await self._execute_goodbyemessage(UnifiedContext.from_interaction(interaction), template)

        # goodbyeembed
        @self._welcome_group.command(name="goodbyeembed", description="Toggle embed styling for goodbye messages.")
        @app_commands.default_permissions(manage_guild=True)
        async def goodbyeembed_slash(interaction: discord.Interaction) -> None:
            await self._execute_goodbyeembed(UnifiedContext.from_interaction(interaction))

        # goodbyetest
        @self._welcome_group.command(name="goodbyetest", description="Simulate a farewell preview.")
        @app_commands.default_permissions(manage_guild=True)
        async def goodbyetest_slash(interaction: discord.Interaction) -> None:
            await self._execute_goodbyetest(UnifiedContext.from_interaction(interaction))

        # welcomereset
        @self._welcome_group.command(name="welcomereset", description="Reset all welcome and goodbye settings.")
        @app_commands.default_permissions(manage_guild=True)
        async def welcomereset_slash(interaction: discord.Interaction) -> None:
            await self._execute_welcomereset(UnifiedContext.from_interaction(interaction))'''

content = content.replace(old_class, new_class)

# Remove all @welcome.command decorators
content = re.sub(r'^\s*@welcome\.command\(.*?\n', '', content, flags=re.MULTILINE)

with open('bot/cogs/welcome/cog.py', 'w', encoding='utf-8') as f:
    f.write(content)

print('Done')

import re