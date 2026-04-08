import discord
from discord.ext import commands
from discord import app_commands
from datetime import timedelta
import json
import os

WARNS_FILE = "warns.json"

def load_warns():
    if os.path.exists(WARNS_FILE):
        with open(WARNS_FILE, "r") as f:
            return json.load(f)
    return {}

def save_warns(data):
    with open(WARNS_FILE, "w") as f:
        json.dump(data, f, indent=2)

def mod_embed(title, description, color=discord.Color.red()):
    embed = discord.Embed(title=title, description=description, color=color)
    embed.set_footer(text="Moderation System")
    return embed

async def _kick(guild, author, member, reason):
    if member.top_role >= author.top_role:
        return None, "You can't kick someone with an equal or higher role."
    await member.kick(reason=reason)
    embed = mod_embed("Member Kicked", f"{member.mention} has been kicked.\n**Reason:** {reason}", discord.Color.orange())
    embed.set_thumbnail(url=member.display_avatar.url)
    return embed, None

async def _ban(guild, author, member, reason):
    if member.top_role >= author.top_role:
        return None, "You can't ban someone with an equal or higher role."
    await member.ban(reason=reason)
    embed = mod_embed("Member Banned", f"{member.mention} has been banned.\n**Reason:** {reason}")
    embed.set_thumbnail(url=member.display_avatar.url)
    return embed, None

async def _mute(guild, author, member, minutes, reason):
    if member.top_role >= author.top_role:
        return None, "You can't mute someone with an equal or higher role."
    await member.timeout(timedelta(minutes=minutes), reason=reason)
    embed = mod_embed("Member Muted", f"{member.mention} has been muted for **{minutes} minute(s)**.\n**Reason:** {reason}", discord.Color.orange())
    embed.set_thumbnail(url=member.display_avatar.url)
    return embed, None

async def _warn(guild, author, member, reason):
    warns = load_warns()
    guild_id = str(guild.id)
    user_id = str(member.id)
    if guild_id not in warns:
        warns[guild_id] = {}
    if user_id not in warns[guild_id]:
        warns[guild_id][user_id] = []
    warns[guild_id][user_id].append({"reason": reason, "by": str(author)})
    save_warns(warns)
    count = len(warns[guild_id][user_id])
    embed = mod_embed("Member Warned", f"{member.mention} has been warned.\n**Reason:** {reason}\n**Total Warnings:** {count}", discord.Color.yellow())
    embed.set_thumbnail(url=member.display_avatar.url)
    return embed, count

class Moderation(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    # ── Prefix Commands ──────────────────────────────────────────────────────

    @commands.command(name="kick")
    @commands.has_permissions(kick_members=True)
    async def kick(self, ctx, member: discord.Member, *, reason="No reason provided"):
        embed, err = await _kick(ctx.guild, ctx.author, member, reason)
        if err:
            return await ctx.send(embed=mod_embed("Error", err))
        await ctx.send(embed=embed)

    @commands.command(name="ban")
    @commands.has_permissions(ban_members=True)
    async def ban(self, ctx, member: discord.Member, *, reason="No reason provided"):
        embed, err = await _ban(ctx.guild, ctx.author, member, reason)
        if err:
            return await ctx.send(embed=mod_embed("Error", err))
        await ctx.send(embed=embed)

    @commands.command(name="unban")
    @commands.has_permissions(ban_members=True)
    async def unban(self, ctx, *, user):
        bans = [ban async for ban in ctx.guild.bans()]
        for ban_entry in bans:
            if str(ban_entry.user) == user or str(ban_entry.user.id) == user:
                await ctx.guild.unban(ban_entry.user)
                return await ctx.send(embed=mod_embed("Member Unbanned", f"{ban_entry.user.mention} has been unbanned.", discord.Color.green()))
        await ctx.send(embed=mod_embed("Error", f"No ban found for `{user}`."))

    @commands.command(name="mute")
    @commands.has_permissions(moderate_members=True)
    async def mute(self, ctx, member: discord.Member, minutes: int = 10, *, reason="No reason provided"):
        embed, err = await _mute(ctx.guild, ctx.author, member, minutes, reason)
        if err:
            return await ctx.send(embed=mod_embed("Error", err))
        await ctx.send(embed=embed)

    @commands.command(name="unmute")
    @commands.has_permissions(moderate_members=True)
    async def unmute(self, ctx, member: discord.Member):
        await member.timeout(None)
        await ctx.send(embed=mod_embed("Member Unmuted", f"{member.mention} has been unmuted.", discord.Color.green()))

    @commands.command(name="warn")
    @commands.has_permissions(kick_members=True)
    async def warn(self, ctx, member: discord.Member, *, reason="No reason provided"):
        embed, count = await _warn(ctx.guild, ctx.author, member, reason)
        await ctx.send(embed=embed)
        try:
            await member.send(embed=mod_embed(f"You were warned in {ctx.guild.name}", f"**Reason:** {reason}\n**Total Warnings:** {count}", discord.Color.yellow()))
        except discord.Forbidden:
            pass

    @commands.command(name="warnings")
    @commands.has_permissions(kick_members=True)
    async def warnings(self, ctx, member: discord.Member):
        warns = load_warns()
        user_warns = warns.get(str(ctx.guild.id), {}).get(str(member.id), [])
        if not user_warns:
            return await ctx.send(embed=mod_embed("Warnings", f"{member.mention} has no warnings.", discord.Color.green()))
        desc = "\n".join([f"**{i+1}.** {w['reason']} *(by {w['by']})*" for i, w in enumerate(user_warns)])
        await ctx.send(embed=mod_embed("Warnings", f"{member.mention} has **{len(user_warns)}** warning(s):\n{desc}", discord.Color.yellow()))

    @commands.command(name="clearwarns")
    @commands.has_permissions(administrator=True)
    async def clearwarns(self, ctx, member: discord.Member):
        warns = load_warns()
        guild_id, user_id = str(ctx.guild.id), str(member.id)
        if guild_id in warns and user_id in warns[guild_id]:
            warns[guild_id][user_id] = []
            save_warns(warns)
        await ctx.send(embed=mod_embed("Warnings Cleared", f"All warnings for {member.mention} have been cleared.", discord.Color.green()))

    @commands.command(name="role")
    @commands.has_permissions(manage_roles=True)
    async def role(self, ctx, member: discord.Member, role: discord.Role):
        if role >= ctx.guild.me.top_role:
            return await ctx.send(embed=mod_embed("Error", f"I can't assign {role.mention} — it's above my highest role."))
        if role in member.roles:
            await member.remove_roles(role, reason=f"Role removed by {ctx.author}")
            await ctx.send(embed=mod_embed("Role Removed", f"Removed {role.mention} from {member.mention}.", discord.Color.orange()))
        else:
            await member.add_roles(role, reason=f"Role added by {ctx.author}")
            await ctx.send(embed=mod_embed("Role Added", f"Added {role.mention} to {member.mention}.", discord.Color.green()))

    @commands.command(name="roleall")
    @commands.has_permissions(manage_roles=True)
    async def roleall(self, ctx, role: discord.Role):
        if role >= ctx.guild.me.top_role:
            return await ctx.send(embed=mod_embed("Error", f"I can't assign {role.mention} — it's above my highest role."))
        progress = await ctx.send(embed=mod_embed("Working…", f"Adding {role.mention} to all members — please wait.", discord.Color.blurple()))
        success, failed = 0, 0
        for member in ctx.guild.members:
            if role not in member.roles:
                try:
                    await member.add_roles(role, reason=f"roleall by {ctx.author}")
                    success += 1
                except Exception:
                    failed += 1
        await progress.delete()
        desc = f"Added {role.mention} to **{success}** member(s)."
        if failed:
            desc += f"\n⚠️ Failed for **{failed}** member(s) (likely bots or higher roles)."
        await ctx.send(embed=mod_embed("Role Added to All", desc, discord.Color.green()))

    @commands.command(name="purge")
    @commands.has_permissions(manage_messages=True)
    async def purge(self, ctx, amount: int = 10):
        if amount > 100:
            return await ctx.send(embed=mod_embed("Error", "Cannot delete more than 100 messages at once."))
        deleted = await ctx.channel.purge(limit=amount + 1)
        msg = await ctx.send(embed=mod_embed("Purge", f"Deleted **{len(deleted)-1}** message(s).", discord.Color.green()))
        await msg.delete(delay=3)

    @kick.error
    @ban.error
    @mute.error
    @warn.error
    async def mod_error(self, ctx, error):
        if isinstance(error, commands.MissingPermissions):
            await ctx.send(embed=mod_embed("Permission Denied", "You don't have permission to use this command."))
        elif isinstance(error, commands.MemberNotFound):
            await ctx.send(embed=mod_embed("Error", "Member not found."))
        else:
            await ctx.send(embed=mod_embed("Error", str(error)))

    # ── Slash Commands ────────────────────────────────────────────────────────

    @app_commands.command(name="kick", description="Kick a member from the server")
    @app_commands.describe(member="The member to kick", reason="Reason for the kick")
    @app_commands.checks.has_permissions(kick_members=True)
    async def slash_kick(self, interaction: discord.Interaction, member: discord.Member, reason: str = "No reason provided"):
        embed, err = await _kick(interaction.guild, interaction.user, member, reason)
        if err:
            return await interaction.response.send_message(embed=mod_embed("Error", err), ephemeral=True)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="ban", description="Ban a member from the server")
    @app_commands.describe(member="The member to ban", reason="Reason for the ban")
    @app_commands.checks.has_permissions(ban_members=True)
    async def slash_ban(self, interaction: discord.Interaction, member: discord.Member, reason: str = "No reason provided"):
        embed, err = await _ban(interaction.guild, interaction.user, member, reason)
        if err:
            return await interaction.response.send_message(embed=mod_embed("Error", err), ephemeral=True)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="unban", description="Unban a user by their tag or ID")
    @app_commands.describe(user="Username#discriminator or user ID")
    @app_commands.checks.has_permissions(ban_members=True)
    async def slash_unban(self, interaction: discord.Interaction, user: str):
        bans = [ban async for ban in interaction.guild.bans()]
        for ban_entry in bans:
            if str(ban_entry.user) == user or str(ban_entry.user.id) == user:
                await interaction.guild.unban(ban_entry.user)
                return await interaction.response.send_message(embed=mod_embed("Member Unbanned", f"{ban_entry.user.mention} has been unbanned.", discord.Color.green()))
        await interaction.response.send_message(embed=mod_embed("Error", f"No ban found for `{user}`."), ephemeral=True)

    @app_commands.command(name="mute", description="Timeout a member")
    @app_commands.describe(member="The member to mute", minutes="Duration in minutes (default 10)", reason="Reason for the mute")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def slash_mute(self, interaction: discord.Interaction, member: discord.Member, minutes: int = 10, reason: str = "No reason provided"):
        embed, err = await _mute(interaction.guild, interaction.user, member, minutes, reason)
        if err:
            return await interaction.response.send_message(embed=mod_embed("Error", err), ephemeral=True)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="unmute", description="Remove timeout from a member")
    @app_commands.describe(member="The member to unmute")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def slash_unmute(self, interaction: discord.Interaction, member: discord.Member):
        await member.timeout(None)
        await interaction.response.send_message(embed=mod_embed("Member Unmuted", f"{member.mention} has been unmuted.", discord.Color.green()))

    @app_commands.command(name="warn", description="Warn a member")
    @app_commands.describe(member="The member to warn", reason="Reason for the warning")
    @app_commands.checks.has_permissions(kick_members=True)
    async def slash_warn(self, interaction: discord.Interaction, member: discord.Member, reason: str = "No reason provided"):
        embed, count = await _warn(interaction.guild, interaction.user, member, reason)
        await interaction.response.send_message(embed=embed)
        try:
            await member.send(embed=mod_embed(f"You were warned in {interaction.guild.name}", f"**Reason:** {reason}\n**Total Warnings:** {count}", discord.Color.yellow()))
        except discord.Forbidden:
            pass

    @app_commands.command(name="warnings", description="View a member's warnings")
    @app_commands.describe(member="The member to check")
    @app_commands.checks.has_permissions(kick_members=True)
    async def slash_warnings(self, interaction: discord.Interaction, member: discord.Member):
        warns = load_warns()
        user_warns = warns.get(str(interaction.guild.id), {}).get(str(member.id), [])
        if not user_warns:
            return await interaction.response.send_message(embed=mod_embed("Warnings", f"{member.mention} has no warnings.", discord.Color.green()))
        desc = "\n".join([f"**{i+1}.** {w['reason']} *(by {w['by']})*" for i, w in enumerate(user_warns)])
        await interaction.response.send_message(embed=mod_embed("Warnings", f"{member.mention} has **{len(user_warns)}** warning(s):\n{desc}", discord.Color.yellow()))

    @app_commands.command(name="clearwarns", description="Clear all warnings for a member")
    @app_commands.describe(member="The member whose warnings to clear")
    @app_commands.checks.has_permissions(administrator=True)
    async def slash_clearwarns(self, interaction: discord.Interaction, member: discord.Member):
        warns = load_warns()
        guild_id, user_id = str(interaction.guild.id), str(member.id)
        if guild_id in warns and user_id in warns[guild_id]:
            warns[guild_id][user_id] = []
            save_warns(warns)
        await interaction.response.send_message(embed=mod_embed("Warnings Cleared", f"All warnings for {member.mention} have been cleared.", discord.Color.green()))

    @app_commands.command(name="role", description="Add or remove a role from a specific member (toggles)")
    @app_commands.describe(member="The member to update", role="The role to add or remove")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def slash_role(self, interaction: discord.Interaction, member: discord.Member, role: discord.Role):
        if role >= interaction.guild.me.top_role:
            return await interaction.response.send_message(
                embed=mod_embed("Error", f"I can't assign {role.mention} — it's above my highest role."), ephemeral=True
            )
        if role in member.roles:
            await member.remove_roles(role, reason=f"Role removed by {interaction.user}")
            await interaction.response.send_message(embed=mod_embed("Role Removed", f"Removed {role.mention} from {member.mention}.", discord.Color.orange()))
        else:
            await member.add_roles(role, reason=f"Role added by {interaction.user}")
            await interaction.response.send_message(embed=mod_embed("Role Added", f"Added {role.mention} to {member.mention}.", discord.Color.green()))

    @app_commands.command(name="roleall", description="Give a role to every member in the server")
    @app_commands.describe(role="The role to assign to all members")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def slash_roleall(self, interaction: discord.Interaction, role: discord.Role):
        if role >= interaction.guild.me.top_role:
            return await interaction.response.send_message(
                embed=mod_embed("Error", f"I can't assign {role.mention} — it's above my highest role."), ephemeral=True
            )
        await interaction.response.defer()
        success, failed = 0, 0
        for member in interaction.guild.members:
            if role not in member.roles:
                try:
                    await member.add_roles(role, reason=f"roleall by {interaction.user}")
                    success += 1
                except Exception:
                    failed += 1
        desc = f"Added {role.mention} to **{success}** member(s)."
        if failed:
            desc += f"\n⚠️ Failed for **{failed}** member(s) (likely bots or higher roles)."
        await interaction.followup.send(embed=mod_embed("Role Added to All", desc, discord.Color.green()))

    @app_commands.command(name="purge", description="Delete a number of messages from this channel")
    @app_commands.describe(amount="Number of messages to delete (max 100)")
    @app_commands.checks.has_permissions(manage_messages=True)
    async def slash_purge(self, interaction: discord.Interaction, amount: int = 10):
        if amount > 100:
            return await interaction.response.send_message(embed=mod_embed("Error", "Cannot delete more than 100 messages at once."), ephemeral=True)
        await interaction.response.defer(ephemeral=True)
        deleted = await interaction.channel.purge(limit=amount)
        await interaction.followup.send(embed=mod_embed("Purge", f"Deleted **{len(deleted)}** message(s).", discord.Color.green()), ephemeral=True)

    @slash_kick.error
    @slash_ban.error
    @slash_mute.error
    @slash_warn.error
    @slash_warnings.error
    @slash_clearwarns.error
    @slash_purge.error
    @slash_role.error
    @slash_roleall.error
    async def slash_mod_error(self, interaction: discord.Interaction, error: app_commands.AppCommandError):
        msg = "You don't have permission to use this command." if isinstance(error, app_commands.MissingPermissions) else str(error)
        if not interaction.response.is_done():
            await interaction.response.send_message(embed=mod_embed("Error", msg), ephemeral=True)
        else:
            await interaction.followup.send(embed=mod_embed("Error", msg), ephemeral=True)

async def setup(bot):
    await bot.add_cog(Moderation(bot))
