import sys
sys.path.insert(0, '.')
from bot.core.bot import DeathBot
from bot.config import BotConfig
import asyncio

async def audit():
    # Load config without validation
    config = BotConfig.from_env(validate=False)
    print(f'Config loaded: {config.bot_name}')
    
    # Create bot instance
    bot = DeathBot(config=config)
    
    # Load cogs
    await bot.load_cogs()
    
    # Get all commands
    print(f'\n=== SLASH COMMANDS ===')
    slash_cmds = bot.tree.get_commands()
    print(f'Total slash command groups: {len(slash_cmds)}')
    for cmd in slash_cmds:
        print(f'  /{cmd.name} - {cmd.description[:80]}')
        if hasattr(cmd, 'commands'):
            for sub in cmd.commands:
                print(f'    /{cmd.name} {sub.name} - {sub.description[:80]}')
                if hasattr(sub, 'commands'):
                    for sub2 in sub.commands:
                        print(f'      /{cmd.name} {sub.name} {sub2.name} - {sub2.description[:80]}')
    
    print(f'\n=== PREFIX COMMANDS ===')
    prefix_cmds = bot.commands
    print(f'Total prefix commands: {len(prefix_cmds)}')
    for cmd in prefix_cmds:
        help_text = cmd.help[:80] if cmd.help else "No help"
        print(f'  !{cmd.name} - {help_text}')
    
    print(f'\n=== COGS LOADED ===')
    for name, cog in bot.cogs.items():
        print(f'  {name}')

asyncio.run(audit())