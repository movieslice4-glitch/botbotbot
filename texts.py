T = {
    "ru": {
        "choose_lang": "🌐 Выберите язык / Choose language",
        "default_greeting": "👋 Добро пожаловать в магазин!\n\nВыберите раздел ниже.",
        "default_support": "🆘 Поддержка\n\nЕсли возникли вопросы, напишите нам.",
        "btn_shop": "🛒 Магазин",
        "btn_profile": "👤 Мой профиль",
        "btn_lang": "🌐 Язык",
        "btn_support": "🆘 Поддержка",
        "btn_back": "⬅️ Назад",
        "btn_home": "🏠 Меню",
        "btn_write": "✉️ Написать в поддержку",
        "shop_title": "🛒 <b>Магазин</b>\n\nВыберите товар:",
        "shop_empty": "🛒 Пока нет доступных товаров.",
        "product_card": "<b>{name}</b>\n\n{desc}\n\nЦена: ⭐ {stars} / 💲 {usd}",
        "choose_pay": "Выберите способ оплаты:",
        "pay_stars": "⭐ Telegram Stars",
        "pay_crypto": "🪙 CryptoBot",
        "pay_ton": "💎 TON (на адрес)",
        "pay_usdt": "💵 USDT (на адрес)",
        "unavailable": "Недоступно",
        "crypto_invoice": "🪙 <b>Заказ #{id}</b>\n\nСумма: <b>${amount}</b>\nНажмите «Оплатить», затем «Проверить оплату».",
        "crypto_err": "Не удалось создать счёт. Попробуйте позже.",
        "btn_pay_link": "💳 Оплатить",
        "btn_check": "🔄 Проверить оплату",
        "btn_paid": "✅ Я оплатил",
        "not_paid_yet": "Оплата пока не найдена.",
        "manual_pay": (
            "💳 <b>Заказ #{id}</b>\n\n"
            "Сумма: <b>${amount}</b> (оплатите эквивалент в {coin} по текущему курсу)\n\n"
            "Адрес{net}:\n<code>{addr}</code>\n\n"
            "После перевода нажмите «Я оплатил» и отправьте хэш транзакции или скриншот."
        ),
        "send_proof": "Отправьте хэш транзакции или скриншот перевода одним сообщением.\n/cancel для отмены.",
        "proof_sent": "✅ Отправлено на проверку. Мы сообщим, когда оплата будет подтверждена.",
        "order_paid": "✅ Заказ #{id} оплачен. Администратор скоро выдаст товар.",
        "order_status": "Статус заказа #{id}: {status}",
        "delivery_header": "📦 Ваш заказ #{id}:",
        "order_rejected": "❌ Оплата заказа #{id} не подтверждена. Если это ошибка, обратитесь в поддержку.",
        "profile": "👤 <b>Профиль</b>\n\nID: <code>{id}</code>\nИмя: {name}\nЯзык: {lang}\nОплаченных заказов: {count}\n\n<b>Последние заказы:</b>\n{orders}",
        "status": {
            "pending": "⏳ ожидает оплаты",
            "review": "🔎 на проверке",
            "paid": "💰 оплачен",
            "delivered": "✅ выдан",
            "rejected": "❌ отклонён",
        },
    },
    "en": {
        "choose_lang": "🌐 Выберите язык / Choose language",
        "default_greeting": "👋 Welcome to the shop!\n\nChoose a section below.",
        "default_support": "🆘 Support\n\nIf you have any questions, contact us.",
        "btn_shop": "🛒 Shop",
        "btn_profile": "👤 My profile",
        "btn_lang": "🌐 Language",
        "btn_support": "🆘 Support",
        "btn_back": "⬅️ Back",
        "btn_home": "🏠 Menu",
        "btn_write": "✉️ Contact support",
        "shop_title": "🛒 <b>Shop</b>\n\nChoose a product:",
        "shop_empty": "🛒 No products available yet.",
        "product_card": "<b>{name}</b>\n\n{desc}\n\nPrice: ⭐ {stars} / 💲 {usd}",
        "choose_pay": "Choose a payment method:",
        "pay_stars": "⭐ Telegram Stars",
        "pay_crypto": "🪙 CryptoBot",
        "pay_ton": "💎 TON (to address)",
        "pay_usdt": "💵 USDT (to address)",
        "unavailable": "Unavailable",
        "crypto_invoice": "🪙 <b>Order #{id}</b>\n\nAmount: <b>${amount}</b>\nPress “Pay”, then “Check payment”.",
        "crypto_err": "Could not create the invoice. Please try later.",
        "btn_pay_link": "💳 Pay",
        "btn_check": "🔄 Check payment",
        "btn_paid": "✅ I have paid",
        "not_paid_yet": "Payment not found yet.",
        "manual_pay": (
            "💳 <b>Order #{id}</b>\n\n"
            "Amount: <b>${amount}</b> (pay the {coin} equivalent at the current rate)\n\n"
            "Address{net}:\n<code>{addr}</code>\n\n"
            "After the transfer press “I have paid” and send the transaction hash or a screenshot."
        ),
        "send_proof": "Send the transaction hash or a screenshot in one message.\n/cancel to abort.",
        "proof_sent": "✅ Sent for review. We will notify you once the payment is confirmed.",
        "order_paid": "✅ Order #{id} is paid. The admin will deliver your item soon.",
        "order_status": "Order #{id} status: {status}",
        "delivery_header": "📦 Your order #{id}:",
        "order_rejected": "❌ Payment for order #{id} was not confirmed. If this is a mistake, contact support.",
        "profile": "👤 <b>Profile</b>\n\nID: <code>{id}</code>\nName: {name}\nLanguage: {lang}\nPaid orders: {count}\n\n<b>Recent orders:</b>\n{orders}",
        "status": {
            "pending": "⏳ awaiting payment",
            "review": "🔎 under review",
            "paid": "💰 paid",
            "delivered": "✅ delivered",
            "rejected": "❌ rejected",
        },
    },
}


def t(lang: str, key: str, **kw):
    val = T.get(lang, T["ru"]).get(key, T["ru"].get(key, key))
    return val.format(**kw) if kw and isinstance(val, str) else val
