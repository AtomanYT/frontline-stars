import asyncio
import json
import logging
import os
from aiohttp import web
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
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

class OrderState(StatesGroup):
    waiting_for_receipt = State()

def get_main_kb():
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(
                    text="⭐ Відкрити магазин FrontLine Stars",
                    web_app=WebAppInfo(url=WEBAPP_URL),
                )
            ]
        ],
        resize_keyboard=True,
    )

@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    await message.answer(
        "👋 Вітаємо у **FrontLine Stars**!\n\n"
        "Тут ти можеш купити Telegram Stars за вигідним курсом (0.76 ₴ / ⭐) без передачі даних від акаунта.\n\n"
        "👇 Натисни кнопку нижче, щоб відкрити магазин:",
        reply_markup=get_main_kb(),
        parse_mode="Markdown",
    )

@dp.message(F.web_app_data)
async def handle_webapp_data(message: types.Message, state: FSMContext):
    data = json.loads(message.web_app_data.data)
    await state.update_data(order=data)
    await state.set_state(OrderState.waiting_for_receipt)

    await message.answer(
        f"🧾 **Замовлення #{data['receipt']} створено!**\n\n"
        f"👤 Отримувач: `{data['username']}`\n"
        f"⭐ Кількість: **{data['stars']} зірок**\n"
        f"💳 Сума до сплати: **{data['sum']} ₴**\n\n"
        f"📸 **Тепер надішли у цей чат скріншот (фото) квитанції про оплату:**",
        parse_mode="Markdown",
    )

@dp.message(OrderState.waiting_for_receipt, F.photo)
async def handle_receipt_photo(message: types.Message, state: FSMContext):
    user_data = await state.get_data()
    order = user_data.get("order")
    photo_id = message.photo[-1].file_id

    admin_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Підтвердити і видати",
                    callback_data=f"approve_{message.from_user.id}_{order['receipt']}_{order['stars']}_{order['username']}",
                ),
                InlineKeyboardButton(
                    text="❌ Відхилити",
                    callback_data=f"reject_{message.from_user.id}_{order['receipt']}",
                ),
            ]
        ]
    )

    await bot.send_photo(
        chat_id=ADMIN_ID,
        photo=photo_id,
        caption=(
            f"🔔 **НОВА ОПЛАТА! Квитанція #{order['receipt']}**\n\n"
            f"👤 Покупець: @{message.from_user.username or 'без_юзернейму'} (`{message.from_user.id}`)\n"
            f"🎯 Кому зірки: `{order['username']}`\n"
            f"⭐ Кількість: **{order['stars']} ⭐**\n"
            f"💰 Сума: **{order['sum']} ₴**\n\n"
            f"Перевір картку, відправ зірки через Fragment і натисни кнопку нижче:"
        ),
        reply_markup=admin_kb,
        parse_mode="Markdown",
    )

    await message.answer(
        f"✅ **Квитанцію #{order['receipt']} прийнято на перевірку!**\n"
        f"Зазвичай зарахування зірок займає 2–5 хвилин. Очікуй сповіщення про виконання.",
        reply_markup=get_main_kb(),
        parse_mode="Markdown",
    )
    await state.clear()

@dp.callback_query(F.data.startswith("approve_"))
async def approve_order(callback: types.CallbackQuery):
    _, user_id, receipt, stars, target_user = callback.data.split("_", 4)

    await bot.send_message(
        chat_id=int(user_id),
        text=(
            f"✅ **Замовлення #{receipt} виконано!**\n\n"
            f"⭐ Нараховано: **{stars} Stars**\n"
            f"👤 Отримувач: `{target_user}`\n"
            f"Статус: **Оплачено та відправлено**\n\n"
            f"Дякуємо, що обираєш **FrontLine Stars**! Будемо раді твоєму відгуку 💜"
        ),
        parse_mode="Markdown",
    )

    await callback.message.edit_caption(
        caption=callback.message.caption + "\n\n✅ **ПІДТВЕРДЖЕНО ТОБОЮ**",
        parse_mode="Markdown",
    )
    await callback.answer("Чек відправлено клієнту!")

@dp.callback_query(F.data.startswith("reject_"))
async def reject_order(callback: types.CallbackQuery):
    _, user_id, receipt = callback.data.split("_", 2)

    await bot.send_message(
        chat_id=int(user_id),
        text=(
            f"❌ **Замовлення #{receipt} відхилено.**\n"
            f"Оплата не надійшла або скріншот некоректний. Якщо сталася помилка — напиши в підтримку."
        ),
        parse_mode="Markdown",
    )

    await callback.message.edit_caption(
        caption=callback.message.caption + "\n\n❌ **ВІДХИЛЕНО**",
        parse_mode="Markdown",
    )
    await callback.answer("Замовлення відхилено")

# Міні-сервер для Render, щоб не було помилки No open ports detected
async def health_check(request):
    return web.Response(text="FrontLine Stars Bot is running!")

async def start_web_server():
    app = web.Application()
    app.router.add_get("/", health_check)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", 10000))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()

async def main():
    await start_web_server()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
