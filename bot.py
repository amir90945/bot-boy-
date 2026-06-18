"""
VordexFX PRO Bot — کاملاً دکمه‌ای
همه عملیات ادمین و کاربر از طریق Inline Keyboard انجام می‌شه
"""

import asyncio
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, ConversationHandler, ContextTypes, filters
)
from config import BOT_TOKEN, ADMIN_IDS, PUBLIC_CHANNEL_ID, PRIVATE_CHANNEL_ID
from modules.vip import set_vip, is_vip
from modules.vip_subscription import vip_scheduler

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ─── CONVERSATION STATES ──────────────────────────────────────────────────────
(
    # ادمین — سیگنال
    SIG_SYMBOL, SIG_ENTRY, SIG_TP, SIG_SL, SIG_RISK, SIG_TARGET,
    # ادمین — VIP settings
    VIP_FIELD,
    # ادمین — کد تخفیف
    DISC_PCT,
    # ادمین — ارسال کد به کاربر
    DISC_SEND_UID, DISC_SEND_PCT,
    # ادمین — درس
    LESSON_INPUT,
    # ادمین — مسابقه
    CONTEST_SYMBOL, CONTEST_PRICE_MEDIA, CONTEST_DUR,
    CONTEST_END_PRICE,
    CHART_START_INPUT,
    CHART_END_ANSWER,
    CANDLE_END_PRICE,
    # ادمین — مأموریت
    MISSION_INPUT,
    # ادمین — تمدید VIP
    VIP_EXT_UID, VIP_EXT_DAYS,
    # کاربر — خرید VIP
    BUY_COUPON, BUY_RECEIPT,
    # کاربر — ماشین‌حساب ریسک
    CALC_SYMBOL, CALC_BALANCE, CALC_RISK, CALC_ENTRY, CALC_SL,
    # کاربر — مسابقه
    GUESS_PRICE,
    CHART_GUESS,
    CANDLE_GUESS,
) = range(31)

# ─── HELPERS ─────────────────────────────────────────────────────────────────
def is_admin(uid): return int(uid) in ADMIN_IDS

def back_btn(cb): return [[InlineKeyboardButton("🔙 بازگشت", callback_data=cb)]]

async def edit(q, text, kb=None):
    markup = InlineKeyboardMarkup(kb) if kb else None
    try:
        await q.edit_message_text(text, reply_markup=markup, parse_mode="HTML")
    except Exception:
        pass

async def send(update, text, kb=None):
    markup = InlineKeyboardMarkup(kb) if kb else None
    await update.effective_message.reply_text(text, reply_markup=markup, parse_mode="HTML")


def contest_duration_kb():
    return [
        [InlineKeyboardButton("1 ساعت", callback_data="cdur_60"),
         InlineKeyboardButton("6 ساعت", callback_data="cdur_360"),
         InlineKeyboardButton("24 ساعت", callback_data="cdur_1440")],
        [InlineKeyboardButton("⏭ بدون عکس", callback_data="contest_price_media_skip")],
        back_btn("a_contest")[0],
    ]


async def ask_price_contest_duration(update_or_q, ctx: ContextTypes.DEFAULT_TYPE):
    text = "⏱ مدت مسابقه را انتخاب کن:"
    kb = contest_duration_kb()
    if hasattr(update_or_q, 'edit_message_text'):
        await edit(update_or_q, text, kb)
    else:
        await send(update_or_q, text, kb)
    return CONTEST_DUR

# ─── DB ───────────────────────────────────────────────────────────────────────
from core.db import load_db, save_db

# ═════════════════════════════════════════════════════════════════════════════
# KEYBOARDS
# ═════════════════════════════════════════════════════════════════════════════
def main_menu_kb(is_admin_user=False):
    kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
        [InlineKeyboardButton("💎 خرید اشتراک VIP", callback_data="u_vip"),
         InlineKeyboardButton("📚 آموزش", callback_data="u_edu")],
        [InlineKeyboardButton("🧮 ماشین‌حساب ریسک", callback_data="u_calc"),
         InlineKeyboardButton("💹 قیمت لحظه‌ای", callback_data="u_price")],
        [InlineKeyboardButton("🏆 امتیاز و لیگ من", callback_data="u_score"),
         InlineKeyboardButton("🎯 مسابقه‌ها", callback_data="u_contests")],
        [InlineKeyboardButton("👥 لینک معرف", callback_data="u_referral"),
         InlineKeyboardButton("🎁 فروشگاه جوایز", callback_data="u_rewards")],
        [InlineKeyboardButton("🎫 پشتیبانی", callback_data="u_support"),
         InlineKeyboardButton("❓ سوالات متداول", callback_data="u_faq")],
    ]
    if is_admin_user:
        kb.append([InlineKeyboardButton("🛠 پنل ادمین", callback_data="admin_home")])
    return kb

def admin_home_kb():
    return [
        [InlineKeyboardButton("📡 ارسال سیگنال", callback_data="a_signal"),
         InlineKeyboardButton("📥 پرداخت‌های معلق", callback_data="a_pending")],
        [InlineKeyboardButton("💳 تنظیمات VIP", callback_data="a_vip_settings"),
         InlineKeyboardButton("🎟 مدیریت تخفیف", callback_data="a_disc")],
        [InlineKeyboardButton("📚 مدیریت آموزش", callback_data="a_edu"),
         InlineKeyboardButton("🎯 مسابقه‌ها", callback_data="a_contest")],
        [InlineKeyboardButton("🎯 مأموریت‌ها", callback_data="a_missions"),
         InlineKeyboardButton("👑 تمدید VIP", callback_data="a_vip_ext")],
        [InlineKeyboardButton("📊 داشبورد", callback_data="a_dashboard"),
         InlineKeyboardButton("📜 لاگ ادمین", callback_data="a_logs")],
        [InlineKeyboardButton("🏆 لیدربورد", callback_data="a_leaderboard")],
        [InlineKeyboardButton("🔙 منوی اصلی", callback_data="home")],
    ]

# ═════════════════════════════════════════════════════════════════════════════
# START / HOME
# ═════════════════════════════════════════════════════════════════════════════
async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    # referral check
    if ctx.args:
        code = ctx.args[0]
        db = load_db()
        for ref_uid, data in db.get("user_referrals", {}).items():
            if data.get("code") == code and str(uid) not in data.get("invited", []):
                data.setdefault("invited", []).append(str(uid))
                data["points"] = (len(data["invited"]) // 5) * 2
                save_db(db)
                break

    kb = main_menu_kb(is_admin(uid))
    await send(update, "🏠 <b>خوش اومدی به VordexFX PRO</b>\nیه گزینه انتخاب کن:", kb)

async def home_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    uid = q.from_user.id
    kb = main_menu_kb(is_admin(uid))
    await edit(q, "🏠 <b>منوی اصلی</b>", kb)
    return ConversationHandler.END

# ═════════════════════════════════════════════════════════════════════════════
# USER — VIP BUY FLOW
# ═════════════════════════════════════════════════════════════════════════════
async def u_vip(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    db = load_db()
    s = db.get("vip_settings", {})
    price = s.get("price", "—")
    card = s.get("card_number", "—")
    owner = s.get("owner_name", "—")
    kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
        [InlineKeyboardButton("✅ دارم کوپن تخفیف", callback_data="buy_has_coupon"),
         InlineKeyboardButton("❌ کوپن ندارم", callback_data="buy_no_coupon")],
        back_btn("home")[0],
    ]
    await edit(q,
        f"💎 <b>اشتراک VIP</b>\n\n"
        f"💰 قیمت: <b>{price:,} تومان</b>\n"
        f"💳 شماره کارت: <code>{card}</code>\n"
        f"👤 به نام: <b>{owner}</b>\n\n"
        f"پس از واریز، فیش رو ارسال کن.",
        kb)

async def buy_has_coupon(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    await edit(q, "🎟 کد کوپن خودت رو تایپ کن:", back_btn("u_vip"))
    return BUY_COUPON

async def buy_no_coupon(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    ctx.user_data["coupon"] = None
    await edit(q, "📸 عکس فیش واریزی رو ارسال کن:", back_btn("u_vip"))
    return BUY_RECEIPT

async def buy_coupon_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data["coupon"] = update.message.text.strip()
    await send(update, "📸 حالا عکس فیش واریزی رو ارسال کن:")
    return BUY_RECEIPT

async def buy_receipt(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    import uuid
    from datetime import datetime
    user = update.effective_user
    db = load_db()
    coupon_code = ctx.user_data.get("coupon")
    price = db.get("vip_settings", {}).get("price", 0)
    discount_obj = None
    if coupon_code:
        for pool in db.get("discount_pools", {}).values():
            for c in pool:
                if c.get("code") == coupon_code and not c.get("used"):
                    discount_obj = c
                    break
            if discount_obj:
                break
    final_price = price
    if discount_obj:
        final_price = int(price - price * discount_obj["percent"] / 100)
        discount_obj["used"] = True

    order = {
        "order_id": str(uuid.uuid4())[:8],
        "user_id": user.id,
        "username": user.username or "",
        "price": final_price,
        "status": "pending",
        "coupon": coupon_code,
        "created_at": datetime.utcnow().isoformat(),
    }
    db.setdefault("vip_orders", []).append(order)
    save_db(db)

    for admin_id in ADMIN_IDS:
        try:
            if update.message.photo:
                await ctx.bot.forward_message(admin_id, user.id, update.message.message_id)
            text_to_admin = (
                f"💳 <b>سفارش جدید VIP</b>\n"
                f"👤 کاربر: @{user.username or 'بدون_یوزرنیم'} (<code>{user.id}</code>)\n"
                f"💰 مبلغ: <b>{final_price:,}</b>\n"
                f"🎟 کوپن: {coupon_code or '—'}\n"
                f"🆔 شناسه: <code>{order['order_id']}</code>"
            )
            kb_admin = [[
                InlineKeyboardButton("✅ تأیید", callback_data=f"ap_{order['order_id']}"),
                InlineKeyboardButton("❌ رد", callback_data=f"re_{order['order_id']}"),
            ]]
            await ctx.bot.send_message(
                chat_id=admin_id,
                text=text_to_admin,
                reply_markup=InlineKeyboardMarkup(kb_admin),
                parse_mode="HTML",
            )
        except Exception:
            pass

    await send(update, "✅ سفارشت ثبت شد! ادمین بررسی می‌کنه و بهت خبر می‌ده.", main_menu_kb(is_admin(user.id)))
    return ConversationHandler.END

# ═════════════════════════════════════════════════════════════════════════════
# USER — RISK CALCULATOR FLOW
# ═════════════════════════════════════════════════════════════════════════════
SYMBOLS_LIST = ["XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "XAGUSD", "US100", "BTCUSD"]

async def u_calc(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
    ] + [[InlineKeyboardButton(s, callback_data=f"calc_sym_{s}")] for s in SYMBOLS_LIST]
    kb += back_btn("home")
    await edit(q, "🧮 <b>ماشین‌حساب ریسک</b>\nنماد رو انتخاب کن:", kb)
    return CALC_SYMBOL

async def calc_sym(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    ctx.user_data["calc_symbol"] = q.data.replace("calc_sym_", "")
    await edit(q, f"💰 موجودی حسابت (به دلار) رو وارد کن:\nمثال: <code>1000</code>",
               back_btn("u_calc"))
    return CALC_BALANCE

async def calc_balance(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    try:
        ctx.user_data["calc_balance"] = float(update.message.text.strip())
        kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
            [InlineKeyboardButton("0.5%", callback_data="calc_risk_0.5"),
             InlineKeyboardButton("1%", callback_data="calc_risk_1"),
             InlineKeyboardButton("1.5%", callback_data="calc_risk_1.5"),
             InlineKeyboardButton("2%", callback_data="calc_risk_2")],
            [InlineKeyboardButton("2.5%", callback_data="calc_risk_2.5"),
             InlineKeyboardButton("3%", callback_data="calc_risk_3"),
             InlineKeyboardButton("5%", callback_data="calc_risk_5"),
             InlineKeyboardButton("✏️ دستی وارد کن", callback_data="calc_risk_manual")],
        ]
        await send(update, "📉 درصد ریسک رو انتخاب کن:", kb)
        return CALC_RISK
    except ValueError:
        await send(update, "❌ عدد معتبر وارد کن:")
        return CALC_BALANCE

async def calc_risk_btn(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    val = q.data.replace("calc_risk_", "")
    if val == "manual":
        await edit(q, "📉 درصد ریسک رو تایپ کن (مثال: 1.5):", back_btn("u_calc"))
        return CALC_RISK
    ctx.user_data["calc_risk"] = float(val)
    await edit(q, "📍 قیمت ورود (Entry) رو وارد کن:", back_btn("u_calc"))
    return CALC_ENTRY

async def calc_risk_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    try:
        ctx.user_data["calc_risk"] = float(update.message.text.strip())
        await send(update, "📍 قیمت ورود (Entry) رو وارد کن:")
        return CALC_ENTRY
    except ValueError:
        await send(update, "❌ عدد معتبر وارد کن:")
        return CALC_RISK

async def calc_entry(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    try:
        ctx.user_data["calc_entry"] = float(update.message.text.strip())
        await send(update, "🛑 قیمت حد ضرر (SL) رو وارد کن:")
        return CALC_SL
    except ValueError:
        await send(update, "❌ عدد معتبر وارد کن:")
        return CALC_ENTRY

async def calc_sl(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    try:
        from modules.calculator import calculate_position_size
        sl = float(update.message.text.strip())
        d = ctx.user_data
        result = calculate_position_size(
            symbol=d["calc_symbol"],
            balance_usd=d["calc_balance"],
            risk_percent=d["calc_risk"],
            entry_price=d["calc_entry"],
            stop_price=sl,
            current_price=d["calc_entry"],
        )
        text = (
            f"📊 <b>نتیجه محاسبه</b>\n\n"
            f"📌 نماد: <b>{result['symbol']}</b>\n"
            f"💰 موجودی: <b>${d['calc_balance']:,.2f}</b>\n"
            f"📉 ریسک: <b>{d['calc_risk']}%</b> = <b>${result['risk_amount']:,.2f}</b>\n"
            f"📏 فاصله SL: <b>{result['distance']}</b>\n"
            f"📦 حجم معامله: <b>{result['lot']:.2f} Lot</b>\n"
        )
        if result["below_minimum"]:
            text += "\n⚠️ حجم کمتر از حداقل لات است!"
        kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
            [InlineKeyboardButton("🔁 محاسبه مجدد", callback_data="u_calc"),
             InlineKeyboardButton("🏠 خانه", callback_data="home")]
        ]
        await send(update, text, kb)
    except Exception as e:
        await send(update, f"❌ خطا: {e}\n\nدوباره تلاش کن.", [[InlineKeyboardButton("🔁 برگشت", callback_data="u_calc")]])
    return ConversationHandler.END

# ═════════════════════════════════════════════════════════════════════════════
# USER — PRICE
# ═════════════════════════════════════════════════════════════════════════════
async def u_price(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
        [InlineKeyboardButton("🥇 GOLD", callback_data="price_XAUUSD"),
         InlineKeyboardButton("EUR/USD", callback_data="price_EURUSD"),
         InlineKeyboardButton("GBP/USD", callback_data="price_GBPUSD")],
        [InlineKeyboardButton("USD/JPY", callback_data="price_USDJPY")],
        back_btn("home")[0],
    ]
    await edit(q, "💹 نماد رو انتخاب کن:", kb)

async def price_fetch(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer("⏳ در حال دریافت...")
    sym = q.data.replace("price_", "")
    try:
        import requests
        if "XAU" in sym:
            r = requests.get("https://api.metals.live/v1/spot/gold", timeout=8).json()
            p = r[0]["price"]
        elif sym == "EURUSD":
            r = requests.get("https://api.frankfurter.app/latest?from=EUR&to=USD", timeout=8).json()
            p = r["rates"]["USD"]
        elif sym == "GBPUSD":
            r = requests.get("https://api.frankfurter.app/latest?from=GBP&to=USD", timeout=8).json()
            p = r["rates"]["USD"]
        elif sym == "USDJPY":
            r = requests.get("https://api.frankfurter.app/latest?from=USD&to=JPY", timeout=8).json()
            p = r["rates"]["JPY"]
        else:
            p = "نامشخص"
        text = f"💹 <b>{sym}</b>: <code>{p}</code>"
    except Exception as e:
        text = f"❌ خطا در دریافت قیمت: {e}"
    kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
        [InlineKeyboardButton("🔄 تازه‌سازی", callback_data=f"price_{sym}"),
         InlineKeyboardButton("🔙 بازگشت", callback_data="u_price")]
    ]
    await edit(q, text, kb)

# ═════════════════════════════════════════════════════════════════════════════
# USER — SCORE / LEAGUE
# ═════════════════════════════════════════════════════════════════════════════
async def u_score(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    uid = str(q.from_user.id)
    db = load_db()
    pts = db.get("user_points", {}).get(uid, 0)
    from core.levels import get_level
    level = get_level(pts, db)
    from modules.league import get_league
    league = get_league(pts)
    text = (
        f"🏆 <b>امتیاز و لیگ تو</b>\n\n"
        f"⭐️ امتیاز: <b>{pts}</b>\n"
        f"🎖 سطح: <b>{level}</b>\n"
        f"🏅 لیگ: <b>{league}</b>"
    )
    await edit(q, text, back_btn("home"))

# ═════════════════════════════════════════════════════════════════════════════
# USER — CONTESTS MENU
# ═════════════════════════════════════════════════════════════════════════════
async def u_contests(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
        [InlineKeyboardButton("🎯 مسابقه قیمت‌پیش‌بینی", callback_data="contest_price")],
        [InlineKeyboardButton("📊 مسابقه چارت", callback_data="contest_chart")],
        [InlineKeyboardButton("🕯 مسابقه کندل", callback_data="contest_candle")],
        back_btn("home")[0],
    ]
    await edit(q, "🎯 <b>مسابقه‌ها</b>\nانتخاب کن:", kb)

async def contest_price_join(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    db = load_db()
    from modules.contest import get_active_contest
    c = get_active_contest(db)
    if not c:
        await edit(q, "❌ الان مسابقه‌ای فعال نیست.", back_btn("u_contests"))
        return ConversationHandler.END
    from datetime import datetime
    ends = datetime.fromisoformat(c["ends_at"]).strftime("%H:%M")
    custom_q = c.get("question", "").strip()
    caption = (
        f"🎯 <b>مسابقه قیمت‌پیش‌بینی</b>\n"
        f"{custom_q + '\n' if custom_q else ''}"
        f"📌 نماد: <b>{c['symbol']}</b>\n"
        f"⏰ پایان: <b>{ends}</b>\n\n"
        f"🏆 نزدیک‌ترین جواب ۵ امتیاز می‌گیرد.\n"
        f"قیمت پیش‌بینی‌ات رو وارد کن:"
    )
    if c.get("photo_file_id"):
        await q.message.reply_photo(
            photo=c["photo_file_id"],
            caption=caption,
            reply_markup=InlineKeyboardMarkup(back_btn("u_contests")),
            parse_mode="HTML",
        )
        try:
            await edit(q, "📩 جزئیات مسابقه برات ارسال شد. حالا قیمت پیش‌بینی‌ات رو بفرست:", back_btn("u_contests"))
        except Exception:
            pass
    else:
        await edit(q, caption, back_btn("u_contests"))
    return GUESS_PRICE

async def contest_price_guess(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    from modules.contest import add_guess
    db = load_db()
    try:
        guess = float(update.message.text.strip())
        result = add_guess(db, update.effective_user.id, guess)
        save_db(db)
        msgs = {
            "OK": f"✅ حدس <b>{guess}</b> ثبت شد!",
            "NO_ACTIVE": "❌ مسابقه‌ای فعال نیست.",
            "EXPIRED": "❌ مسابقه تموم شده.",
            "ALREADY": "⚠️ قبلاً ثبت کردی.",
        }
        await send(update, msgs.get(result, "خطا"), back_btn("u_contests"))
    except ValueError:
        await send(update, "❌ عدد معتبر وارد کن:")
        return GUESS_PRICE
    return ConversationHandler.END

async def contest_chart_join(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    db = load_db()
    ch = db.get("chart_contest", {})
    if not ch.get("active"):
        await edit(q, "❌ مسابقه چارتی فعال نیست.", back_btn("u_contests"))
        return ConversationHandler.END
    kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
        [InlineKeyboardButton("📈 صعودی", callback_data="chart_guess_UP"),
         InlineKeyboardButton("📉 نزولی", callback_data="chart_guess_DOWN"),
         InlineKeyboardButton("➡️ خنثی", callback_data="chart_guess_FLAT")],
        back_btn("u_contests")[0],
    ]
    text = f"📊 <b>مسابقه چارت</b>\n{ch.get('question','جهت بعدی بازار؟')}\n\n✅ جواب درست ۵ امتیاز دارد."
    if ch.get("photo_file_id"):
        await q.message.reply_photo(
            photo=ch["photo_file_id"],
            caption=text,
            reply_markup=InlineKeyboardMarkup(kb),
            parse_mode="HTML",
        )
        try:
            await edit(q, "📩 سؤال و عکس مسابقه چارت برات ارسال شد.", back_btn("u_contests"))
        except Exception:
            pass
    else:
        await edit(q, text, kb)
    return CHART_GUESS

async def chart_guess_btn(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    choice = q.data.replace("chart_guess_", "")
    db = load_db()
    db.setdefault("chart_contest", {}).setdefault("answers", []).append(
        {"user_id": q.from_user.id, "choice": choice}
    )
    save_db(db)
    await edit(q, f"✅ جواب <b>{choice}</b> ثبت شد!", back_btn("u_contests"))
    return ConversationHandler.END

async def contest_candle_join(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    db = load_db()
    cn = db.get("candle_contest", {})
    if not cn.get("active"):
        await edit(q, "❌ مسابقه کندلی فعال نیست.", back_btn("u_contests"))
        return ConversationHandler.END
    await edit(q,
        f"🕯 <b>مسابقه کندل</b>\nقیمت بسته شدن کندل رو حدس بزن:",
        back_btn("u_contests"))
    return CANDLE_GUESS

async def candle_guess_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    try:
        guess = float(update.message.text.strip())
        db = load_db()
        db.setdefault("candle_contest", {}).setdefault("answers", []).append(
            {"user_id": update.effective_user.id, "guess": guess}
        )
        save_db(db)
        await send(update, f"✅ حدس <b>{guess}</b> ثبت شد!", back_btn("u_contests"))
    except ValueError:
        await send(update, "❌ عدد معتبر:")
        return CANDLE_GUESS
    return ConversationHandler.END

# ═════════════════════════════════════════════════════════════════════════════
# USER — REFERRAL
# ═════════════════════════════════════════════════════════════════════════════
async def u_referral(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    import uuid
    uid = str(q.from_user.id)
    db = load_db()
    ur = db.setdefault("user_referrals", {})
    if uid not in ur:
        ur[uid] = {"code": uuid.uuid4().hex[:6].upper(), "invited": [], "points": 0}
        save_db(db)
    data = ur[uid]
    from config import BOT_USERNAME
    link = f"https://t.me/{BOT_USERNAME}?start={data['code']}"
    text = (
        f"👥 <b>لینک معرف تو</b>\n\n"
        f"🔗 <code>{link}</code>\n\n"
        f"👤 تعداد دعوت‌شده: <b>{len(data['invited'])}</b>\n"
        f"⭐️ امتیاز رفرال: <b>{data['points']}</b>\n\n"
        f"<i>هر ۵ نفر دعوت = +۲ امتیاز</i>"
    )
    await edit(q, text, back_btn("home"))

# ═════════════════════════════════════════════════════════════════════════════
# USER — REWARDS
# ═════════════════════════════════════════════════════════════════════════════
async def u_rewards(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    uid = str(q.from_user.id)
    db = load_db()
    pts = db.get("user_points", {}).get(uid, 0)
    items = db.get("settings", {}).get("rewardItems", [])
    text = f"🎁 <b>فروشگاه جوایز</b>\n⭐️ امتیاز تو: <b>{pts}</b>\n\n"
    kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
    ]
    for item in items:
        can = "✅" if pts >= item["points"] else "🔒"
        kb.append([InlineKeyboardButton(
            f"{can} {item['name']} ({item['points']} امتیاز)",
            callback_data=f"redeem_{item['id']}"
        )])
    kb += back_btn("home")
    await edit(q, text, kb)

async def redeem_reward(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    rid = int(q.data.split("_")[1])
    uid = str(q.from_user.id)
    db = load_db()
    pts = db.get("user_points", {}).get(uid, 0)
    items = db.get("settings", {}).get("rewardItems", [])
    item = next((i for i in items if i["id"] == rid), None)
    if not item:
        await q.answer("❌ جایزه پیدا نشد"); return
    if pts < item["points"]:
        await q.answer(f"❌ امتیاز کافی نداری ({pts}/{item['points']})", show_alert=True); return
    db.setdefault("user_points", {})[uid] = pts - item["points"]
    save_db(db)
    await edit(q, f"✅ جایزه <b>{item['name']}</b> دریافت شد!\n\nادمین به‌زودی باهات تماس می‌گیره.", back_btn("u_rewards"))

# ═════════════════════════════════════════════════════════════════════════════
# USER — EDUCATION
# ═════════════════════════════════════════════════════════════════════════════
async def u_edu(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    db = load_db()
    cats = list(set(l["category"] for l in db.get("lessons", [])))
    if not cats:
        await edit(q, "📚 هنوز درسی اضافه نشده.", back_btn("home")); return
    kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
    ] + [[InlineKeyboardButton(f"📂 {c}", callback_data=f"edu_cat_{c}")] for c in cats]
    kb += back_btn("home")
    await edit(q, "📚 <b>کتابخانه آموزشی</b>\nدسته‌بندی رو انتخاب کن:", kb)

async def edu_cat(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    cat = q.data.replace("edu_cat_", "")
    uid = str(q.from_user.id)
    db = load_db()
    # check vip
    is_vip_user = any(
        o.get("user_id") == q.from_user.id and o.get("status") == "approved"
        for o in db.get("vip_orders", [])
    )
    lessons = [l for l in db.get("lessons", []) if l["category"] == cat]
    kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
    ]
    for l in lessons:
        lock = "🔒" if l.get("vip") == "1" and not is_vip_user else "📖"
        kb.append([InlineKeyboardButton(f"{lock} {l['title']}", callback_data=f"edu_lesson_{l['id']}")])
    kb += [[InlineKeyboardButton("🔙 دسته‌ها", callback_data="u_edu")]]
    await edit(q, f"📂 <b>{cat}</b>", kb)

async def edu_lesson(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    lid = int(q.data.split("_")[2])
    db = load_db()
    is_vip_user = any(
        o.get("user_id") == q.from_user.id and o.get("status") == "approved"
        for o in db.get("vip_orders", [])
    )
    for l in db.get("lessons", []):
        if l["id"] == lid:
            if l.get("vip") == "1" and not is_vip_user:
                await q.answer("🔒 این درس فقط برای VIP است!", show_alert=True); return
            l["views"] = l.get("views", 0) + 1
            save_db(db)
            cat = l.get("category", "")
            await edit(q,
                f"📖 <b>{l['title']}</b>\n\n{l['text']}\n\n👁 {l['views']} بازدید",
                [[InlineKeyboardButton("🔙 بازگشت", callback_data=f"edu_cat_{cat}")]])
            return

# ═════════════════════════════════════════════════════════════════════════════
# USER — SUPPORT / FAQ
# ═════════════════════════════════════════════════════════════════════════════
async def u_support(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    await edit(q,
        "🎫 <b>پشتیبانی</b>\n\nمشکلت رو با @VordexFX_Support در میان بذار یا پیام مستقیم بده.",
        back_btn("home"))

async def u_faq(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    db = load_db()
    faqs = db.get("faq", [])
    if not faqs:
        await edit(q, "❓ هنوز سوالی اضافه نشده.", back_btn("home")); return
    kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
    ] + [[InlineKeyboardButton(f"❓ {f['q']}", callback_data=f"faq_{i}")] for i, f in enumerate(faqs)]
    kb += back_btn("home")
    await edit(q, "❓ <b>سوالات متداول</b>", kb)

async def faq_answer(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    idx = int(q.data.split("_")[1])
    db = load_db()
    faqs = db.get("faq", [])
    if idx < len(faqs):
        f = faqs[idx]
        await edit(q, f"❓ <b>{f['q']}</b>\n\n💬 {f['a']}", back_btn("u_faq"))

# ═════════════════════════════════════════════════════════════════════════════
# USER — LEADERBOARD
# ═════════════════════════════════════════════════════════════════════════════
async def u_leaderboard(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    db = load_db()
    pts = db.get("user_points", {})
    top = sorted(pts.items(), key=lambda x: x[1], reverse=True)[:10]
    medals = ["🥇","🥈","🥉"]
    text = "🏆 <b>لیدربورد TOP 10</b>\n\n"
    for i, (uid, p) in enumerate(top):
        m = medals[i] if i < 3 else f"{i+1}."
        text += f"{m} <code>{uid}</code> — <b>{p}</b> امتیاز\n"
    await edit(q, text, back_btn("home"))

# ═════════════════════════════════════════════════════════════════════════════
# ADMIN — APPROVE / REJECT PAYMENT
# ═════════════════════════════════════════════════════════════════════════════
async def admin_approve(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    if not is_admin(q.from_user.id):
        await q.answer("❌ دسترسی ندارید", show_alert=True); return
    order_id = q.data.replace("ap_", "")
    db = load_db()
    from datetime import datetime, timedelta
    for o in db.get("vip_orders", []):
        if o["order_id"] == order_id:
            uid = o["user_id"]
            o["status"] = "approved"
            o["vip_active"] = True
            days = db.get("saas_config", {}).get("auto_vip_days", 30)
            expire = datetime.utcnow() + timedelta(days=days)
            o["expires_at"] = expire.isoformat()
            invite_url = None
            try:
                link = await ctx.bot.create_chat_invite_link(
                    chat_id=PRIVATE_CHANNEL_ID,
                    member_limit=1,
                )
                invite_url = getattr(link, "invite_link", None)
            except Exception:
                invite_url = None
            set_vip(str(uid), days, invite_url)
            save_db(db)
            try:
                await ctx.bot.send_message(
                    chat_id=uid,
                    text=(
                        f"👑 VIP شما فعال شد!\n"
                        f"⏳ مدت: {days} روز\n"
                        f"🔗 لینک ورود: {invite_url if invite_url else 'خطا در ساخت لینک'}"
                    ),
                )
            except Exception:
                pass
            await edit(q, f"✅ سفارش <code>{order_id}</code> تأیید شد.", back_btn("a_pending"))
            return
    await q.answer("❌ سفارش پیدا نشد", show_alert=True)

async def admin_reject(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    if not is_admin(q.from_user.id):
        await q.answer("❌ دسترسی ندارید", show_alert=True); return
    order_id = q.data.replace("re_", "")
    db = load_db()
    for o in db.get("vip_orders", []):
        if o["order_id"] == order_id:
            uid = o["user_id"]
            o["status"] = "rejected"
            save_db(db)
            try:
                await ctx.bot.send_message(
                    chat_id=uid,
                    text="❌ سفارش اشتراک شما توسط ادمین رد شد. برای پیگیری به پشتیبانی پیام بده.",
                )
            except Exception:
                pass
            await edit(q, f"❌ سفارش <code>{order_id}</code> رد شد.", back_btn("a_pending"))
            return
    await q.answer("❌ سفارش پیدا نشد", show_alert=True)

# ═════════════════════════════════════════════════════════════════════════════
# ADMIN — HOME
# ═════════════════════════════════════════════════════════════════════════════
async def admin_home(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    if not is_admin(q.from_user.id):
        await q.answer("❌ دسترسی ندارید", show_alert=True); return
    await edit(q, "🛠 <b>پنل ادمین</b>", admin_home_kb())

# ═════════════════════════════════════════════════════════════════════════════
# ADMIN — SIGNAL FLOW
# ═════════════════════════════════════════════════════════════════════════════
async def a_signal(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    if not is_admin(q.from_user.id): await q.answer("❌", show_alert=True); return
    kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
    ] + [[InlineKeyboardButton(s, callback_data=f"sig_sym_{s}")] for s in SYMBOLS_LIST]
    kb += back_btn("admin_home")
    await edit(q, "📡 <b>ارسال سیگنال</b>\nنماد رو انتخاب کن:", kb)
    return SIG_SYMBOL

async def sig_symbol(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    ctx.user_data["sig"] = {"symbol": q.data.replace("sig_sym_", "")}
    kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
        [InlineKeyboardButton("🟢 BUY", callback_data="sig_type_buy"),
         InlineKeyboardButton("🔴 SELL", callback_data="sig_type_sell")]
    ]
    await edit(q, f"📌 نماد: <b>{ctx.user_data['sig']['symbol']}</b>\nنوع سیگنال:", kb)
    return SIG_ENTRY

async def sig_type(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    ctx.user_data["sig"]["type"] = q.data.replace("sig_type_", "")
    await edit(q, "📍 قیمت ورود (Entry) رو وارد کن:", back_btn("a_signal"))
    return SIG_ENTRY

async def sig_entry(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data["sig"]["entry"] = update.message.text.strip()
    await send(update, "🎯 اهداف TP رو وارد کن (با کاما جدا کن):\nمثال: <code>1920, 1925, 1930</code>")
    return SIG_TP

async def sig_tp(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data["sig"]["tp"] = [t.strip() for t in update.message.text.split(",")]
    await send(update, "🛑 حد ضرر (SL) رو وارد کن:")
    return SIG_SL

async def sig_sl(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data["sig"]["sl"] = update.message.text.strip()
    kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
        [InlineKeyboardButton("0.5%", callback_data="sig_risk_0.5"),
         InlineKeyboardButton("1%", callback_data="sig_risk_1"),
         InlineKeyboardButton("2%", callback_data="sig_risk_2")],
        [InlineKeyboardButton("✏️ دستی", callback_data="sig_risk_manual")]
    ]
    await send(update, "⚡️ درصد ریسک:", kb)
    return SIG_RISK

async def sig_risk_btn(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    val = q.data.replace("sig_risk_", "")
    if val == "manual":
        await edit(q, "⚡️ درصد ریسک رو تایپ کن:"); return SIG_RISK
    ctx.user_data["sig"]["risk"] = val
    kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
        [InlineKeyboardButton("📢 عمومی", callback_data="sig_target_عمومی"),
         InlineKeyboardButton("🔒 خصوصی", callback_data="sig_target_خصوصی"),
         InlineKeyboardButton("🔁 هر دو", callback_data="sig_target_هر دو")]
    ]
    await edit(q, "📤 ارسال به:", kb)
    return SIG_TARGET

async def sig_risk_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data["sig"]["risk"] = update.message.text.strip()
    kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
        [InlineKeyboardButton("📢 عمومی", callback_data="sig_target_عمومی"),
         InlineKeyboardButton("🔒 خصوصی", callback_data="sig_target_خصوصی"),
         InlineKeyboardButton("🔁 هر دو", callback_data="sig_target_هر دو")]
    ]
    await send(update, "📤 ارسال به:", kb)
    return SIG_TARGET

async def sig_target(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    target = q.data.replace("sig_target_", "")
    from modules.signal import create_signal, send_signal
    s = ctx.user_data["sig"]
    signal = create_signal(s["symbol"], s["entry"], s["tp"], s["sl"], s.get("type","buy"), s.get("risk","1"))
    errors = await send_signal(ctx.bot, signal, target, PUBLIC_CHANNEL_ID, PRIVATE_CHANNEL_ID)
    if errors:
        await edit(q, f"⚠️ ارسال با خطا:\n" + "\n".join(errors), back_btn("admin_home"))
    else:
        await edit(q, "✅ سیگنال ارسال شد!", back_btn("admin_home"))
    from core.audit import add_admin_log
    add_admin_log(q.from_user.id, "send_signal", str(s))
    return ConversationHandler.END

# ═════════════════════════════════════════════════════════════════════════════
# ADMIN — VIP SETTINGS
# ═════════════════════════════════════════════════════════════════════════════
async def a_vip_settings(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    if not is_admin(q.from_user.id): return
    db = load_db()
    s = db.get("vip_settings", {})
    kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
        [InlineKeyboardButton("💰 تغییر قیمت", callback_data="vip_set_price")],
        [InlineKeyboardButton("💳 تغییر شماره کارت", callback_data="vip_set_card")],
        [InlineKeyboardButton("👤 تغییر نام صاحب کارت", callback_data="vip_set_owner")],
        back_btn("admin_home")[0],
    ]
    await edit(q,
        f"💳 <b>تنظیمات VIP</b>\n\n"
        f"💰 قیمت: <b>{s.get('price',0):,}</b>\n"
        f"💳 کارت: <code>{s.get('card_number','—')}</code>\n"
        f"👤 نام: <b>{s.get('owner_name','—')}</b>",
        kb)
    return VIP_FIELD

async def vip_field_select(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    field = q.data.replace("vip_set_", "")
    ctx.user_data["vip_field"] = field
    labels = {"price": "💰 قیمت جدید (عدد):", "card": "💳 شماره کارت جدید:", "owner": "👤 نام صاحب کارت:"}
    await edit(q, labels.get(field, "مقدار جدید:"), back_btn("a_vip_settings"))
    return VIP_FIELD

async def vip_field_value(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    field = ctx.user_data.get("vip_field")
    val = update.message.text.strip()
    db = load_db()
    db.setdefault("vip_settings", {})
    if field == "price":
        db["vip_settings"]["price"] = int(val)
    elif field == "card":
        db["vip_settings"]["card_number"] = val
    elif field == "owner":
        db["vip_settings"]["owner_name"] = val
    save_db(db)
    await send(update, "✅ بروزرسانی شد!", back_btn("admin_home"))
    return ConversationHandler.END

# ═════════════════════════════════════════════════════════════════════════════
# ADMIN — DISCOUNT
# ═════════════════════════════════════════════════════════════════════════════
async def a_disc(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    if not is_admin(q.from_user.id): return
    kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
        [InlineKeyboardButton("➕ ساخت کد جدید", callback_data="disc_create")],
        [InlineKeyboardButton("📋 لیست کدها", callback_data="disc_list")],
        [InlineKeyboardButton("📤 ارسال کد به کاربر", callback_data="disc_send")],
        back_btn("admin_home")[0],
    ]
    await edit(q, "🎟 <b>مدیریت کدهای تخفیف</b>", kb)

async def disc_create_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
        [InlineKeyboardButton("10%", callback_data="disc_pct_10"),
         InlineKeyboardButton("20%", callback_data="disc_pct_20"),
         InlineKeyboardButton("30%", callback_data="disc_pct_30")],
        [InlineKeyboardButton("50%", callback_data="disc_pct_50"),
         InlineKeyboardButton("100%", callback_data="disc_pct_100")],
        back_btn("a_disc")[0],
    ]
    await edit(q, "🎟 درصد تخفیف رو انتخاب کن:", kb)
    return DISC_PCT

async def disc_pct_select(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    import uuid
    from datetime import datetime, timedelta
    pct = int(q.data.replace("disc_pct_", ""))
    code = f"OFF{pct}-{uuid.uuid4().hex[:6].upper()}"
    db = load_db()
    db.setdefault("discount_pools", {}).setdefault(str(pct), []).append({
        "code": code, "percent": pct,
        "expires_at": (datetime.utcnow() + timedelta(days=30)).isoformat(),
        "used": False, "assigned_to": None
    })
    save_db(db)
    await edit(q, f"✅ کد ساخته شد:\n<code>{code}</code>", back_btn("a_disc"))
    return ConversationHandler.END

async def disc_list(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    db = load_db()
    text = "📋 <b>کدهای تخفیف فعال</b>\n\n"
    total = 0
    for pct, codes in db.get("discount_pools", {}).items():
        active = [c for c in codes if not c.get("used")]
        if active:
            text += f"<b>{pct}%</b> ({len(active)} کد):\n"
            for c in active[:3]:
                text += f"  <code>{c['code']}</code>\n"
            if len(active) > 3:
                text += f"  ... و {len(active)-3} کد دیگه\n"
            total += len(active)
    if not total:
        text += "هیچ کد فعالی وجود ندارد."
    await edit(q, text, back_btn("a_disc"))

async def disc_send_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    await edit(q, "👤 آیدی عددی کاربر رو وارد کن:", back_btn("a_disc"))
    return DISC_SEND_UID

async def disc_send_uid(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data["disc_uid"] = update.message.text.strip()
    kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
        [InlineKeyboardButton("10%", callback_data="dsend_pct_10"),
         InlineKeyboardButton("20%", callback_data="dsend_pct_20"),
         InlineKeyboardButton("30%", callback_data="dsend_pct_30")],
        [InlineKeyboardButton("50%", callback_data="dsend_pct_50"),
         InlineKeyboardButton("100%", callback_data="dsend_pct_100")],
    ]
    await send(update, "🎟 درصد تخفیف:", kb)
    return DISC_SEND_PCT

async def disc_send_pct(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    pct = q.data.replace("dsend_pct_", "")
    uid = int(ctx.user_data["disc_uid"])
    db = load_db()
    pool = db.get("discount_pools", {}).get(pct, [])
    available = [c for c in pool if not c.get("used") and not c.get("assigned_to")]
    if not available:
        await edit(q, f"❌ کدی با {pct}% موجود نیست.", back_btn("a_disc"))
        return ConversationHandler.END
    code = available[0]
    code["assigned_to"] = uid
    save_db(db)
    try:
        await ctx.bot.send_message(
            chat_id=uid,
            text=(
                f"🎟 کد تخفیف ویژه برای شما ارسال شد!\n"
                f"درصد تخفیف: <b>{pct}%</b>\n"
                f"کد: <code>{code['code']}</code>"
            ),
            parse_mode="HTML",
        )
        await edit(q, f"✅ کد <code>{code['code']}</code> برای کاربر {uid} ارسال شد.", back_btn("a_disc"))
    except Exception as e:
        await edit(q, f"❌ خطا در ارسال: {e}", back_btn("a_disc"))
    return ConversationHandler.END

# ═════════════════════════════════════════════════════════════════════════════
# ADMIN — EDUCATION
# ═════════════════════════════════════════════════════════════════════════════
async def a_edu(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    if not is_admin(q.from_user.id): return
    kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
        [InlineKeyboardButton("➕ افزودن درس جدید", callback_data="edu_add")],
        [InlineKeyboardButton("📋 لیست دروس", callback_data="edu_admin_list")],
        back_btn("admin_home")[0],
    ]
    await edit(q, "📚 <b>مدیریت آموزش</b>", kb)

async def edu_add_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    await edit(q,
        "📚 درس رو با فرمت زیر ارسال کن:\n\n"
        "<code>عنوان | دسته‌بندی | متن درس | vip(1/0)</code>\n\n"
        "مثال:\n<code>پرایس اکشن | آموزش تکنیکال | متن درس... | 0</code>",
        back_btn("a_edu"))
    return LESSON_INPUT

async def edu_add_input(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    raw = update.message.text.strip()
    parts = [p.strip() for p in raw.split("|")]
    if len(parts) < 2:
        await send(update, "❌ فرمت اشتباه. دوباره امتحان کن:"); return LESSON_INPUT
    db = load_db()
    lesson = {
        "id": len(db.get("lessons", [])) + 1,
        "title": parts[0],
        "category": parts[1] if len(parts) > 1 else "general",
        "text": parts[2] if len(parts) > 2 else "",
        "vip": parts[3] if len(parts) > 3 else "0",
        "views": 0
    }
    db.setdefault("lessons", []).append(lesson)
    save_db(db)
    await send(update, f"✅ درس «{lesson['title']}» اضافه شد!", back_btn("admin_home"))
    return ConversationHandler.END

async def edu_admin_list(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    db = load_db()
    lessons = db.get("lessons", [])
    if not lessons:
        await edit(q, "📚 هیچ درسی ثبت نشده.", back_btn("a_edu")); return
    kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
    ]
    for l in lessons[-20:]:
        vip_tag = " 🔒" if l.get("vip") == "1" else ""
        kb.append([InlineKeyboardButton(f"🗑 {l['title']}{vip_tag}", callback_data=f"edu_del_{l['id']}")])
    kb += back_btn("a_edu")
    await edit(q, "📋 <b>لیست دروس</b> (کلیک برای حذف):", kb)

async def edu_del(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    lid = int(q.data.split("_")[2])
    db = load_db()
    db["lessons"] = [l for l in db.get("lessons", []) if l["id"] != lid]
    save_db(db)
    await q.answer("🗑 درس حذف شد", show_alert=True)
    await edu_admin_list(update, ctx)

# ═════════════════════════════════════════════════════════════════════════════
# ADMIN — CONTEST
# ═════════════════════════════════════════════════════════════════════════════
async def a_contest(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    if not is_admin(q.from_user.id): return
    kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
        [InlineKeyboardButton("🚀 شروع مسابقه قیمت", callback_data="contest_start")],
        [InlineKeyboardButton("🏁 پایان مسابقه قیمت", callback_data="contest_end")],
        [InlineKeyboardButton("📊 شروع مسابقه چارت", callback_data="chart_start")],
        [InlineKeyboardButton("🏁 پایان مسابقه چارت", callback_data="chart_end")],
        [InlineKeyboardButton("🕯 شروع مسابقه کندل", callback_data="candle_start")],
        [InlineKeyboardButton("🏁 پایان مسابقه کندل", callback_data="candle_end")],
        back_btn("admin_home")[0],
    ]
    await edit(q, "🎯 <b>مدیریت مسابقه‌ها</b>", kb)

async def contest_start_sym(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
    ] + [[InlineKeyboardButton(s, callback_data=f"cstart_sym_{s}")] for s in SYMBOLS_LIST]
    await edit(q, "📌 نماد مسابقه قیمت را انتخاب کن:", kb)
    return CONTEST_SYMBOL

async def contest_start_sym_sel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    ctx.user_data["contest_sym"] = q.data.replace("cstart_sym_", "")
    await edit(
        q,
        "🖼 اگر می‌خواهی مسابقه قیمت همراه عکس ارسال شود، همین حالا عکس را همراه کپشن دلخواه بفرست.\nاگر عکس نمی‌خواهی روی «بدون عکس» بزن.",
        [
            [InlineKeyboardButton("⏭ بدون عکس", callback_data="contest_price_media_skip")],
            back_btn("a_contest")[0],
        ],
    )
    return CONTEST_PRICE_MEDIA

async def contest_price_media_skip(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    ctx.user_data["contest_price_photo"] = None
    ctx.user_data["contest_price_question"] = ""
    await edit(q, "⏱ مدت مسابقه را انتخاب کن:", [
        [InlineKeyboardButton("1 ساعت", callback_data="cdur_60"),
         InlineKeyboardButton("6 ساعت", callback_data="cdur_360"),
         InlineKeyboardButton("24 ساعت", callback_data="cdur_1440")],
        back_btn("a_contest")[0],
    ])
    return CONTEST_DUR

async def contest_price_media_input(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if update.message.photo:
        ctx.user_data["contest_price_photo"] = update.message.photo[-1].file_id
        ctx.user_data["contest_price_question"] = (update.message.caption or "").strip()
    else:
        ctx.user_data["contest_price_photo"] = None
        ctx.user_data["contest_price_question"] = update.message.text.strip()
    await send(update, "⏱ مدت مسابقه را انتخاب کن:", [
        [InlineKeyboardButton("1 ساعت", callback_data="cdur_60"),
         InlineKeyboardButton("6 ساعت", callback_data="cdur_360"),
         InlineKeyboardButton("24 ساعت", callback_data="cdur_1440")],
        back_btn("a_contest")[0],
    ])
    return CONTEST_DUR

async def contest_start_dur(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    dur = int(q.data.replace("cdur_", ""))
    from modules.contest import start_contest
    db = load_db()
    try:
        c = start_contest(
            db,
            ctx.user_data["contest_sym"],
            dur,
            question=ctx.user_data.get("contest_price_question", ""),
            photo_file_id=ctx.user_data.get("contest_price_photo"),
        )
        save_db(db)
        await edit(
            q,
            f"✅ مسابقه قیمت <b>{c['symbol']}</b> شروع شد!\n⏰ پایان: {dur} دقیقه دیگه\n🏆 نزدیک‌ترین جواب درست ۵ امتیاز می‌گیرد.",
            back_btn("a_contest"),
        )
    except ValueError as e:
        await edit(q, f"❌ {e}", back_btn("a_contest"))
    return ConversationHandler.END

async def contest_end_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    await edit(q, "💲 قیمت نهایی را وارد کن:", back_btn("a_contest"))
    return CONTEST_END_PRICE

async def contest_end_price(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    from modules.contest import end_contest
    try:
        final = float(update.message.text.strip())
        db = load_db()
        contest, results = end_contest(db, final)
        save_db(db)
        if not contest:
            await send(update, "❌ مسابقه‌ای فعال نیست.")
            return ConversationHandler.END
        winners = [r for r in results if int(r.get("points", 0)) == 5]
        text = f"🏁 <b>مسابقه قیمت تموم شد!</b>\n\n💲 قیمت نهایی: <b>{final}</b>\n"
        if winners:
            text += f"🏆 تعداد برنده‌ها: <b>{len(winners)}</b> نفر (+5 امتیاز)\n\n"
            for idx, r in enumerate(winners[:10], start=1):
                text += f"{idx}. <code>{r['uid']}</code> — حدس: {r['guess']}\n"
        else:
            text += "هیچ برنده‌ای ثبت نشد."
        await send(update, text, back_btn("a_contest"))
    except ValueError:
        await send(update, "❌ عدد معتبر وارد کن:")
        return CONTEST_END_PRICE
    return ConversationHandler.END

async def chart_contest_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    await edit(
        q,
        "📊 سوال مسابقه چارت را بنویس یا یک عکس همراه با کپشن سؤال بفرست.\n🏆 جواب درست ۵ امتیاز دارد.",
        back_btn("a_contest"),
    )
    return CHART_START_INPUT

async def chart_contest_input(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    db = load_db()
    if update.message.photo:
        file_id = update.message.photo[-1].file_id
        question = (update.message.caption or "جهت بعدی بازار؟").strip()
        db["chart_contest"] = {"active": True, "question": question, "photo_file_id": file_id, "answers": []}
    else:
        question = update.message.text.strip()
        db["chart_contest"] = {"active": True, "question": question, "photo_file_id": None, "answers": []}
    save_db(db)
    await send(update, "✅ مسابقه چارت شروع شد!\n🖼 اگر عکس فرستاده باشی به همراه سؤال به کاربران نمایش داده می‌شود.", back_btn("a_contest"))
    return ConversationHandler.END

async def chart_contest_end(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    await edit(q, "✅ جواب صحیح (UP/DOWN/FLAT) را وارد کن:", back_btn("a_contest"))
    return CHART_END_ANSWER

async def chart_end_answer(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    correct = update.message.text.strip().upper()
    db = load_db()
    answers = db.get("chart_contest", {}).get("answers", [])
    pts = db.setdefault("user_points", {})
    winners = 0
    seen = set()
    for a in answers:
        uid = str(a["user_id"])
        if uid in seen:
            continue
        seen.add(uid)
        if a["choice"].upper() == correct:
            pts[uid] = pts.get(uid, 0) + 5
            winners += 1
    db.setdefault("chart_contest", {})["active"] = False
    save_db(db)
    await send(update, f"🏁 مسابقه چارت تموم شد!\n✅ جواب: <b>{correct}</b>\n🏆 برندگان: <b>{winners}</b> نفر (+5 امتیاز)", back_btn("a_contest"))
    return ConversationHandler.END

async def candle_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    db = load_db()
    db["candle_contest"] = {"active": True, "answers": []}
    save_db(db)
    await edit(q, "✅ مسابقه کندل شروع شد!\nکاربران می‌تونن حدس بزنن.", back_btn("a_contest"))

async def candle_end_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    await edit(q, "💲 قیمت بسته‌شدن کندل رو وارد کن:", back_btn("a_contest"))
    return CANDLE_END_PRICE

async def candle_end_price(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    try:
        close = float(update.message.text.strip())
        db = load_db()
        answers = db.get("candle_contest", {}).get("answers", [])
        pts = db.setdefault("user_points", {})
        ranked = sorted(answers, key=lambda a: abs(a["guess"] - close))
        reward_map = {0: 20, 1: 15, 2: 10}
        for i, a in enumerate(ranked):
            uid = str(a["user_id"])
            r = reward_map.get(i, 5 if i < 10 else 1)
            pts[uid] = pts.get(uid, 0) + r
        db["candle_contest"]["active"] = False
        save_db(db)
        text = f"🏁 مسابقه کندل تموم شد!\n💲 قیمت: <b>{close}</b>\n\n"
        medals = ["🥇","🥈","🥉"]
        for i, a in enumerate(ranked[:5]):
            r = reward_map.get(i, 5)
            m = medals[i] if i < 3 else f"{i+1}."
            text += f"{m} <code>{a['user_id']}</code> — حدس: {a['guess']} (+{r})\n"
        await send(update, text, back_btn("a_contest"))
    except ValueError:
        await send(update, "❌ عدد معتبر:"); return CANDLE_END_PRICE
    return ConversationHandler.END

# ═════════════════════════════════════════════════════════════════════════════
# ADMIN — MISSIONS
# ═════════════════════════════════════════════════════════════════════════════
async def a_missions(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    if not is_admin(q.from_user.id): return
    db = load_db()
    kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
        [InlineKeyboardButton("➕ مأموریت جدید", callback_data="mission_add")],
    ]
    for m in db.get("missions", []):
        kb.append([InlineKeyboardButton(f"🗑 {m['title']} (+{m['reward']})", callback_data=f"mission_del_{m['id']}")])
    kb += back_btn("admin_home")
    await edit(q, "🎯 <b>مأموریت‌ها</b>", kb)

async def mission_add_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    await edit(q, "🎯 مأموریت رو با فرمت زیر بنویس:\n<code>عنوان | امتیاز</code>\n\nمثال:\n<code>برنده مسابقه شو | 50</code>",
               back_btn("a_missions"))
    return MISSION_INPUT

async def mission_input(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    raw = update.message.text.strip()
    if "|" not in raw:
        await send(update, "❌ فرمت اشتباه:"); return MISSION_INPUT
    title, reward = raw.split("|", 1)
    db = load_db()
    missions = db.get("missions", [])
    mid = max((m["id"] for m in missions), default=0) + 1
    missions.append({"id": mid, "title": title.strip(), "reward": int(reward.strip()), "active": True})
    db["missions"] = missions
    save_db(db)
    await send(update, f"✅ مأموریت «{title.strip()}» اضافه شد!", back_btn("admin_home"))
    return ConversationHandler.END

async def mission_del(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    mid = int(q.data.split("_")[2])
    db = load_db()
    db["missions"] = [m for m in db.get("missions", []) if m["id"] != mid]
    save_db(db)
    await q.answer("🗑 حذف شد", show_alert=True)
    await a_missions(update, ctx)

# ═════════════════════════════════════════════════════════════════════════════
# ADMIN — VIP EXTEND
# ═════════════════════════════════════════════════════════════════════════════
async def a_vip_ext(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    if not is_admin(q.from_user.id): return
    kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
        [InlineKeyboardButton("👤 تمدید یک کاربر", callback_data="vip_ext_one")],
        [InlineKeyboardButton("👥 تمدید همه کاربران", callback_data="vip_ext_all")],
        back_btn("admin_home")[0],
    ]
    await edit(q, "👑 <b>تمدید VIP</b>", kb)

async def vip_ext_one_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    ctx.user_data["vip_ext_mode"] = "one"
    await edit(q, "👤 آیدی عددی کاربر رو وارد کن:", back_btn("a_vip_ext"))
    return VIP_EXT_UID

async def vip_ext_all_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    ctx.user_data["vip_ext_mode"] = "all"
    ctx.user_data["vip_ext_uid"] = None
    kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
        [InlineKeyboardButton("7 روز", callback_data="vext_days_7"),
         InlineKeyboardButton("15 روز", callback_data="vext_days_15"),
         InlineKeyboardButton("30 روز", callback_data="vext_days_30")],
    ]
    await edit(q, "📅 چند روز تمدید شود؟", kb)
    return VIP_EXT_DAYS

async def vip_ext_uid(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data["vip_ext_uid"] = update.message.text.strip()
    kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
        [InlineKeyboardButton("7 روز", callback_data="vext_days_7"),
         InlineKeyboardButton("15 روز", callback_data="vext_days_15"),
         InlineKeyboardButton("30 روز", callback_data="vext_days_30")],
    ]
    await send(update, "📅 چند روز تمدید شود؟", kb)
    return VIP_EXT_DAYS

async def vip_ext_days(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    from datetime import datetime, timedelta
    days = int(q.data.replace("vext_days_", ""))

    mode = ctx.user_data.get("vip_ext_mode", "one")
    uid = ctx.user_data.get("vip_ext_uid")

    if mode == "all":
        db = load_db()
        vip_extend_all(db, days)
        save_db(db)
        await edit(q, f"✅ همه کاربران VIP {days} روز تمدید شدند.", back_btn("admin_home"))
        return ConversationHandler.END

    uid = int(uid)
    expire = datetime.utcnow() + timedelta(days=days)
    try:
        invite = await ctx.bot.create_chat_invite_link(
            chat_id=PRIVATE_CHANNEL_ID,
            member_limit=1,
            expire_date=expire,
        )
        link = invite.invite_link
    except Exception:
        link = None

    db = load_db()
    vip_extend_user(db, uid, days)
    save_db(db)

    try:
        await ctx.bot.send_message(
            chat_id=uid,
            text=(
                f"👑 VIP فعال شد!\n"
                f"⏳ مدت: {days} روز\n"
                f"🔗 لینک ورود: {link if link else 'خطا'}"
            ),
        )
    except Exception:
        pass

    await edit(q, f"✅ کاربر {uid} — {days} روز تمدید شد.", back_btn("admin_home"))
    return ConversationHandler.END

# ═════════════════════════════════════════════════════════════════════════════
# ADMIN — DASHBOARD / LOGS / LEADERBOARD / PENDING
# ═════════════════════════════════════════════════════════════════════════════
async def a_dashboard(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    if not is_admin(q.from_user.id): return
    db = load_db()
    signals = len(db.get("signals", []))
    broadcasts = len(db.get("broadcast_logs", []))
    discounts = sum(len(v) for v in db.get("discount_pools", {}).values())
    orders = db.get("vip_orders", [])
    pending = sum(1 for o in orders if o.get("status") == "pending")
    approved = sum(1 for o in orders if o.get("status") == "approved")
    users = len(db.get("user_points", {}))
    await edit(q,
        f"📊 <b>داشبورد ادمین</b>\n\n"
        f"👥 کاربران فعال: <b>{users}</b>\n"
        f"💎 VIP فعال: <b>{approved}</b>\n"
        f"⏳ پرداخت معلق: <b>{pending}</b>\n"
        f"📡 سیگنال‌ها: <b>{signals}</b>\n"
        f"📣 بردکست‌ها: <b>{broadcasts}</b>\n"
        f"🎟 کدهای تخفیف: <b>{discounts}</b>\n"
        f"🎯 مأموریت‌ها: <b>{len(db.get('missions',[]))}</b>\n"
        f"📚 دروس: <b>{len(db.get('lessons',[]))}</b>",
        back_btn("admin_home"))

async def a_logs(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    if not is_admin(q.from_user.id): return
    db = load_db()
    logs = db.get("admin_logs", [])[-10:]
    text = "📜 <b>آخرین لاگ‌های ادمین</b>\n\n"
    for l in reversed(logs):
        text += f"🕐 {l['time'][:16]} | {l['action']}\n"
    await edit(q, text or "هیچ لاگی وجود ندارد.", back_btn("admin_home"))

async def a_leaderboard(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    if not is_admin(q.from_user.id): return
    await u_leaderboard(update, ctx)

async def a_pending(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    if not is_admin(q.from_user.id): return
    db = load_db()
    pending = [o for o in db.get("vip_orders", []) if o.get("status") == "pending"]
    if not pending:
        await edit(q, "✅ هیچ پرداخت معلقی وجود ندارد.", back_btn("admin_home")); return
    kb = [
        [InlineKeyboardButton("🚀 ورود به اپ حرفه‌ای", web_app=WebAppInfo(url="https://YOUR-DOMAIN.com/webapp/"))],
    ]
    for o in pending:
        kb.append([
            InlineKeyboardButton(f"✅ تأیید {o['order_id']}", callback_data=f"ap_{o['order_id']}"),
            InlineKeyboardButton(f"❌ رد {o['order_id']}", callback_data=f"re_{o['order_id']}"),
        ])
    kb += back_btn("admin_home")
    text = f"📥 <b>{len(pending)} پرداخت معلق</b>\n\n"
    for o in pending:
        text += f"👤 <code>{o['user_id']}</code> | 💰 {o['price']:,} | 🎟 {o.get('coupon','—')}\n"
    await edit(q, text, kb)

# ═════════════════════════════════════════════════════════════════════════════
# VIP EXTEND HELPERS (referenced from main bot.py)
# ═════════════════════════════════════════════════════════════════════════════
from datetime import datetime, timedelta

def vip_extend_user(db, user_id, days):
    uid = str(user_id)
    now = datetime.now()
    db.setdefault("vip_users", {})
    if uid in db["vip_users"]:
        exp = datetime.fromisoformat(db["vip_users"][uid]["expire"])
        new_exp = exp + timedelta(days=days)
    else:
        new_exp = now + timedelta(days=days)
    db["vip_users"][uid] = {"start": now.isoformat(), "expire": new_exp.isoformat()}

def vip_extend_all(db, days):
    db.setdefault("vip_users", {})
    for uid in db["vip_users"]:
        exp = datetime.fromisoformat(db["vip_users"][uid]["expire"])
        db["vip_users"][uid]["expire"] = (exp + timedelta(days=days)).isoformat()

# ═════════════════════════════════════════════════════════════════════════════
# MAIN
# ═════════════════════════════════════════════════════════════════════════════

# ═══════════════════════════════════════════════════════
# ADMIN — CONTEST STATS PANEL
# ═══════════════════════════════════════════════════════

from collections import Counter


def build_contest_stats(db):
    stats = {}

    # Price contest
    contests = db.get("contests", [])
    active = next((c for c in contests if c.get("active")), None)

    if active:
        participants = active.get("participants", {})
        stats["price"] = {
            "count": len(participants),
            "symbol": active.get("symbol"),
            "avg_guess": (
                sum([p["guess"] for p in participants.values()]) / len(participants)
                if participants else 0
            ),
        }

    # Chart contest
    chart = db.get("chart_contest", {})
    if chart:
        answers = chart.get("answers", [])
        counter = Counter([a["choice"] for a in answers])
        stats["chart"] = {
            "total": len(answers),
            "up": counter.get("UP", 0),
            "down": counter.get("DOWN", 0),
            "flat": counter.get("FLAT", 0),
        }

    return stats


async def a_contest_stats(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()

    db = load_db()
    stats = build_contest_stats(db)

    text = "📊 <b>Contest Statistics Panel</b>\n\n"

    if "price" in stats:
        p = stats["price"]
        text += f"💰 Price Contest\n"
        text += f"👥 Participants: {p['count']}\n"
        text += f"📊 Avg Guess: {round(p['avg_guess'], 5)}\n\n"

    if "chart" in stats:
        c = stats["chart"]
        text += f"📈 Chart Contest\n"
        text += f"Total Votes: {c['total']}\n"
        text += f"UP: {c['up']} | DOWN: {c['down']} | FLAT: {c['flat']}\n"

    await ctx.bot.send_message(chat_id=q.message.chat.id, text=text, parse_mode="HTML")


def main():
    app = Application.builder().token(BOT_TOKEN).build()

    # ── Conversation: خرید VIP
    buy_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(buy_has_coupon, pattern="^buy_has_coupon$"),
                      CallbackQueryHandler(buy_no_coupon, pattern="^buy_no_coupon$")],
        states={
            BUY_COUPON: [MessageHandler(filters.TEXT & ~filters.COMMAND, buy_coupon_text)],
            BUY_RECEIPT: [MessageHandler(filters.PHOTO | filters.TEXT, buy_receipt)],
        },
        fallbacks=[CallbackQueryHandler(home_callback, pattern="^home$")],
        per_message=False,
    )

    # ── Conversation: ماشین‌حساب ریسک
    calc_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(u_calc, pattern="^u_calc$")],
        states={
            CALC_SYMBOL: [CallbackQueryHandler(calc_sym, pattern="^calc_sym_")],
            CALC_BALANCE: [MessageHandler(filters.TEXT & ~filters.COMMAND, calc_balance)],
            CALC_RISK: [
                CallbackQueryHandler(calc_risk_btn, pattern="^calc_risk_"),
                MessageHandler(filters.TEXT & ~filters.COMMAND, calc_risk_text),
            ],
            CALC_ENTRY: [MessageHandler(filters.TEXT & ~filters.COMMAND, calc_entry)],
            CALC_SL: [MessageHandler(filters.TEXT & ~filters.COMMAND, calc_sl)],
        },
        fallbacks=[CallbackQueryHandler(home_callback, pattern="^home$")],
        per_message=False,
    )

    # ── Conversation: سیگنال ادمین
    signal_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(a_signal, pattern="^a_signal$")],
        states={
            SIG_SYMBOL: [CallbackQueryHandler(sig_symbol, pattern="^sig_sym_")],
            SIG_ENTRY: [
                CallbackQueryHandler(sig_type, pattern="^sig_type_"),
                MessageHandler(filters.TEXT & ~filters.COMMAND, sig_entry),
            ],
            SIG_TP: [MessageHandler(filters.TEXT & ~filters.COMMAND, sig_tp)],
            SIG_SL: [MessageHandler(filters.TEXT & ~filters.COMMAND, sig_sl)],
            SIG_RISK: [
                CallbackQueryHandler(sig_risk_btn, pattern="^sig_risk_"),
                MessageHandler(filters.TEXT & ~filters.COMMAND, sig_risk_text),
            ],
            SIG_TARGET: [CallbackQueryHandler(sig_target, pattern="^sig_target_")],
        },
        fallbacks=[CallbackQueryHandler(admin_home, pattern="^admin_home$")],
        per_message=False,
    )

    # ── Conversation: VIP Settings ادمین
    vip_set_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(a_vip_settings, pattern="^a_vip_settings$")],
        states={
            VIP_FIELD: [
                CallbackQueryHandler(vip_field_select, pattern="^vip_set_"),
                MessageHandler(filters.TEXT & ~filters.COMMAND, vip_field_value),
            ],
        },
        fallbacks=[CallbackQueryHandler(admin_home, pattern="^admin_home$")],
        per_message=False,
    )

    # ── Conversation: Discount ادمین
    disc_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(disc_create_start, pattern="^disc_create$"),
                      CallbackQueryHandler(disc_send_start, pattern="^disc_send$")],
        states={
            DISC_PCT: [CallbackQueryHandler(disc_pct_select, pattern="^disc_pct_")],
            DISC_SEND_UID: [MessageHandler(filters.TEXT & ~filters.COMMAND, disc_send_uid)],
            DISC_SEND_PCT: [CallbackQueryHandler(disc_send_pct, pattern="^dsend_pct_")],
        },
        fallbacks=[CallbackQueryHandler(a_disc, pattern="^a_disc$")],
        per_message=False,
    )

    # ── Conversation: آموزش ادمین
    edu_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(edu_add_start, pattern="^edu_add$")],
        states={
            LESSON_INPUT: [MessageHandler(filters.TEXT & ~filters.COMMAND, edu_add_input)],
        },
        fallbacks=[CallbackQueryHandler(a_edu, pattern="^a_edu$")],
        per_message=False,
    )

    # ── Conversation: مسابقه ادمین
    contest_conv = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(contest_start_sym, pattern="^contest_start$"),
            CallbackQueryHandler(contest_end_start, pattern="^contest_end$"),
            CallbackQueryHandler(chart_contest_start, pattern="^chart_start$"),
            CallbackQueryHandler(chart_contest_end, pattern="^chart_end$"),
            CallbackQueryHandler(candle_end_start, pattern="^candle_end$"),
        ],
        states={
            CONTEST_SYMBOL: [CallbackQueryHandler(contest_start_sym_sel, pattern="^cstart_sym_")],
            CONTEST_PRICE_MEDIA: [
                CallbackQueryHandler(contest_price_media_skip, pattern="^contest_price_media_skip$"),
                MessageHandler(filters.PHOTO | (filters.TEXT & ~filters.COMMAND), contest_price_media_input),
            ],
            CONTEST_DUR: [CallbackQueryHandler(contest_start_dur, pattern="^cdur_")],
            CONTEST_END_PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, contest_end_price)],
            CHART_START_INPUT: [MessageHandler(filters.PHOTO | (filters.TEXT & ~filters.COMMAND), chart_contest_input)],
            CHART_END_ANSWER: [MessageHandler(filters.TEXT & ~filters.COMMAND, chart_end_answer)],
            CANDLE_END_PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, candle_end_price)],
        },
        fallbacks=[CallbackQueryHandler(a_contest, pattern="^a_contest$")],
        per_message=False,
    )

    # ── Conversation: مأموریت ادمین
    mission_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(mission_add_start, pattern="^mission_add$")],
        states={
            MISSION_INPUT: [MessageHandler(filters.TEXT & ~filters.COMMAND, mission_input)],
        },
        fallbacks=[CallbackQueryHandler(a_missions, pattern="^a_missions$")],
        per_message=False,
    )

    # ── Conversation: تمدید VIP ادمین
    vip_ext_conv = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(vip_ext_one_start, pattern="^vip_ext_one$"),
            CallbackQueryHandler(vip_ext_all_start, pattern="^vip_ext_all$"),
        ],
        states={
            VIP_EXT_UID: [MessageHandler(filters.TEXT & ~filters.COMMAND, vip_ext_uid)],
            VIP_EXT_DAYS: [CallbackQueryHandler(vip_ext_days, pattern="^vext_days_")],
        },
        fallbacks=[CallbackQueryHandler(a_vip_ext, pattern="^a_vip_ext$")],
        per_message=False,
    )

    # ── Conversation: مسابقه کاربر
    user_contest_conv = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(contest_price_join, pattern="^contest_price$"),
            CallbackQueryHandler(contest_chart_join, pattern="^contest_chart$"),
            CallbackQueryHandler(contest_candle_join, pattern="^contest_candle$"),
        ],
        states={
            GUESS_PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, contest_price_guess)],
            CHART_GUESS: [CallbackQueryHandler(chart_guess_btn, pattern="^chart_guess_")],
            CANDLE_GUESS: [MessageHandler(filters.TEXT & ~filters.COMMAND, candle_guess_text)],
        },
        fallbacks=[CallbackQueryHandler(u_contests, pattern="^u_contests$")],
        per_message=False,
    )

    # ── Register all handlers
    app.add_handler(CommandHandler("start", start))

    # Conversations (باید قبل از عام‌ها ثبت بشن)
    for conv in [buy_conv, calc_conv, signal_conv, vip_set_conv, disc_conv,
                 edu_conv, contest_conv, mission_conv, vip_ext_conv, user_contest_conv]:
        app.add_handler(conv)

    # Simple callbacks
    app.add_handler(CallbackQueryHandler(home_callback,      pattern="^home$"))
    app.add_handler(CallbackQueryHandler(admin_home,         pattern="^admin_home$"))
    app.add_handler(CallbackQueryHandler(u_vip,              pattern="^u_vip$"))
    app.add_handler(CallbackQueryHandler(u_edu,              pattern="^u_edu$"))
    app.add_handler(CallbackQueryHandler(u_price,            pattern="^u_price$"))
    app.add_handler(CallbackQueryHandler(price_fetch,        pattern="^price_"))
    app.add_handler(CallbackQueryHandler(u_score,            pattern="^u_score$"))
    app.add_handler(CallbackQueryHandler(u_contests,         pattern="^u_contests$"))
    app.add_handler(CallbackQueryHandler(u_referral,         pattern="^u_referral$"))
    app.add_handler(CallbackQueryHandler(u_rewards,          pattern="^u_rewards$"))
    app.add_handler(CallbackQueryHandler(redeem_reward,      pattern="^redeem_"))
    app.add_handler(CallbackQueryHandler(u_support,          pattern="^u_support$"))
    app.add_handler(CallbackQueryHandler(u_faq,              pattern="^u_faq$"))
    app.add_handler(CallbackQueryHandler(faq_answer,         pattern="^faq_"))
    app.add_handler(CallbackQueryHandler(u_leaderboard,      pattern="^u_leaderboard$"))
    app.add_handler(CallbackQueryHandler(edu_cat,            pattern="^edu_cat_"))
    app.add_handler(CallbackQueryHandler(edu_lesson,         pattern="^edu_lesson_"))
    app.add_handler(CallbackQueryHandler(admin_approve,      pattern="^ap_"))
    app.add_handler(CallbackQueryHandler(admin_reject,       pattern="^re_"))
    app.add_handler(CallbackQueryHandler(a_disc,             pattern="^a_disc$"))
    app.add_handler(CallbackQueryHandler(disc_list,          pattern="^disc_list$"))
    app.add_handler(CallbackQueryHandler(a_edu,              pattern="^a_edu$"))
    app.add_handler(CallbackQueryHandler(edu_admin_list,     pattern="^edu_admin_list$"))
    app.add_handler(CallbackQueryHandler(edu_del,            pattern="^edu_del_"))
    app.add_handler(CallbackQueryHandler(a_contest,          pattern="^a_contest$"))
    app.add_handler(CallbackQueryHandler(candle_start,       pattern="^candle_start$"))
    app.add_handler(CallbackQueryHandler(a_missions,         pattern="^a_missions$"))
    app.add_handler(CallbackQueryHandler(mission_del,        pattern="^mission_del_"))
    app.add_handler(CallbackQueryHandler(a_vip_ext,          pattern="^a_vip_ext$"))
    app.add_handler(CallbackQueryHandler(a_dashboard,        pattern="^a_dashboard$"))
    app.add_handler(CallbackQueryHandler(a_logs,             pattern="^a_logs$"))
    app.add_handler(CallbackQueryHandler(a_leaderboard,      pattern="^a_leaderboard$"))
    app.add_handler(CallbackQueryHandler(a_pending,          pattern="^a_pending$"))
    app.add_handler(CallbackQueryHandler(a_contest_stats,    pattern="^a_contest_stats$"))

    logger.info("🚀 VordexFX PRO Bot started!")
    app.run_polling()

if __name__ == "__main__":
    main()
