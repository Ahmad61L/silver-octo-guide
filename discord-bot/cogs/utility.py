import discord
from discord.ext import commands, tasks
from discord import app_commands
import json
import os
from datetime import datetime, timezone

REMINDERS_FILE = "reminders.json"

def load_json(path):
    if os.path.exists(path):
        with open(path, "r") as f:
            return json.load(f)
    return {}

def save_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2)

def util_embed(title, description, color=discord.Color.blue()):
    embed = discord.Embed(title=title, description=description, color=color)
    embed.timestamp = datetime.now(timezone.utc)
    return embed

def _serverstats_embed(guild):
    total = guild.member_count
    bots = sum(1 for m in guild.members if m.bot)
    humans = total - bots
    online = sum(1 for m in guild.members if m.status != discord.Status.offline and not m.bot)
    embed = discord.Embed(title=f"📊 {guild.name} Stats", color=discord.Color.blurple())
    if guild.icon:
        embed.set_thumbnail(url=guild.icon.url)
    embed.add_field(name="👥 Members", value=f"Total: {total}\nHumans: {humans}\nBots: {bots}\nOnline: {online}", inline=True)
    embed.add_field(name="💬 Channels", value=f"Text: {len(guild.text_channels)}\nVoice: {len(guild.voice_channels)}\nCategories: {len(guild.categories)}", inline=True)
    embed.add_field(name="🏷️ Roles", value=str(len(guild.roles) - 1), inline=True)
    embed.add_field(name="📅 Created", value=guild.created_at.strftime("%B %d, %Y"), inline=True)
    embed.add_field(name="👑 Owner", value=guild.owner.mention if guild.owner else "Unknown", inline=True)
    embed.add_field(name="🌍 Locale", value=str(guild.preferred_locale), inline=True)
    embed.set_footer(text=f"ID: {guild.id}")
    embed.timestamp = datetime.now(timezone.utc)
    return embed

def _userinfo_embed(member):
    roles = [r.mention for r in reversed(member.roles) if r.name != "@everyone"]
    embed = discord.Embed(title=f"User Info — {member}", color=member.color)
    embed.set_thumbnail(url=member.display_avatar.url)
    embed.add_field(name="🆔 ID", value=member.id, inline=True)
    embed.add_field(name="📅 Joined Server", value=member.joined_at.strftime("%B %d, %Y") if member.joined_at else "Unknown", inline=True)
    embed.add_field(name="📅 Account Created", value=member.created_at.strftime("%B %d, %Y"), inline=True)
    embed.add_field(name="🤖 Bot", value="Yes" if member.bot else "No", inline=True)
    embed.add_field(name=f"🏷️ Roles ({len(roles)})", value=" ".join(roles[:10]) if roles else "None", inline=False)
    embed.timestamp = datetime.now(timezone.utc)
    return embed

def _serverinfo_embed(guild):
    embed = discord.Embed(title=guild.name, description=guild.description or "No description", color=discord.Color.blurple())
    if guild.icon:
        embed.set_thumbnail(url=guild.icon.url)
    embed.add_field(name="Owner", value=guild.owner.mention if guild.owner else "Unknown")
    embed.add_field(name="Members", value=guild.member_count)
    embed.add_field(name="Channels", value=len(guild.channels))
    embed.add_field(name="Roles", value=len(guild.roles))
    embed.add_field(name="Boost Level", value=guild.premium_tier)
    embed.add_field(name="Boosts", value=guild.premium_subscription_count)
    embed.add_field(name="Created", value=guild.created_at.strftime("%B %d, %Y"))
    embed.set_footer(text=f"ID: {guild.id}")
    embed.timestamp = datetime.now(timezone.utc)
    return embed

def _parse_time(time_str):
    units = {"s": 1, "m": 60, "h": 3600, "d": 86400}
    unit = time_str[-1].lower()
    if unit not in units:
        return None, "Use format like `10m`, `2h`, `1d`."
    try:
        amount = int(time_str[:-1])
    except ValueError:
        return None, "Invalid time format. Example: `10m`, `2h`"
    seconds = amount * units[unit]
    if seconds > 604800:
        return None, "Reminders can't be longer than 7 days."
    return seconds, None

class Utility(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.reminders = load_json(REMINDERS_FILE)
        self.reminder_loop.start()

    def cog_unload(self):
        self.reminder_loop.cancel()

    @tasks.loop(seconds=30)
    async def reminder_loop(self):
        now = datetime.now(timezone.utc).timestamp()
        to_remove = []
        for key, reminder in self.reminders.items():
            if now >= reminder["time"]:
                channel = self.bot.get_channel(reminder["channel_id"])
                if channel:
                    try:
                        await channel.send(embed=util_embed("⏰ Reminder!", f"<@{reminder['user_id']}> Here's your reminder:\n**{reminder['message']}**", discord.Color.gold()))
                    except Exception:
                        pass
                to_remove.append(key)
        for key in to_remove:
            del self.reminders[key]
        if to_remove:
            save_json(REMINDERS_FILE, self.reminders)

    @reminder_loop.before_loop
    async def before_reminder_loop(self):
        await self.bot.wait_until_ready()

    # ── Prefix Commands ───────────────────────────────────────────────────────

    @commands.command(name="remind")
    async def remind(self, ctx, time: str, *, message: str):
        seconds, err = _parse_time(time)
        if err:
            return await ctx.send(embed=util_embed("Error", err))
        fire_time = datetime.now(timezone.utc).timestamp() + seconds
        key = f"{ctx.author.id}_{int(fire_time)}"
        self.reminders[key] = {"user_id": ctx.author.id, "channel_id": ctx.channel.id, "time": fire_time, "message": message}
        save_json(REMINDERS_FILE, self.reminders)
        await ctx.send(embed=util_embed("Reminder Set ⏰", f"Got it! I'll remind you in **{time}**:\n*{message}*", discord.Color.green()))

    @commands.command(name="reminders")
    async def list_reminders(self, ctx):
        now = datetime.now(timezone.utc).timestamp()
        user_reminders = {k: v for k, v in self.reminders.items() if v["user_id"] == ctx.author.id}
        if not user_reminders:
            return await ctx.send(embed=util_embed("Reminders", "You have no active reminders."))
        desc = ""
        for i, (k, v) in enumerate(user_reminders.items(), 1):
            secs_left = max(0, int(v["time"] - now))
            m, s = divmod(secs_left, 60)
            h, m = divmod(m, 60)
            desc += f"**{i}.** {v['message']} *(in {'{}h {}m'.format(h,m) if h else '{}m {}s'.format(m,s)})*\n"
        await ctx.send(embed=util_embed(f"Your Reminders ({len(user_reminders)})", desc))

    @commands.command(name="poll")
    async def poll(self, ctx, question: str, *options):
        if len(options) < 2:
            return await ctx.send(embed=util_embed("Poll", 'Provide a question in quotes and at least 2 options.\nExample: `!poll "Best color?" Red Blue Green`'))
        if len(options) > 10:
            return await ctx.send(embed=util_embed("Poll", "Maximum 10 options for a poll."))
        number_emojis = ["1️⃣","2️⃣","3️⃣","4️⃣","5️⃣","6️⃣","7️⃣","8️⃣","9️⃣","🔟"]
        desc = f"**{question}**\n\n" + "\n".join(f"{number_emojis[i]} {opt}" for i, opt in enumerate(options))
        embed = discord.Embed(title="📊 Poll", description=desc, color=discord.Color.blurple())
        embed.set_footer(text=f"Poll by {ctx.author.display_name}")
        embed.timestamp = datetime.now(timezone.utc)
        msg = await ctx.send(embed=embed)
        for i in range(len(options)):
            await msg.add_reaction(number_emojis[i])
        try:
            await ctx.message.delete()
        except discord.Forbidden:
            pass

    @commands.command(name="serverstats")
    async def serverstats(self, ctx):
        await ctx.send(embed=_serverstats_embed(ctx.guild))

    @commands.command(name="userinfo")
    async def userinfo(self, ctx, member: discord.Member = None):
        await ctx.send(embed=_userinfo_embed(member or ctx.author))

    @commands.command(name="serverinfo")
    async def serverinfo(self, ctx):
        await ctx.send(embed=_serverinfo_embed(ctx.guild))

    @commands.command(name="ping")
    async def ping(self, ctx):
        latency = round(self.bot.latency * 1000)
        color = discord.Color.green() if latency < 100 else discord.Color.yellow() if latency < 200 else discord.Color.red()
        await ctx.send(embed=util_embed("🏓 Pong!", f"Bot latency: **{latency}ms**", color))

    @commands.command(name="avatar")
    async def avatar(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        embed = discord.Embed(title=f"{member.display_name}'s Avatar", color=member.color)
        embed.set_image(url=member.display_avatar.url)
        await ctx.send(embed=embed)

    # ── Slash Commands ────────────────────────────────────────────────────────

    @app_commands.command(name="remind", description="Set a reminder")
    @app_commands.describe(time="Time until reminder (e.g. 10m, 2h, 1d)", message="What to remind you about")
    async def slash_remind(self, interaction: discord.Interaction, time: str, message: str):
        seconds, err = _parse_time(time)
        if err:
            return await interaction.response.send_message(embed=util_embed("Error", err), ephemeral=True)
        fire_time = datetime.now(timezone.utc).timestamp() + seconds
        key = f"{interaction.user.id}_{int(fire_time)}"
        self.reminders[key] = {"user_id": interaction.user.id, "channel_id": interaction.channel.id, "time": fire_time, "message": message}
        save_json(REMINDERS_FILE, self.reminders)
        await interaction.response.send_message(embed=util_embed("Reminder Set ⏰", f"Got it! I'll remind you in **{time}**:\n*{message}*", discord.Color.green()), ephemeral=True)

    @app_commands.command(name="reminders", description="List your active reminders")
    async def slash_reminders(self, interaction: discord.Interaction):
        now = datetime.now(timezone.utc).timestamp()
        user_reminders = {k: v for k, v in self.reminders.items() if v["user_id"] == interaction.user.id}
        if not user_reminders:
            return await interaction.response.send_message(embed=util_embed("Reminders", "You have no active reminders."), ephemeral=True)
        desc = ""
        for i, (k, v) in enumerate(user_reminders.items(), 1):
            secs_left = max(0, int(v["time"] - now))
            m, s = divmod(secs_left, 60)
            h, m = divmod(m, 60)
            desc += f"**{i}.** {v['message']} *(in {'{}h {}m'.format(h,m) if h else '{}m {}s'.format(m,s)})*\n"
        await interaction.response.send_message(embed=util_embed(f"Your Reminders ({len(user_reminders)})", desc), ephemeral=True)

    @app_commands.command(name="poll", description="Create a reaction poll")
    @app_commands.describe(
        question="The poll question",
        option1="Option 1", option2="Option 2", option3="Option 3 (optional)",
        option4="Option 4 (optional)", option5="Option 5 (optional)"
    )
    async def slash_poll(self, interaction: discord.Interaction, question: str, option1: str, option2: str, option3: str = None, option4: str = None, option5: str = None):
        options = [o for o in [option1, option2, option3, option4, option5] if o]
        number_emojis = ["1️⃣","2️⃣","3️⃣","4️⃣","5️⃣"]
        desc = f"**{question}**\n\n" + "\n".join(f"{number_emojis[i]} {opt}" for i, opt in enumerate(options))
        embed = discord.Embed(title="📊 Poll", description=desc, color=discord.Color.blurple())
        embed.set_footer(text=f"Poll by {interaction.user.display_name}")
        embed.timestamp = datetime.now(timezone.utc)
        await interaction.response.send_message(embed=embed)
        msg = await interaction.original_response()
        for i in range(len(options)):
            await msg.add_reaction(number_emojis[i])

    @app_commands.command(name="serverstats", description="View detailed server statistics")
    async def slash_serverstats(self, interaction: discord.Interaction):
        await interaction.response.send_message(embed=_serverstats_embed(interaction.guild))

    @app_commands.command(name="userinfo", description="View information about a user")
    @app_commands.describe(member="The member to look up (defaults to you)")
    async def slash_userinfo(self, interaction: discord.Interaction, member: discord.Member = None):
        await interaction.response.send_message(embed=_userinfo_embed(member or interaction.user))

    @app_commands.command(name="serverinfo", description="View server information")
    async def slash_serverinfo(self, interaction: discord.Interaction):
        await interaction.response.send_message(embed=_serverinfo_embed(interaction.guild))

    @app_commands.command(name="ping", description="Check the bot's latency")
    async def slash_ping(self, interaction: discord.Interaction):
        latency = round(self.bot.latency * 1000)
        color = discord.Color.green() if latency < 100 else discord.Color.yellow() if latency < 200 else discord.Color.red()
        await interaction.response.send_message(embed=util_embed("🏓 Pong!", f"Bot latency: **{latency}ms**", color))

    @app_commands.command(name="avatar", description="Display a user's avatar")
    @app_commands.describe(member="The member whose avatar to show (defaults to you)")
    async def slash_avatar(self, interaction: discord.Interaction, member: discord.Member = None):
        member = member or interaction.user
        embed = discord.Embed(title=f"{member.display_name}'s Avatar", color=member.color)
        embed.set_image(url=member.display_avatar.url)
        await interaction.response.send_message(embed=embed)

async def setup(bot):
    await bot.add_cog(Utility(bot))
