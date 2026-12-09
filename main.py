import ast
import asyncio
import logging
import operator
import os
import random
import string
import time
from aiohttp import web
from telethon import TelegramClient, events, functions, types
from telethon.errors import (
    FloodWaitError,
    PhoneCodeExpiredError,
    PhoneCodeInvalidError,
    PhoneNumberInvalidError,
    SessionPasswordNeededError,
)
from telethon.sessions import StringSession

# ==========================================================
# 1. CONFIGURATION & AUTO-REPLY MESSAGES (EDIT HERE)
# ==========================================================
API_ID = int(os.environ.get("API_ID", 0))
API_HASH = os.environ.get("API_HASH", "")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
OWNER_ID = int(os.environ.get("OWNER_ID", 0))
STRING_SESSION = os.environ.get("STRING_SESSION", "")
PORT = int(os.environ.get("PORT", 8080))

DEVELOPER = "𝓐𝓭𝓲𝓽𝓲"
BOT_NAME = "𝓐𝓭𝓲𝓽𝓲 𝓤𝓼𝓮𝓻𝓫𝓸𝓽"
CMD_PREFIX = "."

# Add your direct auto-reply texts below (no trigger words needed).
# Whenever a targeted user sends ANY message, the bot replies instantly from this list.
# Empty "" lines are automatically ignored.
AUTO_REPLY_MESSAGES: list[str] = [
    "",
    "",
    "",
    "",
]

# How to pick from AUTO_REPLY_MESSAGES:
# "cycle"  -> sends 1st, 2nd, 3rd... in order and loops
# "random" -> picks a random message from the list each time
AUTO_REPLY_MODE: str = "cycle"

# ==========================================================
# 2. UNICODE FONT ENGINE
# ==========================================================
def _make_range_map(upper_start: int, lower_start: int, digit_start: int | None = None) -> dict[int, str]:
    mapping = {}
    for i, ch in enumerate(string.ascii_uppercase):
        mapping[ord(ch)] = chr(upper_start + i)
    for i, ch in enumerate(string.ascii_lowercase):
        mapping[ord(ch)] = chr(lower_start + i)
    if digit_start is not None:
        for i, ch in enumerate(string.digits):
            mapping[ord(ch)] = chr(digit_start + i)
    return mapping


_SMALL_CAPS = str.maketrans(string.ascii_lowercase, "ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀꜱᴛᴜᴠᴡxʏᴢ")
_BUBBLE_MAP = _make_range_map(0x24B6, 0x24D0)
_BUBBLE_MAP[ord("0")] = "⓪"
for _i in range(1, 10):
    _BUBBLE_MAP[ord(str(_i))] = chr(0x2460 + _i - 1)

FONT_TABLES: dict[str, dict[int, int | str]] = {
    "script": _make_range_map(0x1D4D0, 0x1D4EA),              # 𝓐𝓭𝓲𝓽𝓲
    "bold": _make_range_map(0x1D400, 0x1D41A, 0x1D7CE),       # 𝐀𝐝𝐢𝐭𝐢
    "sans": _make_range_map(0x1D5D4, 0x1D5EE, 0x1D7EC),       # 𝗔𝗱𝗶𝘁𝗶
    "italic": _make_range_map(0x1D63C, 0x1D656),              # 𝘼𝙙𝙞𝙩𝙞
    "mono": _make_range_map(0x1D670, 0x1D68A, 0x1D7F6),       # 𝙰𝚍𝚒𝚝𝚒
    "wide": _make_range_map(0xFF21, 0xFF41, 0xFF10),          # Ａｄｉｔｉ
    "bubble": _BUBBLE_MAP,                                    # Ⓐⓓⓘⓣⓘ
    "smallcaps": _SMALL_CAPS,                                 # Aᴅɪᴛɪ
}


def convert_font(text: str, style: str = "script") -> str:
    table = FONT_TABLES.get(style.lower())
    return text.translate(table) if table else text


def get_font_preview(sample: str = "Aditi Userbot") -> str:
    return "\n".join(f"• `{name}` → {convert_font(sample, name)}" for name in FONT_TABLES)


# ==========================================================
# 3. RUNTIME STATE & HELPERS
# ==========================================================
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("AditiUserbot")

STATE = {
    "me_id": 0,
    "start_time": time.time(),
    # Auto-Font
    "font_enabled": True,
    "font_style": "script",
    # Spam
    "spam_active": False,
    # Instant Target Auto-Reply (zero delay)
    "ar_messages": [m.strip() for m in AUTO_REPLY_MESSAGES if m.strip()],
    "ar_mode": AUTO_REPLY_MODE if AUTO_REPLY_MODE in ("cycle", "random") else "cycle",
    "ar_users": set(),         # User IDs targeted via reply (.ar)
    "ar_user_custom": {},      # Optional per-user single text override {user_id: text}
    "ar_user_index": {},       # Next cycle index per user {user_id: int}
    "ar_dm_all": False,        # Optional: auto-reply to all incoming DMs
    # Auto-React
    "autoreact_global": False,
    "autoreact_emoji": "❤️",
    "autoreact_chats": {},
    "autoreact_users": {},
    # AFK
    "afk_enabled": False,
    "afk_reason": "",
    "afk_since": 0.0,
    "afk_notified": set(),
}

_SAFE_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
    ast.USub: operator.neg,
}


def _safe_eval_math(expr: str):
    def _eval(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_OPS:
            return _SAFE_OPS[type(node.op)](_eval(node.left), _eval(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_OPS:
            return _SAFE_OPS[type(node.op)](_eval(node.operand))
        raise ValueError("Unsupported expression")

    return _eval(ast.parse(expr, mode="eval").body)


def _format_uptime(seconds: float) -> str:
    secs = int(seconds)
    days, secs = divmod(secs, 86400)
    hours, secs = divmod(secs, 3600)
    mins, secs = divmod(secs, 60)
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}h")
    if mins:
        parts.append(f"{mins}m")
    parts.append(f"{secs}s")
    return " ".join(parts)


def _next_auto_reply_text(user_id: int) -> str:
    # Use per-user custom text if set
    if user_id in STATE["ar_user_custom"]:
        return STATE["ar_user_custom"][user_id]
    msgs = STATE["ar_messages"]
    if not msgs:
        return ""
    if STATE["ar_mode"] == "random":
        return random.choice(msgs)
    idx = STATE["ar_user_index"].get(user_id, 0) % len(msgs)
    STATE["ar_user_index"][user_id] = idx + 1
    return msgs[idx]


async def _fire_and_ignore_flood(coro) -> None:
    """Executes an API call immediately; silently ignores FloodWait without sleeping."""
    try:
        await coro
    except FloodWaitError:
        pass
    except Exception:
        pass


# ==========================================================
# 4. USERBOT COMMANDS & AUTOMATION HANDLERS
# ==========================================================
def register_userbot_handlers(client: TelegramClient) -> None:
    # Disable Telethon's automatic FloodWait sleeping globally
    client.flood_sleep_threshold = 0
    STATE["start_time"] = time.time()
    p = "\\" + CMD_PREFIX

    # --- AUTO-FONT & AFK RESET ---
    @client.on(events.NewMessage(outgoing=True))
    async def auto_font_and_afk_reset(event):
        text = event.raw_text or ""

        if STATE["afk_enabled"] and not text.startswith(f"{CMD_PREFIX}afk"):
            elapsed = _format_uptime(time.time() - STATE["afk_since"])
            STATE["afk_enabled"] = False
            STATE["afk_reason"] = ""
            STATE["afk_notified"].clear()
            notice = await event.respond(f"Back online after `{elapsed}`.")
            await asyncio.sleep(4)
            await notice.delete()

        # Skip font edits on commands, spam, forwards, or automated reply texts
        if (
            not STATE["font_enabled"]
            or STATE["spam_active"]
            or not text
            or text.startswith(CMD_PREFIX)
            or event.forward
            or text in STATE["ar_messages"]
            or text in STATE["ar_user_custom"].values()
        ):
            return

        styled = convert_font(text, STATE["font_style"])
        if styled != text:
            asyncio.create_task(_fire_and_ignore_flood(event.edit(styled)))

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}font(?:\s+(.*))?$"))
    async def font_cmd(event):
        arg = (event.pattern_match.group(1) or "").strip().lower()
        if not arg:
            status = "ON" if STATE["font_enabled"] else "OFF"
            return await event.edit(
                f"**Auto-Font:** `{status}` | **Style:** `{STATE['font_style']}`\n"
                f"Usage: `.font on` | `.font off` | `.font list` | `.font <style>`"
            )
        if arg == "on":
            STATE["font_enabled"] = True
            return await event.edit(f"Auto-Font **enabled** (`{STATE['font_style']}`).")
        if arg == "off":
            STATE["font_enabled"] = False
            return await event.edit("Auto-Font **disabled**.")
        if arg == "list":
            return await event.edit(f"**Available Font Styles:**\n\n{get_font_preview()}")
        if arg in FONT_TABLES:
            STATE["font_style"] = arg
            STATE["font_enabled"] = True
            return await event.edit(convert_font(f"Font set to {arg}", arg))
        await event.edit(f"Unknown font `{arg}`. Use `.font list`.")

    # --- INSTANT TARGET AUTO-REPLY (ZERO DELAY / NO FLOODWAIT SLEEP) ---
    @client.on(events.NewMessage(incoming=True))
    async def instant_auto_reply_listener(event):
        uid = event.sender_id
        if not uid or uid == STATE["me_id"]:
            return

        # Case 1: Targeted user (works in BOTH groups and DMs, zero delay)
        if uid in STATE["ar_users"] or uid in STATE["ar_user_custom"]:
            reply_text = _next_auto_reply_text(uid)
            if reply_text:
                asyncio.create_task(_fire_and_ignore_flood(event.reply(reply_text)))
            return

        # Case 2: Optional all-DMs auto-reply mode
        if STATE["ar_dm_all"] and event.is_private:
            sender = await event.get_sender()
            if sender and not getattr(sender, "bot", False):
                reply_text = _next_auto_reply_text(uid)
                if reply_text:
                    asyncio.create_task(_fire_and_ignore_flood(event.reply(reply_text)))

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}(?:ar|autoreply)(?:\s+(.*))?$"))
    async def autoreply_cmd(event):
        raw = (event.pattern_match.group(1) or "").strip()
        replied = await event.get_reply_message()

        # Reply to a user's message with ".ar" -> toggle instant auto-reply on that user
        if replied and not raw.lower().startswith(("add ", "del ", "list", "mode ", "dm ", "stop", "clear")):
            uid = replied.sender_id
            if not uid or uid == STATE["me_id"]:
                return await event.edit("Cannot target yourself or an anonymous message.")

            if raw.lower() == "off":
                STATE["ar_users"].discard(uid)
                STATE["ar_user_custom"].pop(uid, None)
                return await event.edit(f"Auto-Reply **stopped** for `{uid}`.")

            if raw:
                # Target user with a specific one-off custom text
                STATE["ar_user_custom"][uid] = raw
                STATE["ar_users"].add(uid)
                return await event.edit(f"Instant Auto-Reply **ON** for `{uid}`.\n**Text:** `{raw}`")

            # Toggle using saved AUTO_REPLY_MESSAGES list
            if uid in STATE["ar_users"]:
                STATE["ar_users"].discard(uid)
                STATE["ar_user_custom"].pop(uid, None)
                return await event.edit(f"Auto-Reply **OFF** for `{uid}`.")

            if not STATE["ar_messages"]:
                return await event.edit(
                    "Your auto-reply list is empty. Add text in `main.py` (`AUTO_REPLY_MESSAGES`) "
                    "or run `.ar add <your text>` first."
                )
            STATE["ar_users"].add(uid)
            return await event.edit(
                f"Instant Auto-Reply **ON** for `{uid}` (`{len(STATE['ar_messages'])}` saved texts, mode: `{STATE['ar_mode']}`)."
            )

        # Management subcommands (no reply needed)
        parts = raw.split(maxsplit=1)
        sub = parts[0].lower() if parts else ""
        val = parts[1].strip() if len(parts) > 1 else ""

        if sub == "add" and val:
            STATE["ar_messages"].append(val)
            return await event.edit(f"Added auto-reply `#{len(STATE['ar_messages'])}`:\n`{val}`")

        if sub == "del" and val.isdigit():
            idx = int(val) - 1
            if 0 <= idx < len(STATE["ar_messages"]):
                removed = STATE["ar_messages"].pop(idx)
                return await event.edit(f"Removed `#{val}`: `{removed}`")
            return await event.edit("Invalid message number. Check `.ar list`.")

        if sub == "clear":
            STATE["ar_messages"].clear()
            return await event.edit("Cleared all saved auto-reply texts.")

        if sub == "stop":
            STATE["ar_users"].clear()
            STATE["ar_user_custom"].clear()
            STATE["ar_dm_all"] = False
            return await event.edit("Stopped auto-reply for all targeted users and DMs.")

        if sub == "mode" and val.lower() in ("cycle", "random"):
            STATE["ar_mode"] = val.lower()
            return await event.edit(f"Auto-Reply mode set to **`{STATE['ar_mode']}`**.")

        if sub == "dm" and val.lower() in ("on", "off"):
            STATE["ar_dm_all"] = val.lower() == "on"
            return await event.edit(f"All-DM Auto-Reply **`{'ON' if STATE['ar_dm_all'] else 'OFF'}`**.")

        if sub == "list" or not sub:
            lines = [
                f"**Instant Auto-Reply Status**",
                f"• **Targeted Users:** `{len(STATE['ar_users'])}` {list(STATE['ar_users']) or ''}",
                f"• **All DMs:** `{'ON' if STATE['ar_dm_all'] else 'OFF'}` | **Mode:** `{STATE['ar_mode']}`\n",
                "**Saved Texts:**",
            ]
            if STATE["ar_messages"]:
                for i, msg in enumerate(STATE["ar_messages"], 1):
                    lines.append(f"`{i}.` {msg}")
            else:
                lines.append("_(empty — add in `AUTO_REPLY_MESSAGES` or `.ar add <text>`)_")
            lines.append(
                "\n**Usage:** Reply to a user with `.ar` (toggle) or `.ar <custom text>` | "
                "`.ar add <text>` | `.ar del <no>` | `.ar mode cycle/random` | `.ar dm on/off` | `.ar stop`"
            )
            return await event.edit("\n".join(lines))

        await event.edit("Invalid `.ar` usage. Send `.ar` to view commands.")

    # --- SPAM SUITE (.spam, .dspam, .rspam, .stopspam) ---
    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}spam\s+(\d+)\s+(.+)$"))
    async def spam_cmd(event):
        count = int(event.pattern_match.group(1))
        text = event.pattern_match.group(2)
        await event.delete()
        STATE["spam_active"] = True
        try:
            for _ in range(count):
                if not STATE["spam_active"]:
                    break
                await _fire_and_ignore_flood(client.send_message(event.chat_id, text))
        finally:
            STATE["spam_active"] = False

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}dspam\s+(\d+(?:\.\d+)?)\s+(\d+)\s+(.+)$"))
    async def delay_spam_cmd(event):
        delay = float(event.pattern_match.group(1))
        count = int(event.pattern_match.group(2))
        text = event.pattern_match.group(3)
        await event.delete()
        STATE["spam_active"] = True
        try:
            for _ in range(count):
                if not STATE["spam_active"]:
                    break
                await _fire_and_ignore_flood(client.send_message(event.chat_id, text))
                await asyncio.sleep(delay)
        finally:
            STATE["spam_active"] = False

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}rspam\s+(\d+)$"))
    async def reply_spam_cmd(event):
        replied = await event.get_reply_message()
        if not replied:
            return await event.edit("Reply to a message/media to repeat it.")
        count = int(event.pattern_match.group(1))
        await event.delete()
        STATE["spam_active"] = True
        try:
            for _ in range(count):
                if not STATE["spam_active"]:
                    break
                await _fire_and_ignore_flood(client.send_message(event.chat_id, replied))
        finally:
            STATE["spam_active"] = False

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}stopspam$"))
    async def stop_spam_cmd(event):
        STATE["spam_active"] = False
        await event.edit("Spam stopped.")

    # --- AUTO-REACT (Global, Per-Chat, Per-User) ---
    @client.on(events.NewMessage(incoming=True))
    async def auto_react_listener(event):
        emoji = None
        if event.sender_id in STATE["autoreact_users"]:
            emoji = STATE["autoreact_users"][event.sender_id]
        elif event.chat_id in STATE["autoreact_chats"]:
            emoji = STATE["autoreact_chats"][event.chat_id]
        elif STATE["autoreact_global"]:
            emoji = STATE["autoreact_emoji"]

        if emoji:
            asyncio.create_task(
                _fire_and_ignore_flood(
                    client(
                        functions.messages.SendReactionRequest(
                            peer=event.chat_id,
                            msg_id=event.id,
                            reaction=[types.ReactionEmoji(emoticon=emoji)],
                        )
                    )
                )
            )

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}autoreact(?:\s+(.*))?$"))
    async def autoreact_cmd(event):
        parts = (event.pattern_match.group(1) or "").strip().split()
        if not parts:
            return await event.edit(
                f"**Auto-React:** Global `{'ON' if STATE['autoreact_global'] else 'OFF'}` ({STATE['autoreact_emoji']}) | "
                f"Chats `{len(STATE['autoreact_chats'])}` | Users `{len(STATE['autoreact_users'])}`\n\n"
                f"Usage: `.autoreact on 🔥` | `.autoreact off` | `.autoreact chat ❤️` | `.autoreact user 😎` (reply)"
            )
        sub = parts[0].lower()
        emoji = parts[1] if len(parts) > 1 else STATE["autoreact_emoji"]

        if sub == "on":
            STATE["autoreact_global"] = True
            STATE["autoreact_emoji"] = emoji
            return await event.edit(f"Global Auto-React **ON** with {emoji}")
        if sub == "off":
            STATE["autoreact_global"] = False
            STATE["autoreact_chats"].clear()
            STATE["autoreact_users"].clear()
            return await event.edit("All Auto-React rules **OFF**.")
        if sub == "chat":
            if event.chat_id in STATE["autoreact_chats"] and len(parts) == 1:
                del STATE["autoreact_chats"][event.chat_id]
                return await event.edit("Chat Auto-React **OFF**.")
            STATE["autoreact_chats"][event.chat_id] = emoji
            return await event.edit(f"Chat Auto-React **ON** with {emoji}")
        if sub == "user":
            replied = await event.get_reply_message()
            if not replied:
                return await event.edit("Reply to a user to toggle user Auto-React.")
            uid = replied.sender_id
            if uid in STATE["autoreact_users"] and len(parts) == 1:
                del STATE["autoreact_users"][uid]
                return await event.edit(f"User Auto-React **OFF** for `{uid}`.")
            STATE["autoreact_users"][uid] = emoji
            return await event.edit(f"User Auto-React **ON** for `{uid}` with {emoji}")
        await event.edit("Invalid option. Send `.autoreact` for usage.")

    # --- PURGER (.purge all / .purge <no> / reply .purge / .del) ---
    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}purge(?:\s+(all|\d+))?$"))
    async def purge_cmd(event):
        arg = (event.pattern_match.group(1) or "").lower()
        chat_id = event.chat_id
        deleted_total = 0

        if arg == "all":
            await event.edit("Purging all of your messages in this chat...")
            batch = []
            async for msg in client.iter_messages(chat_id, from_user="me"):
                batch.append(msg.id)
                if len(batch) >= 100:
                    await _fire_and_ignore_flood(client.delete_messages(chat_id, batch))
                    deleted_total += len(batch)
                    batch.clear()
            if batch:
                await _fire_and_ignore_flood(client.delete_messages(chat_id, batch))
                deleted_total += len(batch)
            done = await client.send_message(chat_id, f"Purged `{deleted_total}` messages.")
            await asyncio.sleep(3)
            return await done.delete()

        if arg.isdigit():
            count = int(arg)
            if count <= 0:
                return await event.edit("Provide a number greater than 0.")
            msg_ids = [msg.id async for msg in client.iter_messages(chat_id, from_user="me", limit=count + 1)]
            for i in range(0, len(msg_ids), 100):
                chunk = msg_ids[i : i + 100]
                await _fire_and_ignore_flood(client.delete_messages(chat_id, chunk))
                deleted_total += len(chunk)
            done = await client.send_message(chat_id, f"Purged `{max(deleted_total - 1, 0)}` messages.")
            await asyncio.sleep(3)
            return await done.delete()

        replied = await event.get_reply_message()
        if not replied:
            return await event.edit("Usage: `.purge <number>`, `.purge all`, or reply to a message with `.purge`.")

        msg_ids = [msg.id async for msg in client.iter_messages(chat_id, from_user="me", min_id=replied.id - 1)]
        for i in range(0, len(msg_ids), 100):
            chunk = msg_ids[i : i + 100]
            await _fire_and_ignore_flood(client.delete_messages(chat_id, chunk))
            deleted_total += len(chunk)
        done = await client.send_message(chat_id, f"Purged `{deleted_total}` messages.")
        await asyncio.sleep(3)
        await done.delete()

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}del$"))
    async def del_single_cmd(event):
        replied = await event.get_reply_message()
        ids = [event.id] + ([replied.id] if replied else [])
        await _fire_and_ignore_flood(client.delete_messages(event.chat_id, ids))

    # --- AFK MODE ---
    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}afk(?:\s+(.*))?$"))
    async def afk_cmd(event):
        reason = (event.pattern_match.group(1) or "").strip()
        STATE["afk_enabled"] = True
        STATE["afk_reason"] = reason
        STATE["afk_since"] = time.time()
        STATE["afk_notified"].clear()
        await event.edit(f"Going **AFK**.\n**Reason:** `{reason}`" if reason else "Going **AFK**.")

    @client.on(events.NewMessage(incoming=True))
    async def afk_listener(event):
        if not STATE["afk_enabled"] or not (event.is_private or event.mentioned):
            return
        sender = await event.get_sender()
        if not sender or getattr(sender, "bot", False) or sender.id in STATE["afk_notified"]:
            return
        STATE["afk_notified"].add(sender.id)
        duration = _format_uptime(time.time() - STATE["afk_since"])
        reason_line = f"\n**Reason:** {STATE['afk_reason']}" if STATE["afk_reason"] else ""
        asyncio.create_task(
            _fire_and_ignore_flood(event.reply(f"I'm currently **AFK** (`{duration}`).{reason_line}"))
        )

    # --- UTILITIES (.alive, .ping, .id, .info, .save, .type, .calc, .help) ---
    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}alive$"))
    async def alive_cmd(event):
        me = await client.get_me()
        uptime = _format_uptime(time.time() - STATE["start_time"])
        await event.edit(
            f"**{BOT_NAME}** is running.\n\n"
            f"• **Owner:** `{me.first_name}` (`{me.id}`)\n"
            f"• **Developer:** {DEVELOPER}\n"
            f"• **Uptime:** `{uptime}`\n"
            f"• **Auto-Font:** `{'ON' if STATE['font_enabled'] else 'OFF'}` (`{STATE['font_style']}`)\n"
            f"• **Auto-Reply Targets:** `{len(STATE['ar_users'])}` | **Saved Texts:** `{len(STATE['ar_messages'])}`\n"
            f"• **Auto-React:** `{'ON' if STATE['autoreact_global'] else 'OFF'}`"
        )

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}ping$"))
    async def ping_cmd(event):
        t0 = time.perf_counter()
        await event.edit("Pinging...")
        ms = (time.perf_counter() - t0) * 1000
        await event.edit(f"**Pong!** `{ms:.2f} ms` | Dev: {DEVELOPER}")

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}id$"))
    async def id_cmd(event):
        replied = await event.get_reply_message()
        lines = [f"**Chat ID:** `{event.chat_id}`", f"**Your ID:** `{event.sender_id}`"]
        if replied:
            lines.append(f"**Replied User ID:** `{replied.sender_id}`")
            lines.append(f"**Replied Msg ID:** `{replied.id}`")
        await event.edit("\n".join(lines))

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}info$"))
    async def info_cmd(event):
        replied = await event.get_reply_message()
        user = await replied.get_sender() if replied else await client.get_me()
        uname = f"@{user.username}" if getattr(user, "username", None) else "None"
        await event.edit(
            f"**User Info**\n"
            f"• **Name:** `{user.first_name or ''} {user.last_name or ''}`\n"
            f"• **Username:** {uname}\n"
            f"• **User ID:** `{user.id}`\n"
            f"• **Bot:** `{getattr(user, 'bot', False)}`"
        )

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}save$"))
    async def save_cmd(event):
        replied = await event.get_reply_message()
        if not replied:
            return await event.edit("Reply to a message/media to save it to Saved Messages.")
        await event.delete()
        if replied.media:
            path = await client.download_media(replied)
            await client.send_file("me", path, caption=replied.text or "")
        else:
            await client.send_message("me", replied.text or "")

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}type\s+(.+)$"))
    async def type_cmd(event):
        text = event.pattern_match.group(1)
        typed = ""
        for ch in text:
            typed += ch
            await _fire_and_ignore_flood(event.edit(typed + "▌"))
            await asyncio.sleep(0.08)
        await _fire_and_ignore_flood(event.edit(typed))

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}calc\s+(.+)$"))
    async def calc_cmd(event):
        expr = event.pattern_match.group(1).strip()
        try:
            await event.edit(f"`{expr}` = **{_safe_eval_math(expr)}**")
        except Exception:
            await event.edit("Invalid expression. Example: `.calc (25 * 4) + 10`")

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}help$"))
    async def help_cmd(event):
        await event.edit(
            f"**{BOT_NAME} — Command Guide**\n"
            f"**Developer:** {DEVELOPER}\n\n"
            f"**Auto-Font**\n"
            f"• `.font on/off/list/<style>` — Auto-style outgoing text\n\n"
            f"**Instant Target Auto-Reply**\n"
            f"• `.ar` (reply to user) — Toggle instant auto-reply on that user\n"
            f"• `.ar <text>` (reply) — Target user with one custom text\n"
            f"• `.ar add <text>` / `.ar del <no>` / `.ar list`\n"
            f"• `.ar mode cycle|random` | `.ar dm on|off` | `.ar stop`\n\n"
            f"**Spam**\n"
            f"• `.spam <count> <text>` — Instant repeat\n"
            f"• `.dspam <sec> <count> <text>` — Delayed repeat\n"
            f"• `.rspam <count>` (reply) | `.stopspam`\n\n"
            f"**Auto-React**\n"
            f"• `.autoreact on [emoji]` | `.autoreact off`\n"
            f"• `.autoreact chat [emoji]` | `.autoreact user [emoji]` (reply)\n\n"
            f"**Purge & Delete**\n"
            f"• `.purge <no>` | `.purge all` | `.purge` (reply) | `.del` (reply)\n\n"
            f"**Utilities**\n"
            f"• `.alive` | `.ping` | `.afk [reason]` | `.id` | `.info` | `.save` | `.type` | `.calc`"
        )


# ==========================================================
# 5. EXTERNAL ASSISTANT BOT LOGIN & RENDER HEALTH SERVER
# ==========================================================
user_client: TelegramClient | None = None
user_task: asyncio.Task | None = None
login_lock = asyncio.Lock()


async def start_userbot_from_client(client: TelegramClient) -> None:
    global user_client, user_task
    client.flood_sleep_threshold = 0
    user_client = client
    me = await user_client.get_me()
    STATE["me_id"] = me.id
    register_userbot_handlers(user_client)
    log.info("Userbot started for %s (%s)", me.first_name, me.id)
    user_task = asyncio.create_task(user_client.run_until_disconnected())


async def start_health_server() -> web.AppRunner:
    app = web.Application()
    app.router.add_get("/", lambda _: web.Response(text=f"{BOT_NAME} | Developer: {DEVELOPER}"))
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()
    log.info("Health server running on port %s", PORT)
    return runner


async def main() -> None:
    global user_client, user_task

    if not all([API_ID, API_HASH, BOT_TOKEN, OWNER_ID]):
        raise RuntimeError("Set API_ID, API_HASH, BOT_TOKEN, and OWNER_ID environment variables.")

    await start_health_server()

    bot = TelegramClient(StringSession(), API_ID, API_HASH)
    await bot.start(bot_token=BOT_TOKEN)
    log.info("Assistant Bot is online.")

    if STRING_SESSION:
        try:
            existing = TelegramClient(StringSession(STRING_SESSION), API_ID, API_HASH)
            existing.flood_sleep_threshold = 0
            await existing.connect()
            if await existing.is_user_authorized():
                await start_userbot_from_client(existing)
                await bot.send_message(OWNER_ID, f"{BOT_NAME} auto-started from `STRING_SESSION`.")
            else:
                await existing.disconnect()
        except Exception as exc:
            log.warning("Auto-login failed: %s", exc)

    def is_owner(event) -> bool:
        return event.sender_id == OWNER_ID

    @bot.on(events.NewMessage(pattern=r"^/start$"))
    async def start_handler(event):
        if not is_owner(event):
            return await event.reply("Unauthorized.")
        status = "Connected" if (user_client and user_client.is_connected()) else "Not Logged In"
        await event.reply(
            f"**{BOT_NAME} — Assistant Panel**\n"
            f"**Developer:** {DEVELOPER}\n"
            f"**Status:** `{status}`\n\n"
            f"• `/login` — Log in interactively (no session file needed)\n"
            f"• `/status` — Check status\n"
            f"• `/disconnect` — Stop userbot\n"
            f"• `/logout` — Terminate session"
        )

    @bot.on(events.NewMessage(pattern=r"^/status$"))
    async def status_handler(event):
        if not is_owner(event):
            return
        if user_client and user_client.is_connected():
            me = await user_client.get_me()
            return await event.reply(f"Userbot **ONLINE** as `{me.first_name}` (`{me.id}`).")
        await event.reply("Userbot **OFFLINE**. Send `/login` to connect.")

    @bot.on(events.NewMessage(pattern=r"^/disconnect$"))
    async def disconnect_handler(event):
        global user_client, user_task
        if not is_owner(event) or not user_client:
            return
        await user_client.disconnect()
        if user_task:
            user_task.cancel()
        user_client, user_task = None, None
        await event.reply("Userbot **disconnected**.")

    @bot.on(events.NewMessage(pattern=r"^/logout$"))
    async def logout_handler(event):
        global user_client, user_task
        if not is_owner(event) or not user_client:
            return
        try:
            await user_client.log_out()
        finally:
            if user_task:
                user_task.cancel()
            user_client, user_task = None, None
        await event.reply("Logged out and terminated session.")

    @bot.on(events.NewMessage(pattern=r"^/login$"))
    async def login_handler(event):
        if not is_owner(event):
            return await event.reply("Unauthorized.")
        if user_client and user_client.is_connected():
            return await event.reply("Already logged in. Use `/disconnect` first.")
        if login_lock.locked():
            return await event.reply("Login already in progress.")

        async with login_lock:
            temp_client = TelegramClient(StringSession(), API_ID, API_HASH)
            temp_client.flood_sleep_threshold = 0
            await temp_client.connect()

            try:
                async with bot.conversation(event.chat_id, timeout=180) as conv:
                    await conv.send_message(
                        "Send your **phone number** with country code (e.g., `+919876543210`).\n"
                        "Send `/cancel` anytime to abort."
                    )
                    phone = (await conv.get_response()).raw_text.strip()
                    if phone.lower() == "/cancel":
                        await temp_client.disconnect()
                        return await conv.send_message("Login cancelled.")

                    try:
                        sent_code = await temp_client.send_code_request(phone)
                    except PhoneNumberInvalidError:
                        await temp_client.disconnect()
                        return await conv.send_message("Invalid phone number. Run `/login` again.")

                    await conv.send_message("Enter the **OTP code** with spaces between digits (e.g., `1 2 3 4 5`):")
                    raw_code = (await conv.get_response()).raw_text.strip()
                    if raw_code.lower() == "/cancel":
                        await temp_client.disconnect()
                        return await conv.send_message("Login cancelled.")

                    code = raw_code.replace(" ", "").replace("-", "")
                    try:
                        await temp_client.sign_in(phone=phone, code=code, phone_code_hash=sent_code.phone_code_hash)
                    except SessionPasswordNeededError:
                        await conv.send_message("Send your **2FA password**:")
                        pwd = (await conv.get_response()).raw_text.strip()
                        if pwd.lower() == "/cancel":
                            await temp_client.disconnect()
                            return await conv.send_message("Login cancelled.")
                        await temp_client.sign_in(password=pwd)
                    except (PhoneCodeInvalidError, PhoneCodeExpiredError):
                        await temp_client.disconnect()
                        return await conv.send_message("Invalid or expired OTP. Run `/login` again.")

                    session_str = temp_client.session.save()
                    await start_userbot_from_client(temp_client)
                    await conv.send_message(
                        f"**Login Successful!** {BOT_NAME} is live.\n"
                        f"Optional `STRING_SESSION` for auto-login after Render restarts:"
                    )
                    await conv.send_message(f"`{session_str}`")
            except asyncio.TimeoutError:
                await temp_client.disconnect()
                await event.reply("Login timed out. Run `/login` again.")
            except Exception as exc:
                await temp_client.disconnect()
                await event.reply(f"Login failed: `{exc}`")

    await bot.run_until_disconnected()


if __name__ == "__main__":
    asyncio.run(main())
