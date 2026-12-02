"""Обязательная подписка: доступ к боту открывается, когда пользователь подал заявку
на вступление в канал (или уже состоит в нём)."""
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
    "Подайте заявку на вступление в наш канал, и бот сразу откроет доступ 👇\n\n"
    "<i>Submit a join request to our channel and the bot will unlock access.</i>"
)
GATE_FAIL = "Заявка пока не найдена. Подайте заявку по кнопке и нажмите снова.\nRequest not found yet."
GATE_OK = (
    "✅ <b>Заявка получена!</b>\nДоступ к боту открыт. / Access granted."
)


async def has_access(bot: Bot, uid: int) -> bool:
    cid = await db.get_setting("channel_id")
    if not cid:
        return True
    if await is_admin(uid) or await db.has_pass(uid):
        return True
    try:  # уже состоит в канале
        m = await bot.get_chat_member(int(cid), uid)
        if m.status in ("member", "administrator", "creator") or (
            m.status == "restricted" and getattr(m, "is_member", False)
        ):
            await db.add_pass(uid)
            return True
    except Exception:
        pass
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
        if await has_access(bot, u.id):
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
    if await has_access(bot, cb.from_user.id):
        await state.clear()
        await cb.answer("✅")
        await do_start(cb, "")
    else:
        await cb.answer(GATE_FAIL, show_alert=True)


@router.chat_join_request()
async def on_join_request(req: ChatJoinRequest, bot: Bot):
    cid = await db.get_setting("channel_id")
    if not cid or str(req.chat.id) != cid:
        return
    # бот только фиксирует заявку и открывает доступ к боту, заявку в канал он не одобряет
    await db.add_pass(req.from_user.id)
    kb = InlineKeyboardBuilder()
    kb.button(text="🚀 Открыть меню / Open menu", callback_data="sub:check")
    try:  # бот может написать пользователю в течение 5 минут после заявки
        await bot.send_message(
            getattr(req, "user_chat_id", None) or req.from_user.id, GATE_OK, reply_markup=kb.as_markup()
        )
    except Exception:
        pass
