import telebot
import sqlite3
import time
from telebot import types
from config import TOKEN

bot = telebot.TeleBot(TOKEN)

# --- 1. BAZA (MULTI-CHAT) ---
def init_db():
    conn = sqlite3.connect('asuka_gang.db')
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            chat_id INTEGER,
            user_id INTEGER,
            name TEXT,
            added_count INTEGER DEFAULT 0,
            warns INTEGER DEFAULT 0,
            PRIMARY KEY (chat_id, user_id)
        )
    ''')
    conn.commit()
    conn.close()

def update_user(chat_id, user_id, name=None, added=0, warn=0):
    conn = sqlite3.connect('asuka_gang.db')
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO users (chat_id, user_id, name) VALUES (?, ?, ?)", 
                   (chat_id, user_id, name))
    
    if name:
        cursor.execute("UPDATE users SET name = ?, added_count = added_count + ?, warns = warns + ? WHERE chat_id = ? AND user_id = ?", 
                       (name, added, warn, chat_id, user_id))
    else:
        cursor.execute("UPDATE users SET added_count = added_count + ?, warns = warns + ? WHERE chat_id = ? AND user_id = ?", 
                       (added, warn, chat_id, user_id))
    
    cursor.execute("SELECT name, added_count, warns FROM users WHERE chat_id = ? AND user_id = ?", (chat_id, user_id))
    res = cursor.fetchone()
    conn.commit()
    conn.close()
    return res

# --- 2. TEKSHIRUVLAR ---
def is_admin(chat_id, user_id):
    if chat_id > 0: return False
    status = bot.get_chat_member(chat_id, user_id).status
    return status in ['administrator', 'creator']

# --- 3. TUGMALAR ---
def admin_buttons(chat_id, target_id):
    markup = types.InlineKeyboardMarkup(row_width=2)
    unban = types.InlineKeyboardButton("🔓 Unban", callback_data=f"unb_{chat_id}_{target_id}")
    unmute = types.InlineKeyboardButton("🔊 Unmute", callback_data=f"unm_{chat_id}_{target_id}")
    delwarn = types.InlineKeyboardButton("🛡️ Warn-0", callback_data=f"clw_{chat_id}_{target_id}")
    markup.add(unban, unmute, delwarn)
    return markup

# --- 4. START VA ADMIN BUYRUQLARI ---

@bot.message_handler(commands=['start'])
def start_handler(message):
    if message.chat.type == 'private':
        markup = types.InlineKeyboardMarkup()
        bot_username = bot.get_me().username
        add_url = f"https://t.me/{bot_username}?startgroup=true"
        markup.add(types.InlineKeyboardButton("➕ Botni guruhga qo'shish", url=add_url))
        markup.add(types.InlineKeyboardButton("📜 Qoidalar", url="https://telegra.ph/Asuka-boti-qoidalari-02-21"))
        bot.send_message(message.chat.id, "👋 Salom! Men ASUKA Gang botiman. Meni guruhingizga qo'shing!", reply_markup=markup, parse_mode='Markdown')

# BAN buyrug'i
@bot.message_handler(commands=['ban'])
def ban_user(message):
    if not is_admin(message.chat.id, message.from_user.id): return
    if not message.reply_to_message:
        bot.reply_to(message, "Ban qilish uchun foydalanuvchining xabariga reply qiling.")
        return
    
    target = message.reply_to_message.from_user
    bot.ban_chat_member(message.chat.id, target.id)
    bot.send_message(message.chat.id, f"❌ <b>{target.first_name}</b> guruhdan haydaldi (Banned).", 
                     reply_markup=admin_buttons(message.chat.id, target.id), parse_mode='HTML')

# MUTE buyrug'i
@bot.message_handler(commands=['mute'])
def mute_user(message):
    if not is_admin(message.chat.id, message.from_user.id): return
    if not message.reply_to_message:
        bot.reply_to(message, "Mute qilish uchun foydalanuvchining xabariga reply qiling.")
        return
    
    target = message.reply_to_message.from_user
    bot.restrict_chat_member(message.chat.id, target.id, can_send_messages=False)
    bot.send_message(message.chat.id, f"🔇 <b>{target.first_name}</b> yozish huquqidan mahrum qilindi (Muted).", 
                     reply_markup=admin_buttons(message.chat.id, target.id), parse_mode='HTML')

# WARN buyrug'i
@bot.message_handler(commands=['warn'])
def warn_handler(message):
    if not is_admin(message.chat.id, message.from_user.id): return
    if not message.reply_to_message: return
    
    target = message.reply_to_message.from_user
    res = update_user(message.chat.id, target.id, name=target.first_name, warn=1)
    current_warns = res[2]

    if current_warns >= 3:
        bot.ban_chat_member(message.chat.id, target.id)
        bot.send_message(message.chat.id, f"❌ <b>{target.first_name}</b> ban qilindi (3/3 warn)!", 
                         reply_markup=admin_buttons(message.chat.id, target.id), parse_mode='HTML')
        update_user(message.chat.id, target.id, warn=-current_warns)
    else:
        bot.send_message(message.chat.id, f"⚠️ <b>{target.first_name}</b>, ogohlantirish ({current_warns}/3)",
                         reply_markup=admin_buttons(message.chat.id, target.id), parse_mode='HTML')

# --- 5. QOLGAN FUNKSIYALAR (Addstats, Callback, Tracking) ---

@bot.message_handler(commands=['addstats'])
def top_adders(message):
    if message.chat.type == 'private': return
    conn = sqlite3.connect('asuka_gang.db')
    cursor = conn.cursor()
    cursor.execute("SELECT name, added_count FROM users WHERE chat_id = ? AND added_count > 0 ORDER BY added_count DESC LIMIT 10", (message.chat.id,))
    rows = cursor.fetchall()
    conn.close()
    if not rows: return bot.reply_to(message, "Hozircha hech kim odam qo'shmagan.")
    text = f"🏆 <b>{message.chat.title} Top 10:</b>\n\n"
    for i, row in enumerate(rows, 1): text += f"{i}. {row[0]} — {row[1]} ta\n"
    bot.send_message(message.chat.id, text, parse_mode='HTML')

@bot.callback_query_handler(func=lambda call: True)
def handle_query(call):
    data = call.data.split('_')
    action, cid, uid = data[0], int(data[1]), int(data[2])
    if not is_admin(call.message.chat.id, call.from_user.id):
        bot.answer_callback_query(call.id, "❌ Siz admin emassiz!", show_alert=True)
        return
    if action == "unb":
        bot.unban_chat_member(cid, uid, only_if_banned=True)
        bot.edit_message_text("✅ Bandan olindi.", call.message.chat.id, call.message.message_id)
    elif action == "unm":
        bot.restrict_chat_member(cid, uid, can_send_messages=True, can_send_media_messages=True, can_send_other_messages=True, can_add_web_page_previews=True)
        bot.edit_message_text("🔊 Ovoz berish tiklandi.", call.message.chat.id, call.message.message_id)
    elif action == "clw":
        conn = sqlite3.connect('asuka_gang.db')
        conn.execute("UPDATE users SET warns = 0 WHERE chat_id = ? AND user_id = ?", (cid, uid))
        conn.commit()
        conn.close()
        bot.edit_message_text("🛡️ Warnlar tozalandi.", call.message.chat.id, call.message.message_id)

@bot.message_handler(content_types=['new_chat_members'])
def welcome_track(message):
    inviter = message.from_user
    update_user(message.chat.id, inviter.id, name=inviter.first_name, added=len(message.new_chat_members))
    for member in message.new_chat_members:
        user_link = f'<a href="tg://user?id={member.id}">{member.first_name}</a>'
        bot.send_message(message.chat.id, f"Assalomu alaykum {user_link}!\n<b>{message.chat.title}</b> chatiga xush kelibsiz! ✨", parse_mode='HTML')

@bot.message_handler(func=lambda m: True)
def track_all(message):
    if message.chat.type != 'private':
        update_user(message.chat.id, message.from_user.id, name=message.from_user.first_name)

if __name__ == "__main__":
    init_db()
    print("ASUKA Gang Bot ishga tushdi...")
    bot.infinity_polling()