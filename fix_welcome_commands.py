with open('bot/cogs/welcome/cog.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Replace @app_commands.command with @welcome.command for all welcome slash commands
replacements = [
    ('@app_commands.command(name="welcomestatus"', '@welcome.command(name="welcomestatus"'),
    ('@app_commands.command(name="welcometest"', '@welcome.command(name="welcometest"'),
    ('@app_commands.command(name="welcomesetup"', '@welcome.command(name="welcomesetup"'),
    ('@app_commands.command(name="welcomemessage"', '@welcome.command(name="welcomemessage"'),
    ('@app_commands.command(name="welcomeembed"', '@welcome.command(name="welcomeembed"'),
    ('@app_commands.command(name="welcomecolor"', '@welcome.command(name="welcomecolor"'),
    ('@app_commands.command(name="welcomeimage"', '@welcome.command(name="welcomeimage"'),
    ('@app_commands.command(name="welcomedm"', '@welcome.command(name="welcomedm"'),
    ('@app_commands.command(name="welcomeautorole"', '@welcome.command(name="welcomeautorole"'),
    ('@app_commands.command(name="goodbyesetup"', '@welcome.command(name="goodbyesetup"'),
    ('@app_commands.command(name="goodbyemessage"', '@welcome.command(name="goodbyemessage"'),
    ('@app_commands.command(name="goodbyeembed"', '@welcome.command(name="goodbyeembed"'),
    ('@app_commands.command(name="goodbyetest"', '@welcome.command(name="goodbyetest"'),
    ('@app_commands.command(name="welcomereset"', '@welcome.command(name="welcomereset"'),
]

for old, new in replacements:
    content = content.replace(old, new)

with open('bot/cogs/welcome/cog.py', 'w', encoding='utf-8') as f:
    f.write(content)

print('Done')