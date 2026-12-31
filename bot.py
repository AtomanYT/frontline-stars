import asyncio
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

# Просте сховище замовлень у пам'яті (історія замовлень користувачів)
ORDERS_DB = {}  # {user_id: [ {receipt, username, stars, sum, status, date} ]}
USER_LANG = {}  # {user_id: 'uk' | 'ru' | 'en'}

class OrderState(StatesGroup):
    waiting_for_receipt = State()

def get_lang(user_id):
    return USER_LANG.get(user_id, "uk")

def get_main_kb(lang="uk"):
    texts = {
        "uk": ("⭐ Магазин", "📦 Мої замовлення", "🌐 Мова"),
        "ru": ("⭐ Магазин", "📦 Мои заказы", "🌐 Язык"),
        "en": ("⭐ Store", "📦 My Orders", "🌐 Language"),
    }
    t_shop, t_orders, t_lang = texts.get(lang, texts["uk"])
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=t_shop, web_app=WebAppInfo(url=WEBAPP_URL))],
            [KeyboardButton(text=t_orders), KeyboardButton(text=t_lang)],
        ],
        resize_keyboard=True,
    )

# Генерація красивого PNG-чека як на скріншоті
def generate_receipt_image(receipt_id: str, stars: str, target_user: str, amount: str) -> bytes:
    w, h = 640, 740
    img = Image.new("RGB", (w, h), color=(15, 10, 28))
    draw = ImageDraw.Draw(img)

    # Фіолетова рамка
    draw.rounded_rectangle([24, 24, w - 24, h - 24], radius=32, fill=(24, 16, 44), outline=(139, 92, 246), width=3)

    # Зелене коло з галочкою зверху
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
        "uk": "👋 Вітаємо у **FrontLine Stars**!\n\nКупуй Telegram Stars за вигідним курсом (0.76 ₴ / ⭐).\n👇 Тисни **⭐ Магазин** внизу:",
        "ru": "👋 Добро пожаловать в **FrontLine Stars**!\n\nПокупай Telegram Stars по выгодному курсу (0.76 ₴ / ⭐).\n👇 Жми **⭐ Магазин** внизу:",
        "en": "👋 Welcome to **FrontLine Stars**!\n\nBuy Telegram Stars at the best rate (0.76 ₴ / ⭐).\n👇 Tap **⭐ Store** below:",
    }
    await message.answer(welcome[lang], reply_markup=get_main_kb(lang), parse_mode="Markdown")

# Вибір мови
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

# Мої замовлення
@dp.message(F.text.in_(["📦 Мої замовлення", "📦 Мои заказы", "📦 My Orders"]))
async def my_orders(message: types.Message):
    uid = message.from_user.id
    lang = get_lang(uid)
    orders = ORDERS_DB.get(uid, [])
    if not orders:
        empty = {"uk": "📭 У тебе ще немає замовлень.", "ru": "📭 У тебя пока нет заказов.", "en": "📭 You have no orders yet."}
        await message.answer(empty[lang])
        return

    lines = ["📦 **Історія замовлень / Orders:**\n"]
    buttons = []
    for o in orders[-5:]:
        lines.append(f"• `#{o['receipt']}` — **{o['stars']} ⭐** ({o['sum']} ₴) → {o['status']}")
        if o["status"] == "✅ Виконано":
            buttons.append([InlineKeyboardButton(
                text=f"🧾 Чек #{o['receipt']}",
                callback_data=f"getreceipt_{o['receipt']}_{o['stars']}_{o['username']}_{o['sum']}"
            )])
    kb = InlineKeyboardMarkup(inline_keyboard=buttons) if buttons else None
    await message.answer("\n".join(lines), reply_markup=kb, parse_mode="Markdown")

# Видача чека по кнопці
@dp.callback_query(F.data.startswith("getreceipt_"))
async def send_receipt_again(callback: types.CallbackQuery):
    _, receipt, stars, target_user, amount = callback.data.split("_", 4)
    png_bytes = generate_receipt_image(receipt, stars, target_user, amount)
    photo = BufferedInputFile(png_bytes, filename=f"receipt_{receipt}.png")
    await callback.message.answer_photo(photo=photo, caption=f"🧾 Чек по замовленню **#{receipt}**", parse_mode="Markdown")
    await callback.answer()

# Отримання замовлення з Mini App
@dp.message(F.web_app_data)
async def handle_webapp_data(message: types.Message, state: FSMContext):
    data = json.loads(message.web_app_data.data)
    uid = message.from_user.id
    if "lang" in data:
        USER_LANG[uid] = data["lang"]

    ORDERS_DB.setdefault(uid, []).append({
        "receipt": data["receipt"],
        "username": data["username"],
        "stars": data["stars"],
        "sum": data["sum"],
        "status": "⏳ Очікує оплату",
    })

    await state.update_data(order=data)
    await state.set_state(OrderState.waiting_for_receipt)

    await message.answer(
        f"🧾 **Замовлення #{data['receipt']} створено!**\n"
        f"👤 Отримувач: `{data['username']}` | ⭐ **{data['stars']}** | 💰 **{data['sum']} ₴**\n\n"
        f"📸 **Надішли у цей чат фото квитанції про оплату:**",
        parse_mode="Markdown",
    )

# Прийом скріншота оплати
@dp.message(OrderState.waiting_for_receipt, F.photo)
async def handle_receipt_photo(message: types.Message, state: FSMContext):
    user_data = await state.get_data()
    order = user_data.get("order")
    uid = message.from_user.id
    photo_id = message.photo[-1].file_id

    for o in ORDERS_DB.get(uid, []):
        if o["receipt"] == order["receipt"]:
            o["status"] = "🔍 На перевірці"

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

# Підтвердження адміном -> Відправка PNG-чека + Кнопки відгуку
@dp.callback_query(F.data.startswith("approve_"))
async def approve_order(callback: types.CallbackQuery):
    _, user_id, receipt, stars, target_user, amount = callback.data.split("_", 5)
    uid = int(user_id)

    for o in ORDERS_DB.get(uid, []):
        if o["receipt"] == receipt:
            o["status"] = "✅ Виконано"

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

async def health_check(request):
    return web.Response(text="OK")

async def start_web_server():
    app = web.Application()
    app.router.add_get("/", health_check)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", int(os.environ.get("PORT", 10000)))
    await site.start()

async def main():
    await start_web_server()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
