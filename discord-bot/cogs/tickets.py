import discord
from discord.ext import commands
from discord import app_commands
from datetime import datetime, timezone
from typing import Optional
import re

# ── Config ────────────────────────────────────────────────────────────────────

SUPPORT_CATEGORY_NAME  = "Support Tickets"
PURCHASE_CATEGORY_NAME = "Purchase Tickets"
STAFF_ROLE_NAME        = "Staff"
PURCHASE_ROLE_NAME     = "Purchase"

# ── Helpers ───────────────────────────────────────────────────────────────────

def ticket_embed(title: str, description: str, color: discord.Color) -> discord.Embed:
    embed = discord.Embed(title=title, description=description, color=color)
    embed.timestamp = datetime.now(timezone.utc)
    return embed

def ts_embed() -> datetime:
    return datetime.now(timezone.utc)

async def get_or_create_role(guild: discord.Guild, name: str, color: discord.Color = discord.Color.default(), **kwargs) -> discord.Role:
    role = discord.utils.get(guild.roles, name=name)
    if not role:
        role = await guild.create_role(name=name, color=color, reason="Ticket system auto-setup", **kwargs)
    return role

async def get_or_create_category(guild: discord.Guild, name: str) -> discord.CategoryChannel:
    cat = discord.utils.get(guild.categories, name=name)
    if not cat:
        cat = await guild.create_category(name=name, reason="Ticket system auto-setup")
    return cat

def creator_id_from_topic(topic: Optional[str]) -> Optional[int]:
    """Extract the creator user ID stored in the channel topic."""
    if not topic:
        return None
    match = re.search(r"\((\d+)\)$", topic)
    return int(match.group(1)) if match else None

# ── Plan Selection View (Monthly / Lifetime) ──────────────────────────────────

class PlanSelectionView(discord.ui.View):
    """Sent inside a ticket so the opener can choose Monthly or Lifetime."""

    def __init__(self):
        super().__init__(timeout=None)  # persistent — survives bot restart

    def _get_creator_id(self, channel: discord.TextChannel) -> Optional[int]:
        return creator_id_from_topic(channel.topic)

    def _can_select(self, interaction: discord.Interaction) -> bool:
        creator_id = self._get_creator_id(interaction.channel)
        return creator_id is None or interaction.user.id == creator_id

    async def _handle_selection(self, interaction: discord.Interaction, plan: str, emoji: str, color: discord.Color):
        if not self._can_select(interaction):
            return await interaction.response.send_message(
                "Only the ticket creator can select the plan.", ephemeral=True
            )

        for item in self.children:
            item.disabled = True

        selected_embed = discord.Embed(
            title=f"{emoji} Plan Selected: {plan}",
            description=f"{interaction.user.mention} has selected the **{plan}** plan.\n\nOur team will follow up with the details shortly.",
            color=color
        )
        selected_embed.timestamp = ts_embed()
        await interaction.response.edit_message(embed=selected_embed, view=self)

    @discord.ui.button(label="📅 Monthly", style=discord.ButtonStyle.primary, custom_id="plan_monthly")
    async def monthly(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._handle_selection(interaction, "Monthly", "📅", discord.Color.blue())

    @discord.ui.button(label="♾️ Lifetime", style=discord.ButtonStyle.success, custom_id="plan_lifetime")
    async def lifetime(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._handle_selection(interaction, "Lifetime", "♾️", discord.Color.gold())


# ── Close Ticket View ─────────────────────────────────────────────────────────

class CloseTicketView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    def _can_close(self, interaction: discord.Interaction) -> bool:
        member = interaction.user
        creator_id = creator_id_from_topic(interaction.channel.topic)
        if creator_id and member.id == creator_id:
            return True
        role_names = {r.name for r in member.roles}
        return (
            STAFF_ROLE_NAME in role_names
            or PURCHASE_ROLE_NAME in role_names
            or member.guild_permissions.administrator
        )

    @discord.ui.button(label="🔒 Close Ticket", style=discord.ButtonStyle.danger, custom_id="close_ticket")
    async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self._can_close(interaction):
            return await interaction.response.send_message(
                "Only the ticket creator or a staff member can close this ticket.",
                ephemeral=True
            )

        for item in self.children:
            item.disabled = True

        embed = ticket_embed(
            "🔒 Ticket Closing",
            f"This ticket was closed by {interaction.user.mention}.\nThe channel will be deleted in **5 seconds**.",
            discord.Color.red()
        )
        await interaction.response.edit_message(embed=embed, view=self)

        import asyncio
        await asyncio.sleep(5)
        try:
            await interaction.channel.delete(reason=f"Ticket closed by {interaction.user}")
        except Exception:
            pass


# ── Individual Panel Buttons (dynamic — can be added selectively) ─────────────

class SupportTicketButton(discord.ui.Button):
    def __init__(self):
        super().__init__(
            label="🎫 Support Ticket",
            style=discord.ButtonStyle.primary,
            custom_id="open_support_ticket"
        )

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild  = interaction.guild
        member = interaction.user

        safe_name = member.name.lower().replace(" ", "-")[:20]
        channel_name = f"support-{safe_name}"

        existing = discord.utils.get(guild.text_channels, name=channel_name)
        if existing:
            return await interaction.followup.send(
                f"You already have an open support ticket: {existing.mention}", ephemeral=True
            )

        staff_role = await get_or_create_role(
            guild, STAFF_ROLE_NAME,
            color=discord.Color.blue(), hoist=True, mentionable=True
        )
        category = await get_or_create_category(guild, SUPPORT_CATEGORY_NAME)

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            member:             discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, attach_files=True),
            staff_role:         discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, manage_messages=True, attach_files=True),
            guild.me:           discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True, embed_links=True),
        }

        channel = await guild.create_text_channel(
            name=channel_name,
            category=category,
            overwrites=overwrites,
            topic=f"Support ticket opened by {member} ({member.id})",
            reason=f"Support ticket by {member}"
        )

        # Welcome embed
        welcome_embed = discord.Embed(
            title="🎫 Support Ticket",
            description=(
                f"Welcome {member.mention}! A member of our **{STAFF_ROLE_NAME}** team will be with you shortly.\n\n"
                "**Please describe your issue in detail** so we can assist you as quickly as possible.\n\n"
                "Use the **Close Ticket** button once your issue is resolved."
            ),
            color=discord.Color.blue()
        )
        welcome_embed.set_footer(text=f"Ticket opened by {member}")
        welcome_embed.timestamp = ts_embed()
        await channel.send(
            content=f"{member.mention} | {staff_role.mention}",
            embed=welcome_embed,
            view=CloseTicketView()
        )

        await interaction.followup.send(
            f"✅ Your support ticket has been opened: {channel.mention}", ephemeral=True
        )


class PurchaseTicketButton(discord.ui.Button):
    def __init__(self):
        super().__init__(
            label="💰 Purchase Ticket",
            style=discord.ButtonStyle.success,
            custom_id="open_purchase_ticket"
        )

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild  = interaction.guild
        member = interaction.user

        safe_name = member.name.lower().replace(" ", "-")[:20]
        channel_name = f"purchase-{safe_name}"

        existing = discord.utils.get(guild.text_channels, name=channel_name)
        if existing:
            return await interaction.followup.send(
                f"You already have an open purchase ticket: {existing.mention}", ephemeral=True
            )

        purchase_role = await get_or_create_role(
            guild, PURCHASE_ROLE_NAME,
            color=discord.Color.gold(), hoist=True, mentionable=True
        )
        category = await get_or_create_category(guild, PURCHASE_CATEGORY_NAME)

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            member:             discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, attach_files=True),
            purchase_role:      discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, manage_messages=True, attach_files=True),
            guild.me:           discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True, embed_links=True),
        }

        channel = await guild.create_text_channel(
            name=channel_name,
            category=category,
            overwrites=overwrites,
            topic=f"Purchase ticket opened by {member} ({member.id})",
            reason=f"Purchase ticket by {member}"
        )

        # Welcome embed
        welcome_embed = discord.Embed(
            title="💰 Purchase Ticket",
            description=(
                f"Welcome {member.mention}! A member of our **{PURCHASE_ROLE_NAME}** team will be with you shortly.\n\n"
                "**Please describe what you'd like to purchase** and include any relevant details.\n\n"
                "Use the **Close Ticket** button when you're done."
            ),
            color=discord.Color.gold()
        )
        welcome_embed.set_footer(text=f"Ticket opened by {member}")
        welcome_embed.timestamp = ts_embed()
        await channel.send(
            content=f"{member.mention} | {purchase_role.mention}",
            embed=welcome_embed,
            view=CloseTicketView()
        )

        # Plan selection
        plan_embed = discord.Embed(
            title="📋 Select Your Plan",
            description="Please select which plan you'd like to purchase:",
            color=discord.Color.greyple()
        )
        plan_embed.timestamp = ts_embed()
        await channel.send(embed=plan_embed, view=PlanSelectionView())

        await interaction.followup.send(
            f"✅ Your purchase ticket has been opened: {channel.mention}", ephemeral=True
        )


# ── Ticket Panel View (built from individual buttons) ─────────────────────────

class TicketPanelView(discord.ui.View):
    """Panel posted in a channel. show_support / show_purchase control which buttons appear."""

    def __init__(self, show_support: bool = True, show_purchase: bool = True):
        super().__init__(timeout=None)
        if show_support:
            self.add_item(SupportTicketButton())
        if show_purchase:
            self.add_item(PurchaseTicketButton())


# ── Ticket Setup View (shown to admin before posting the panel) ───────────────

class TicketSetupView(discord.ui.View):
    """Ephemeral config UI: admin selects which buttons the posted panel will have."""

    def __init__(self):
        super().__init__(timeout=90)
        self.show_support  = True
        self.show_purchase = True
        self.confirmed     = False
        self._refresh_buttons()

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _refresh_buttons(self):
        self.clear_items()
        self.add_item(self._toggle_btn("🎫 Support Ticket",  "support",  self.show_support))
        self.add_item(self._toggle_btn("💰 Purchase Ticket", "purchase", self.show_purchase))
        self.add_item(self._select_all_btn())
        confirm = discord.ui.Button(
            label="✅ Post Panel",
            style=discord.ButtonStyle.success,
            custom_id="setup_confirm",
            disabled=not (self.show_support or self.show_purchase),
            row=1
        )
        confirm.callback = self._on_confirm
        self.add_item(confirm)
        cancel = discord.ui.Button(label="❌ Cancel", style=discord.ButtonStyle.secondary, custom_id="setup_cancel", row=1)
        cancel.callback = self._on_cancel
        self.add_item(cancel)

    def _toggle_btn(self, label: str, key: str, active: bool) -> discord.ui.Button:
        btn = discord.ui.Button(
            label=label,
            style=discord.ButtonStyle.success if active else discord.ButtonStyle.secondary,
            custom_id=f"setup_toggle_{key}",
            row=0
        )
        async def callback(interaction: discord.Interaction, _k=key):
            if _k == "support":
                self.show_support = not self.show_support
            else:
                self.show_purchase = not self.show_purchase
            self._refresh_buttons()
            await interaction.response.edit_message(embed=self._status_embed(), view=self)
        btn.callback = callback
        return btn

    def _select_all_btn(self) -> discord.ui.Button:
        all_on = self.show_support and self.show_purchase
        btn = discord.ui.Button(
            label="⚡ Select All" if not all_on else "⚡ Deselect All",
            style=discord.ButtonStyle.blurple,
            custom_id="setup_all",
            row=0
        )
        async def callback(interaction: discord.Interaction):
            new = not (self.show_support and self.show_purchase)
            self.show_support = self.show_purchase = new
            self._refresh_buttons()
            await interaction.response.edit_message(embed=self._status_embed(), view=self)
        btn.callback = callback
        return btn

    def _status_embed(self) -> discord.Embed:
        lines = [
            f"{'✅' if self.show_support  else '⬜'} **Support Ticket** button",
            f"{'✅' if self.show_purchase else '⬜'} **Purchase Ticket** button",
        ]
        embed = discord.Embed(
            title="🎟️ Configure Ticket Panel",
            description="Toggle which buttons will appear on the panel, then click **Post Panel**.\n\n" + "\n".join(lines),
            color=discord.Color.blurple()
        )
        embed.set_footer(text="Times out in 90 seconds")
        return embed

    async def _on_confirm(self, interaction: discord.Interaction):
        self.confirmed = True
        for item in self.children:
            item.disabled = True
        await interaction.response.edit_message(
            embed=ticket_embed("✅ Panel Posted", "The ticket panel has been posted below.", discord.Color.green()),
            view=self
        )
        self.stop()

    async def _on_cancel(self, interaction: discord.Interaction):
        for item in self.children:
            item.disabled = True
        await interaction.response.edit_message(
            embed=ticket_embed("❌ Cancelled", "No panel was posted.", discord.Color.red()),
            view=self
        )
        self.stop()

    async def on_timeout(self):
        pass  # ephemeral message expires on its own


# ── Cog ───────────────────────────────────────────────────────────────────────

class Tickets(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        # Register persistent views so all button custom_ids are handled after restart
        bot.add_view(TicketPanelView(show_support=True, show_purchase=True))
        bot.add_view(CloseTicketView())
        bot.add_view(PlanSelectionView())

    # ── Panel embed (used by both prefix and slash) ───────────────────────────

    def _panel_embed(self, show_support: bool, show_purchase: bool, guild: Optional[discord.Guild] = None) -> discord.Embed:
        parts = []
        if show_support:
            parts.append("🎫 **Support Ticket**\n　Get help from our Staff team. Only you and Staff can see your ticket.")
        if show_purchase:
            parts.append("💰 **Purchase Ticket**\n　Start a purchase. Only you and the Purchase team can see your ticket.")
        parts.append("*You can only have one ticket of each type open at a time.*")

        embed = discord.Embed(
            title="🎟️ Ticket System",
            description="Need help or want to make a purchase? Open a ticket below!\n\n" + "\n\n".join(parts),
            color=discord.Color.blurple()
        )
        if guild and guild.icon:
            embed.set_thumbnail(url=guild.icon.url)
        embed.set_footer(text="Click a button below to open a ticket")
        embed.timestamp = ts_embed()
        return embed

    # ── Prefix command ────────────────────────────────────────────────────────

    @commands.command(name="ticket", aliases=["tickets", "ticketpanel"])
    @commands.has_permissions(administrator=True)
    async def ticket_panel(self, ctx):
        """Interactive setup then post the ticket panel in this channel."""
        await ctx.message.delete()
        setup = TicketSetupView()
        setup_msg = await ctx.send(embed=setup._status_embed(), view=setup, ephemeral=False)
        await setup.wait()
        try:
            await setup_msg.delete()
        except Exception:
            pass
        if setup.confirmed:
            panel_view = TicketPanelView(show_support=setup.show_support, show_purchase=setup.show_purchase)
            await ctx.send(
                embed=self._panel_embed(setup.show_support, setup.show_purchase, ctx.guild),
                view=panel_view
            )

    @ticket_panel.error
    async def ticket_error(self, ctx, error):
        if isinstance(error, commands.MissingPermissions):
            await ctx.send(embed=ticket_embed(
                "Permission Denied",
                "You need **Administrator** permission to post the ticket panel.",
                discord.Color.red()
            ))

    # ── Slash command ─────────────────────────────────────────────────────────

    @app_commands.command(name="ticket", description="Configure and post the ticket panel (Administrator only)")
    @app_commands.checks.has_permissions(administrator=True)
    async def slash_ticket(self, interaction: discord.Interaction):
        setup = TicketSetupView()
        await interaction.response.send_message(embed=setup._status_embed(), view=setup, ephemeral=True)
        await setup.wait()
        if setup.confirmed:
            panel_view = TicketPanelView(show_support=setup.show_support, show_purchase=setup.show_purchase)
            await interaction.channel.send(
                embed=self._panel_embed(setup.show_support, setup.show_purchase, interaction.guild),
                view=panel_view
            )

    @slash_ticket.error
    async def slash_ticket_error(self, interaction: discord.Interaction, error: app_commands.AppCommandError):
        msg = "You need **Administrator** permission to post the ticket panel."
        if not interaction.response.is_done():
            await interaction.response.send_message(
                embed=ticket_embed("Permission Denied", msg, discord.Color.red()), ephemeral=True
            )

async def setup(bot):
    await bot.add_cog(Tickets(bot))
