import os
import discord
from discord.ext import commands, tasks
from discord import app_commands
from datetime import datetime, timezone, timedelta
from collections import defaultdict, deque
import aiohttp
import xml.etree.ElementTree as ET
import re
import urllib.parse

# ==================== НАСТРОЙКИ ====================
GUILD_ID = 995429412814200945              # ID твоего сервера

# Переменные берутся из настроек хостинга
TICKET_CATEGORY_ID = int(os.getenv("TICKET_CATEGORY_ID", 0))
PANEL_CHANNEL_ID = int(os.getenv("PANEL_CHANNEL_ID", 0))
WELCOME_CHANNEL_ID = int(os.getenv("WELCOME_CHANNEL_ID", 0))
AUTO_ROLE_ID = int(os.getenv("AUTO_ROLE_ID", 0))
NEWS_CHANNEL_ID = int(os.getenv("NEWS_CHANNEL_ID", 0))

# --- НАСТРОЙКИ РОЛЕЙ ПО КНОПКАМ ---
ROLE_ID_1 = 1508787180586143794            # ID первой роли
ROLE_ID_2 = 123456789012345678             # ЗАМЕНИ НА СВОЙ ID (вторая роль)
ACCEPT_ROLE_ID = 123456789012345678        # ЗАМЕНИ НА СВОЙ ID (роль при принятии заявки)

# --- НАСТРОЙКИ НОВОСТЕЙ ---
RSS_URL = "https://store.steampowered.com/feeds/news/app/252490/?cc=RU&l=english&snr=1_2108_9__2107" # Берем англ, чтобы перевести
last_news_guid = None 

# Настройки анти-спама
SPAM_MESSAGES = 5
SPAM_SECONDS = 4
MUTE_MINUTES = 10

intents = discord.Intents.default()
intents.members = True
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)
spam_history = defaultdict(lambda: deque())

# --- ФУНКЦИЯ ПЕРЕВОДА ---
async def translate_text(text: str) -> str:
    """Переводит текст на русский через бесплатный API Google."""
    if not text or not text.strip():
        return text
    try:
        url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=en&tl=ru&dt=t&q={urllib.parse.quote(text)}"
        async with aiohttp.ClientSession() as session:
            async with session.get(url) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    # Google возвращает сложный массив, собираем из него текст
                    translated = "".join([item[0] for item in data[0]])
                    return translated
    except Exception as e:
        print(f"Ошибка перевода: {e}")
    return text # Если не удалось, возвращаем оригинал

# Текст анкеты
ANKETA_TEXT = """1) Сколько лет? Ваше имя.
2) Сколько часов?
3) Желаемая роль в клане?
4) В каких именно кланах играли?
5) Ссылка на стим/батлметрикс профиль

Опиши свой ответ ниже."""

@bot.event
async def on_ready():
    print(f"✅ Бот {bot.user} онлайн!")
    try:
        bot.tree.copy_global_to(guild=discord.Object(id=GUILD_ID))
        await bot.tree.sync(guild=discord.Object(id=GUILD_ID))
        print("✅ Слэш-команды синхронизированы!")
    except Exception as e:
        print(f"❌ Ошибка синхронизации: {e}")

    # Запуск проверки новостей
    if not check_rust_news.is_running():
        check_rust_news.start()

    # Отправка панели тикетов
    if PANEL_CHANNEL_ID != 0:
        channel = bot.get_channel(PANEL_CHANNEL_ID)
        if channel:
            async for message in channel.history(limit=20):
                if message.author == bot.user and message.components:
                    return 
            embed = discord.Embed(title="📝 Подать заявку в клан", description=ANKETA_TEXT, color=discord.Color.green())
            await channel.send(embed=embed, view=TicketView())

# --- ФОНОВАЯ ЗАДАЧА: ПАРСИНГ И ПЕРЕВОД НОВОСТЕЙ ---
@tasks.loop(minutes=30)
async def check_rust_news():
    global last_news_guid
    if NEWS_CHANNEL_ID == 0:
        return

    channel = bot.get_channel(NEWS_CHANNEL_ID)
    if not channel:
        return

    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(RSS_URL) as resp:
                if resp.status != 200:
                    return
                data = await resp.text()

        root = ET.fromstring(data)
        items = root.findall(".//item")
        
        if not items:
            return

        latest_item = items[0]
        guid = latest_item.find("guid").text
        title = latest_item.find("title").text
        link = latest_item.find("link").text
        description = latest_item.find("description").text
        
        if guid == last_news_guid:
            return

        last_news_guid = guid 

        # Чистим HTML
        clean_desc = re.sub('<[^<]+?>', '', description)[:300] + "..."

        # ПЕРЕВОДИМ ТЕКСТ
        print(f"Перевод новости: {title}")
        translated_title = await translate_text(title)
        translated_desc = await translate_text(clean_desc)

        embed = discord.Embed(
            title=f"📰 {translated_title}",
            description=translated_desc,
            url=link,
            color=discord.Color.orange()
        )
        embed.set_footer(text="Rust • Steam Новости (Перевод)")
        
        await channel.send(embed=embed)

    except Exception as e:
        print(f"Ошибка при парсинге новостей: {e}")

# --- ПРИВЕТСТВИЕ И ПРОЩАНИЕ ---
@bot.event
async def on_member_join(member: discord.Member):
    if AUTO_ROLE_ID != 0:
        role = member.guild.get_role(AUTO_ROLE_ID)
        if role:
            try: await member.add_roles(role, reason="Автороль")
            except: pass
    if WELCOME_CHANNEL_ID != 0:
        channel = member.guild.get_channel(WELCOME_CHANNEL_ID)
        if channel:
            embed = discord.Embed(title=f"Добро пожаловать, {member.name}!", description=f"Ты попал на сервер **{member.guild.name}**.", color=discord.Color.green())
            embed.set_thumbnail(url=member.display_avatar.url)
            await channel.send(content=member.mention, embed=embed)

@bot.event
async def on_member_remove(member: discord.Member):
    if WELCOME_CHANNEL_ID != 0:
        channel = member.guild.get_channel(WELCOME_CHANNEL_ID)
        if channel:
            embed = discord.Embed(title=f"Прощай, {member.name}...", description="Пользователь покинул наш сервер.", color=discord.Color.red())
            embed.set_thumbnail(url=member.display_avatar.url)
            await channel.send(embed=embed)

# --- АНТИ-СПАМ ---
@bot.event
async def on_message(message: discord.Message):
    if message.author.bot or not message.guild: return
    member = message.author
    if member.guild_permissions.administrator: return

    now = datetime.now(timezone.utc)
    history = spam_history[member.id]
    history.append(now)
    while history and (now - history[0]).total_seconds() > SPAM_SECONDS:
        history.popleft()

    if len(history) >= SPAM_MESSAGES:
        history.clear()
        try:
            await message.channel.purge(limit=SPAM_MESSAGES, check=lambda m: m.author == member)
            until = discord.utils.utcnow() + timedelta(minutes=MUTE_MINUTES)
            await member.timeout(until, reason="Антиспам")
            await message.channel.send(f"🚫 {member.mention} замьючен на {MUTE_MINUTES} мин.", delete_after=10)
        except: pass
    await bot.process_commands(message)

# --- СИСТЕМА ВЫДАЧИ РОЛЕЙ ---
class RoleButton(discord.ui.Button):
    def __init__(self, role_id: int, label: str, emoji: str):
        super().__init__(label=label, style=discord.ButtonStyle.primary, custom_id=f"role_{role_id}", emoji=emoji)
        self.role_id = role_id

    async def callback(self, interaction: discord.Interaction):
        role = interaction.guild.get_role(self.role_id)
        if not role:
            await interaction.response.send_message("Ошибка: Роль не найдена.", ephemeral=True)
            return
        if role in interaction.user.roles:
            await interaction.user.remove_roles(role)
            await interaction.response.send_message(f"Ты снял роль **{role.name}**.", ephemeral=True)
        else:
            await interaction.user.add_roles(role)
            await interaction.response.send_message(f"Ты получил роль **{role.name}**!", ephemeral=True)

class RoleView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(RoleButton(ROLE_ID_1, "Выбрать роль 1", "1️⃣"))
        self.add_item(RoleButton(ROLE_ID_2, "Выбрать роль 2", "2️⃣"))

@bot.tree.command(name="roles_panel", description="Создать панель для выдачи ролей")
@app_commands.default_permissions(administrator=True)
async def roles_panel(interaction: discord.Interaction):
    embed = discord.Embed(title="🎭 Выбери свои роли", description="Нажми на кнопку ниже.", color=discord.Color.gold())
    await interaction.channel.send(embed=embed, view=RoleView())
    await interaction.response.send_message("Панель ролей создана!", ephemeral=True)

# --- СИСТЕМА ТИКЕТОВ ---
class TicketView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Создать тикет", style=discord.ButtonStyle.primary, emoji="📩", custom_id="ticket_create")
    async def create_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        guild = interaction.guild
        existing_channel = discord.utils.get(guild.channels, name=f"тикет-{interaction.user.name.lower()}")
        if existing_channel:
            await interaction.response.send_message(f"У тебя уже есть тикет: {existing_channel.mention}", ephemeral=True)
            return

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(read_messages=False),
            interaction.user: discord.PermissionOverwrite(read_messages=True, send_messages=True),
            guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True)
        }
        
        category = guild.get_channel(TICKET_CATEGORY_ID)
        channel = await guild.create_text_channel(name=f"тикет-{interaction.user.name}", overwrites=overwrites, category=category)
        embed = discord.Embed(title="Заявка в клан", description=ANKETA_TEXT, color=discord.Color.green())
        await channel.send(content=f"{interaction.user.mention}, заполни заявку ниже.", embed=embed, view=AdminTicketView(interaction.user.id))
        await interaction.response.send_message(f"Тикет создан: {channel.mention}", ephemeral=True)

class AdminTicketView(discord.ui.View):
    def __init__(self, user_id: int):
        super().__init__(timeout=None)
        self.user_id = user_id

    @discord.ui.button(label="Принять и выдать роль", style=discord.ButtonStyle.success, emoji="✅", custom_id="ticket_accept")
    async def accept_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Только администраторы могут принять заявку.", ephemeral=True)
            return
        member = interaction.guild.get_member(self.user_id)
        role = interaction.guild.get_role(ACCEPT_ROLE_ID)
        if member and role:
            await member.add_roles(role, reason="Заявка принята")
            await interaction.response.send_message(f"✅ Заявка принята! Выдана роль **{role.name}**. Удаление через 5 сек...", ephemeral=False)
            await discord.utils.sleep_until(datetime.now(timezone.utc) + timedelta(seconds=5))
            await interaction.channel.delete()
        else:
            await interaction.response.send_message("Ошибка: Не удалось найти пользователя или роль.", ephemeral=True)

    @discord.ui.button(label="Отклонить", style=discord.ButtonStyle.danger, emoji="❌", custom_id="ticket_reject")
    async def reject_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Только администраторы могут отклонить заявку.", ephemeral=True)
            return
        await interaction.response.send_message("❌ Заявка отклонена. Удаление через 5 сек...", ephemeral=False)
        await discord.utils.sleep_until(datetime.now(timezone.utc) + timedelta(seconds=5))
        await interaction.channel.delete()

# --- ЗАПУСК ---
TOKEN = os.getenv("DISCORD_TOKEN")
if TOKEN:
    bot.run(TOKEN)
else:
    print("❌ Ошибка: Токен не найден в переменных окружения!")
