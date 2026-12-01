import logging

from aiogram import Bot, F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, LabeledPrice, Message, PreCheckoutQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder

import crypto
import db
from config import CRYPTOBOT_TOKEN
from texts import t
from utils import (
    esc, is_admin, mark_paid, not_cmd, notify_admins, order_card,
    pdesc, pname, show, ulang,
)

router = Router()


class Proof(StatesGroup):
    waiting = State()


# ---------------- клавиатуры ----------------
def lang_kb(back: bool = False):
    kb = InlineKeyboardBuilder()
    kb.button(text="🇷🇺 Русский", callback_data="setlang:ru")
    kb.button(text="🇬🇧 English", callback_data="setlang:en")
    kb.adjust(2)
    return kb.as_markup()


async def main_kb(lang: str, uid: int):
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "btn_shop"), callback_data="menu:shop")
    kb.button(text=t(lang, "btn_profile"), callback_data="menu:profile")
    kb.button(text=t(lang, "btn_lang"), callback_data="menu:lang")
    kb.button(text=t(lang, "btn_support"), callback_data="menu:support")
    if await is_admin(uid):
        kb.button(text="⚙️ Админ-панель", callback_data="adm:home")
    kb.adjust(1, 2, 1, 1)
    return kb.as_markup()


def back_kb(lang: str, to: str = "menu:home"):
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "btn_back"), callback_data=to)
    return kb.as_markup()


async def send_home(ev, lang: str):
    text = await db.get_setting(f"greeting_{lang}") or t(lang, "default_greeting")
    kb = await main_kb(lang, ev.from_user.id)
    # текст приветствия отправляется без разметки, чтобы админ мог писать что угодно
    await show(ev, text, kb, parse_mode=None)


# ---------------- /start и меню ----------------
@router.message(CommandStart())
async def start(m: Message, state: FSMContext):
    await state.clear()
    existing = await db.get_user(m.from_user.id)
    await db.upsert_user(m.from_user)
    if not existing:
        await m.answer(t("ru", "choose_lang"), reply_markup=lang_kb(), parse_mode=None)
        return
    await send_home(m, existing["lang"])


@router.callback_query(F.data == "menu:home")
async def cb_home(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await send_home(cb, await ulang(cb.from_user.id))
    await cb.answer()


@router.callback_query(F.data == "menu:lang")
async def cb_lang(cb: CallbackQuery):
    await show(cb, t("ru", "choose_lang"), lang_kb(), parse_mode=None)
    await cb.answer()


@router.callback_query(F.data.startswith("setlang:"))
async def cb_setlang(cb: CallbackQuery):
    lang = cb.data.split(":")[1]
    if lang not in ("ru", "en"):
        return await cb.answer()
    await db.upsert_user(cb.from_user)
    await db.set_lang(cb.from_user.id, lang)
    await send_home(cb, lang)
    await cb.answer()


@router.callback_query(F.data == "menu:support")
async def cb_support(cb: CallbackQuery):
    lang = await ulang(cb.from_user.id)
    text = await db.get_setting(f"support_{lang}") or t(lang, "default_support")
    username = (await db.get_setting("support_username")).lstrip("@").strip()
    kb = InlineKeyboardBuilder()
    if username:
        kb.button(text=t(lang, "btn_write"), url=f"https://t.me/{username}")
    kb.button(text=t(lang, "btn_back"), callback_data="menu:home")
    kb.adjust(1)
    await show(cb, text, kb.as_markup(), parse_mode=None)
    await cb.answer()


@router.callback_query(F.data == "menu:profile")
async def cb_profile(cb: CallbackQuery):
    uid = cb.from_user.id
    lang = await ulang(uid)
    await db.upsert_user(cb.from_user)
    u = await db.get_user(uid)
    orders = await db.user_orders(uid, 5)
    lines = [
        f"#{o['id']} · {esc(o.get('name_' + lang) or o.get('name_ru') or '?')} · "
        f"{t(lang, 'status').get(o['status'], o['status'])}"
        for o in orders
    ]
    text = t(
        lang, "profile",
        id=uid, name=esc(u["name"] or ""), lang="Русский" if lang == "ru" else "English",
        count=await db.user_paid_count(uid), orders="\n".join(lines) or "—",
    )
    await show(cb, text, back_kb(lang))
    await cb.answer()


# ---------------- магазин ----------------
@router.callback_query(F.data == "menu:shop")
async def cb_shop(cb: CallbackQuery):
    lang = await ulang(cb.from_user.id)
    products = await db.list_products(True)
    kb = InlineKeyboardBuilder()
    for p in products:
        kb.button(
            text=f"{pname(p, lang)} — ⭐{p['price_stars']} / ${p['price_usd']:g}",
            callback_data=f"prod:{p['id']}",
        )
    kb.button(text=t(lang, "btn_back"), callback_data="menu:home")
    kb.adjust(1)
    await show(cb, t(lang, "shop_title" if products else "shop_empty"), kb.as_markup())
    await cb.answer()


@router.callback_query(F.data.startswith("prod:"))
async def cb_product(cb: CallbackQuery):
    lang = await ulang(cb.from_user.id)
    p = await db.get_product(int(cb.data.split(":")[1]))
    if not p or not p["active"]:
        return await cb.answer(t(lang, "unavailable"), show_alert=True)
    text = t(
        lang, "product_card",
        name=esc(pname(p, lang)), desc=esc(pdesc(p, lang)),
        stars=p["price_stars"], usd=f"{p['price_usd']:g}",
    ) + "\n\n" + t(lang, "choose_pay")
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "pay_stars"), callback_data=f"buy:{p['id']}:stars")
    if CRYPTOBOT_TOKEN:
        kb.button(text=t(lang, "pay_crypto"), callback_data=f"buy:{p['id']}:crypto")
    if await db.get_setting("wallet_ton"):
        kb.button(text=t(lang, "pay_ton"), callback_data=f"buy:{p['id']}:ton")
    if await db.get_setting("wallet_usdt"):
        kb.button(text=t(lang, "pay_usdt"), callback_data=f"buy:{p['id']}:usdt")
    kb.button(text=t(lang, "btn_back"), callback_data="menu:shop")
    kb.adjust(1)
    await show(cb, text, kb.as_markup())
    await cb.answer()


# ---------------- оплата ----------------
@router.callback_query(F.data.startswith("buy:"))
async def cb_buy(cb: CallbackQuery, bot: Bot):
    _, pid, method = cb.data.split(":")
    uid = cb.from_user.id
    lang = await ulang(uid)
    p = await db.get_product(int(pid))
    if not p or not p["active"]:
        return await cb.answer(t(lang, "unavailable"), show_alert=True)
    await db.upsert_user(cb.from_user)
    name = pname(p, lang) or "Product"
    back = f"prod:{p['id']}"

    if method == "stars":
        oid = await db.create_order(uid, p["id"], "stars", p["price_stars"])
        await bot.send_invoice(
            chat_id=uid,
            title=name[:32],
            description=(pdesc(p, lang) or name)[:255],
            payload=f"order:{oid}",
            currency="XTR",
            prices=[LabeledPrice(label=name[:32], amount=p["price_stars"])],
        )
        return await cb.answer()

    if method == "crypto":
        if not CRYPTOBOT_TOKEN:
            return await cb.answer(t(lang, "unavailable"), show_alert=True)
        oid = await db.create_order(uid, p["id"], "crypto", f"{p['price_usd']:g}")
        try:
            inv = await crypto.create_invoice(p["price_usd"], name, f"order:{oid}")
        except Exception:
            logging.exception("CryptoBot createInvoice failed")
            await db.update_order(oid, status="rejected")
            return await cb.answer(t(lang, "crypto_err"), show_alert=True)
        await db.update_order(oid, invoice_id=str(inv["invoice_id"]))
        kb = InlineKeyboardBuilder()
        kb.button(text=t(lang, "btn_pay_link"), url=inv.get("bot_invoice_url") or inv["pay_url"])
        kb.button(text=t(lang, "btn_check"), callback_data=f"chk:{oid}")
        kb.button(text=t(lang, "btn_back"), callback_data=back)
        kb.adjust(1)
        await show(cb, t(lang, "crypto_invoice", id=oid, amount=f"{p['price_usd']:g}"), kb.as_markup())
        return await cb.answer()

    if method in ("ton", "usdt"):
        addr = await db.get_setting(f"wallet_{method}")
        if not addr:
            return await cb.answer(t(lang, "unavailable"), show_alert=True)
        net = ""
        if method == "usdt":
            n = await db.get_setting("usdt_network")
            net = f" ({esc(n)})" if n else ""
        oid = await db.create_order(uid, p["id"], method, f"{p['price_usd']:g}")
        kb = InlineKeyboardBuilder()
        kb.button(text=t(lang, "btn_paid"), callback_data=f"paid:{oid}")
        kb.button(text=t(lang, "btn_back"), callback_data=back)
        kb.adjust(1)
        text = t(
            lang, "manual_pay", id=oid, amount=f"{p['price_usd']:g}",
            coin=method.upper(), net=net, addr=esc(addr),
        )
        await show(cb, text, kb.as_markup())
        return await cb.answer()

    await cb.answer()


@router.callback_query(F.data.startswith("chk:"))
async def cb_check(cb: CallbackQuery, bot: Bot):
    lang = await ulang(cb.from_user.id)
    o = await db.get_order(int(cb.data.split(":")[1]))
    if not o or o["user_id"] != cb.from_user.id:
        return await cb.answer()
    if o["status"] != "pending":
        st = t(lang, "status").get(o["status"], o["status"])
        return await cb.answer(t(lang, "order_status", id=o["id"], status=st), show_alert=True)
    try:
        inv = await crypto.get_invoice(o["invoice_id"])
    except Exception:
        logging.exception("CryptoBot getInvoices failed")
        inv = None
    if inv and inv.get("status") == "paid":
        await mark_paid(bot, o["id"])
        await cb.answer("✅")
    else:
        await cb.answer(t(lang, "not_paid_yet"), show_alert=True)


@router.callback_query(F.data.startswith("paid:"))
async def cb_paid(cb: CallbackQuery, state: FSMContext):
    lang = await ulang(cb.from_user.id)
    o = await db.get_order(int(cb.data.split(":")[1]))
    if not o or o["user_id"] != cb.from_user.id or o["status"] != "pending":
        return await cb.answer()
    await state.set_state(Proof.waiting)
    await state.update_data(oid=o["id"])
    await cb.message.answer(t(lang, "send_proof"), parse_mode=None)
    await cb.answer()


@router.message(Proof.waiting, not_cmd)
async def got_proof(m: Message, state: FSMContext, bot: Bot):
    lang = await ulang(m.from_user.id)
    oid = (await state.get_data()).get("oid")
    await state.clear()
    o = await db.get_order(oid) if oid else None
    if not o or o["status"] != "pending":
        return
    await db.update_order(oid, status="review")
    text, kb = await order_card(oid)
    from utils import admin_ids
    for aid in await admin_ids():
        try:
            await bot.send_message(aid, "🔎 Проверьте перевод!\n\n" + text, reply_markup=kb)
            await m.copy_to(aid)
        except Exception:
            pass
    await m.answer(t(lang, "proof_sent"))


# ---------------- Telegram Stars ----------------
@router.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery):
    ok = False
    try:
        o = await db.get_order(int(q.invoice_payload.split(":")[1]))
        ok = bool(o and o["status"] == "pending" and o["user_id"] == q.from_user.id)
    except Exception:
        pass
    await q.answer(ok=ok, error_message=None if ok else "Order is not available")


@router.message(F.successful_payment)
async def stars_paid(m: Message, bot: Bot):
    sp = m.successful_payment
    oid = int(sp.invoice_payload.split(":")[1])
    await db.update_order(oid, charge_id=sp.telegram_payment_charge_id)
    await mark_paid(bot, oid)
