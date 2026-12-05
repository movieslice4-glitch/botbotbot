"""Обязательная подписка. Доступ к боту выдаётся только после нажатия «Я подал заявку»,
если бот видит заявку в канал или человек уже состоит в канале."""
from aiogram import BaseMiddleware, Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, ChatJoinRequest, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

import db
from handlers_user import do_start
from texts import D
from utils import is_admin

router = Router()

GATE_TEXT = (
    f"🔒 <b>Доступ к боту</b>\n{D}\n"
    "1️⃣ Нажмите «Подать заявку» и отправьте заявку на вступление в канал\n"
    "2️⃣ Вернитесь сюда и нажмите «Я подал заявку» 👇\n\n"
    "<i>Submit a join request to our channel, then press “I applied” here.</i>"
)
GATE_FAIL = "Заявка не найдена. Подайте заявку по кнопке «Подать заявку» и нажмите снова.\nRequest not found."


async def has_access(uid: int) -> bool:
    """Доступ есть у админов и у тех, кому его уже выдали кнопкой. Сам по себе бот доступ не открывает."""
    cid = await db.get_setting("channel_id")
    if not cid:
        return True
    return await is_admin(uid) or await db.has_pass(uid)


async def can_grant(bot: Bot, uid: int) -> bool:
    """Проверка по нажатию кнопки: заявка в канал видна боту или человек уже в канале."""
    if await db.has_join_request(uid):
        return True
    cid = await db.get_setting("channel_id")
    try:
        m = await bot.get_chat_member(int(cid), uid)
        return m.status in ("member", "administrator", "creator") or (
            m.status == "restricted" and getattr(m, "is_member", False)
        )
    except Exception:
        return False


async def gate_kb():
    kb = InlineKeyboardBuilder()
    link = await db.get_setting("channel_link")
    if link:
        kb.button(text="📢 Подать заявку / Join", url=link)
    kb.button(text="✅ Я подал заявку / I applied", callback_data="sub:check")
    kb.adjust(1)
    return kb.as_markup()


class GateMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        u = getattr(event, "from_user", None)
        if u is None:
            return await handler(event, data)
        if isinstance(event, Message) and event.successful_payment:
            return await handler(event, data)
        if isinstance(event, CallbackQuery) and event.data == "sub:check":
            return await handler(event, data)
        bot: Bot = data["bot"]
        if await has_access(u.id):
            return await handler(event, data)

        # запоминаем реферала, пока человек не прошёл проверку
        if isinstance(event, Message) and event.text and event.text.startswith("/start"):
            parts = event.text.split(maxsplit=1)
            if (
                len(parts) == 2 and parts[1].startswith("ref_") and parts[1][4:].isdigit()
                and await db.get_user(u.id) is None
            ):
                await db.save_pending_ref(u.id, int(parts[1][4:]))
        if isinstance(event, CallbackQuery):
            await event.answer()
        await bot.send_message(u.id, GATE_TEXT, reply_markup=await gate_kb())
        return None


@router.callback_query(F.data == "sub:check")
async def sub_check(cb: CallbackQuery, bot: Bot, state: FSMContext):
    uid = cb.from_user.id
    if await has_access(uid) or await can_grant(bot, uid):
        await db.add_pass(uid)  # доступ выдаётся только здесь, после нажатия кнопки
        await state.clear()
        await cb.answer("✅")
        await do_start(cb, "")
    else:
        await cb.answer(GATE_FAIL, show_alert=True)


@router.chat_join_request()
async def on_join_request(req: ChatJoinRequest, bot: Bot):
    """Бот только запоминает заявку. Доступ человек получает сам, нажав «Я подал заявку».
    Заявку в канал бот не одобряет и не отклоняет."""
    cid = await db.get_setting("channel_id")
    if not cid or str(req.chat.id) != cid:
        return
    await db.add_join_request(req.from_user.id)
