import asyncio
import base64
import io
import json
import logging
import os
from datetime import datetime
from aiohttp import web
from PIL import Image, ImageDraw, ImageFont
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BufferedInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    WebAppInfo,
)

# --- НАЛАШТУВАННЯ ---
BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = 7576481952
WEBAPP_URL = "https://atomanyt.github.io/frontline-stars/"
# --------------------

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

ORDERS_DB = {}
USER_LANG = {}

class OrderState(StatesGroup):
    waiting_for_receipt = State()

def get_lang(user_id):
    return USER_LANG.get(user_id, "uk")

def get_main_kb(lang="uk"):
    texts = {
        "uk": ("⭐ Відкрити FrontLine Stars", "🌐 Мова"),
        "ru": ("⭐ Открыть FrontLine Stars", "🌐 Язык"),
        "en": ("⭐ Open FrontLine Stars", "🌐 Language"),
    }
    t_shop, t_lang = texts.get(lang, texts["uk"])
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=t_shop, web_app=WebAppInfo(url=WEBAPP_URL))],
            [KeyboardButton(text=t_lang)],
        ],
        resize_keyboard=True,
    )

def generate_receipt_image(receipt_id: str, stars: str, target_user: str, amount: str) -> bytes:
    w, h = 640, 740
    img = Image.new("RGB", (w, h), color=(15, 10, 28))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([24, 24, w - 24, h - 24], radius=32, fill=(24, 16, 44), outline=(139, 92, 246), width=3)

    cx, cy = w // 2, 115
    draw.ellipse([cx - 44, cy - 44, cx + 44, cy + 44], fill=(16, 185, 129))
    draw.line([(cx - 18, cy), (cx - 4, cy + 16), (cx + 22, cy - 16)], fill=(255, 255, 255), width=7)

    font_lg = ImageFont.load_default(size=30)
    font_md = ImageFont.load_default(size=22)
    font_sm = ImageFont.load_default(size=18)

    draw.text((w // 2, 195), "PAYMENT COMPLETED", fill=(255, 255, 255), anchor="mm", font=font_lg)
    draw.text((w // 2, 235), f"Order #{receipt_id}", fill=(168, 85, 247), anchor="mm", font=font_md)
    draw.line([(60, 275), (w - 60, 275)], fill=(60, 40, 100), width=2)

    rows = [
        ("Stars:", f"{stars} Stars"),
        ("Recipient:", f"{target_user}"),
        ("Method:", "Card UAH"),
        ("Status:", "Delivered"),
    ]
    y = 325
    for label, val in rows:
        draw.text((65, y), label, fill=(148, 163, 184), font=font_md)
        draw.text((w - 65, y), val, fill=(255, 255, 255), anchor="ra", font=font_md)
        y += 55

    draw.line([(60, 555), (w - 60, 555)], fill=(60, 40, 100), width=2)
    draw.text((65, 595), "Total:", fill=(255, 255, 255), font=font_lg)
    draw.text((w - 65, 595), f"{amount} UAH", fill=(52, 211, 153), anchor="ra", font=font_lg)

    now_str = datetime.now().strftime("%d.%m.%Y %H:%M")
    draw.text((w // 2, 675), f"FrontLine Stars  •  {now_str}", fill=(120, 110, 150), anchor="mm", font=font_sm)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()

@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    lang = get_lang(message.from_user.id)
    welcome = {
        "uk": "👋 Вітаємо у **FrontLine Stars**!\n\nКупуй Telegram Stars за вигідним курсом (0.76 ₴ / ⭐).\n👇 Тисни кнопку нижче, щоб відкрити магазин:",
        "ru": "👋 Добро пожаловать в **FrontLine Stars**!\n\nПокупай Telegram Stars по выгодному курсу (0.76 ₴ / ⭐).\n👇 Жми кнопку ниже, чтобы открыть магазин:",
        "en": "👋 Welcome to **FrontLine Stars**!\n\nBuy Telegram Stars at the best rate (0.76 ₴ / ⭐).\n👇 Tap below to open the store:",
    }
    await message.answer(welcome[lang], reply_markup=get_main_kb(lang), parse_mode="Markdown")

@dp.message(F.text.in_(["🌐 Мова", "🌐 Язык", "🌐 Language"]))
async def choose_lang(message: types.Message):
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="🇺🇦 Українська", callback_data="setlang_uk"),
        InlineKeyboardButton(text="🇷🇺 Русский", callback_data="setlang_ru"),
        InlineKeyboardButton(text="🇬🇧 English", callback_data="setlang_en"),
    ]])
    await message.answer("🌐 Оберіть мову / Выберите язык / Choose language:", reply_markup=kb)

@dp.callback_query(F.data.startswith("setlang_"))
async def set_lang_cb(callback: types.CallbackQuery):
    lang = callback.data.split("_")[1]
    USER_LANG[callback.from_user.id] = lang
    done = {"uk": "✅ Мову змінено на українську!", "ru": "✅ Язык изменён на русский!", "en": "✅ Language set to English!"}
    await callback.message.answer(done[lang], reply_markup=get_main_kb(lang))
    await callback.answer()

@dp.message(F.web_app_data)
async def handle_webapp_data(message: types.Message, state: FSMContext):
    data = json.loads(message.web_app_data.data)
    uid = message.from_user.id
    if "lang" in data:
        USER_LANG[uid] = data["lang"]

    await state.update_data(order=data)
    await state.set_state(OrderState.waiting_for_receipt)

    await message.answer(
        f"🧾 **Замовлення #{data['receipt']} створено!**\n"
        f"👤 Отримувач: `{data['username']}` | ⭐ **{data['stars']}** | 💰 **{data['sum']} ₴**\n\n"
        f"📸 **Надішли у цей чат фото квитанції про оплату:**",
        parse_mode="Markdown",
    )

@dp.message(OrderState.waiting_for_receipt, F.photo)
async def handle_receipt_photo(message: types.Message, state: FSMContext):
    user_data = await state.get_data()
    order = user_data.get("order")
    uid = message.from_user.id
    photo_id = message.photo[-1].file_id

    admin_kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text="✅ Підтвердити",
            callback_data=f"approve_{uid}_{order['receipt']}_{order['stars']}_{order['username']}_{order['sum']}",
        ),
        InlineKeyboardButton(text="❌ Відхилити", callback_data=f"reject_{uid}_{order['receipt']}"),
    ]])

    await bot.send_photo(
        chat_id=ADMIN_ID,
        photo=photo_id,
        caption=(
            f"🔔 **НОВА ОПЛАТА #{order['receipt']}**\n"
            f"👤 Від: @{message.from_user.username or 'user'} (`{uid}`)\n"
            f"🎯 Кому: `{order['username']}`\n"
            f"⭐ Кількість: **{order['stars']} ⭐** | 💰 **{order['sum']} ₴**"
        ),
        reply_markup=admin_kb,
        parse_mode="Markdown",
    )

    await message.answer(
        f"✅ **Квитанцію #{order['receipt']} прийнято!** Перевірка триває 2–5 хв.",
        reply_markup=get_main_kb(get_lang(uid)),
        parse_mode="Markdown",
    )
    await state.clear()

@dp.callback_query(F.data.startswith("approve_"))
async def approve_order(callback: types.CallbackQuery):
    _, user_id, receipt, stars, target_user, amount = callback.data.split("_", 5)
    uid = int(user_id)

    png_bytes = generate_receipt_image(receipt, stars, target_user, amount)
    photo = BufferedInputFile(png_bytes, filename=f"receipt_{receipt}.png")

    review_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⚡ Швидко і без проблем, дякую!", callback_data=f"rev_{receipt}_Швидко і без проблем!")],
        [InlineKeyboardButton(text="👍 Гарна ціна, все чітко", callback_data=f"rev_{receipt}_Гарна ціна, все чітко!")],
        [InlineKeyboardButton(text="💯 Чесний магазин, рекомендую", callback_data=f"rev_{receipt}_Чесний магазин, рекомендую!")],
    ])

    await bot.send_photo(
        chat_id=uid,
        photo=photo,
        caption=(
            f"✅ **Замовлення #{receipt} виконано! Зірки вже на акаунті `{target_user}`.**\n\n"
            f"Як пройшла покупка? Залиш швидкий відгук в один клік 👇"
        ),
        reply_markup=review_kb,
        parse_mode="Markdown",
    )

    await callback.message.edit_caption(caption=callback.message.caption + "\n\n✅ **ПІДТВЕРДЖЕНО**", parse_mode="Markdown")
    await callback.answer("Чек відправлено клієнту!")

@dp.callback_query(F.data.startswith("rev_"))
async def handle_review(callback: types.CallbackQuery):
    _, receipt, text = callback.data.split("_", 2)
    await bot.send_message(
        chat_id=ADMIN_ID,
        text=f"💬 **Новий відгук по #{receipt}** від @{callback.from_user.username or 'user'}:\n«{text}»",
        parse_mode="Markdown",
    )
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.answer("Дякуємо за відгук! 💜", show_alert=True)

@dp.callback_query(F.data.startswith("reject_"))
async def reject_order(callback: types.CallbackQuery):
    _, user_id, receipt = callback.data.split("_", 2)
    await bot.send_message(chat_id=int(user_id), text=f"❌ Замовлення #{receipt} відхилено. Перевір оплату.")
    await callback.message.edit_caption(caption=callback.message.caption + "\n\n❌ **ВІДХИЛЕНО**", parse_mode="Markdown")
    await callback.answer("Відхилено")

# --- API ПОШУКУ АВАТАРКИ ТА ІМЕНІ КОРИСТУВАЧА ДЛЯ MINI APP ---
async def api_lookup_user(request):
    headers = {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Methods": "GET, OPTIONS",
        "Access-Control-Allow-Headers": "*",
    }
    if request.method == "OPTIONS":
        return web.Response(headers=headers)

    username = request.query.get("username", "").strip().lstrip("@")
    if not username:
        return web.json_response({"ok": False}, headers=headers)

    try:
        chat = await bot.get_chat(f"@{username}")
        full_name = f"{chat.first_name or ''} {chat.last_name or ''}".strip() or username
        avatar_b64 = ""
        if chat.photo:
            file_info = await bot.get_file(chat.photo.small_file_id)
            file_bytes = await bot.download_file(file_info.file_path)
            b64 = base64.b64encode(file_bytes.read()).decode("utf-8")
            avatar_b64 = f"data:image/jpeg;base64,{b64}"
        return web.json_response({"ok": True, "name": full_name, "avatar": avatar_b64}, headers=headers)
    except Exception:
        return web.json_response({"ok": False}, headers=headers)

async def health_check(request):
    return web.Response(text="OK")

async def start_web_server():
    app = web.Application()
    app.router.add_get("/", health_check)
    app.router.add_route("*", "/api/user", api_lookup_user)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", int(os.environ.get("PORT", 10000)))
    await site.start()

async def main():
    await start_web_server()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
