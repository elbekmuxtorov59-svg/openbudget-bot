import asyncio
import logging
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from playwright.async_api import async_playwright

logging.basicConfig(level=logging.INFO)

# Token va Linkni shu yerda o'zgartiring
BOT_TOKEN = "8696555754:AAG0BzUALmgoEC1tcrFqkeiTVDl6o_WK6Og"
LOYIHA_LINKI = "https://openbudget.uz/boards/initiatives/initiative/32/LOYIHA_ID"

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

class OpenBudgetVote(StatesGroup):
    waiting_for_phone = State()
    waiting_for_sms = State()

active_sessions = {}

@dp.message(Command("start"))
async def start_handler(message: types.Message, state: FSMContext):
    await state.clear()
    keyboard = types.ReplyKeyboardMarkup(
        keyboard=[[types.KeyboardButton(text="📱 Raqamni yuborish", request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=True
    )
    await message.answer(
        "Assalomu alaykum! Ovoz berish uchun **'Raqamni yuborish'** tugmasini bosing yoki raqamingizni yozing (Masalan: +998901234567):",
        reply_markup=keyboard,
        parse_mode="Markdown"
    )
    await state.set_state(OpenBudgetVote.waiting_for_phone)

@dp.message(OpenBudgetVote.waiting_for_phone)
async def phone_received_handler(message: types.Message, state: FSMContext):
    if message.contact:
        phone = message.contact.phone_number
        if not phone.startswith("+"):
            phone = "+" + phone
    else:
        phone = message.text.strip()
        if not phone.startswith("+") and phone.isdigit() and len(phone) == 12:
            phone = "+" + phone
    
    if not (phone.startswith("+998") and len(phone) == 13):
        await message.answer("Iltimos, faqat O'zbekiston raqamlarini kiriting:")
        return

    await message.answer("Tizimga ulanmoqda, SMS kod yuborilishini kuting...", reply_markup=types.ReplyKeyboardRemove())

    playwright = await async_playwright().start()
    browser = await playwright.chromium.launch(
        headless=True,
        args=["--disable-blink-features=AutomationControlled"]
    )
    context = await browser.new_context(
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    )
    page = await context.new_page()

    try:
        await page.goto(LOYIHA_LINKI, timeout=60000)
        await asyncio.sleep(2)

        vote_btn = page.locator("text='Ovoz berish'").first
        await vote_btn.click()
        await asyncio.sleep(2)

        phone_input = page.locator("input[type='tel']").first
        await phone_input.fill(phone)
        
        send_sms_btn = page.locator("text='Yuborish'").first
        await send_sms_btn.click()
        await asyncio.sleep(3)

        active_sessions[message.from_user.id] = {
            "playwright": playwright,
            "browser": browser,
            "page": page,
            "context": context
        }

        await message.answer("Sizga SMS yuborildi. Kelgan 6 xonali kodni botga yozing:")
        await state.update_data(user_phone=phone)
        await state.set_state(OpenBudgetVote.waiting_for_sms)

    except Exception as e:
        logging.error(f"Xatolik: {e}")
        await message.answer("Xatolik yuz berdi. Qaytadan urinib ko'ring: /start")
        await browser.close()
        await playwright.stop()
        await state.clear()

@dp.message(OpenBudgetVote.waiting_for_sms)
async def sms_received_handler(message: types.Message, state: FSMContext):
    sms_code = message.text.strip()
    user_id = message.from_user.id

    if not (sms_code.isdigit() and len(sms_code) == 6):
        await message.answer("SMS kod 6 ta raqam bo'lishi kerak. Qayta kiriting:")
        return

    if user_id not in active_sessions:
        await message.answer("Sessiya muddati tugadi. Qaytadan boshlang: /start")
        await state.clear()
        return

    await message.answer("Ovoz tasdiqlanmoqda...")

    session = active_sessions[user_id]
    page = session["page"]
    browser = session["browser"]
    playwright = session["playwright"]

    try:
        sms_input = page.locator("input[placeholder*='kod']").first
        await sms_input.fill(sms_code)

        confirm_btn = page.locator("text='Tasdiqlash'").first
        await confirm_btn.click()
        await asyncio.sleep(5)

        page_content = await page.content()
        if "muvaffaqiyatli" in page_content.lower() or "qabul" in page_content.lower():
            await message.answer("🎉 Ovozingiz muvaffaqiyatli qabul qilindi!")
        else:
            await message.answer("Ovoz berildi, lekin tizim tasdiqlay olmadi. Saytdan tekshirib ko'ring.")

    except Exception as e:
        logging.error(f"Xatolik: {e}")
        await message.answer("Xatolik yuz berdi. Qaytadan boshlang: /start")
    finally:
        await browser.close()
        await playwright.stop()
        del active_sessions[user_id]
        await state.clear()

async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
