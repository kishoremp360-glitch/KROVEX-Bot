with open('bot/cogs/moderation/cog.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Sanctions subgroup
content = content.replace('@mod.command(name="ban",', '@sanctions.command(name="ban",')
content = content.replace('@mod.command(name="unban",', '@sanctions.command(name="unban",')
content = content.replace('@mod.command(name="kick",', '@sanctions.command(name="kick",')
content = content.replace('@mod.command(name="timeout",', '@sanctions.command(name="timeout",')
content = content.replace('@mod.command(name="untimeout",', '@sanctions.command(name="untimeout",')
content = content.replace('@mod.command(name="softban",', '@sanctions.command(name="softban",')
content = content.replace('@mod.command(name="tempban",', '@sanctions.command(name="tempban",')

# Warnings subgroup
content = content.replace('@mod.command(name="warn",', '@warnings.command(name="warn",')
content = content.replace('@mod.command(name="warnings",', '@warnings.command(name="warnings",')
content = content.replace('@mod.command(name="clearwarns",', '@warnings.command(name="clearwarns",')

# Messages subgroup
content = content.replace('@mod.command(name="purge",', '@messages.command(name="purge",')
content = content.replace('@mod.command(name="slowmode",', '@messages.command(name="slowmode",')

# Channels subgroup
content = content.replace('@mod.command(name="lock",', '@channels.command(name="lock",')
content = content.replace('@mod.command(name="unlock",', '@channels.command(name="unlock",')

# Cases subgroup
content = content.replace('@mod.command(name="case",', '@cases.command(name="case",')
content = content.replace('@mod.command(name="modhistory",', '@cases.command(name="modhistory",')
content = content.replace('@mod.command(name="modstats",', '@cases.command(name="modstats",')
content = content.replace('@mod.command(name="caseedit",', '@cases.command(name="caseedit",')
content = content.replace('@mod.command(name="caseclose",', '@cases.command(name="caseclose",')
content = content.replace('@mod.command(name="note",', '@cases.command(name="note",')
content = content.replace('@mod.command(name="notes",', '@cases.command(name="notes",')

# Bulk subgroup
content = content.replace('@mod.command(name="bulkban",', '@bulk.command(name="bulkban",')
content = content.replace('@mod.command(name="bulkkick",', '@bulk.command(name="bulkkick",')
content = content.replace('@mod.command(name="bulktimeout",', '@bulk.command(name="bulktimeout",')
content = content.replace('@mod.command(name="bulkwarn",', '@bulk.command(name="bulkwarn",')

# Nick - keep under mod group

with open('bot/cogs/moderation/cog.py', 'w', encoding='utf-8') as f:
    f.write(content)

print('Done')