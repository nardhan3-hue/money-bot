import os
import sqlite3
import matplotlib.pyplot as plt
from datetime import datetime
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
    ContextTypes,
)
from openpyxl import Workbook

# -----------------------------------------
# Get BOT TOKEN from environment variable
# -----------------------------------------
TOKEN = os.environ.get("BOT_TOKEN")
ADMIN_ID = 123456789  # Replace with your Telegram ID if you want admin features

# ---------------- DATABASE ----------------
conn = sqlite3.connect("moneybot.db", check_same_thread=False)
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    type TEXT,
    amount REAL,
    category TEXT,
    date TEXT
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS budgets (
    user_id INTEGER PRIMARY KEY,
    amount REAL
)
""")

conn.commit()

# ---------------- MAIN MENU ----------------
def main_menu():
    keyboard = [
        [InlineKeyboardButton("➕ Add Expense", callback_data="add_expense")],
        [InlineKeyboardButton("💵 Add Income", callback_data="add_income")],
        [InlineKeyboardButton("📊 Monthly Report", callback_data="monthly")],
        [InlineKeyboardButton("📂 Categories", callback_data="categories")],
        [InlineKeyboardButton("📈 Chart", callback_data="chart")],
        [InlineKeyboardButton("🎯 Set Budget", callback_data="set_budget")],
        [InlineKeyboardButton("📥 Export Excel", callback_data="export_excel")],
        [InlineKeyboardButton("🤖 AI Advice", callback_data="ai_advice")],
        [InlineKeyboardButton("🗑 Delete Transaction", callback_data="delete")]
    ]
    return InlineKeyboardMarkup(keyboard)

# ---------------- START ----------------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "💰 Smart Money Bot ULTRA\nChoose an option:",
        reply_markup=main_menu()
    )

# ---------------- BUTTON HANDLER ----------------
async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    data = query.data

    if data == "add_expense":
        context.user_data["type"] = "expense"
        await query.message.reply_text("Enter expense like:\n200 food")

    elif data == "add_income":
        context.user_data["type"] = "income"
        await query.message.reply_text("Enter income like:\n10000 salary")

    elif data == "monthly":
        month_now = datetime.now().strftime("%Y-%m")
        cursor.execute(
            "SELECT type, SUM(amount) FROM transactions WHERE user_id=? AND date LIKE ? GROUP BY type",
            (user_id, f"{month_now}%")
        )
        rows = cursor.fetchall()
        income = 0
        expense = 0
        for r in rows:
            if r[0] == "income":
                income = r[1]
            else:
                expense = r[1]

        await query.message.reply_text(
            f"📊 Monthly Report\nIncome: ₹{income}\nExpense: ₹{expense}\nBalance: ₹{income-expense}",
            reply_markup=main_menu()
        )

    elif data == "categories":
        cursor.execute(
            "SELECT category, SUM(amount) FROM transactions WHERE user_id=? AND type='expense' GROUP BY category",
            (user_id,)
        )
        rows = cursor.fetchall()

        if not rows:
            await query.message.reply_text("No expenses yet.", reply_markup=main_menu())
            return

        msg = "📂 Category Summary\n\n"
        for r in rows:
            msg += f"{r[0]}: ₹{r[1]}\n"

        await query.message.reply_text(msg, reply_markup=main_menu())

    elif data == "chart":
        cursor.execute(
            "SELECT category, SUM(amount) FROM transactions WHERE user_id=? AND type='expense' GROUP BY category",
            (user_id,)
        )
        rows = cursor.fetchall()

        if not rows:
            await query.message.reply_text("No data for chart.", reply_markup=main_menu())
            return

        categories = [r[0] for r in rows]
        amounts = [r[1] for r in rows]

        plt.figure()
        plt.pie(amounts, labels=categories, autopct="%1.1f%%")
        plt.title("Expense Distribution")
        plt.savefig("chart.png")
        plt.close()

        await query.message.reply_photo(photo=open("chart.png", "rb"), reply_markup=main_menu())

    elif data == "set_budget":
        context.user_data["set_budget"] = True
        await query.message.reply_text("Enter budget amount:")

    elif data == "export_excel":
        await export_excel(query, user_id)

    elif data == "ai_advice":
        await ai_advice(query, user_id)

    elif data == "delete":
        cursor.execute(
            "SELECT id, amount, category FROM transactions WHERE user_id=? ORDER BY id DESC LIMIT 5",
            (user_id,)
        )
        rows = cursor.fetchall()

        if not rows:
            await query.message.reply_text("No transactions to delete.", reply_markup=main_menu())
            return

        msg = "Reply with ID to delete:\n\n"
        for r in rows:
            msg += f"ID:{r[0]} ₹{r[1]} {r[2]}\n"

        context.user_data["delete"] = True
        await query.message.reply_text(msg)

# ---------------- MESSAGE HANDLER ----------------
async def message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    text = update.message.text

    if "type" in context.user_data:
        try:
            amount, category = text.split()
            amount = float(amount)
            t_type = context.user_data["type"]
            date = datetime.now().strftime("%Y-%m-%d")

            cursor.execute(
                "INSERT INTO transactions (user_id, type, amount, category, date) VALUES (?, ?, ?, ?, ?)",
                (user_id, t_type, amount, category, date)
            )
            conn.commit()

            # Budget warning
            if t_type == "expense":
                cursor.execute("SELECT amount FROM budgets WHERE user_id=?", (user_id,))
                budget = cursor.fetchone()
                if budget:
                    cursor.execute(
                        "SELECT SUM(amount) FROM transactions WHERE user_id=? AND type='expense'",
                        (user_id,)
                    )
                    total_expense = cursor.fetchone()[0] or 0
                    if total_expense > budget[0]:
                        await update.message.reply_text("⚠ Budget Exceeded!")

            await update.message.reply_text("✅ Transaction Added!", reply_markup=main_menu())
            context.user_data.pop("type")
        except:
            await update.message.reply_text("Invalid format. Example:\n200 food")

    elif "set_budget" in context.user_data:
        try:
            amount = float(text)
            cursor.execute(
                "INSERT OR REPLACE INTO budgets (user_id, amount) VALUES (?, ?)",
                (user_id, amount)
            )
            conn.commit()
            await update.message.reply_text("🎯 Budget Set!", reply_markup=main_menu())
            context.user_data.pop("set_budget")
        except:
            await update.message.reply_text("Enter valid number.")

    elif "delete" in context.user_data:
        try:
            trans_id = int(text)
            cursor.execute("DELETE FROM transactions WHERE id=? AND user_id=?", (trans_id, user_id))
            conn.commit()
            await update.message.reply_text("🗑 Deleted!", reply_markup=main_menu())
            context.user_data.pop("delete")
        except:
            await update.message.reply_text("Enter valid ID.")

# ---------------- EXCEL EXPORT ----------------
async def export_excel(query, user_id):
    cursor.execute(
        "SELECT type, amount, category, date FROM transactions WHERE user_id=?",
        (user_id,)
    )
    rows = cursor.fetchall()

    if not rows:
        await query.message.reply_text("No data to export.", reply_markup=main_menu())
        return

    wb = Workbook()
    ws = wb.active
    ws.append(["Type", "Amount", "Category", "Date"])

    for r in rows:
        ws.append(r)

    file_name = "expenses.xlsx"
    wb.save(file_name)

    await query.message.reply_document(document=open(file_name, "rb"), reply_markup=main_menu())

# ---------------- AI ADVICE ----------------
async def ai_advice(query, user_id):
    cursor.execute(
        "SELECT category, SUM(amount) FROM transactions WHERE user_id=? AND type='expense' GROUP BY category",
        (user_id,)
    )
    rows = cursor.fetchall()

    if not rows:
        await query.message.reply_text("No data for advice.", reply_markup=main_menu())
        return

    total = sum(r[1] for r in rows)
    advice = "🤖 AI Spending Advice\n\n"

    for r in rows:
        percent = (r[1] / total) * 100
        if percent > 40:
            advice += f"⚠ High spending on {r[0]} ({percent:.1f}%)\n"
        else:
            advice += f"✅ {r[0]} spending normal ({percent:.1f}%)\n"

    await query.message.reply_text(advice, reply_markup=main_menu())

# ---------------- MAIN ----------------
if __name__ == "__main__":
    app = ApplicationBuilder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message_handler))

    app.run_polling()