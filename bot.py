import telebot
from telebot import types
import sqlite3
import time
from flask import Flask
from threading import Thread

# ================= সার্ভার জিইয়ে রাখা (Keep Alive) =================
app = Flask('')

@app.route('/')
def home():
    return "I am alive! The Bot is Running..."

def run():
    app.run(host='0.0.0.0', port=8080)

def keep_alive():
    t = Thread(target=run)
    t.start()

# ================= আপনার তথ্য বসান =================
# আপনার টোকেনটি নিচে '...' এর জায়গায় বসাবেন
TOKEN = '8202616081:AAHVmnFyiGNw2yhI1bVE2ZtFTOzo3p5lTwc' 
ADMIN_ID = 8057994286

bot = telebot.TeleBot(TOKEN)

# ================= ডাটাবেস সেটআপ =================
def init_db():
    conn = sqlite3.connect('taskbot.db', check_same_thread=False)
    c = conn.cursor()
    
    # ইউজার টেবিল
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (user_id INTEGER PRIMARY KEY, 
                  balance REAL DEFAULT 0.0,
                  referrer_id INTEGER DEFAULT 0,
                  total_ref_income REAL DEFAULT 0.0)''')
    
    # টাস্ক টেবিল
    c.execute('''CREATE TABLE IF NOT EXISTS tasks
                 (task_id INTEGER PRIMARY KEY AUTOINCREMENT, 
                  creator_id INTEGER, 
                  task_text TEXT, 
                  platform TEXT,
                  needs_screenshot INTEGER, 
                  reward REAL, 
                  count INTEGER)''')
    
    # সম্পন্ন করা কাজের টেবিল
    c.execute('''CREATE TABLE IF NOT EXISTS completed_tasks
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  user_id INTEGER,
                  task_id INTEGER)''')
    
    # পেন্ডিং প্রুফ টেবিল
    c.execute('''CREATE TABLE IF NOT EXISTS proofs
                 (proof_id INTEGER PRIMARY KEY AUTOINCREMENT,
                  task_id INTEGER,
                  worker_id INTEGER,
                  creator_id INTEGER,
                  reward REAL,
                  status TEXT DEFAULT 'pending')''')
                  
    conn.commit()
    conn.close()

init_db()

# ================= সাহায্যকারী ফাংশন =================
def get_balance(user_id):
    conn = sqlite3.connect('taskbot.db', check_same_thread=False)
    c = conn.cursor()
    c.execute("SELECT balance FROM users WHERE user_id=?", (user_id,))
    result = c.fetchone()
    conn.close()
    return result[0] if result else 0.0

def add_balance(user_id, amount):
    conn = sqlite3.connect('taskbot.db', check_same_thread=False)
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO users (user_id, balance, referrer_id, total_ref_income) VALUES (?, 0, 0, 0)", (user_id,))
    c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
    conn.commit()
    conn.close()

def pay_worker_and_referrer(worker_id, amount):
    conn = sqlite3.connect('taskbot.db', check_same_thread=False)
    c = conn.cursor()
    
    # ১. ওয়ার্কার পেমেন্ট
    c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, worker_id))
    
    # ২. রেফার কমিশন (১%)
    c.execute("SELECT referrer_id FROM users WHERE user_id = ?", (worker_id,))
    res = c.fetchone()
    if res and res[0] != 0:
        referrer_id = res[0]
        bonus = amount * 0.01  # ১% কমিশন
        c.execute("UPDATE users SET balance = balance + ?, total_ref_income = total_ref_income + ? WHERE user_id = ?", (bonus, bonus, referrer_id))
        try:
            bot.send_message(referrer_id, f"🎉 আপনার রেফার করা মেম্বার কাজ করেছে! আপনি {bonus:.2f} টাকা বোনাস পেয়েছেন।")
        except:
            pass
            
    conn.commit()
    conn.close()

def deduct_balance(user_id, amount):
    current = get_balance(user_id)
    if current >= amount:
        add_balance(user_id, -amount)
        return True
    return False

# ================= মেইন মেনু =================
def main_menu():
    markup = types.ReplyKeyboardMarkup(row_width=2, resize_keyboard=True)
    btn1 = types.KeyboardButton('💰 ব্যালেন্স')
    btn2 = types.KeyboardButton('💸 ইনকাম করুন')
    btn3 = types.KeyboardButton('📝 কাজ দিন (Post Task)')
    btn4 = types.KeyboardButton('💳 ডিপোজিট')
    btn5 = types.KeyboardButton('👤 প্রোফাইল')
    btn6 = types.KeyboardButton('📢 রেফার করুন')
    markup.add(btn1, btn2, btn3, btn4, btn5, btn6)
    return markup

@bot.message_handler(commands=['start'])
def send_welcome(message):
    user_id = message.chat.id
    args = message.text.split()
    
    conn = sqlite3.connect('taskbot.db', check_same_thread=False)
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
    exists = c.fetchone()
    
    if not exists:
        referrer = 0
        if len(args) > 1:
            try:
                ref_id = int(args[1])
                if ref_id != user_id:
                    referrer = ref_id
            except:
                pass
        c.execute("INSERT INTO users (user_id, balance, referrer_id, total_ref_income) VALUES (?, 0, ?, 0)", (user_id, referrer))
        conn.commit()
        if referrer != 0:
            try:
                bot.send_message(referrer, "🎉 নতুন একজন ইউজার আপনার লিংকে জয়েন করেছে!")
            except:
                pass
    conn.close()
    
    bot.send_message(user_id, "স্বাগতম! টাস্ক কমপ্লিট করে আয় করুন অথবা নিজের কাজ পোস্ট করুন।", reply_markup=main_menu())

# ================= ফিচারসমূহ =================
@bot.message_handler(func=lambda message: message.text == '💰 ব্যালেন্স' or message.text == '👤 প্রোফাইল')
def check_balance_msg(message):
    conn = sqlite3.connect('taskbot.db', check_same_thread=False)
    c = conn.cursor()
    c.execute("SELECT balance, total_ref_income FROM users WHERE user_id=?", (message.chat.id,))
    res = c.fetchone()
    conn.close()
    
    bal = res[0] if res else 0.0
    ref_income = res[1] if res else 0.0
    
    msg = f"🆔 **ইউজার আইডি:** `{message.chat.id}`\n💰 **বর্তমান ব্যালেন্স:** {bal:.2f} টাকা\n👥 **রেফার ইনকাম:** {ref_income:.2f} টাকা"
    bot.reply_to(message, msg, parse_mode='Markdown')

@bot.message_handler(func=lambda message: message.text == '📢 রেফার করুন')
def refer_system(message):
    user_id = message.chat.id
    conn = sqlite3.connect('taskbot.db', check_same_thread=False)
    c = conn.cursor()
    c.execute("SELECT count(*) FROM users WHERE referrer_id=?", (user_id,))
    total_refs = c.fetchone()[0]
    c.execute("SELECT total_ref_income FROM users WHERE user_id=?", (user_id,))
    income = c.fetchone()[0]
    conn.close()
    
    link = f"https://t.me/{bot.get_me().username}?start={user_id}"
    msg = f"📢 **রেফারেল প্রোগ্রাম**\n\nআপনার লিংক দিয়ে কাউকে জয়েন করালে এবং সে কাজ করলে আপনি ১% কমিশন পাবেন।\n\n🔗 **লিংক:** `{link}`\n\n👥 মোট রেফার: {total_refs} জন\n💰 রেফার থেকে আয়: {income:.2f} টাকা"
    bot.send_message(message.chat.id, msg, parse_mode='Markdown')

# পোস্ট টাস্ক লজিক
user_task_data = {}

@bot.message_handler(func=lambda message: message.text == '📝 কাজ দিন (Post Task)')
def post_task_start(message):
    markup = types.InlineKeyboardMarkup()
    btns = [
        types.InlineKeyboardButton("Telegram", callback_data="platform_Telegram"),
        types.InlineKeyboardButton("YouTube", callback_data="platform_YouTube"),
        types.InlineKeyboardButton("Facebook", callback_data="platform_Facebook")
    ]
    markup.add(*btns)
    bot.send_message(message.chat.id, "কোন প্লাটফর্মের কাজ দিতে চান?", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith('platform_'))
def select_platform(call):
    platform = call.data.split('_')[1]
    user_task_data[call.message.chat.id] = {'platform': platform}
    
    if platform == 'Telegram':
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("Auto Check", callback_data="tg_auto"),
                   types.InlineKeyboardButton("Screenshot Proof", callback_data="tg_ss"))
        bot.edit_message_text("টেলিগ্রাম কাজের ধরন সিলেক্ট করুন:", call.message.chat.id, call.message.message_id, reply_markup=markup)
    else:
        user_task_data[call.message.chat.id]['needs_screenshot'] = 1
        msg = bot.send_message(call.message.chat.id, "কাজের লিংক বা বিবরণ দিন:")
        bot.register_next_step_handler(msg, process_task_text)

@bot.callback_query_handler(func=lambda call: call.data in ['tg_auto', 'tg_ss'])
def set_proof_req(call):
    if call.data == 'tg_auto':
        user_task_data[call.message.chat.id]['needs_screenshot'] = 0
        msg = bot.send_message(call.message.chat.id, "চ্যানেল/গ্রুপের লিংক দিন (বটকে অ্যাডমিন করুন):")
    else:
        user_task_data[call.message.chat.id]['needs_screenshot'] = 1
        msg = bot.send_message(call.message.chat.id, "চ্যানেল/গ্রুপের লিংক দিন:")
    bot.register_next_step_handler(msg, process_task_text)

def process_task_text(message):
    user_task_data[message.chat.id]['text'] = message.text
    msg = bot.send_message(message.chat.id, "প্রতি কাজের জন্য কত টাকা খরচ করবেন? (মিনিমাম ০.৫০)")
    bot.register_next_step_handler(msg, process_task_reward)

def process_task_reward(message):
    try:
        cost = float(message.text)
        if cost < 0.50:
            msg = bot.send_message(message.chat.id, "❌ মিনিমাম ০.৫০ টাকা হতে হবে। আবার লিখুন:")
            bot.register_next_step_handler(msg, process_task_reward)
            return
        
        user_task_data[message.chat.id]['cost'] = cost
        user_task_data[message.chat.id]['reward'] = cost * 0.75
        msg = bot.send_message(message.chat.id, "কতজন কাজটি করবে? (সংখ্যা লিখুন):")
        bot.register_next_step_handler(msg, process_task_count)
    except:
        bot.send_message(message.chat.id, "সংখ্যা লিখুন (যেমন: 1.0)।")

def process_task_count(message):
    try:
        count = int(message.text)
        data = user_task_data[message.chat.id]
        total = data['cost'] * count
        
        if deduct_balance(message.chat.id, total):
            conn = sqlite3.connect('taskbot.db', check_same_thread=False)
            c = conn.cursor()
            c.execute("INSERT INTO tasks (creator_id, task_text, platform, needs_screenshot, reward, count) VALUES (?, ?, ?, ?, ?, ?)",
                      (message.chat.id, data['text'], data['platform'], data['needs_screenshot'], data['reward'], count))
            conn.commit()
            conn.close()
            bot.send_message(message.chat.id, f"✅ টাস্ক পোস্ট হয়েছে!\nমোট খরচ: {total} টাকা।")
        else:
            bot.send_message(message.chat.id, f"❌ আপনার ব্যালেন্স নেই! প্রয়োজন {total} টাকা।")
    except:
        bot.send_message(message.chat.id, "ভুল হয়েছে। আবার চেষ্টা করুন।")

# ইনকাম লজিক
@bot.message_handler(func=lambda message: message.text == '💸 ইনকাম করুন')
def earn_money(message):
    user_id = message.chat.id
    conn = sqlite3.connect('taskbot.db', check_same_thread=False)
    c = conn.cursor()
    c.execute("SELECT * FROM tasks WHERE count > 0 AND task_id NOT IN (SELECT task_id FROM completed_tasks WHERE user_id = ?) ORDER BY task_id DESC LIMIT 1", (user_id,))
    task = c.fetchone()
    conn.close()
    
    if task:
        markup = types.InlineKeyboardMarkup()
        if task[4] == 0: # needs_screenshot
             markup.add(types.InlineKeyboardButton("Join & Check ✅", callback_data=f"check_tg_{task[0]}"))
        else:
             markup.add(types.InlineKeyboardButton("Submit Proof 📸", callback_data=f"proof_{task[0]}"))
             
        bot.send_message(user_id, f"📝 **নতুন কাজ!**\n\nপ্লাটফর্ম: {task[3]}\nটাকা: {task[5]:.2f}\nবিবরণ: {task[2]}", reply_markup=markup, parse_mode='Markdown')
    else:
        bot.send_message(user_id, "⚠️ কোনো কাজ নেই।")

@bot.callback_query_handler(func=lambda call: call.data.startswith('check_tg_'))
def tg_auto_check(call):
    try:
        task_id = int(call.data.split('_')[2])
        conn = sqlite3.connect('taskbot.db', check_same_thread=False)
        c = conn.cursor()
        c.execute("SELECT task_text, reward FROM tasks WHERE task_id=?", (task_id,))
        task = c.fetchone()
        
        username = task[0].split('/')[-1].replace('@', '')
        status = bot.get_chat_member(f"@{username}", call.message.chat.id).status
        if status in ['creator', 'administrator', 'member']:
            complete_task_db(call.message.chat.id, task_id, task[1])
            bot.send_message(call.message.chat.id, f"✅ ভেরিফাইড! {task[1]} টাকা পেয়েছেন।")
            bot.delete_message(call.message.chat.id, call.message.message_id)
        else:
            bot.answer_callback_query(call.id, "❌ জয়েন করেননি!", show_alert=True)
        conn.close()
    except:
        bot.answer_callback_query(call.id, "❌ বট চেক করতে পারছে না।", show_alert=True)

@bot.callback_query_handler(func=lambda call: call.data.startswith('proof_'))
def ask_proof(call):
    task_id = int(call.data.split('_')[1])
    msg = bot.send_message(call.message.chat.id, "📸 কাজের স্ক্রিনশট দিন:")
    bot.register_next_step_handler(msg, process_screenshot, task_id)

def process_screenshot(message, task_id):
    if message.content_type == 'photo':
        conn = sqlite3.connect('taskbot.db', check_same_thread=False)
        c = conn.cursor()
        c.execute("SELECT creator_id, reward, task_text FROM tasks WHERE task_id=?", (task_id,))
        task = c.fetchone()
        
        c.execute("INSERT INTO proofs (task_id, worker_id, creator_id, reward, status) VALUES (?, ?, ?, ?, 'pending')",
                  (task_id, message.chat.id, task[0], task[1]))
        proof_id = c.lastrowid
        conn.commit()
        conn.close()
        
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("Approve", callback_data=f"apr_{proof_id}"),
                   types.InlineKeyboardButton("Reject", callback_data=f"rej_{proof_id}"))
        bot.send_photo(task[0], message.photo[-1].file_id, caption=f"নতুন প্রুফ!\nWorker: {message.chat.id}", reply_markup=markup)
        bot.send_message(message.chat.id, "✅ জমা হয়েছে! মালিক চেক করলে টাকা পাবেন।")

@bot.callback_query_handler(func=lambda call: call.data.startswith(('apr_', 'rej_')))
def handle_approval(call):
    action, proof_id = call.data.split('_')
    conn = sqlite3.connect('taskbot.db', check_same_thread=False)
    c = conn.cursor()
    c.execute("SELECT task_id, worker_id, reward FROM proofs WHERE proof_id=?", (proof_id,))
    proof = c.fetchone()
    
    if action == 'apr':
        complete_task_db(proof[1], proof[0], proof[2])
        bot.edit_message_caption("✅ অ্যাপ্রুভড।", call.message.chat.id, call.message.message_id)
        bot.send_message(proof[1], f"🎉 আপনার কাজ অ্যাপ্রুভ হয়েছে! {proof[2]} টাকা পেয়েছেন।")
    else:
        bot.edit_message_caption("❌ রিজেক্টেড।", call.message.chat.id, call.message.message_id)
    
    c.execute("DELETE FROM proofs WHERE proof_id=?", (proof_id,))
    conn.commit()
    conn.close()

def complete_task_db(user_id, task_id, reward):
    conn = sqlite3.connect('taskbot.db', check_same_thread=False)
    c = conn.cursor()
    c.execute("UPDATE tasks SET count = count - 1 WHERE task_id=?", (task_id,))
    c.execute("INSERT INTO completed_tasks (user_id, task_id) VALUES (?, ?)", (user_id, task_id))
    conn.commit()
    conn.close()
    pay_worker_and_referrer(user_id, reward)

@bot.message_handler(func=lambda message: message.text == '💳 ডিপোজিট')
def deposit_info(message):
    bot.reply_to(message, f"টাকা পাঠাতে অ্যাডমিনকে মেসেজ দিন:\ntg://user?id={ADMIN_ID}")

@bot.message_handler(commands=['addbal'])
def admin_add_balance(message):
    if message.chat.id == ADMIN_ID:
        try:
            parts = message.text.split()
            add_balance(int(parts[1]), float(parts[2]))
            bot.reply_to(message, "✅ ব্যালেন্স অ্যাড হয়েছে।")
        except:
            pass

# সার্ভার রান করা
keep_alive()
bot.polling(none_stop=True)