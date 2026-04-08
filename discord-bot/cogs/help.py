import discord
from discord.ext import commands
from discord import app_commands
from typing import Literal

CATEGORIES = {
    "moderation": {
        "emoji": "🛡️",
        "label": "Moderation",
        "color": discord.Color.red(),
        "description": "Tools for keeping your server safe and orderly.",
        "commands": [
            ("`/kick` `!kick @user [reason]`", "Kick a member from the server"),
            ("`/ban` `!ban @user [reason]`", "Ban a member from the server"),
            ("`/unban` `!unban user`", "Unban a user by tag or ID"),
            ("`/mute` `!mute @user [minutes] [reason]`", "Timeout a member (default 10 min)"),
            ("`/unmute` `!unmute @user`", "Remove a member's timeout"),
            ("`/warn` `!warn @user [reason]`", "Warn a member (DMs them too)"),
            ("`/warnings` `!warnings @user`", "View a member's warnings"),
            ("`/clearwarns` `!clearwarns @user`", "Clear all warnings for a member"),
            ("`/purge` `!purge [amount]`", "Delete messages (max 100)"),
            ("`/role` `!role @user @role`", "Add or remove a role from a specific member (toggles on/off)"),
            ("`/roleall` `!roleall @role`", "Give a role to **every** member in the server"),
        ],
    },
    "fun": {
        "emoji": "🎮",
        "label": "Fun & Games",
        "color": discord.Color.purple(),
        "description": "Games, randomness, and entertainment for your server.",
        "commands": [
            ("`/trivia` `!trivia`", "Answer a trivia question (15s timer)"),
            ("`/meme` `!meme`", "Get a random meme from Reddit"),
            ("`/8ball` `!8ball <question>`", "Ask the magic 8-ball"),
            ("`/rps` `!rps rock|paper|scissors`", "Play Rock Paper Scissors"),
            ("`/coinflip` `!coinflip`", "Flip a coin"),
            ("`/dice` `!dice [sides]`", "Roll a dice (default d6)"),
            ("`/howcool` `!howcool [@user]`", "Check how cool someone is"),
            ("`/choose` `!choose option1 option2...`", "Randomly pick from options"),
            ("`/hangman` `!hangman`", "Play a game of Hangman"),
        ],
    },
    "utility": {
        "emoji": "🔧",
        "label": "Utility",
        "color": discord.Color.blue(),
        "description": "Helpful tools and server information commands.",
        "commands": [
            ("`/remind` `!remind 10m <message>`", "Set a reminder (s/m/h/d)"),
            ("`/reminders` `!reminders`", "List your active reminders"),
            ("`/poll` `!poll \"Q\" opt1 opt2...`", "Create a reaction poll (up to 10 options)"),
            ("`/serverstats` `!serverstats`", "Detailed server statistics"),
            ("`/serverinfo` `!serverinfo`", "General server information"),
            ("`/userinfo` `!userinfo [@user]`", "View user profile info"),
            ("`/avatar` `!avatar [@user]`", "Show a user's avatar"),
            ("`/ping` `!ping`", "Check the bot's latency"),
        ],
    },
    "tickets": {
        "emoji": "🎟️",
        "label": "Ticket System",
        "color": discord.Color.blurple(),
        "description": "Open support or purchase tickets. Admins post the panel; anyone can open a ticket.",
        "commands": [
            ("`/ticket` `!ticket`", "Opens a setup panel to choose which buttons to include, then posts the panel *(Admin only)*"),
            ("🎫 **Support Ticket** button", "Creates a private channel visible to you + the **Staff** role. Pings @Staff on creation."),
            ("💰 **Purchase Ticket** button", "Creates a private channel visible only to you + the **Purchase** role. Pings @Purchase on creation."),
            ("📅 **Monthly** / ♾️ **Lifetime** buttons", "Appear inside every ticket after it opens. Only the ticket creator can select. Updates the embed with the chosen plan."),
            ("`🔒 Close Ticket` button", "Closes and deletes the ticket channel. Available to the ticket creator, Staff, or Purchase team."),
        ],
    },
    "template": {
        "emoji": "📋",
        "label": "Template & Server Admin",
        "color": discord.Color.gold(),
        "description": "Server structure tools — clone templates, mass-delete, and undo. All require Administrator.",
        "commands": [
            ("`/clonetemplate` `!clonetemplate <link>`", "Fetch a template and interactively choose what to clone: server name, roles, channels (with hierarchy & permission overwrites)"),
            ("`/deleteallchannels` `!deleteallchannels`", "Delete every channel in the server. Saves a snapshot automatically so you can undo."),
            ("`/deleteallroles` `!deleteallroles`", "Delete all deletable roles (skips @everyone and the bot's own roles). Saves a snapshot."),
            ("`/undo` `!undo`", "Restore the server to its state before the last clonetemplate, deleteallchannels, or deleteallroles action."),
        ],
    },
}

def build_overview_embed(bot):
    embed = discord.Embed(
        title="📖 Bot Help",
        description=(
            "A full-featured Discord bot with moderation, fun, utility, and template cloning.\n\n"
            "**Prefix:** `!` &nbsp;|&nbsp; **Slash:** `/`\n\n"
            "Use `/help <category>` or `!help <category>` for detailed command info."
        ),
        color=discord.Color.blurple()
    )
    for key, cat in CATEGORIES.items():
        embed.add_field(
            name=f"{cat['emoji']} {cat['label']}",
            value=f"{cat['description']}\n`/help {key}`",
            inline=False
        )
    embed.set_footer(text=f"{len(bot.commands)} prefix commands • {sum(len(c['commands']) for c in CATEGORIES.values())} total commands")
    return embed

def build_category_embed(category_key):
    cat = CATEGORIES.get(category_key)
    if not cat:
        return None
    embed = discord.Embed(
        title=f"{cat['emoji']} {cat['label']} Commands",
        description=cat["description"],
        color=cat["color"]
    )
    for cmd, desc in cat["commands"]:
        embed.add_field(name=cmd, value=desc, inline=False)
    embed.set_footer(text="Both prefix (!) and slash (/) versions are available for all commands.")
    return embed

class Help(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    # ── Prefix Command ────────────────────────────────────────────────────────

    @commands.command(name="help")
    async def help_command(self, ctx, category: str = None):
        if category is None:
            return await ctx.send(embed=build_overview_embed(self.bot))
        category = category.lower().replace("-", "").replace("_", "")
        key_map = {
            "moderation": "moderation", "mod": "moderation",
            "fun": "fun", "games": "fun", "game": "fun",
            "utility": "utility", "util": "utility", "utils": "utility",
            "template": "template", "templateclone": "template", "clone": "template",
        }
        key = key_map.get(category)
        if not key:
            embed = discord.Embed(
                title="Unknown Category",
                description=f"No category named `{category}`.\n\nAvailable: `moderation`, `fun`, `utility`, `template`",
                color=discord.Color.red()
            )
            return await ctx.send(embed=embed)
        await ctx.send(embed=build_category_embed(key))

    # ── Slash Command ─────────────────────────────────────────────────────────

    @app_commands.command(name="help", description="View all bot commands and categories")
    @app_commands.describe(category="The category to view (leave blank for overview)")
    async def slash_help(
        self,
        interaction: discord.Interaction,
        category: Literal["moderation", "fun", "utility", "tickets", "template"] = None
    ):
        if category is None:
            await interaction.response.send_message(embed=build_overview_embed(self.bot))
        else:
            embed = build_category_embed(category)
            if embed:
                await interaction.response.send_message(embed=embed)
            else:
                await interaction.response.send_message(
                    embed=discord.Embed(title="Unknown Category", color=discord.Color.red()),
                    ephemeral=True
                )

async def setup(bot):
    await bot.add_cog(Help(bot))
