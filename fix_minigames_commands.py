with open('bot/cogs/minigames/cog.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Replace @app_commands.command with @minigames.command for all minigames slash commands
replacements = [
    ('@app_commands.command(name="coinflip"', '@minigames.command(name="coinflip"'),
    ('@app_commands.command(name="dice"', '@minigames.command(name="dice"'),
    ('@app_commands.command(name="rps"', '@minigames.command(name="rps"'),
    ('@app_commands.command(name="roulette"', '@minigames.command(name="roulette"'),
    ('@app_commands.command(name="diceduel"', '@minigames.command(name="diceduel"'),
    ('@app_commands.command(name="tictactoe"', '@minigames.command(name="tictactoe"'),
    ('@app_commands.command(name="connectfour"', '@minigames.command(name="connectfour"'),
    ('@app_commands.command(name="blackjack"', '@minigames.command(name="blackjack"'),
    ('@app_commands.command(name="higherlower"', '@minigames.command(name="higherlower"'),
    ('@app_commands.command(name="guessnumber"', '@minigames.command(name="guessnumber"'),
    ('@app_commands.command(name="wordguess"', '@minigames.command(name="wordguess"'),
    ('@app_commands.command(name="trivia"', '@minigames.command(name="trivia"'),
    ('@app_commands.command(name="daily"', '@minigames.command(name="daily"'),
    ('@app_commands.command(name="stats"', '@minigames.command(name="stats"'),
    ('@app_commands.command(name="leaderboard"', '@minigames.command(name="leaderboard"'),
    ('@app_commands.command(name="toggle"', '@minigames.command(name="toggle"'),
    ('@app_commands.command(name="cooldown"', '@minigames.command(name="cooldown"'),
    ('@app_commands.command(name="config"', '@minigames.command(name="config"'),
    ('@app_commands.command(name="8ball"', '@minigames.command(name="8ball"'),
    ('@app_commands.command(name="coinflip"', '@minigames.command(name="coinflip"'),
    ('@app_commands.command(name="roll"', '@minigames.command(name="roll"'),
    ('@app_commands.command(name="tournament"', '@minigames.command(name="tournament"'),
]

for old, new in replacements:
    content = content.replace(old, new)

with open('bot/cogs/minigames/cog.py', 'w', encoding='utf-8') as f:
    f.write(content)

print('Done')