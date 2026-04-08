import discord
from discord.ext import commands
from discord import app_commands
import asyncio
import re
import json
import os
from datetime import datetime, timezone
from typing import Dict, Optional

SNAPSHOTS_FILE = "snapshots.json"

# ── Embed helper ──────────────────────────────────────────────────────────────

def tc_embed(title, description, color=discord.Color.blurple()):
    embed = discord.Embed(title=title, description=description, color=color)
    embed.timestamp = datetime.now(timezone.utc)
    return embed

# ── Clone Selection View (multi-toggle buttons) ───────────────────────────────

class CloneSelectionView(discord.ui.View):
    """
    Interactive multi-select panel for template clone options.
    Each option button toggles on/off (green = selected, grey = not selected).
    The embed updates live to reflect the current selection.
    Confirm is disabled until at least one option is chosen.
    """

    LABELS = {
        "name":     ("🏷️ Server Name",  "Rename this server to the template name"),
        "roles":    ("👑 Roles",         "Full hierarchy, colors & permissions"),
        "channels": ("💬 Channels",      "Categories → channels with permission overwrites\n*(Selecting Channels clones role perms onto channels)*"),
    }

    def __init__(self, author: discord.Member, template, source, num_roles, num_cats, num_chans):
        super().__init__(timeout=90)
        self.author = author
        self.template = template
        self.source = source
        self.num_roles = num_roles
        self.num_cats = num_cats
        self.num_chans = num_chans

        self.selected: set[str] = set()
        self.result: Optional[set] = None   # None = timeout/cancel, set = confirmed choices
        self._message: Optional[discord.Message] = None

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _status_icon(self, key: str) -> str:
        return "✅" if key in self.selected else "⬜"

    def build_embed(self) -> discord.Embed:
        usage = getattr(self.template, "uses", getattr(self.template, "usage_count", "N/A"))
        lines = [
            f"**Template:** {self.template.name}",
            f"**Description:** {self.template.description or 'No description'}",
            f"**Creator:** {str(self.template.creator) if self.template.creator else 'Unknown'}",
            f"**Used:** {usage} times",
            f"**Contains:** {self.num_roles} roles • {self.num_cats} categories • {self.num_chans} channels",
            "",
            "**Toggle the options you want to clone, then click Confirm:**",
            "",
        ]
        for key, (label, desc) in self.LABELS.items():
            icon = self._status_icon(key)
            lines.append(f"{icon} **{label}**\n　　{desc}")
        lines += [
            "",
            "ℹ️ Message history is not part of Discord templates.",
            "💾 A snapshot is saved automatically so you can `!undo` afterwards.",
        ]
        color = discord.Color.gold() if not self.selected else discord.Color.green()
        embed = discord.Embed(
            title="🛠️ Server Template Clone",
            description="\n".join(lines),
            color=color
        )
        embed.set_footer(text="Select options → Confirm  |  Times out in 90 seconds")
        embed.timestamp = datetime.now(timezone.utc)
        return embed

    def _refresh_confirm_button(self):
        for item in self.children:
            if getattr(item, "custom_id", None) == "clone_confirm":
                item.disabled = len(self.selected) == 0

    async def _update(self, interaction: discord.Interaction):
        self._refresh_confirm_button()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    # ── Toggle buttons ────────────────────────────────────────────────────────

    @discord.ui.button(label="🏷️ Server Name", style=discord.ButtonStyle.secondary, row=0)
    async def toggle_name(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.author:
            return await interaction.response.send_message("This isn't your panel.", ephemeral=True)
        self.selected ^= {"name"}
        button.style = discord.ButtonStyle.success if "name" in self.selected else discord.ButtonStyle.secondary
        await self._update(interaction)

    @discord.ui.button(label="👑 Roles", style=discord.ButtonStyle.secondary, row=0)
    async def toggle_roles(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.author:
            return await interaction.response.send_message("This isn't your panel.", ephemeral=True)
        self.selected ^= {"roles"}
        button.style = discord.ButtonStyle.success if "roles" in self.selected else discord.ButtonStyle.secondary
        await self._update(interaction)

    @discord.ui.button(label="💬 Channels", style=discord.ButtonStyle.secondary, row=0)
    async def toggle_channels(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.author:
            return await interaction.response.send_message("This isn't your panel.", ephemeral=True)
        self.selected ^= {"channels"}
        button.style = discord.ButtonStyle.success if "channels" in self.selected else discord.ButtonStyle.secondary
        await self._update(interaction)

    @discord.ui.button(label="⚡ Select All", style=discord.ButtonStyle.primary, row=1)
    async def select_all(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.author:
            return await interaction.response.send_message("This isn't your panel.", ephemeral=True)
        all_keys = set(self.LABELS.keys())
        if self.selected == all_keys:
            # Deselect all
            self.selected.clear()
            button.label = "⚡ Select All"
            for item in self.children:
                if isinstance(item, discord.ui.Button) and item.row == 0:
                    item.style = discord.ButtonStyle.secondary
        else:
            # Select all
            self.selected = all_keys.copy()
            button.label = "🚫 Deselect All"
            for item in self.children:
                if isinstance(item, discord.ui.Button) and item.row == 0:
                    item.style = discord.ButtonStyle.success
        await self._update(interaction)

    @discord.ui.button(label="✅ Confirm", style=discord.ButtonStyle.success,
                       row=1, custom_id="clone_confirm", disabled=True)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.author:
            return await interaction.response.send_message("This isn't your panel.", ephemeral=True)
        self.result = self.selected.copy()
        self.stop()
        # Disable all buttons to freeze the UI
        for item in self.children:
            item.disabled = True
        confirm_embed = self.build_embed()
        confirm_embed.color = discord.Color.blurple()
        confirm_embed.set_footer(text="Confirmed — cloning in progress...")
        await interaction.response.edit_message(embed=confirm_embed, view=self)

    @discord.ui.button(label="❌ Cancel", style=discord.ButtonStyle.danger, row=1)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.author:
            return await interaction.response.send_message("This isn't your panel.", ephemeral=True)
        self.result = None
        self.stop()
        for item in self.children:
            item.disabled = True
        cancel_embed = tc_embed("Cancelled", "Template clone was cancelled.", discord.Color.red())
        await interaction.response.edit_message(embed=cancel_embed, view=self)

    async def on_timeout(self):
        self.result = None
        for item in self.children:
            item.disabled = True
        if self._message:
            try:
                await self._message.edit(
                    embed=tc_embed("Timed Out", "No selection made within 90 seconds. Clone cancelled.", discord.Color.red()),
                    view=self
                )
            except Exception:
                pass

# ── Template code extraction ──────────────────────────────────────────────────

def extract_template_code(text):
    text = text.strip()
    # Match known URL patterns — allow alphanumeric, hyphens, underscores
    for pattern in [
        r"discord\.new/([A-Za-z0-9_-]+)",
        r"discord\.com/template/([A-Za-z0-9_-]+)",
    ]:
        match = re.search(pattern, text)
        if match:
            return match.group(1)
    # Accept a bare code (4+ chars, alphanumeric/hyphen/underscore)
    if re.match(r"^[A-Za-z0-9_-]{4,}$", text):
        return text
    return None

# ── Snapshot helpers ──────────────────────────────────────────────────────────

def load_snapshots() -> dict:
    if os.path.exists(SNAPSHOTS_FILE):
        with open(SNAPSHOTS_FILE, "r") as f:
            return json.load(f)
    return {}

def save_snapshots(data: dict):
    with open(SNAPSHOTS_FILE, "w") as f:
        json.dump(data, f, indent=2)

def serialize_overwrites(channel) -> dict:
    result = {}
    try:
        for target, overwrite in channel.overwrites.items():
            if isinstance(target, discord.Role):
                allow, deny = overwrite.pair()
                result[target.name] = {"allow": allow.value, "deny": deny.value}
    except Exception:
        pass
    return result

def deserialize_overwrites(data: dict, role_map: Dict[str, discord.Role]) -> dict:
    overwrites = {}
    for role_name, perms in data.items():
        role = role_map.get(role_name)
        if role:
            allow = discord.Permissions(perms["allow"])
            deny  = discord.Permissions(perms["deny"])
            overwrites[role] = discord.PermissionOverwrite.from_pair(allow, deny)
    return overwrites

def snapshot_guild(guild: discord.Guild, operation: str) -> dict:
    """Serialise all channels and roles of a guild into a JSON-safe dict."""
    roles_data = []
    for role in sorted(guild.roles, key=lambda r: r.position):
        if role.name == "@everyone":
            continue
        roles_data.append({
            "name": role.name,
            "color": role.color.value,
            "permissions": role.permissions.value,
            "hoist": role.hoist,
            "mentionable": role.mentionable,
            "position": role.position,
        })

    channels_data = []
    # Categories first
    for ch in sorted(guild.channels, key=lambda c: c.position):
        if isinstance(ch, discord.CategoryChannel):
            channels_data.append({
                "type": "category",
                "name": ch.name,
                "position": ch.position,
                "overwrites": serialize_overwrites(ch),
            })
    # Then text/voice under their categories
    for ch in sorted(guild.channels, key=lambda c: c.position):
        if isinstance(ch, (discord.TextChannel, discord.VoiceChannel)):
            entry = {
                "type": "text" if isinstance(ch, discord.TextChannel) else "voice",
                "name": ch.name,
                "position": ch.position,
                "category": ch.category.name if ch.category else None,
                "overwrites": serialize_overwrites(ch),
            }
            if isinstance(ch, discord.TextChannel):
                entry["topic"] = ch.topic or ""
                entry["slowmode"] = ch.slowmode_delay
                entry["nsfw"] = ch.nsfw
            else:
                entry["bitrate"] = ch.bitrate
                entry["user_limit"] = ch.user_limit
            channels_data.append(entry)

    return {
        "operation": operation,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "server_name": guild.name,
        "roles": roles_data,
        "channels": channels_data,
    }

# ── Permission overwrite builder (for template source channels) ───────────────

def build_overwrite_dict(channel, role_map: Dict[str, discord.Role]) -> dict:
    overwrites = {}
    try:
        for target, overwrite in channel.overwrites.items():
            if isinstance(target, discord.Role):
                mapped = role_map.get(target.name)
                if mapped is not None:
                    overwrites[mapped] = overwrite
    except Exception:
        pass
    return overwrites

# ── Confirmation helper ───────────────────────────────────────────────────────

async def confirm_action(bot, author, send_fn, description: str) -> bool:
    embed = discord.Embed(
        title="⚠️ Confirm Action",
        description=description + "\n\n**React ✅ to confirm or ❌ to cancel.**",
        color=discord.Color.orange()
    )
    embed.set_footer(text="You have 30 seconds to respond.")
    msg = await send_fn(embed=embed)
    await msg.add_reaction("✅")
    await msg.add_reaction("❌")

    def check(reaction, user):
        return user == author and reaction.message.id == msg.id and str(reaction.emoji) in ["✅", "❌"]

    try:
        reaction, _ = await bot.wait_for("reaction_add", timeout=30.0, check=check)
        return str(reaction.emoji) == "✅"
    except asyncio.TimeoutError:
        await send_fn(embed=tc_embed("Timed Out", "No response received. Action cancelled.", discord.Color.red()))
        return False


class TemplateClone(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    # ── Internal: clone roles ─────────────────────────────────────────────────

    async def _clone_roles(self, guild: discord.Guild, source, template_name: str):
        results = []
        role_map: Dict[str, discord.Role] = {"@everyone": guild.default_role}

        template_roles = sorted(
            [r for r in source.roles if r.name != "@everyone"],
            key=lambda r: r.position
        )

        existing_by_name = {r.name.lower(): r for r in guild.roles}
        created = skipped = 0
        created_role_positions = []

        for t_role in template_roles:
            if t_role.name.lower() in existing_by_name:
                role_map[t_role.name] = existing_by_name[t_role.name.lower()]
                skipped += 1
                continue
            try:
                perms = getattr(t_role, "permissions", discord.Permissions.none())
                new_role = await guild.create_role(
                    name=t_role.name,
                    color=t_role.color,
                    hoist=t_role.hoist,
                    mentionable=t_role.mentionable,
                    permissions=perms,
                    reason=f"Template: {template_name}"
                )
                role_map[t_role.name] = new_role
                created_role_positions.append((t_role.position, new_role))
                created += 1
                await asyncio.sleep(0.5)
            except discord.Forbidden:
                results.append("❌ Missing permissions to create roles")
                return role_map, results
            except Exception:
                pass

        if created_role_positions:
            try:
                await guild.edit_role_positions(
                    positions={role: pos for pos, role in created_role_positions},
                    reason=f"Template hierarchy: {template_name}"
                )
                await asyncio.sleep(1)
            except Exception:
                pass

        results.append(
            f"✅ **Roles:** {created} created, {skipped} skipped — "
            "hierarchy, colors & permissions applied"
        )
        return role_map, results

    # ── Internal: clone channels ──────────────────────────────────────────────

    async def _clone_channels(self, guild, source, template_name, role_map):
        results = []
        category_map: Dict[str, discord.CategoryChannel] = {}
        created_cats = created_text = created_voice = skipped = 0
        existing_by_name = {c.name.lower(): c for c in guild.channels}

        source_cats = sorted(
            [c for c in source.channels if isinstance(c, discord.CategoryChannel)],
            key=lambda c: c.position
        )
        for cat in source_cats:
            key = cat.name.lower()
            if key in existing_by_name and isinstance(existing_by_name[key], discord.CategoryChannel):
                category_map[cat.name] = existing_by_name[key]
                skipped += 1
                continue
            try:
                new_cat = await guild.create_category(
                    name=cat.name,
                    overwrites=build_overwrite_dict(cat, role_map),
                    reason=f"Template: {template_name}"
                )
                category_map[cat.name] = new_cat
                created_cats += 1
                await asyncio.sleep(0.5)
            except discord.Forbidden:
                results.append("❌ Missing permissions to create categories")
                return results
            except Exception:
                pass

        source_chans = sorted(
            [c for c in source.channels if not isinstance(c, discord.CategoryChannel)],
            key=lambda c: c.position
        )
        for chan in source_chans:
            if chan.name.lower() in existing_by_name:
                skipped += 1
                continue
            try:
                parent_cat = category_map.get(chan.category.name) if getattr(chan, "category", None) else None
                overwrites = build_overwrite_dict(chan, role_map)
                if isinstance(chan, discord.TextChannel):
                    await guild.create_text_channel(
                        name=chan.name, category=parent_cat,
                        topic=getattr(chan, "topic", None) or "",
                        slowmode_delay=getattr(chan, "slowmode_delay", 0),
                        nsfw=getattr(chan, "nsfw", False),
                        overwrites=overwrites, reason=f"Template: {template_name}"
                    )
                    created_text += 1
                elif isinstance(chan, discord.VoiceChannel):
                    await guild.create_voice_channel(
                        name=chan.name, category=parent_cat,
                        bitrate=min(getattr(chan, "bitrate", 64000), guild.bitrate_limit),
                        user_limit=getattr(chan, "user_limit", 0),
                        overwrites=overwrites, reason=f"Template: {template_name}"
                    )
                    created_voice += 1
                await asyncio.sleep(0.5)
            except discord.Forbidden:
                results.append("❌ Missing permissions to create channels")
                return results
            except Exception:
                pass

        results.append(f"✅ **Categories:** {created_cats} created")
        results.append(f"✅ **Text channels:** {created_text} created — placed in correct categories")
        results.append(f"✅ **Voice channels:** {created_voice} created — placed in correct categories")
        results.append("✅ **Permission overwrites** applied to all channels")
        if skipped:
            results.append(f"ℹ️ {skipped} item(s) skipped (already existed)")
        return results

    # ── Internal: restore from snapshot ──────────────────────────────────────

    async def _restore_snapshot(self, guild: discord.Guild, snap: dict, send_fn, reason="Undo"):
        results = []
        bot_member = guild.me

        # ── Delete current channels ──
        progress = await send_fn(embed=tc_embed("♻️ Restoring...", "Step 1/3: Removing current channels...", discord.Color.blue()))
        deleted_ch = 0
        for ch in list(guild.channels):
            try:
                await ch.delete(reason=reason)
                deleted_ch += 1
                await asyncio.sleep(0.4)
            except Exception:
                pass
        results.append(f"🗑️ Removed {deleted_ch} current channel(s)")

        # ── Delete current roles ──
        try:
            await progress.edit(embed=tc_embed("♻️ Restoring...", "Step 2/3: Removing current roles...", discord.Color.blue()))
        except Exception:
            pass

        bot_top = bot_member.top_role
        deleted_r = 0
        for role in list(guild.roles):
            if role.name == "@everyone" or role >= bot_top or role in bot_member.roles:
                continue
            try:
                await role.delete(reason=reason)
                deleted_r += 1
                await asyncio.sleep(0.4)
            except Exception:
                pass
        results.append(f"🗑️ Removed {deleted_r} current role(s)")

        # ── Recreate roles ──
        role_map: Dict[str, discord.Role] = {"@everyone": guild.default_role}
        snap_roles = sorted(snap.get("roles", []), key=lambda r: r["position"])
        created_r = 0
        for rd in snap_roles:
            try:
                new_role = await guild.create_role(
                    name=rd["name"],
                    color=discord.Color(rd["color"]),
                    permissions=discord.Permissions(rd["permissions"]),
                    hoist=rd["hoist"],
                    mentionable=rd["mentionable"],
                    reason=reason
                )
                role_map[rd["name"]] = new_role
                created_r += 1
                await asyncio.sleep(0.5)
            except Exception:
                pass

        # Restore hierarchy
        if created_r:
            try:
                pos_map = {}
                for rd in snap_roles:
                    r = role_map.get(rd["name"])
                    if r and r != guild.default_role:
                        pos_map[r] = rd["position"]
                if pos_map:
                    await guild.edit_role_positions(positions=pos_map, reason=reason)
                    await asyncio.sleep(1)
            except Exception:
                pass
        results.append(f"✅ Restored {created_r} role(s) with hierarchy")

        # ── Recreate channels ──
        try:
            await progress.edit(embed=tc_embed("♻️ Restoring...", "Step 3/3: Recreating channels...", discord.Color.blue()))
        except Exception:
            pass

        category_map: Dict[str, discord.CategoryChannel] = {}
        created_cats = created_ch = 0

        snap_channels = snap.get("channels", [])
        for cd in [c for c in snap_channels if c["type"] == "category"]:
            try:
                overwrites = deserialize_overwrites(cd.get("overwrites", {}), role_map)
                new_cat = await guild.create_category(name=cd["name"], overwrites=overwrites, reason=reason)
                category_map[cd["name"]] = new_cat
                created_cats += 1
                await asyncio.sleep(0.5)
            except Exception:
                pass

        for cd in [c for c in snap_channels if c["type"] != "category"]:
            try:
                parent_cat = category_map.get(cd.get("category")) if cd.get("category") else None
                overwrites = deserialize_overwrites(cd.get("overwrites", {}), role_map)
                if cd["type"] == "text":
                    await guild.create_text_channel(
                        name=cd["name"], category=parent_cat,
                        topic=cd.get("topic", ""),
                        slowmode_delay=cd.get("slowmode", 0),
                        nsfw=cd.get("nsfw", False),
                        overwrites=overwrites, reason=reason
                    )
                elif cd["type"] == "voice":
                    await guild.create_voice_channel(
                        name=cd["name"], category=parent_cat,
                        bitrate=min(cd.get("bitrate", 64000), guild.bitrate_limit),
                        user_limit=cd.get("user_limit", 0),
                        overwrites=overwrites, reason=reason
                    )
                created_ch += 1
                await asyncio.sleep(0.5)
            except Exception:
                pass

        results.append(f"✅ Restored {created_cats} categor(ies) and {created_ch} channel(s)")

        # Restore server name
        old_name = snap.get("server_name")
        if old_name and old_name != guild.name:
            try:
                await guild.edit(name=old_name, reason=reason)
                results.append(f"✅ Server name restored to **{old_name}**")
            except Exception:
                pass

        try:
            await progress.delete()
        except Exception:
            pass

        return results

    # ═══════════════════════════════════════════════════════════════════════════
    # COMMANDS
    # ═══════════════════════════════════════════════════════════════════════════

    # ── Clone Template ────────────────────────────────────────────────────────

    async def _run_clone(self, guild: discord.Guild, author, send_fn, template_input: str):
        code = extract_template_code(template_input)
        if not code:
            return await send_fn(embed=tc_embed("Error", "Invalid template link or code.", discord.Color.red()))

        loading_msg = await send_fn(embed=tc_embed("Loading...", "Fetching template information..."))
        template = await self.fetch_template(code)
        if not template:
            try:
                await loading_msg.delete()
            except Exception:
                pass
            return await send_fn(embed=tc_embed(
                "Template Not Found",
                "Could not fetch that template. Please check:\n"
                "• The link/code is correct (`https://discord.new/XXXXXXXX`)\n"
                "• The template hasn't been deleted by its owner\n"
                "• The template is publicly shared (not private)\n\n"
                "Check the bot console for the exact error.",
                discord.Color.red()
            ))
        try:
            await loading_msg.delete()
        except Exception:
            pass

        source = getattr(template, "source_guild", None)
        num_roles = len([r for r in source.roles if r.name != "@everyone"]) if source else "?"
        num_cats  = len([c for c in source.channels if isinstance(c, discord.CategoryChannel)]) if source else "?"
        num_chans = len([c for c in source.channels if not isinstance(c, discord.CategoryChannel)]) if source else "?"

        # ── Interactive button selection panel ────────────────────────────────
        view = CloneSelectionView(author, template, source, num_roles, num_cats, num_chans)
        selection_msg = await send_fn(embed=view.build_embed(), view=view)
        view._message = selection_msg

        await view.wait()

        # view.result is None if cancelled/timed-out, or a set of keys if confirmed
        if not view.result:
            return  # embed was already updated to cancelled/timed-out by the view

        selected = view.result  # e.g. {"name", "roles", "channels"}

        # Save snapshot BEFORE cloning
        snap = snapshot_guild(guild, "clone_template")
        snaps = load_snapshots()
        snaps[str(guild.id)] = snap
        save_snapshots(snaps)

        progress = await send_fn(embed=tc_embed(
            "⏳ Cloning...",
            "Applying template changes — this may take a moment for large templates...",
            discord.Color.blue()
        ))
        results = []
        role_map: Dict[str, discord.Role] = {"@everyone": guild.default_role}

        if "name" in selected:
            try:
                await guild.edit(name=template.name)
                results.append("✅ **Server name** updated")
            except discord.Forbidden:
                results.append("❌ Failed to update server name (missing permissions)")
            except Exception as e:
                results.append(f"❌ Server name error: {e}")

        if "roles" in selected:
            if source:
                new_role_map, role_results = await self._clone_roles(guild, source, template.name)
                role_map.update(new_role_map)
                results.extend(role_results)
            else:
                results.append("⚠️ Role data unavailable from this template")
        else:
            # Still build role_map from existing roles so channel overwrites can reference them
            for r in guild.roles:
                role_map[r.name] = r

        if "channels" in selected:
            if source:
                chan_results = await self._clone_channels(guild, source, template.name, role_map)
                results.extend(chan_results)
            else:
                results.append("⚠️ Channel data unavailable from this template")

        try:
            await progress.delete()
        except Exception:
            pass

        final = discord.Embed(
            title="✅ Template Clone Complete",
            description=f"**Template:** {template.name}\n\n**Results:**\n" + "\n".join(results) +
                        "\n\n💾 Snapshot saved — use `!undo` or `/undo` to revert.",
            color=discord.Color.green()
        )
        final.set_footer(text=f"Cloned by {author}")
        await send_fn(embed=final)

    async def fetch_template(self, code):
        # Try with the raw code first, then fall back to explicit URL forms
        attempts = [
            code,
            f"https://discord.new/{code}",
            f"https://discord.com/template/{code}",
        ]
        for attempt in attempts:
            try:
                return await self.bot.fetch_template(attempt)
            except discord.NotFound:
                print(f"[TemplateClone] Template not found: {attempt}")
                break  # It truly doesn't exist — no point retrying other formats
            except Exception as e:
                print(f"[TemplateClone] fetch_template error ({attempt}): {e}")
        return None

    # ── Delete All Channels ───────────────────────────────────────────────────

    async def _run_delete_channels(self, guild: discord.Guild, author, send_fn):
        confirmed = await confirm_action(
            self.bot, author, send_fn,
            f"⚠️ This will **delete ALL {len(guild.channels)} channel(s)** in **{guild.name}**.\n\n"
            "💾 Your current structure will be saved so you can use `!undo` to restore it."
        )
        if not confirmed:
            return

        # Save snapshot
        snap = snapshot_guild(guild, "delete_channels")
        snaps = load_snapshots()
        snaps[str(guild.id)] = snap
        save_snapshots(snaps)

        # Delete every channel
        deleted = 0
        for ch in list(guild.channels):
            try:
                await ch.delete(reason=f"deleteallchannels by {author}")
                deleted += 1
                await asyncio.sleep(0.4)
            except Exception:
                pass

        # Create a fresh #general to report in
        try:
            new_ch = await guild.create_text_channel(
                name="general",
                reason="Created after deleteallchannels"
            )
            embed = discord.Embed(
                title="🗑️ All Channels Deleted",
                description=(
                    f"Deleted **{deleted}** channel(s) in **{guild.name}**.\n\n"
                    "💾 Snapshot saved — use `!undo` or `/undo` to restore everything."
                ),
                color=discord.Color.green()
            )
            embed.set_footer(text=f"Action by {author}")
            await new_ch.send(embed=embed)
        except Exception:
            pass

    # ── Delete All Roles ──────────────────────────────────────────────────────

    async def _run_delete_roles(self, guild: discord.Guild, author, send_fn):
        bot_member = guild.me
        bot_top = bot_member.top_role
        deletable = [
            r for r in guild.roles
            if r.name != "@everyone" and r < bot_top and r not in bot_member.roles
        ]

        confirmed = await confirm_action(
            self.bot, author, send_fn,
            f"⚠️ This will delete **{len(deletable)} role(s)** from **{guild.name}**.\n"
            "*(Roles above the bot or assigned to the bot itself are kept.)*\n\n"
            "💾 Your current roles will be saved so you can use `!undo` to restore them."
        )
        if not confirmed:
            return

        # Save snapshot
        snap = snapshot_guild(guild, "delete_roles")
        snaps = load_snapshots()
        snaps[str(guild.id)] = snap
        save_snapshots(snaps)

        deleted = 0
        failed = 0
        for role in deletable:
            try:
                await role.delete(reason=f"deleteallroles by {author}")
                deleted += 1
                await asyncio.sleep(0.4)
            except Exception:
                failed += 1

        embed = discord.Embed(
            title="🗑️ Roles Deleted",
            description=(
                f"Deleted **{deleted}** role(s)."
                + (f"\n⚠️ {failed} role(s) could not be deleted." if failed else "")
                + "\n\n💾 Snapshot saved — use `!undo` or `/undo` to restore."
            ),
            color=discord.Color.green()
        )
        embed.set_footer(text=f"Action by {author}")
        await send_fn(embed=embed)

    # ── Undo ─────────────────────────────────────────────────────────────────

    async def _run_undo(self, guild: discord.Guild, author, send_fn):
        snaps = load_snapshots()
        snap = snaps.get(str(guild.id))

        if not snap:
            return await send_fn(embed=tc_embed(
                "No Snapshot Found",
                "There is no saved snapshot for this server.\n"
                "Snapshots are created automatically when you use:\n"
                "• `!clonetemplate` / `/clonetemplate`\n"
                "• `!deleteallchannels` / `/deleteallchannels`\n"
                "• `!deleteallroles` / `/deleteallroles`",
                discord.Color.red()
            ))

        op = snap.get("operation", "unknown").replace("_", " ").title()
        ts = snap.get("timestamp", "Unknown time")
        num_r = len(snap.get("roles", []))
        num_c = len(snap.get("channels", []))

        confirmed = await confirm_action(
            self.bot, author, send_fn,
            f"**Undo: {op}**\n"
            f"Snapshot from: `{ts}`\n"
            f"Will restore: **{num_r} roles** and **{num_c} channels**\n\n"
            "⚠️ This will **delete all current channels and roles** then restore the snapshot.\n"
            "This action cannot itself be undone."
        )
        if not confirmed:
            return

        results = await self._restore_snapshot(guild, snap, send_fn, reason=f"Undo: {op}")

        # Delete the snapshot after using it
        del snaps[str(guild.id)]
        save_snapshots(snaps)

        # Find any channel to send the result in
        target_ch = None
        for ch in guild.text_channels:
            target_ch = ch
            break

        final = discord.Embed(
            title="✅ Undo Complete",
            description="**Results:**\n" + "\n".join(results),
            color=discord.Color.green()
        )
        final.set_footer(text=f"Restored by {author}")

        if target_ch:
            await target_ch.send(embed=final)
        else:
            try:
                await send_fn(embed=final)
            except Exception:
                pass

    # ═══════════════════════════════════════════════════════════════════════════
    # PREFIX COMMANDS
    # ═══════════════════════════════════════════════════════════════════════════

    @commands.command(name="clonetemplate", aliases=["templateclone"])
    @commands.has_permissions(administrator=True)
    async def clone_template(self, ctx, template_input: str = None):
        if not template_input:
            return await ctx.send(embed=tc_embed(
                "Server Template Clone",
                "**Usage:** `!clonetemplate <link or code>`\n\n"
                "**Accepted formats:**\n"
                "• `https://discord.new/ABC123`\n"
                "• `https://discord.com/template/ABC123`\n"
                "• `ABC123` (just the code)"
            ))
        await self._run_clone(ctx.guild, ctx.author, ctx.send, template_input)

    @commands.command(name="deleteallchannels", aliases=["nukechannels"])
    @commands.has_permissions(administrator=True)
    async def delete_all_channels(self, ctx):
        await self._run_delete_channels(ctx.guild, ctx.author, ctx.send)

    @commands.command(name="deleteallroles", aliases=["nukeroles"])
    @commands.has_permissions(administrator=True)
    async def delete_all_roles(self, ctx):
        await self._run_delete_roles(ctx.guild, ctx.author, ctx.send)

    @commands.command(name="undo")
    @commands.has_permissions(administrator=True)
    async def undo(self, ctx):
        await self._run_undo(ctx.guild, ctx.author, ctx.send)

    @clone_template.error
    @delete_all_channels.error
    @delete_all_roles.error
    @undo.error
    async def admin_error(self, ctx, error):
        if isinstance(error, commands.MissingPermissions):
            await ctx.send(embed=tc_embed("Permission Denied", "You need **Administrator** permission.", discord.Color.red()))
        else:
            await ctx.send(embed=tc_embed("Error", str(error), discord.Color.red()))

    # ═══════════════════════════════════════════════════════════════════════════
    # SLASH COMMANDS
    # ═══════════════════════════════════════════════════════════════════════════

    @app_commands.command(name="clonetemplate", description="Clone a Discord server template into this server")
    @app_commands.describe(template="Discord template link or code (e.g. https://discord.new/ABC123)")
    @app_commands.checks.has_permissions(administrator=True)
    async def slash_clone_template(self, interaction: discord.Interaction, template: str):
        await interaction.response.send_message(
            embed=tc_embed("Template Clone", "Starting the clone process..."), ephemeral=False
        )
        await self._run_clone(interaction.guild, interaction.user, interaction.channel.send, template)

    @app_commands.command(name="deleteallchannels", description="Delete ALL channels in this server (saves a snapshot for undo)")
    @app_commands.checks.has_permissions(administrator=True)
    async def slash_delete_all_channels(self, interaction: discord.Interaction):
        await interaction.response.send_message(
            embed=tc_embed("Delete All Channels", "Starting confirmation..."), ephemeral=False
        )
        await self._run_delete_channels(interaction.guild, interaction.user, interaction.channel.send)

    @app_commands.command(name="deleteallroles", description="Delete all deletable roles in this server (saves a snapshot for undo)")
    @app_commands.checks.has_permissions(administrator=True)
    async def slash_delete_all_roles(self, interaction: discord.Interaction):
        await interaction.response.send_message(
            embed=tc_embed("Delete All Roles", "Starting confirmation..."), ephemeral=False
        )
        await self._run_delete_roles(interaction.guild, interaction.user, interaction.channel.send)

    @app_commands.command(name="undo", description="Undo the last clonetemplate, deleteallchannels, or deleteallroles action")
    @app_commands.checks.has_permissions(administrator=True)
    async def slash_undo(self, interaction: discord.Interaction):
        await interaction.response.send_message(
            embed=tc_embed("Undo", "Checking for saved snapshot..."), ephemeral=False
        )
        await self._run_undo(interaction.guild, interaction.user, interaction.channel.send)

    @slash_clone_template.error
    @slash_delete_all_channels.error
    @slash_delete_all_roles.error
    @slash_undo.error
    async def slash_admin_error(self, interaction: discord.Interaction, error: app_commands.AppCommandError):
        msg = "You need **Administrator** permission." if isinstance(error, app_commands.MissingPermissions) else str(error)
        try:
            if not interaction.response.is_done():
                await interaction.response.send_message(embed=tc_embed("Error", msg, discord.Color.red()), ephemeral=True)
            else:
                await interaction.followup.send(embed=tc_embed("Error", msg, discord.Color.red()), ephemeral=True)
        except Exception:
            pass

async def setup(bot):
    await bot.add_cog(TemplateClone(bot))
