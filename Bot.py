# -*- coding: utf-8 -*-
import os
import re
import time
import threading
import requests
from urllib.parse import urlparse, parse_qs
from dotenv import load_dotenv
import telebot
from telebot import types
from flask import Flask, request

# ================== LOAD ENV VARIABLES ==================
load_dotenv()

TELEGRAM_TOKEN_BOT = os.getenv('TELEGRAM_BOT_TOKEN')
ALIEXPRESS_API_PUBLIC = os.getenv('ALIEXPRESS_API_PUBLIC')
ALIEXPRESS_API_SECRET = os.getenv('ALIEXPRESS_API_SECRET')
ALIEXPRESS_TRACKING_ID = os.getenv('ALIEXPRESS_TRACKING_ID')
ALIEXPRESS_SERVER_URL = "https://api-sg.aliexpress.com/sync"  # Default server URL
PORT = int(os.environ.get("PORT", 3000))  # For Replit / Render

if not TELEGRAM_TOKEN_BOT or not ALIEXPRESS_API_PUBLIC or not ALIEXPRESS_API_SECRET or not ALIEXPRESS_TRACKING_ID:
    print("❌ Missing environment variables! Check your .env file")
    exit(1)

bot = telebot.TeleBot(TELEGRAM_TOKEN_BOT)

# ================== ALIEXPRESS SDK ==================
from iop_sdk import IopClient, IopRequest  # تأكد من رفع ملف iop_sdk.py على Replit

aliexpress_client = IopClient(
    server_url=ALIEXPRESS_SERVER_URL,
    app_key=ALIEXPRESS_API_PUBLIC,
    app_secret=ALIEXPRESS_API_SECRET
)

# ================== HELPERS ==================
def api_safe_call(func, *args, **kwargs):
    time.sleep(0.6)
    try:
        return func(*args, **kwargs)
    except Exception as e:
        print("⚠️ API ERROR — Retrying...", e)
        time.sleep(1)
        return func(*args, **kwargs)

def resolve_full_redirect_chain(link):
    try:
        response = requests.get(link, allow_redirects=True, timeout=10, headers={'User-Agent':'Mozilla/5.0'})
        final_url = response.url
        parsed_url = urlparse(final_url)
        params = parse_qs(parsed_url.query)
        if 'redirectUrl' in params:
            return params['redirectUrl'][0]
        return final_url
    except:
        return link

def extract_product_id(link):
    resolved_link = resolve_full_redirect_chain(link)
    match = re.search(r'/item/(\d+)\.html', resolved_link)
    if match: return match.group(1)
    match_alt = re.search(r'productIds=(\d+)', resolved_link)
    if match_alt: return match_alt.group(1)
    match_long = re.search(r'(\d{13,})', resolved_link)
    if match_long: return match_long.group(1)
    return None

def generate_affiliate_links(product_id, original_link):
    try:
        coin_link = f"https://m.aliexpress.com/p/coin-index/index.html?_immersiveMode=true&from=syicon&productIds={product_id}"
        bundle_link = f"https://star.aliexpress.com/share/share.htm?platform=AE&businessType=ProductDetail&redirectUrl={original_link}?sourceType=560&aff_fcid="
        super_link_resp = api_safe_call(aliexpress_client.execute, IopRequest("aliexpress.affiliate.link.generate"))
        limit_link_resp = api_safe_call(aliexpress_client.execute, IopRequest("aliexpress.affiliate.link.generate"))
        super_link = super_link_resp.body.get('promotion_link', original_link)
        limit_link = limit_link_resp.body.get('promotion_link', original_link)
        return {"coin": coin_link, "bundle": bundle_link, "super": super_link, "limit": limit_link}
    except Exception as e:
        print("⚠️ Failed to generate affiliate links:", e)
        return {"coin": original_link, "bundle": original_link, "super": original_link, "limit": original_link}

def extract_link(text):
    match = re.findall(r'https?://\S+', text)
    return match[0] if match else None

# ================== PROCESS LINK ==================
def process_link(message, message_id, link):
    product_id = extract_product_id(link)
    if not product_id:
        bot.send_message(message.chat.id, '❌ لم أتمكن من استخراج المنتج.')
        return
    links = generate_affiliate_links(product_id, link)

    keyboard_dynamic = types.InlineKeyboardMarkup(row_width=1)
    keyboard_dynamic.add(types.InlineKeyboardButton("💰 تخفيض العملات", url=links["coin"]))
    keyboard_dynamic.add(types.InlineKeyboardButton("📦 رابط الحزمة", url=links["bundle"]))
    keyboard_dynamic.add(types.InlineKeyboardButton("💎 سوبر", url=links["super"]))
    keyboard_dynamic.add(types.InlineKeyboardButton("🔥 محدود", url=links["limit"]))
    keyboard_dynamic.add(types.InlineKeyboardButton("❤️ اشترك في القناة", url="https://t.me/hmida92"))

    try: bot.delete_message(message.chat.id, message_id)
    except: pass

    bot.send_message(message.chat.id,
                     f"📦 المنتج: {product_id}\n💰 روابط التخفيض جاهزة!",
                     reply_markup=keyboard_dynamic)

# ================== BOT HANDLERS ==================
@bot.message_handler(commands=['start'])
def welcome_user(message):
    text = (
        "👋 أهلاً ومرحباً بك في *بوت النقاط (Coins Bot)*\n\n"
        "🎯 مهمته زيادة نسبة التخفيض بالنقاط *(العملات)* حتى 55٪!\n\n"
        "📦 أرسل رابط المنتج من AliExpress وسأجهز لك روابط التخفيض والعروض 👇"
    )
    keyboard_start = types.InlineKeyboardMarkup(row_width=1)
    keyboard_start.add(
        types.InlineKeyboardButton("⭐️ صفحة مراجعة وجمع النقاط يوميا ⭐️", url="https://s.click.aliexpress.com/e/_DdwUZVd"),
        types.InlineKeyboardButton("❤️ اشترك في القناة للمزيد من العروض ❤️", url="https://t.me/hmida92")
    )
    bot.send_message(message.chat.id, text, parse_mode="Markdown", reply_markup=keyboard_start)

@bot.message_handler(func=lambda message: True)
def handle_message(message):
    link = extract_link(message.text)
    if link and "aliexpress.com" in link:
        sent_msg = bot.send_message(message.chat.id, '⏳ جاري تجهيز العروض...')
        threading.Thread(target=process_link, args=(message, sent_msg.message_id, link)).start()
    else:
        bot.send_message(message.chat.id, "❌ يرجى إرسال رابط منتج من AliExpress.")

# ================== FLASK APP FOR UPTIME ROBOT ==================
app = Flask(__name__)

@app.route('/')
def home():
    return "CoinsBot is running!", 200

@app.route('/webhook', methods=['POST'])
def webhook():
    update = telebot.types.Update.de_json(request.get_data().decode('UTF-8'))
    bot.process_new_updates([update])
    return 'OK', 200

# ================== RUN BOT ==================
def run_polling():
    bot.infinity_polling(none_stop=True)

if __name__ == "__main__":
    print("🤖 Starting AliExpress Telegram Bot...")
    # تشغيل البوت في Thread مع Flask
    threading.Thread(target=run_polling, daemon=True).start()
    app.run(host='0.0.0.0', port=PORT)
