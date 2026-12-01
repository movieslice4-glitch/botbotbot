import asyncio

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

import db
from config import OWNER_IDS
from texts import t
from utils import (
    IsAdmin, admin_ids, esc, mark_paid, not_cmd, order_card, show, ulang,
)

router = Router()
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())

SETTINGS = {
    "greeting_ru": "Приветствие (RU), показывается при /start",
    "greeting_en": "Приветствие (EN), показывается при /start",
    "support_ru": "Текст раздела «Поддержка» (RU)",
    "support_en": "Текст раздела «Поддержка» (EN)",
    "support_username": "Username поддержки (например @myshop_support)",
    "wallet_ton": "TON-адрес для оплаты",
    "wallet_usdt": "USDT-адрес для оплаты",
    "usdt_network": "Сеть USDT (например TRC20, TON, ERC20)",
}


class AddProduct(StatesGroup):
    name_ru = State()
    name_en = State()
    desc_ru = State()
    desc_en = State()
    stars = State()
    usd = State()


class EditSetting(StatesGroup):
    value = State()


class Deliver(StatesGroup):
    msg = State()


class Broadcast(StatesGroup):
    msg = State()


class AddAdmin(StatesGroup):
    uid = State()


def kb_of(rows, back="adm:home"):
    kb = InlineKeyboardBuilder()
    for text, data in rows:
        kb.button(text=text, callback_data=data)
    if back:
        kb.button(text="⬅️ Назад", callback_data=back)
    kb.adjust(1)
    return kb.as_markup()


def cancel_kb():
    return kb_of([], back="adm:home")


# ---------------- главное меню ----------------
MENU = [
    ("📦 Товары", "adm:products"),
    ("🧾 Заказы", "adm:orders"),
    ("👋 Приветствие", "adm:greet"),
    ("🆘 Поддержка", "adm:support"),
    ("💼 Кошельки", "adm:wallets"),
    ("📣 Рассылка", "adm:bcast"),
    ("👑 Админы", "adm:admins"),
    ("📊 Статистика", "adm:stats"),
]


@router.message(Command("admin"))
async def admin_cmd(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("⚙️ <b>Админ-панель</b>", reply_markup=kb_of(MENU, back=None))


@router.callback_query(F.data == "adm:home")
async def adm_home(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await show(cb, "⚙️ <b>Админ-панель</b>", kb_of(MENU, back=None))
    await cb.answer()


# ---------------- настройки текстов и кошельков ----------------
SECTIONS = {
    "greet": ("👋 Приветствие при /start", ["greeting_ru", "greeting_en"]),
    "support": ("🆘 Поддержка", ["support_ru", "support_en", "support_username"]),
    "wallets": ("💼 Кошельки для крипты", ["wallet_ton", "wallet_usdt", "usdt_network"]),
}


@router.callback_query(F.data.regexp(r"^adm:(greet|support|wallets)$"))
async def adm_section(cb: CallbackQuery):
    key = cb.data.split(":")[1]
    title, keys = SECTIONS[key]
    lines = []
    for k in keys:
        v = await db.get_setting(k)
        lines.append(f"<b>{esc(SETTINGS[k])}</b>\n{esc(v) if v else '— не задано —'}")
    rows = [(f"✏️ {SETTINGS[k][:40]}", f"adm:set:{k}") for k in keys]
    await show(cb, f"<b>{title}</b>\n\n" + "\n\n".join(lines), kb_of(rows))
    await cb.answer()


@router.callback_query(F.data.startswith("adm:set:"))
async def adm_set(cb: CallbackQuery, state: FSMContext):
    key = cb.data.split(":")[2]
    if key not in SETTINGS:
        return await cb.answer()
    await state.set_state(EditSetting.value)
    await state.update_data(key=key)
    await show(
        cb,
        f"✏️ <b>{esc(SETTINGS[key])}</b>\n\nОтправьте новое значение одним сообщением.\n"
        f"Отправьте <code>-</code>, чтобы очистить.",
        cancel_kb(),
    )
    await cb.answer()


@router.message(EditSetting.value, F.text, not_cmd)
async def adm_set_value(m: Message, state: FSMContext):
    key = (await state.get_data())["key"]
    value = "" if m.text.strip() == "-" else m.text
    await db.set_setting(key, value)
    await state.clear()
    await m.answer("✅ Сохранено", reply_markup=kb_of(MENU, back=None))


# ---------------- товары ----------------
@router.callback_query(F.data == "adm:products")
async def adm_products(cb: CallbackQuery):
    products = await db.list_products(False)
    rows = [
        (f"{'✅' if p['active'] else '🚫'} #{p['id']} {p['name_ru']}", f"adm:p:{p['id']}")
        for p in products
    ]
    rows.append(("➕ Добавить товар", "adm:padd"))
    await show(cb, "📦 <b>Товары</b>", kb_of(rows))
    await cb.answer()


@router.callback_query(F.data.regexp(r"^adm:p:\d+$"))
async def adm_product(cb: CallbackQuery):
    p = await db.get_product(int(cb.data.split(":")[2]))
    if not p:
        return await cb.answer()
    text = (
        f"📦 <b>#{p['id']}</b> {'(виден)' if p['active'] else '(скрыт)'}\n\n"
        f"RU: {esc(p['name_ru'])}\n{esc(p['desc_ru'] or '')}\n\n"
        f"EN: {esc(p['name_en'])}\n{esc(p['desc_en'] or '')}\n\n"
        f"Цена: ⭐ {p['price_stars']} / ${p['price_usd']:g}"
    )
    rows = [("🚫 Скрыть" if p["active"] else "✅ Показать", f"adm:ptog:{p['id']}")]
    await show(cb, text, kb_of(rows, back="adm:products"))
    await cb.answer()


@router.callback_query(F.data.startswith("adm:ptog:"))
async def adm_ptog(cb: CallbackQuery):
    pid = int(cb.data.split(":")[2])
    await db.toggle_product(pid)
    cb.data = f"adm:p:{pid}"
    await adm_product(cb)


@router.callback_query(F.data == "adm:padd")
async def adm_padd(cb: CallbackQuery, state: FSMContext):
    await state.set_state(AddProduct.name_ru)
    await show(cb, "➕ Новый товар\n\nНазвание (RU):", cancel_kb())
    await cb.answer()


@router.message(AddProduct.name_ru, F.text, not_cmd)
async def p_name_ru(m: Message, state: FSMContext):
    await state.update_data(name_ru=m.text)
    await state.set_state(AddProduct.name_en)
    await m.answer("Название (EN):", reply_markup=cancel_kb())


@router.message(AddProduct.name_en, F.text, not_cmd)
async def p_name_en(m: Message, state: FSMContext):
    await state.update_data(name_en=m.text)
    await state.set_state(AddProduct.desc_ru)
    await m.answer("Описание (RU):", reply_markup=cancel_kb())


@router.message(AddProduct.desc_ru, F.text, not_cmd)
async def p_desc_ru(m: Message, state: FSMContext):
    await state.update_data(desc_ru=m.text)
    await state.set_state(AddProduct.desc_en)
    await m.answer("Описание (EN):", reply_markup=cancel_kb())


@router.message(AddProduct.desc_en, F.text, not_cmd)
async def p_desc_en(m: Message, state: FSMContext):
    await state.update_data(desc_en=m.text)
    await state.set_state(AddProduct.stars)
    await m.answer("Цена в звёздах ⭐ (целое число):", reply_markup=cancel_kb())


@router.message(AddProduct.stars, F.text, not_cmd)
async def p_stars(m: Message, state: FSMContext):
    if not m.text.strip().isdigit() or int(m.text) <= 0:
        return await m.answer("Введите целое число больше 0:")
    await state.update_data(stars=int(m.text))
    await state.set_state(AddProduct.usd)
    await m.answer("Цена в долларах $ (для крипты, например 4.99):", reply_markup=cancel_kb())


@router.message(AddProduct.usd, F.text, not_cmd)
async def p_usd(m: Message, state: FSMContext):
    try:
        usd = float(m.text.replace(",", "."))
        assert usd > 0
    except Exception:
        return await m.answer("Введите число больше 0, например 4.99:")
    d = await state.get_data()
    await state.clear()
    pid = await db.add_product(
        d["name_ru"], d["name_en"], d["desc_ru"], d["desc_en"], d["stars"], usd
    )
    await m.answer(f"✅ Товар #{pid} добавлен", reply_markup=kb_of(MENU, back=None))


# ---------------- заказы и выдача ----------------
@router.callback_query(F.data == "adm:orders")
async def adm_orders(cb: CallbackQuery):
    orders = await db.orders_by_status(["paid", "review"])
    rows = [
        (f"{'📦' if o['status'] == 'paid' else '🔎'} #{o['id']} · {o['name_ru']}", f"adm:o:{o['id']}")
        for o in orders
    ]
    title = "🧾 <b>Заказы, требующие действия</b>" if rows else "🧾 Нет заказов, ожидающих действия."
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
        f"📦 Заказ #{oid}: отправьте одним сообщением то, что нужно выдать покупателю "
        f"(текст, файл, фото). Оно будет переслано как есть.\n/cancel для отмены."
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
        return await m.answer(f"❌ Не удалось отправить покупателю: {e}\nПопробуйте ещё раз или /cancel")
    await db.update_order(oid, status="delivered")
    await state.clear()
    await m.answer(f"✅ Заказ #{oid} выдан", reply_markup=kb_of(MENU, back=None))


# ---------------- рассылка ----------------
@router.callback_query(F.data == "adm:bcast")
async def adm_bcast(cb: CallbackQuery, state: FSMContext):
    await state.set_state(Broadcast.msg)
    await show(cb, "📣 Отправьте сообщение для рассылки всем пользователям.", cancel_kb())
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
    await m.answer(f"📣 Готово. Доставлено: {ok}, не доставлено: {fail}", reply_markup=kb_of(MENU, back=None))


# ---------------- админы ----------------
@router.callback_query(F.data == "adm:admins")
async def adm_admins(cb: CallbackQuery):
    extra = await db.list_admins()
    text = "👑 <b>Админы</b>\n\nВладельцы (из переменной ADMIN_IDS в Railway):\n"
    text += "\n".join(f"• <code>{i}</code>" for i in sorted(OWNER_IDS)) or "—"
    rows = [(f"❌ Удалить {i}", f"adm:radm:{i}") for i in extra if i not in OWNER_IDS]
    rows.append(("➕ Добавить админа", "adm:aadm"))
    await show(cb, text, kb_of(rows))
    await cb.answer()


@router.callback_query(F.data.startswith("adm:radm:"))
async def adm_radm(cb: CallbackQuery):
    await db.remove_admin(int(cb.data.split(":")[2]))
    await adm_admins(cb)


@router.callback_query(F.data == "adm:aadm")
async def adm_aadm(cb: CallbackQuery, state: FSMContext):
    await state.set_state(AddAdmin.uid)
    await show(cb, "Отправьте Telegram ID нового админа (число):", cancel_kb())
    await cb.answer()


@router.message(AddAdmin.uid, F.text, not_cmd)
async def do_aadm(m: Message, state: FSMContext):
    if not m.text.strip().isdigit():
        return await m.answer("Нужен числовой ID:")
    await db.add_admin(int(m.text.strip()))
    await state.clear()
    await m.answer("✅ Админ добавлен", reply_markup=kb_of(MENU, back=None))


# ---------------- статистика ----------------
@router.callback_query(F.data == "adm:stats")
async def adm_stats(cb: CallbackQuery):
    s = await db.stats()
    text = (
        "📊 <b>Статистика</b>\n\n"
        f"Пользователей: {s['users']}\n"
        f"Оплаченных заказов: {s['paid']}\n"
        f"Ждут действия: {s['wait']}\n"
        f"Выручка: ⭐ {s['stars']} + ${s['usd']:g}"
    )
    await show(cb, text, kb_of([]))
    await cb.answer()
