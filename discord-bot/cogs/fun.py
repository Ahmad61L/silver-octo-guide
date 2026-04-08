import discord
from discord.ext import commands
from discord import app_commands
import random
import asyncio
import aiohttp
from typing import Literal

TRIVIA_QUESTIONS = [
    {"q": "What is the capital of France?", "a": "paris"},
    {"q": "How many sides does a hexagon have?", "a": "6"},
    {"q": "What planet is known as the Red Planet?", "a": "mars"},
    {"q": "Who wrote 'Romeo and Juliet'?", "a": "shakespeare"},
    {"q": "What is the largest ocean on Earth?", "a": "pacific"},
    {"q": "What is 7 x 8?", "a": "56"},
    {"q": "What language is primarily used in Discord bots made with discord.py?", "a": "python"},
    {"q": "What is the chemical symbol for Gold?", "a": "au"},
    {"q": "In what year was the Eiffel Tower built?", "a": "1889"},
    {"q": "What is the fastest land animal?", "a": "cheetah"},
    {"q": "How many colors are in a rainbow?", "a": "7"},
    {"q": "What is the smallest planet in our solar system?", "a": "mercury"},
    {"q": "Who painted the Mona Lisa?", "a": "da vinci"},
    {"q": "What is H2O more commonly known as?", "a": "water"},
    {"q": "What is the longest river in the world?", "a": "nile"},
]

EIGHT_BALL_RESPONSES = [
    "It is certain.", "It is decidedly so.", "Without a doubt.",
    "Yes, definitely.", "You may rely on it.", "As I see it, yes.",
    "Most likely.", "Outlook good.", "Yes.", "Signs point to yes.",
    "Reply hazy, try again.", "Ask again later.", "Better not tell you now.",
    "Cannot predict now.", "Concentrate and ask again.",
    "Don't count on it.", "My reply is no.", "My sources say no.",
    "Outlook not so good.", "Very doubtful.",
]

RPS_EMOJIS = {"rock": "🪨", "paper": "📄", "scissors": "✂️"}
RPS_WINS = {"rock": "scissors", "paper": "rock", "scissors": "paper"}

def fun_embed(title, description, color=discord.Color.purple()):
    return discord.Embed(title=title, description=description, color=color)

async def _fetch_meme():
    subreddits = ["memes", "dankmemes", "me_irl", "funny"]
    sub = random.choice(subreddits)
    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(
                f"https://www.reddit.com/r/{sub}/random.json?limit=1",
                headers={"User-Agent": "DiscordBot/1.0"}
            ) as resp:
                if resp.status != 200:
                    return None, None
                data = await resp.json()
                post = data[0]["data"]["children"][0]["data"]
                if post.get("over_18"):
                    return None, None
                embed = discord.Embed(title=post["title"], color=discord.Color.purple())
                embed.set_image(url=post["url"])
                embed.set_footer(text=f"👍 {post['ups']} | r/{sub}")
                return embed, None
        except Exception:
            return None, "error"

def _rps_result(choice):
    bot_choice = random.choice(list(RPS_EMOJIS.keys()))
    if choice == bot_choice:
        result, color = "It's a tie!", discord.Color.yellow()
    elif RPS_WINS[choice] == bot_choice:
        result, color = "You win! 🎉", discord.Color.green()
    else:
        result, color = "I win! 😎", discord.Color.red()
    embed = fun_embed(
        "Rock Paper Scissors",
        f"You chose: {RPS_EMOJIS[choice]} **{choice}**\nI chose: {RPS_EMOJIS[bot_choice]} **{bot_choice}**\n\n**{result}**",
        color
    )
    return embed

class Fun(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.active_trivia = {}

    # ── Trivia helper ─────────────────────────────────────────────────────────

    async def _run_trivia(self, channel, send_fn):
        if channel.id in self.active_trivia:
            await send_fn(embed=fun_embed("Trivia", "A trivia game is already running in this channel!"))
            return
        question = random.choice(TRIVIA_QUESTIONS)
        self.active_trivia[channel.id] = True
        await send_fn(embed=fun_embed("Trivia Time!", f"**{question['q']}**\n\nYou have **15 seconds** to answer!", discord.Color.gold()))
        def check(m):
            return m.channel == channel and not m.author.bot
        try:
            answer = await self.bot.wait_for("message", timeout=15.0, check=check)
            if answer.content.lower().strip() == question["a"].lower():
                await channel.send(embed=fun_embed("Correct! ✅", f"{answer.author.mention} got it right! The answer was **{question['a']}**", discord.Color.green()))
            else:
                await channel.send(embed=fun_embed("Wrong! ❌", f"The correct answer was **{question['a']}**. Better luck next time!", discord.Color.red()))
        except asyncio.TimeoutError:
            await channel.send(embed=fun_embed("Time's Up! ⏰", f"Nobody answered in time! The answer was **{question['a']}**.", discord.Color.red()))
        finally:
            self.active_trivia.pop(channel.id, None)

    # ── Prefix Commands ───────────────────────────────────────────────────────

    @commands.command(name="trivia")
    async def trivia(self, ctx):
        await self._run_trivia(ctx.channel, ctx.send)

    @commands.command(name="meme")
    async def meme(self, ctx):
        embed, err = await _fetch_meme()
        if embed:
            await ctx.send(embed=embed)
        else:
            await ctx.send(embed=fun_embed("Meme", "Couldn't fetch a meme right now. Try again!"))

    @commands.command(name="8ball")
    async def eightball(self, ctx, *, question):
        response = random.choice(EIGHT_BALL_RESPONSES)
        await ctx.send(embed=fun_embed("🎱 Magic 8-Ball", f"**Question:** {question}\n**Answer:** {response}"))

    @commands.command(name="rps")
    async def rps(self, ctx, choice: str):
        choice = choice.lower()
        if choice not in RPS_EMOJIS:
            return await ctx.send(embed=fun_embed("RPS", "Choose **rock**, **paper**, or **scissors**!"))
        await ctx.send(embed=_rps_result(choice))

    @commands.command(name="coinflip")
    async def coinflip(self, ctx):
        result = random.choice(["Heads 🪙", "Tails 🪙"])
        await ctx.send(embed=fun_embed("Coin Flip", f"The coin landed on **{result}**!"))

    @commands.command(name="dice")
    async def dice(self, ctx, sides: int = 6):
        if sides < 2 or sides > 100:
            return await ctx.send(embed=fun_embed("Dice", "Sides must be between 2 and 100."))
        await ctx.send(embed=fun_embed("Dice Roll", f"🎲 You rolled a **{random.randint(1, sides)}** (d{sides})"))

    @commands.command(name="howcool")
    async def howcool(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        cool = random.randint(0, 100)
        bar = "█" * (cool // 10) + "░" * (10 - cool // 10)
        await ctx.send(embed=fun_embed("Cool Meter 😎", f"{member.mention} is **{cool}% cool**!\n[{bar}]"))

    @commands.command(name="choose")
    async def choose(self, ctx, *options):
        if len(options) < 2:
            return await ctx.send(embed=fun_embed("Choose", "Provide at least 2 options separated by spaces."))
        await ctx.send(embed=fun_embed("I Choose...", f"🎯 **{random.choice(options)}**"))

    @commands.command(name="hangman")
    async def hangman(self, ctx):
        await self._run_hangman(ctx.channel, ctx.author, ctx.send)

    # ── Hangman helper ────────────────────────────────────────────────────────

    async def _run_hangman(self, channel, author, send_fn):
        words = ["python", "discord", "computer", "elephant", "umbrella", "keyboard", "javascript", "mountain"]
        word = random.choice(words)
        guessed = set()
        wrong = 0
        max_wrong = 6
        STAGES = [
            "```\n  +---+\n  |   |\n      |\n      |\n      |\n      |\n=========```",
            "```\n  +---+\n  |   |\n  O   |\n      |\n      |\n      |\n=========```",
            "```\n  +---+\n  |   |\n  O   |\n  |   |\n      |\n      |\n=========```",
            "```\n  +---+\n  |   |\n  O   |\n /|   |\n      |\n      |\n=========```",
            "```\n  +---+\n  |   |\n  O   |\n /|\\  |\n      |\n      |\n=========```",
            "```\n  +---+\n  |   |\n  O   |\n /|\\  |\n /    |\n      |\n=========```",
            "```\n  +---+\n  |   |\n  O   |\n /|\\  |\n / \\  |\n      |\n=========```",
        ]
        display = lambda: " ".join(l if l in guessed else "_" for l in word)
        def check(m):
            return m.channel == channel and m.author == author and len(m.content) == 1
        embed = discord.Embed(title="Hangman", color=discord.Color.blurple())
        embed.description = f"{STAGES[wrong]}\n**Word:** {display()}\n**Wrong guesses:** {wrong}/{max_wrong}"
        msg = await send_fn(embed=embed)
        while wrong < max_wrong and set(word) - guessed:
            try:
                guess_msg = await self.bot.wait_for("message", timeout=30.0, check=check)
                letter = guess_msg.content.lower()
                if letter in guessed:
                    await channel.send(f"You already guessed `{letter}`!", delete_after=3)
                    continue
                guessed.add(letter)
                if letter not in word:
                    wrong += 1
                embed = discord.Embed(title="Hangman", color=discord.Color.blurple())
                embed.description = f"{STAGES[wrong]}\n**Word:** {display()}\n**Wrong guesses:** {wrong}/{max_wrong}\n**Guessed:** {', '.join(sorted(guessed))}"
                await msg.edit(embed=embed)
            except asyncio.TimeoutError:
                await channel.send(embed=fun_embed("Hangman", f"Time's up! The word was **{word}**.", discord.Color.red()))
                return
        if set(word) - guessed:
            await channel.send(embed=fun_embed("Hangman", f"You lost! The word was **{word}**. 💀", discord.Color.red()))
        else:
            await channel.send(embed=fun_embed("Hangman", f"You won! The word was **{word}**! 🎉", discord.Color.green()))

    # ── Slash Commands ────────────────────────────────────────────────────────

    @app_commands.command(name="trivia", description="Start a trivia question in this channel")
    async def slash_trivia(self, interaction: discord.Interaction):
        await interaction.response.send_message(embed=fun_embed("Trivia", "Starting a trivia question..."), ephemeral=False)
        await self._run_trivia(interaction.channel, interaction.channel.send)

    @app_commands.command(name="meme", description="Get a random meme from Reddit")
    async def slash_meme(self, interaction: discord.Interaction):
        await interaction.response.defer()
        embed, err = await _fetch_meme()
        if embed:
            await interaction.followup.send(embed=embed)
        else:
            await interaction.followup.send(embed=fun_embed("Meme", "Couldn't fetch a meme right now. Try again!"))

    @app_commands.command(name="8ball", description="Ask the magic 8-ball a question")
    @app_commands.describe(question="Your yes/no question")
    async def slash_eightball(self, interaction: discord.Interaction, question: str):
        response = random.choice(EIGHT_BALL_RESPONSES)
        await interaction.response.send_message(embed=fun_embed("🎱 Magic 8-Ball", f"**Question:** {question}\n**Answer:** {response}"))

    @app_commands.command(name="rps", description="Play Rock Paper Scissors against the bot")
    @app_commands.describe(choice="Your choice")
    async def slash_rps(self, interaction: discord.Interaction, choice: Literal["rock", "paper", "scissors"]):
        await interaction.response.send_message(embed=_rps_result(choice))

    @app_commands.command(name="coinflip", description="Flip a coin")
    async def slash_coinflip(self, interaction: discord.Interaction):
        result = random.choice(["Heads 🪙", "Tails 🪙"])
        await interaction.response.send_message(embed=fun_embed("Coin Flip", f"The coin landed on **{result}**!"))

    @app_commands.command(name="dice", description="Roll a dice")
    @app_commands.describe(sides="Number of sides (2-100, default 6)")
    async def slash_dice(self, interaction: discord.Interaction, sides: int = 6):
        if sides < 2 or sides > 100:
            return await interaction.response.send_message(embed=fun_embed("Dice", "Sides must be between 2 and 100."), ephemeral=True)
        await interaction.response.send_message(embed=fun_embed("Dice Roll", f"🎲 You rolled a **{random.randint(1, sides)}** (d{sides})"))

    @app_commands.command(name="howcool", description="Check how cool someone is")
    @app_commands.describe(member="The member to rate (defaults to you)")
    async def slash_howcool(self, interaction: discord.Interaction, member: discord.Member = None):
        member = member or interaction.user
        cool = random.randint(0, 100)
        bar = "█" * (cool // 10) + "░" * (10 - cool // 10)
        await interaction.response.send_message(embed=fun_embed("Cool Meter 😎", f"{member.mention} is **{cool}% cool**!\n[{bar}]"))

    @app_commands.command(name="choose", description="Randomly pick from a list of options")
    @app_commands.describe(options="Options separated by commas (e.g. pizza, burger, sushi)")
    async def slash_choose(self, interaction: discord.Interaction, options: str):
        choices = [o.strip() for o in options.split(",") if o.strip()]
        if len(choices) < 2:
            return await interaction.response.send_message(embed=fun_embed("Choose", "Provide at least 2 options separated by commas."), ephemeral=True)
        await interaction.response.send_message(embed=fun_embed("I Choose...", f"🎯 **{random.choice(choices)}**"))

    @app_commands.command(name="hangman", description="Play a game of Hangman")
    async def slash_hangman(self, interaction: discord.Interaction):
        await interaction.response.send_message(embed=fun_embed("Hangman", "Starting hangman... type one letter at a time!"))
        await self._run_hangman(interaction.channel, interaction.user, interaction.channel.send)

async def setup(bot):
    await bot.add_cog(Fun(bot))
