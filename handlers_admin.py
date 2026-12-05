import asyncio
import html
import re

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

import db
from config import OWNER_IDS
from texts import D, t
from utils import (
    ADMIN_BTN, IsAdmin, SCREENS, esc, extract_photo_id, is_admin, mark_paid, not_cmd, order_card,
    pages_of, plain_name, ref_line, show, show_photo, ulang, who,
)

router = Router()
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())

SETTINGS = {
    "greeting_ru": "Приветствие (RU)",
    "greeting_en": "Приветствие (EN)",
    "support_ru": "Текст «Поддержка» (RU)",
    "support_en": "Текст «Поддержка» (EN)",
    "support_username": "Username поддержки",
    "wallet_ton": "TON-адрес",
    "wallet_usdt": "USDT-адрес",
    "usdt_network": "Сеть USDT",
    "channel_link": "Ссылка-приглашение в канал",
}
# для этих настроек сохраняем форматирование Telegram (жирный, курсив и т.д.)
RICH_KEYS = {"greeting_ru", "greeting_en", "support_ru", "support_en"}


class AddProduct(StatesGroup):
    name_ru = State()
    name_en = State()
    desc_ru = State()
    desc_en = State()
    stars = State()
    usd = State()
    photo = State()


class EditPhoto(StatesGroup):
    photo = State()


class GreetPhoto(StatesGroup):
    photo = State()


class ScreenPhoto(StatesGroup):
    photo = State()


class EditSetting(StatesGroup):
    value = State()


class Deliver(StatesGroup):
    msg = State()


class ReplyUser(StatesGroup):
    msg = State()


class Broadcast(StatesGroup):
    msg = State()


class AddAdmin(StatesGroup):
    uid = State()


class BanUser(StatesGroup):
    uid = State()


class SetChannel(StatesGroup):
    chat = State()


def kb_of(rows, back="adm:home", back_text="⬅️ Назад", width=1):
    kb = InlineKeyboardBuilder()
    for text, data in rows:
        kb.button(text=text, callback_data=data)
    if back:
        kb.button(text=back_text, callback_data=back)
    kb.adjust(width) if width == 1 else kb.adjust(*([width] * (len(rows) // width + 1)), 1)
    return kb.as_markup()


def cancel_kb(extra=None):
    return kb_of(extra or [], back="adm:home", back_text="❌ Отмена")


MENU = [
    ("📦 Товары", "adm:products"),
    ("🧾 Заказы", "adm:orders"),
    ("👋 Приветствие", "adm:greet"),
    ("🖼 Фото экранов", "adm:photos"),
    ("🆘 Поддержка", "adm:support"),
    ("💼 Кошельки", "adm:wallets"),
    ("📣 Рассылка", "adm:bcast"),
    ("🚫 Бан по ID", "adm:bans"),
    ("🤝 Рефералы", "adm:refs"),
    ("📢 Подписка", "adm:gate"),
    ("👑 Админы", "adm:admins"),
    ("📊 Статистика", "adm:stats"),
]
PANEL = f"⚙️ <b>Админ-панель</b>\n{D}\nВыберите раздел 👇"


def menu_kb():
    return kb_of(MENU, back=None, width=2)


def preview(v: str, n: int = 300) -> str:
    plain = html.unescape(re.sub(r"<[^>]+>", "", v))
    return esc(plain[:n] + ("…" if len(plain) > n else ""))


# ---------------- главное меню ----------------
@router.message(Command("admin"))
@router.message(F.text == ADMIN_BTN)
async def admin_cmd(m: Message, state: FSMContext):
    await state.clear()
    await m.answer(PANEL, reply_markup=menu_kb())


@router.callback_query(F.data == "adm:home")
async def adm_home(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await show(cb, PANEL, menu_kb())
    await cb.answer()


# ---------------- тексты и кошельки ----------------
SECTIONS = {
    "greet": ("👋 Приветствие при /start", ["greeting_ru", "greeting_en"]),
    "support": ("🆘 Поддержка", ["support_ru", "support_en", "support_username"]),
    "wallets": ("💼 Кошельки для крипты", ["wallet_ton", "wallet_usdt", "usdt_network"]),
}


async def render_section(cb: CallbackQuery, key: str):
    title, keys = SECTIONS[key]
    lines = []
    for k in keys:
        v = await db.get_setting(k)
        lines.append(f"▫️ <b>{esc(SETTINGS[k])}</b>\n{preview(v) if v else '— не задано —'}")
    rows = [(f"✏️ {SETTINGS[k]}", f"adm:set:{k}") for k in keys]
    if key == "greet":
        has = bool(await db.get_setting("greeting_photo"))
        lines.append(f"▫️ <b>Фото к приветствию</b>\n{'✅ установлено' if has else '— нет —'}")
        rows.append(("🖼 Заменить фото" if has else "🖼 Добавить фото", "adm:gphoto"))
        if has:
            rows.append(("🗑 Убрать фото", "adm:gphotodel"))
    await show(cb, f"<b>{title}</b>\n{D}\n" + "\n\n".join(lines), kb_of(rows))


@router.callback_query(F.data.regexp(r"^adm:(greet|support|wallets)$"))
async def adm_section(cb: CallbackQuery):
    await render_section(cb, cb.data.split(":")[1])
    await cb.answer()


@router.callback_query(F.data == "adm:gphoto")
async def adm_gphoto(cb: CallbackQuery, state: FSMContext):
    await state.set_state(GreetPhoto.photo)
    await show(
        cb,
        f"🖼 <b>Фото к приветствию</b>\n{D}\n"
        f"Отправьте картинку: как обычное фото или файлом (PNG/JPG до 10 МБ). "
        f"Она будет показываться над текстом приветствия.\n\n"
        f"💡 Если текст приветствия длиннее 1000 символов, фото придёт отдельным сообщением перед ним.",
        cancel_kb(),
    )
    await cb.answer()


@router.callback_query(F.data == "adm:gphotodel")
async def adm_gphotodel(cb: CallbackQuery):
    await db.set_setting("greeting_photo", "")
    await render_section(cb, "greet")
    await cb.answer("Фото убрано")


@router.message(GreetPhoto.photo, F.photo | F.document)
async def adm_gphoto_got(m: Message, state: FSMContext, bot: Bot):
    fid = await extract_photo_id(m, bot)
    if not fid:
        return await m.answer("Нужна картинка (фото или файл PNG/JPG). Попробуйте ещё раз:")
    await db.set_setting("greeting_photo", fid)
    await state.clear()
    await m.answer(
        "✅ <b>Фото к приветствию сохранено.</b>\nПроверьте командой /start",
        reply_markup=kb_of([("👋 К настройкам приветствия", "adm:greet")], back="adm:home", back_text="⚙️ В админ-панель"),
    )


@router.message(GreetPhoto.photo, not_cmd)
async def adm_gphoto_bad(m: Message):
    await m.answer("Нужна именно картинка. Отправьте фото или файл PNG/JPG, либо нажмите «Отмена».")


@router.callback_query(F.data.startswith("adm:set:"))
async def adm_set(cb: CallbackQuery, state: FSMContext):
    key = cb.data.split(":")[2]
    if key not in SETTINGS:
        return await cb.answer()
    await state.set_state(EditSetting.value)
    await state.update_data(key=key)
    hint = (
        "\n\n💡 Можно использовать форматирование Telegram: жирный, курсив, ссылки."
        if key in RICH_KEYS else ""
    )
    await show(
        cb,
        f"✏️ <b>{esc(SETTINGS[key])}</b>\n{D}\n"
        f"Отправьте новое значение одним сообщением.\n"
        f"Чтобы очистить, отправьте <code>-</code>{hint}",
        cancel_kb(),
    )
    await cb.answer()


@router.message(EditSetting.value, F.text, not_cmd)
async def adm_set_value(m: Message, state: FSMContext):
    key = (await state.get_data())["key"]
    if m.text.strip() == "-":
        value = ""
    else:
        value = m.html_text if key in RICH_KEYS else m.text.strip()
    if key == "channel_link" and value and not value.startswith("https://t.me/"):
        return await m.answer("Ссылка должна начинаться с https://t.me/")
    if len(value) > 3500:
        return await m.answer("Слишком длинный текст, сократите (до 3500 символов).")
    await db.set_setting(key, value)
    await state.clear()
    await m.answer("✅ <b>Сохранено</b>", reply_markup=menu_kb())


# ---------------- товары ----------------
@router.callback_query(F.data == "adm:products")
async def adm_products(cb: CallbackQuery):
    products = await db.list_products(False)
    rows = [
        (f"{'✅' if p['active'] else '🚫'} #{p['id']} {p['name_ru']}{' 🖼' if p.get('photo') else ''}",
         f"adm:p:{p['id']}")
        for p in products
    ]
    rows.insert(0, ("➕ Добавить товар", "adm:padd"))
    await show(cb, f"📦 <b>Товары</b>\n{D}\nВсего: {len(products)}", kb_of(rows))
    await cb.answer()


async def render_product(cb: CallbackQuery, pid: int):
    p = await db.get_product(pid)
    if not p:
        return
    status = "✅ виден" if p["active"] else "🚫 скрыт"
    rows = [("🚫 Скрыть" if p["active"] else "✅ Показать", f"adm:ptog:{pid}")]
    if p.get("photo"):
        rows.append(("🖼 Заменить фото", f"adm:pphoto:{pid}"))
        rows.append(("🗑 Убрать фото", f"adm:pphotodel:{pid}"))
    else:
        rows.append(("🖼 Добавить фото", f"adm:pphoto:{pid}"))
    kb = kb_of(rows, back="adm:products")
    if p.get("photo"):
        caption = (
            f"📦 <b>#{pid}</b> · {status}\n{D}\n"
            f"🇷🇺 {esc(p['name_ru'])}\n🇬🇧 {esc(p['name_en'])}\n\n"
            f"💰 ⭐ {p['price_stars']} / ${p['price_usd']:g}"
        )
        await show_photo(cb, p["photo"], caption, kb)
    else:
        text = (
            f"📦 <b>#{pid}</b> · {status}\n{D}\n"
            f"🇷🇺 <b>{esc(p['name_ru'])}</b>\n{esc(p['desc_ru'] or '')}\n\n"
            f"🇬🇧 <b>{esc(p['name_en'])}</b>\n{esc(p['desc_en'] or '')}\n\n"
            f"💰 ⭐ {p['price_stars']} / ${p['price_usd']:g}\n🖼 Фото: нет"
        )
        await show(cb, text, kb)


@router.callback_query(F.data.regexp(r"^adm:p:\d+$"))
async def adm_product(cb: CallbackQuery):
    await render_product(cb, int(cb.data.split(":")[2]))
    await cb.answer()


@router.callback_query(F.data.startswith("adm:ptog:"))
async def adm_ptog(cb: CallbackQuery):
    pid = int(cb.data.split(":")[2])
    await db.toggle_product(pid)
    await render_product(cb, pid)
    await cb.answer()


# --- фото существующего товара ---
@router.callback_query(F.data.startswith("adm:pphotodel:"))
async def adm_pphotodel(cb: CallbackQuery):
    pid = int(cb.data.split(":")[2])
    await db.set_product_photo(pid, None)
    await render_product(cb, pid)
    await cb.answer("Фото удалено")


@router.callback_query(F.data.regexp(r"^adm:pphoto:\d+$"))
async def adm_pphoto(cb: CallbackQuery, state: FSMContext):
    pid = int(cb.data.split(":")[2])
    await state.set_state(EditPhoto.photo)
    await state.update_data(pid=pid)
    await show(
        cb,
        f"🖼 <b>Фото для товара #{pid}</b>\n{D}\nОтправьте картинку как <b>фото</b> (не как файл).",
        cancel_kb(),
    )
    await cb.answer()


@router.message(EditPhoto.photo, F.photo | F.document)
async def adm_pphoto_got(m: Message, state: FSMContext, bot: Bot):
    fid = await extract_photo_id(m, bot)
    if not fid:
        return await m.answer("Нужна картинка (фото или файл PNG/JPG). Попробуйте ещё раз:")
    pid = (await state.get_data())["pid"]
    await db.set_product_photo(pid, fid)
    await state.clear()
    await m.answer("✅ <b>Фото сохранено</b>", reply_markup=kb_of([("📦 К товару", f"adm:p:{pid}")], back="adm:products"))


@router.message(EditPhoto.photo, not_cmd)
async def adm_pphoto_bad(m: Message):
    await m.answer("Нужно именно фото. Отправьте картинку как фото или нажмите «Отмена».")


# --- добавление товара ---
def step(n: int, text: str) -> str:
    return f"➕ <b>Новый товар</b> · шаг {n}/7\n{D}\n{text}"


@router.callback_query(F.data == "adm:padd")
async def adm_padd(cb: CallbackQuery, state: FSMContext):
    await state.set_state(AddProduct.name_ru)
    await show(cb, step(1, "Введите <b>название</b> на русском:"), cancel_kb())
    await cb.answer()


@router.message(AddProduct.name_ru, F.text, not_cmd)
async def p_name_ru(m: Message, state: FSMContext):
    if len(m.text) > 100:
        return await m.answer("Слишком длинное название (максимум 100 символов).")
    await state.update_data(name_ru=m.text.strip())
    await state.set_state(AddProduct.name_en)
    await m.answer(step(2, "Введите <b>название</b> на английском:"), reply_markup=cancel_kb())


@router.message(AddProduct.name_en, F.text, not_cmd)
async def p_name_en(m: Message, state: FSMContext):
    if len(m.text) > 100:
        return await m.answer("Слишком длинное название (максимум 100 символов).")
    await state.update_data(name_en=m.text.strip())
    await state.set_state(AddProduct.desc_ru)
    await m.answer(step(3, "Введите <b>описание</b> на русском (до 700 символов):"), reply_markup=cancel_kb())


@router.message(AddProduct.desc_ru, F.text, not_cmd)
async def p_desc_ru(m: Message, state: FSMContext):
    if len(m.text) > 700:
        return await m.answer("Слишком длинное описание (максимум 700 символов).")
    await state.update_data(desc_ru=m.text.strip())
    await state.set_state(AddProduct.desc_en)
    await m.answer(step(4, "Введите <b>описание</b> на английском (до 700 символов):"), reply_markup=cancel_kb())


@router.message(AddProduct.desc_en, F.text, not_cmd)
async def p_desc_en(m: Message, state: FSMContext):
    if len(m.text) > 700:
        return await m.answer("Слишком длинное описание (максимум 700 символов).")
    await state.update_data(desc_en=m.text.strip())
    await state.set_state(AddProduct.stars)
    await m.answer(step(5, "Цена в звёздах ⭐ (целое число):"), reply_markup=cancel_kb())


@router.message(AddProduct.stars, F.text, not_cmd)
async def p_stars(m: Message, state: FSMContext):
    if not m.text.strip().isdigit() or int(m.text) <= 0:
        return await m.answer("Введите целое число больше 0:")
    await state.update_data(stars=int(m.text))
    await state.set_state(AddProduct.usd)
    await m.answer(step(6, "Цена в долларах 💲 для крипты (например 4.99):"), reply_markup=cancel_kb())


@router.message(AddProduct.usd, F.text, not_cmd)
async def p_usd(m: Message, state: FSMContext):
    try:
        usd = float(m.text.replace(",", "."))
        assert usd > 0
    except Exception:
        return await m.answer("Введите число больше 0, например 4.99:")
    await state.update_data(usd=usd)
    await state.set_state(AddProduct.photo)
    await m.answer(
        step(7, "Отправьте <b>фото</b> товара (как фото, не файлом) или пропустите этот шаг."),
        reply_markup=cancel_kb([("⏭ Пропустить", "adm:pskip")]),
    )


async def finish_product(ev, state: FSMContext, photo):
    d = await state.get_data()
    await state.clear()
    pid = await db.add_product(
        d["name_ru"], d["name_en"], d["desc_ru"], d["desc_en"], d["stars"], d["usd"], photo
    )
    target = ev.message if isinstance(ev, CallbackQuery) else ev
    await target.answer(
        f"✅ <b>Товар #{pid} добавлен</b>" + (" с фото 🖼" if photo else ""),
        reply_markup=kb_of([("📦 Открыть товар", f"adm:p:{pid}")], back="adm:products"),
    )


@router.message(AddProduct.photo, F.photo | F.document)
async def p_photo(m: Message, state: FSMContext, bot: Bot):
    fid = await extract_photo_id(m, bot)
    if not fid:
        return await m.answer("Нужна картинка (фото или файл PNG/JPG). Попробуйте ещё раз:")
    await finish_product(m, state, fid)


@router.callback_query(F.data == "adm:pskip", AddProduct.photo)
async def p_skip(cb: CallbackQuery, state: FSMContext):
    await finish_product(cb, state, None)
    await cb.answer()


@router.message(AddProduct.photo, not_cmd)
async def p_photo_bad(m: Message):
    await m.answer("Нужно фото. Отправьте картинку как фото или нажмите «Пропустить».")


# ---------------- заказы и выдача ----------------
@router.callback_query(F.data == "adm:orders")
async def adm_orders(cb: CallbackQuery):
    orders = await db.orders_by_status(["paid", "review"])
    rows = [
        (f"{'📦' if o['status'] == 'paid' else '🔎'} #{o['id']} · {o['name_ru']}", f"adm:o:{o['id']}")
        for o in orders
    ]
    title = (
        f"🧾 <b>Заказы</b>\n{D}\nТребуют действия: {len(rows)}" if rows
        else f"🧾 <b>Заказы</b>\n{D}\nСейчас нет заказов, ожидающих действия 🎉"
    )
    await show(cb, title, kb_of(rows))
    await cb.answer()


@router.callback_query(F.data.regexp(r"^adm:o:\d+$"))
async def adm_order(cb: CallbackQuery):
    text, kb = await order_card(int(cb.data.split(":")[2]))
    await show(cb, text, kb)
    await cb.answer()


@router.callback_query(F.data.startswith("adm_ok:"))
async def adm_ok(cb: CallbackQuery, bot: Bot):
    oid = int(cb.data.split(":")[1])
    if await mark_paid(bot, oid):
        await cb.answer("✅ Оплата подтверждена")
        text, kb = await order_card(oid)
        await show(cb, text, kb)
    else:
        await cb.answer("Заказ уже обработан", show_alert=True)


@router.callback_query(F.data.startswith("adm_no:"))
async def adm_no(cb: CallbackQuery, bot: Bot):
    oid = int(cb.data.split(":")[1])
    o = await db.get_order(oid)
    if not o or o["status"] not in ("pending", "review"):
        return await cb.answer("Заказ уже обработан", show_alert=True)
    await db.update_order(oid, status="rejected")
    try:
        await bot.send_message(o["user_id"], t(await ulang(o["user_id"]), "order_rejected", id=oid))
    except Exception:
        pass
    text, kb = await order_card(oid)
    await show(cb, text, kb)
    await cb.answer("Отклонено")


@router.callback_query(F.data.startswith("adm_deliver:"))
async def adm_deliver(cb: CallbackQuery, state: FSMContext):
    oid = int(cb.data.split(":")[1])
    o = await db.get_order(oid)
    if not o or o["status"] != "paid":
        return await cb.answer("Заказ уже выдан или недоступен", show_alert=True)
    await state.set_state(Deliver.msg)
    await state.update_data(oid=oid)
    await cb.message.answer(
        f"📦 <b>Выдача заказа #{oid}</b>\n{D}\n"
        f"Отправьте одним сообщением то, что нужно выдать покупателю (текст, файл, фото). "
        f"Оно будет переслано как есть.\n/cancel для отмены."
    )
    await cb.answer()


@router.message(Deliver.msg, not_cmd)
async def do_deliver(m: Message, state: FSMContext, bot: Bot):
    oid = (await state.get_data())["oid"]
    o = await db.get_order(oid)
    if not o or o["status"] != "paid":
        await state.clear()
        return await m.answer("Заказ уже выдан или недоступен.")
    lang = await ulang(o["user_id"])
    try:
        await bot.send_message(o["user_id"], t(lang, "delivery_header", id=oid))
        await m.copy_to(o["user_id"])
    except Exception as e:
        return await m.answer(f"❌ Не удалось отправить покупателю: {esc(str(e))}\nПопробуйте ещё раз или /cancel")
    await db.update_order(oid, status="delivered")
    await state.clear()
    await m.answer(f"✅ <b>Заказ #{oid} выдан</b>", reply_markup=menu_kb())


# ---------------- ответ на обращение в поддержку ----------------
@router.callback_query(F.data.startswith("adm_reply:"))
async def adm_reply(cb: CallbackQuery, state: FSMContext):
    uid = int(cb.data.split(":")[1])
    await state.set_state(ReplyUser.msg)
    await state.update_data(uid=uid)
    await cb.message.answer(
        f"↩️ <b>Ответ пользователю</b> <code>{uid}</code>\n{D}\n"
        f"Отправьте ответ одним сообщением (текст, фото, файл).\n/cancel для отмены."
    )
    await cb.answer()


@router.message(ReplyUser.msg, not_cmd)
async def do_reply(m: Message, state: FSMContext, bot: Bot):
    uid = (await state.get_data())["uid"]
    lang = await ulang(uid)
    try:
        await bot.send_message(uid, t(lang, "support_reply_header"))
        await m.copy_to(uid)
    except Exception as e:
        return await m.answer(f"❌ Не удалось отправить: {esc(str(e))}\nПопробуйте ещё раз или /cancel")
    await state.clear()
    await m.answer("✅ <b>Ответ отправлен</b>", reply_markup=kb_of([("🚫 Забанить", f"adm_ban:{uid}")], back="adm:home", back_text="⚙️ В админ-панель"))


# ---------------- бан по ID ----------------
async def do_ban(uid: int) -> str:
    if await is_admin(uid):
        return "Нельзя забанить админа."
    await db.ban(uid)
    return f"🚫 Пользователь {uid} забанен."


@router.callback_query(F.data.startswith("adm_ban:"))
async def adm_ban_btn(cb: CallbackQuery):
    await cb.answer(await do_ban(int(cb.data.split(":")[1])), show_alert=True)


@router.callback_query(F.data == "adm:bans")
async def adm_bans(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    banned = await db.list_banned()
    lines = [f"▫️ <code>{b['id']}</code> {esc(b['name'] or '')}" for b in banned]
    text = f"🚫 <b>Бан по ID</b>\n{D}\n" + (
        "Заблокированные пользователи:\n" + "\n".join(lines) if lines else "Список пуст."
    )
    rows = [("➕ Забанить по ID", "adm:baddid")]
    rows += [(f"✅ Разбанить {b['id']}", f"adm:unban:{b['id']}") for b in banned]
    await show(cb, text, kb_of(rows))
    await cb.answer()


@router.callback_query(F.data.startswith("adm:unban:"))
async def adm_unban(cb: CallbackQuery, state: FSMContext):
    await db.unban(int(cb.data.split(":")[2]))
    await adm_bans(cb, state)


@router.callback_query(F.data == "adm:baddid")
async def adm_baddid(cb: CallbackQuery, state: FSMContext):
    await state.set_state(BanUser.uid)
    await show(cb, f"🚫 <b>Бан по ID</b>\n{D}\nОтправьте Telegram ID пользователя (число):", cancel_kb())
    await cb.answer()


@router.message(BanUser.uid, F.text, not_cmd)
async def do_ban_id(m: Message, state: FSMContext):
    raw = m.text.strip()
    if not raw.isdigit():
        return await m.answer("Нужен числовой ID. Попробуйте ещё раз:")
    result = await do_ban(int(raw))
    await state.clear()
    await m.answer(result, reply_markup=kb_of([("🚫 К списку банов", "adm:bans")], back="adm:home", back_text="⚙️ В админ-панель"))


# ---------------- рассылка ----------------
@router.callback_query(F.data == "adm:bcast")
async def adm_bcast(cb: CallbackQuery, state: FSMContext):
    await state.set_state(Broadcast.msg)
    await show(cb, f"📣 <b>Рассылка</b>\n{D}\nОтправьте сообщение, которое получат все пользователи.", cancel_kb())
    await cb.answer()


@router.message(Broadcast.msg, not_cmd)
async def do_bcast(m: Message, state: FSMContext):
    await state.clear()
    ok = fail = 0
    for uid in await db.all_user_ids():
        try:
            await m.copy_to(uid)
            ok += 1
        except Exception:
            fail += 1
        await asyncio.sleep(0.05)
    await m.answer(f"📣 <b>Готово</b>\nДоставлено: {ok}\nНе доставлено: {fail}", reply_markup=menu_kb())


# ---------------- админы ----------------
@router.callback_query(F.data == "adm:admins")
async def adm_admins(cb: CallbackQuery):
    extra = await db.list_admins()
    text = f"👑 <b>Админы</b>\n{D}\nВладельцы (ADMIN_IDS в Railway):\n"
    text += "\n".join(f"▫️ <code>{i}</code>" for i in sorted(OWNER_IDS)) or "—"
    rows = [("➕ Добавить админа", "adm:aadm")]
    rows += [(f"❌ Удалить {i}", f"adm:radm:{i}") for i in extra if i not in OWNER_IDS]
    await show(cb, text, kb_of(rows))
    await cb.answer()


@router.callback_query(F.data.startswith("adm:radm:"))
async def adm_radm(cb: CallbackQuery):
    await db.remove_admin(int(cb.data.split(":")[2]))
    await adm_admins(cb)


@router.callback_query(F.data == "adm:aadm")
async def adm_aadm(cb: CallbackQuery, state: FSMContext):
    await state.set_state(AddAdmin.uid)
    await show(cb, f"👑 <b>Новый админ</b>\n{D}\nОтправьте Telegram ID (число):", cancel_kb())
    await cb.answer()


@router.message(AddAdmin.uid, F.text, not_cmd)
async def do_aadm(m: Message, state: FSMContext):
    if not m.text.strip().isdigit():
        return await m.answer("Нужен числовой ID:")
    await db.add_admin(int(m.text.strip()))
    await state.clear()
    await m.answer("✅ <b>Админ добавлен</b>", reply_markup=menu_kb())


# ---------------- статистика ----------------
@router.callback_query(F.data == "adm:stats")
async def adm_stats(cb: CallbackQuery):
    s = await db.stats()
    text = (
        f"📊 <b>Статистика</b>\n{D}\n"
        f"👥 Пользователей: <b>{s['users']}</b>\n"
        f"✅ Оплаченных заказов: <b>{s['paid']}</b>\n"
        f"⏳ Ждут действия: <b>{s['wait']}</b>\n"
        f"💰 Выручка: ⭐ {s['stars']} + ${s['usd']:g}"
    )
    await show(cb, text, kb_of([]))
    await cb.answer()


# ---------------- обязательная подписка ----------------
async def render_gate(cb: CallbackQuery):
    cid = await db.get_setting("channel_id")
    link = await db.get_setting("channel_link")
    text = (
        f"📢 <b>Обязательная подписка</b>\n{D}\n"
        f"Статус: <b>{'✅ включена' if cid else '❌ выключена'}</b>\n"
        f"Канал: <code>{esc(cid) if cid else '—'}</code>\n"
        f"Ссылка: {esc(link) if link else '—'}\n"
        f"Заявок замечено: <b>{await db.count_join_requests()}</b>\n"
        f"Получили доступ: <b>{await db.count_passes()}</b>\n\n"
        f"<i>Человек подаёт заявку в канал и нажимает в боте «Я подал заявку». Если бот видит заявку "
        f"или человек уже в канале, доступ открывается. Сам бот доступ не выдаёт и заявки не одобряет, "
        f"это делаете вы. Бот должен быть админом канала с правом «Приглашать пользователей».</i>"
    )
    rows = [
        ("✏️ Задать канал", "adm:gateset"),
        ("🔗 Своя ссылка-приглашение", "adm:set:channel_link"),
    ]
    if cid:
        rows.append(("⏹ Отключить проверку", "adm:gateoff"))
    await show(cb, text, kb_of(rows))


@router.callback_query(F.data == "adm:gate")
async def adm_gate(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await render_gate(cb)
    await cb.answer()


@router.callback_query(F.data == "adm:gateoff")
async def adm_gateoff(cb: CallbackQuery):
    await db.set_setting("channel_id", "")
    await render_gate(cb)
    await cb.answer("Проверка отключена")


@router.callback_query(F.data == "adm:gateset")
async def adm_gateset(cb: CallbackQuery, state: FSMContext):
    await state.set_state(SetChannel.chat)
    await show(
        cb,
        f"📢 <b>Канал для подписки</b>\n{D}\n"
        f"1. Добавьте бота в канал админом с правом «Приглашать пользователей».\n"
        f"2. Перешлите сюда любое сообщение из канала или отправьте его ID (<code>-100…</code>) / @username.\n\n"
        f"Бот сам создаст ссылку-приглашение с подачей заявки.",
        cancel_kb(),
    )
    await cb.answer()


@router.message(SetChannel.chat, not_cmd)
async def gate_set_channel(m: Message, state: FSMContext, bot: Bot):
    chat_id = None
    fo = getattr(m, "forward_origin", None)
    if fo is not None and getattr(fo, "chat", None) is not None:
        chat_id = fo.chat.id
    elif m.text:
        raw = m.text.strip()
        if raw.lstrip("-").isdigit():
            chat_id = int(raw)
        elif raw.startswith("@"):
            chat_id = raw
    if chat_id is None:
        return await m.answer("Не понял. Перешлите сообщение из канала или отправьте ID / @username.")
    try:
        chat = await bot.get_chat(chat_id)
        invite = await bot.create_chat_invite_link(chat.id, name="shop-bot", creates_join_request=True)
    except Exception as e:
        return await m.answer(
            f"❌ Не получилось: {esc(str(e))}\n\nПроверьте, что бот добавлен в канал админом "
            f"с правом «Приглашать пользователей», и попробуйте снова."
        )
    await db.set_setting("channel_id", str(chat.id))
    await db.set_setting("channel_link", invite.invite_link)
    await state.clear()
    await m.answer(
        f"✅ <b>Подписка включена</b>\nКанал: {esc(chat.title or str(chat.id))}\n{esc(invite.invite_link)}",
        reply_markup=kb_of([("📢 К настройкам", "adm:gate")], back="adm:home", back_text="⚙️ В админ-панель"),
    )


# ---------------- рефералы (просмотр для админа) ----------------
class RefLookup(StatesGroup):
    uid = State()


TOP_PAGE = 10
REF_PAGE = 20


@router.callback_query(F.data.regexp(r"^adm:refs(:\d+)?$"))
async def adm_refs(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    parts = cb.data.split(":")
    page_req = int(parts[2]) if len(parts) > 2 else 0
    total_refs, buyers = await db.refs_totals()
    n = await db.referrers_count()
    pages = pages_of(n, TOP_PAGE)
    page = min(page_req, pages - 1)
    top = await db.top_referrers(TOP_PAGE, page * TOP_PAGE)
    text = (
        f"🤝 <b>Рефералы</b>\n{D}\n"
        f"👥 Всего приглашённых: <b>{total_refs}</b>\n"
        f"💰 Из них уже купили: <b>{buyers}</b>\n"
        f"🏷 Пригласивших: <b>{n}</b>\n\n"
        + ("Выберите пригласившего, чтобы увидеть его рефералов 👇" if top else "Рефералов пока нет.")
    )
    rows = [("🔎 Найти по ID", "adm:rlookup")]
    rows += [
        (f"{plain_name(r)} · 👥{r['cnt']} · 💰{r['buyers']}", f"adm:rl:{r['id']}:0")
        for r in top
    ]
    kb = InlineKeyboardBuilder()
    for text_, data in rows:
        kb.button(text=text_, callback_data=data)
    nav = 0
    if page > 0:
        kb.button(text="◀️", callback_data=f"adm:refs:{page - 1}")
        nav += 1
    if page < pages - 1:
        kb.button(text="▶️", callback_data=f"adm:refs:{page + 1}")
        nav += 1
    kb.button(text="⬅️ Назад", callback_data="adm:home")
    kb.adjust(*([1] * len(rows)), *([nav] if nav else []), 1)
    await show(cb, text + (f"\n\nСтраница {page + 1}/{pages}" if pages > 1 else ""), kb.as_markup())
    await cb.answer()


async def render_user_refs(ev, uid: int, page_req: int):
    u = await db.get_user(uid)
    total = await db.ref_count(uid)
    title = who(u) if u else f"<code>{uid}</code>"
    head = f"👥 <b>Рефералы пользователя</b> {title} (<code>{uid}</code>)\n{D}\n"
    kb = InlineKeyboardBuilder()
    if total == 0:
        kb.button(text="⬅️ К списку", callback_data="adm:refs")
        return await show(ev, head + "У этого пользователя пока нет рефералов.", kb.as_markup())
    pages = pages_of(total, REF_PAGE)
    page = min(page_req, pages - 1)
    rows = await db.ref_list(uid, REF_PAGE, page * REF_PAGE)
    buyers = await db.ref_buyers(uid)
    text = (
        head + f"Всего: <b>{total}</b> · купили: <b>{buyers}</b>\n"
        f"💰 уже купил  ▫️ без покупок\n\n"
        + "\n".join(ref_line(r) for r in rows)
        + f"\n\nСтраница {page + 1}/{pages}"
    )
    nav = 0
    if page > 0:
        kb.button(text="◀️", callback_data=f"adm:rl:{uid}:{page - 1}")
        nav += 1
    if page < pages - 1:
        kb.button(text="▶️", callback_data=f"adm:rl:{uid}:{page + 1}")
        nav += 1
    kb.button(text="⬅️ К списку", callback_data="adm:refs")
    kb.adjust(*([nav] if nav else []), 1)
    await show(ev, text, kb.as_markup())


@router.callback_query(F.data.regexp(r"^adm:rl:\d+:\d+$"))
async def adm_rl(cb: CallbackQuery):
    _, _, uid, page = cb.data.split(":")
    await render_user_refs(cb, int(uid), int(page))
    await cb.answer()


@router.callback_query(F.data == "adm:rlookup")
async def adm_rlookup(cb: CallbackQuery, state: FSMContext):
    await state.set_state(RefLookup.uid)
    await show(cb, f"🔎 <b>Рефералы по ID</b>\n{D}\nОтправьте Telegram ID пользователя (число):", cancel_kb())
    await cb.answer()


@router.message(RefLookup.uid, F.text, not_cmd)
async def adm_rlookup_got(m: Message, state: FSMContext):
    raw = m.text.strip()
    if not raw.isdigit():
        return await m.answer("Нужен числовой ID. Попробуйте ещё раз:")
    await state.clear()
    await render_user_refs(m, int(raw), 0)


# ---------------- фото экранов ----------------
async def render_photos(cb: CallbackQuery):
    rows = []
    for key, (title, setting) in SCREENS.items():
        has = bool(await db.get_setting(setting))
        rows.append((f"{'✅' if has else '▫️'} {title}", f"adm:ph:{key}"))
    text = (
        f"🖼 <b>Фото экранов</b>\n{D}\n"
        f"К любому разделу бота можно добавить картинку: она показывается над текстом раздела.\n"
        f"✅ фото есть  ▫️ фото нет\n\n"
        f"<i>Фото товаров задаются в карточке самого товара («Товары»).</i>"
    )
    await show(cb, text, kb_of(rows))


async def render_photo_card(cb: CallbackQuery, key: str):
    title, setting = SCREENS[key]
    photo = await db.get_setting(setting)
    rows = [("🖼 Заменить фото" if photo else "🖼 Добавить фото", f"adm:phset:{key}")]
    if photo:
        rows.append(("🗑 Убрать фото", f"adm:phdel:{key}"))
    kb = kb_of(rows, back="adm:photos")
    caption = f"🖼 <b>{title}</b>\n{D}\n" + ("✅ Фото установлено" if photo else "Фото не задано")
    if photo:
        await show_photo(cb, photo, caption, kb)
    else:
        await show(cb, caption, kb)


@router.callback_query(F.data == "adm:photos")
async def adm_photos(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await render_photos(cb)
    await cb.answer()


@router.callback_query(F.data.regexp(r"^adm:ph:\w+$"))
async def adm_ph(cb: CallbackQuery):
    key = cb.data.split(":")[2]
    if key not in SCREENS:
        return await cb.answer()
    await render_photo_card(cb, key)
    await cb.answer()


@router.callback_query(F.data.regexp(r"^adm:phdel:\w+$"))
async def adm_phdel(cb: CallbackQuery):
    key = cb.data.split(":")[2]
    if key not in SCREENS:
        return await cb.answer()
    await db.set_setting(SCREENS[key][1], "")
    await render_photo_card(cb, key)
    await cb.answer("Фото убрано")


@router.callback_query(F.data.regexp(r"^adm:phset:\w+$"))
async def adm_phset(cb: CallbackQuery, state: FSMContext):
    key = cb.data.split(":")[2]
    if key not in SCREENS:
        return await cb.answer()
    await state.set_state(ScreenPhoto.photo)
    await state.update_data(key=key)
    await show(
        cb,
        f"🖼 <b>{SCREENS[key][0]}</b>\n{D}\n"
        f"Отправьте картинку: как обычное фото или файлом (PNG/JPG до 10 МБ).\n\n"
        f"💡 Если текст раздела длиннее 1000 символов, фото придёт отдельным сообщением перед ним.",
        cancel_kb(),
    )
    await cb.answer()


@router.message(ScreenPhoto.photo, F.photo | F.document)
async def adm_phset_got(m: Message, state: FSMContext, bot: Bot):
    fid = await extract_photo_id(m, bot)
    if not fid:
        return await m.answer("Нужна картинка (фото или файл PNG/JPG). Попробуйте ещё раз:")
    key = (await state.get_data())["key"]
    await db.set_setting(SCREENS[key][1], fid)
    await state.clear()
    await m.answer(
        f"✅ <b>Фото сохранено:</b> {SCREENS[key][0]}",
        reply_markup=kb_of([("🖼 К списку экранов", "adm:photos")], back="adm:home", back_text="⚙️ В админ-панель"),
    )


@router.message(ScreenPhoto.photo, not_cmd)
async def adm_phset_bad(m: Message):
    await m.answer("Нужна именно картинка. Отправьте фото или файл PNG/JPG, либо нажмите «Отмена».")
