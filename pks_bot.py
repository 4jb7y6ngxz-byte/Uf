"""
Telegram-бот турнира "ПКС" (Пиксель Counter-Strike)
Клуб: Pixel, ул. Советская 40, 2 этаж
aiogram 3.x, Python 3.11+

Запуск: python pks_bot.py
Перед запуском впишите BOT_TOKEN и ADMIN_IDS ниже.
"""

import asyncio
import json
import logging
import os
import uuid
from datetime import datetime

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)

# ====================== НАСТРОЙКИ ======================

BOT_TOKEN = "8746994897:AAGEe0cKDofDJYimIEsPwSW9d7qFV9CX0s4"
ADMIN_IDS = [8411878656]  # сюда Telegram ID администраторов

TOURNAMENT_NAME = "ПКС"
TOURNAMENT_FULL_NAME = "Пиксель Counter-Strike"
CLUB_ADDRESS = "ул. Советская 40, 2 этаж"
TOURNAMENT_DATE = "3 июня, 12:00"

DATA_FILE = "pks_data.json"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ====================== ХРАНИЛИЩЕ (JSON) ======================


def load_data() -> dict:
    if not os.path.exists(DATA_FILE):
        return {"teams": {}, "matches": {}}
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, FileNotFoundError):
        return {"teams": {}, "matches": {}}


def save_data(data: dict) -> None:
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_team_by_user(user_id: int) -> dict | None:
    data = load_data()
    for team_id, team in data["teams"].items():
        if team.get("captain_id") == user_id:
            return {**team, "id": team_id}
    return None


def add_team(captain_id: int, captain_username: str, team_name: str,
             player1_nick: str, player2_nick: str) -> str:
    data = load_data()
    team_id = str(uuid.uuid4())[:8]
    data["teams"][team_id] = {
        "captain_id": captain_id,
        "captain_username": captain_username,
        "team_name": team_name,
        "player1_nick": player1_nick,
        "player2_nick": player2_nick,
        "status": "active",  # active | withdrawn
        "registered_at": datetime.now().isoformat(),
    }
    save_data(data)
    return team_id


def withdraw_team(user_id: int) -> bool:
    data = load_data()
    for team_id, team in data["teams"].items():
        if team.get("captain_id") == user_id and team.get("status") == "active":
            data["teams"][team_id]["status"] = "withdrawn"
            save_data(data)
            return True
    return False


def get_active_teams() -> dict:
    data = load_data()
    return {tid: t for tid, t in data["teams"].items() if t.get("status") == "active"}


def add_match(team1_id: str, team2_id: str, round_name: str) -> str:
    data = load_data()
    match_id = str(uuid.uuid4())[:8]
    data["matches"][match_id] = {
        "team1_id": team1_id,
        "team2_id": team2_id,
        "round": round_name,
        "score1": None,
        "score2": None,
        "status": "pending",  # pending | finished
    }
    save_data(data)
    return match_id


def set_match_score(match_id: str, score1: int, score2: int) -> None:
    data = load_data()
    if match_id in data["matches"]:
        data["matches"][match_id]["score1"] = score1
        data["matches"][match_id]["score2"] = score2
        data["matches"][match_id]["status"] = "finished"
        save_data(data)


def get_matches() -> dict:
    data = load_data()
    return data["matches"]


def get_team_name(team_id: str) -> str:
    data = load_data()
    team = data["teams"].get(team_id)
    return team["team_name"] if team else "???"


# ====================== FSM СОСТОЯНИЯ ======================


class Registration(StatesGroup):
    team_name = State()
    player1_nick = State()
    player2_nick = State()
    confirm = State()


class AdminMatch(StatesGroup):
    waiting_score = State()


# ====================== КЛАВИАТУРЫ ======================


def main_menu_kb() -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(text="📝 Зарегистрировать команду", callback_data="register")],
        [InlineKeyboardButton(text="👥 Участники", callback_data="participants")],
        [InlineKeyboardButton(text="🏆 Турнирная таблица", callback_data="bracket")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def back_to_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад в меню", callback_data="back_menu")]]
    )


def confirm_registration_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Подтвердить", callback_data="confirm_reg"),
                InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_reg"),
            ]
        ]
    )


def team_card_kb(is_registered: bool, is_withdrawn: bool) -> InlineKeyboardMarkup:
    if is_withdrawn:
        return back_to_menu_kb()
    if is_registered:
        return InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🚫 Отказаться от турнира", callback_data="withdraw")],
                [InlineKeyboardButton(text="⬅️ Назад в меню", callback_data="back_menu")],
            ]
        )
    return back_to_menu_kb()


def withdraw_confirm_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Да, отказаться", callback_data="withdraw_confirm"),
                InlineKeyboardButton(text="❌ Нет, остаться", callback_data="back_menu"),
            ]
        ]
    )


# ====================== АДМИН-КЛАВИАТУРЫ ======================


def admin_menu_kb() -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(text="👥 Все команды", callback_data="admin_teams")],
        [InlineKeyboardButton(text="⚔️ Матчи", callback_data="admin_matches")],
        [InlineKeyboardButton(text="➕ Создать матч", callback_data="admin_new_match")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def admin_matches_kb() -> InlineKeyboardMarkup:
    matches = get_matches()
    buttons = []
    for match_id, m in matches.items():
        t1 = get_team_name(m["team1_id"])
        t2 = get_team_name(m["team2_id"])
        status_icon = "✅" if m["status"] == "finished" else "⏳"
        label = f"{status_icon} {t1} vs {t2}"
        buttons.append([InlineKeyboardButton(text=label, callback_data=f"admin_match_{match_id}")])
    buttons.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="admin_back")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def admin_match_detail_kb(match_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✏️ Ввести счёт", callback_data=f"admin_setscore_{match_id}")],
            [InlineKeyboardButton(text="⬅️ К матчам", callback_data="admin_matches")],
        ]
    )


def admin_pick_team_kb(prefix: str, exclude_id: str | None = None) -> InlineKeyboardMarkup:
    teams = get_active_teams()
    buttons = []
    for team_id, t in teams.items():
        if team_id == exclude_id:
            continue
        buttons.append(
            [InlineKeyboardButton(text=t["team_name"], callback_data=f"{prefix}_{team_id}")]
        )
    buttons.append([InlineKeyboardButton(text="⬅️ Отмена", callback_data="admin_back")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


# ====================== РОУТЕРЫ ======================

user_router = Router()
admin_router = Router()


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


# ---------- /start ----------


@user_router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    text = (
        f"🎮 <b>Pixel Computer Club</b> объявляет —\n\n"
        f"⚔️ Турнир по <b>Counter-Strike</b>\n\n"
        f"📅 <b>{TOURNAMENT_DATE}</b>\n"
        f"📍 Компьютерный клуб Pixel, {CLUB_ADDRESS}\n\n"
        f"Регистрируй команду и приходи биться за победу! 🏆"
    )
    await message.answer(text, reply_markup=main_menu_kb())


@admin_router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    await state.clear()
    await message.answer("🛠 <b>Админ-панель турнира ПКС</b>", reply_markup=admin_menu_kb())


# ---------- Главное меню: навигация ----------


@user_router.callback_query(F.data == "back_menu")
async def cb_back_menu(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    text = (
        f"🎮 <b>Pixel Computer Club</b> объявляет —\n\n"
        f"⚔️ Турнир по <b>Counter-Strike</b>\n\n"
        f"📅 <b>{TOURNAMENT_DATE}</b>\n"
        f"📍 Компьютерный клуб Pixel, {CLUB_ADDRESS}\n\n"
        f"Регистрируй команду и приходи биться за победу! 🏆"
    )
    await callback.message.edit_text(text, reply_markup=main_menu_kb())
    await callback.answer()


# ---------- Участники ----------


@user_router.callback_query(F.data == "participants")
async def cb_participants(callback: CallbackQuery) -> None:
    teams = get_active_teams()
    if not teams:
        text = "Пока никто не зарегистрировался. Будь первым! 🥇"
    else:
        lines = [f"👥 <b>Зарегистрированные команды ({len(teams)})</b>\n"]
        for i, (team_id, t) in enumerate(teams.items(), start=1):
            lines.append(
                f"{i}. <b>{t['team_name']}</b> — {t['player1_nick']} & {t['player2_nick']}"
            )
        text = "\n".join(lines)
    await callback.message.edit_text(text, reply_markup=back_to_menu_kb())
    await callback.answer()


# ---------- Турнирная таблица ----------


@user_router.callback_query(F.data == "bracket")
async def cb_bracket(callback: CallbackQuery) -> None:
    matches = get_matches()
    if not matches:
        text = "🏆 Турнирная сетка пока пуста.\nАдминистратор сформирует её перед началом турнира."
    else:
        rounds: dict[str, list[str]] = {}
        for m in matches.values():
            rounds.setdefault(m["round"], []).append(m)  # type: ignore

        lines = ["🏆 <b>Турнирная таблица — ПКС</b>\n"]
        for round_name, round_matches in rounds.items():
            lines.append(f"\n<b>{round_name}</b>")
            for m in round_matches:
                t1 = get_team_name(m["team1_id"])
                t2 = get_team_name(m["team2_id"])
                if m["status"] == "finished":
                    lines.append(f"  {t1} {m['score1']} : {m['score2']} {t2} ✅")
                else:
                    lines.append(f"  {t1} vs {t2} — ⏳ матч не сыгран")
        text = "\n".join(lines)
    await callback.message.edit_text(text, reply_markup=back_to_menu_kb())
    await callback.answer()


# ---------- Регистрация команды (FSM) ----------


@user_router.callback_query(F.data == "register")
async def cb_register_start(callback: CallbackQuery, state: FSMContext) -> None:
    existing = get_team_by_user(callback.from_user.id)
    if existing and existing.get("status") == "active":
        text = (
            f"✅ Ты уже зарегистрирован!\n\n"
            f"🏷 Команда: <b>{existing['team_name']}</b>\n"
            f"👤 Игрок 1: {existing['player1_nick']}\n"
            f"👤 Игрок 2: {existing['player2_nick']}"
        )
        await callback.message.edit_text(text, reply_markup=team_card_kb(True, False))
        await callback.answer()
        return
    if existing and existing.get("status") == "withdrawn":
        text = "Ты ранее отказался от участия. Чтобы зарегистрироваться снова — напиши администратору."
        await callback.message.edit_text(text, reply_markup=back_to_menu_kb())
        await callback.answer()
        return

    await state.set_state(Registration.team_name)
    await callback.message.edit_text(
        "📝 <b>Регистрация команды</b>\n\nШаг 1/3. Напиши название своей команды:",
        reply_markup=back_to_menu_kb(),
    )
    await callback.answer()


@user_router.message(Registration.team_name)
async def reg_team_name(message: Message, state: FSMContext) -> None:
    name = message.text.strip()
    if not name or len(name) > 50:
        await message.answer("⚠️ Название должно быть от 1 до 50 символов. Попробуй ещё раз:")
        return
    await state.update_data(team_name=name)
    await state.set_state(Registration.player1_nick)
    await message.answer("Шаг 2/3. Напиши никнейм <b>первого</b> игрока:")


@user_router.message(Registration.player1_nick)
async def reg_player1(message: Message, state: FSMContext) -> None:
    nick = message.text.strip()
    if not nick or len(nick) > 40:
        await message.answer("⚠️ Никнейм должен быть от 1 до 40 символов. Попробуй ещё раз:")
        return
    await state.update_data(player1_nick=nick)
    await state.set_state(Registration.player2_nick)
    await message.answer("Шаг 3/3. Напиши никнейм <b>второго</b> игрока:")


@user_router.message(Registration.player2_nick)
async def reg_player2(message: Message, state: FSMContext) -> None:
    nick = message.text.strip()
    if not nick or len(nick) > 40:
        await message.answer("⚠️ Никнейм должен быть от 1 до 40 символов. Попробуй ещё раз:")
        return
    await state.update_data(player2_nick=nick)

    data = await state.get_data()
    text = (
        "📋 <b>Проверь данные перед отправкой:</b>\n\n"
        f"🏷 Команда: <b>{data['team_name']}</b>\n"
        f"👤 Игрок 1: {data['player1_nick']}\n"
        f"👤 Игрок 2: {data['player2_nick']}\n\n"
        "Всё верно?"
    )
    await state.set_state(Registration.confirm)
    await message.answer(text, reply_markup=confirm_registration_kb())


@user_router.callback_query(Registration.confirm, F.data == "confirm_reg")
async def reg_confirm(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    add_team(
        captain_id=callback.from_user.id,
        captain_username=callback.from_user.username or "без username",
        team_name=data["team_name"],
        player1_nick=data["player1_nick"],
        player2_nick=data["player2_nick"],
    )
    await state.clear()

    text = (
        "✅ <b>Команда зарегистрирована!</b>\n\n"
        f"🏷 {data['team_name']} — {data['player1_nick']} & {data['player2_nick']}\n\n"
        "До встречи на турнире! 🎮"
    )
    await callback.message.edit_text(text, reply_markup=back_to_menu_kb())
    await callback.answer("Готово ✅")

    for admin_id in ADMIN_IDS:
        try:
            await callback.bot.send_message(
                admin_id,
                f"🆕 Новая регистрация:\n"
                f"🏷 {data['team_name']}\n"
                f"👤 {data['player1_nick']} & {data['player2_nick']}\n"
                f"От: @{callback.from_user.username or callback.from_user.id}",
            )
        except Exception:
            logger.warning("Не удалось отправить уведомление админу %s", admin_id)


@user_router.callback_query(Registration.confirm, F.data == "cancel_reg")
async def reg_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text(
        "❌ Регистрация отменена. Можешь начать заново в любой момент.",
        reply_markup=back_to_menu_kb(),
    )
    await callback.answer()


# ---------- Отказ от турнира ----------


@user_router.callback_query(F.data == "withdraw")
async def cb_withdraw_ask(callback: CallbackQuery) -> None:
    await callback.message.edit_text(
        "⚠️ Точно хочешь отказаться от участия в турнире?",
        reply_markup=withdraw_confirm_kb(),
    )
    await callback.answer()


@user_router.callback_query(F.data == "withdraw_confirm")
async def cb_withdraw_confirm(callback: CallbackQuery) -> None:
    ok = withdraw_team(callback.from_user.id)
    if ok:
        text = "🚫 Ты отказался от участия в турнире. Если изменишь решение — пиши администратору."
    else:
        text = "Команда не найдена."
    await callback.message.edit_text(text, reply_markup=back_to_menu_kb())
    await callback.answer()


# ====================== АДМИН: УПРАВЛЕНИЕ ======================


@admin_router.callback_query(F.data == "admin_back")
async def admin_cb_back(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        return
    await state.clear()
    await callback.message.edit_text("🛠 <b>Админ-панель турнира ПКС</b>", reply_markup=admin_menu_kb())
    await callback.answer()


@admin_router.callback_query(F.data == "admin_teams")
async def admin_cb_teams(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    data = load_data()
    teams = data["teams"]
    if not teams:
        text = "Команд пока нет."
    else:
        lines = ["👥 <b>Все команды:</b>\n"]
        for i, (team_id, t) in enumerate(teams.items(), start=1):
            status = "✅ активна" if t["status"] == "active" else "🚫 отказ"
            lines.append(
                f"{i}. <b>{t['team_name']}</b> [{status}]\n"
                f"   {t['player1_nick']} & {t['player2_nick']}\n"
                f"   @{t.get('captain_username', '—')} | id:{team_id}"
            )
        text = "\n".join(lines)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="admin_back")]]
    )
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()


@admin_router.callback_query(F.data == "admin_matches")
async def admin_cb_matches(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    matches = get_matches()
    if not matches:
        text = "Матчей пока нет. Создай первый матч кнопкой ниже."
    else:
        text = "⚔️ <b>Матчи турнира</b>\nВыбери матч, чтобы посмотреть детали или ввести счёт:"
    await callback.message.edit_text(text, reply_markup=admin_matches_kb())
    await callback.answer()


@admin_router.callback_query(F.data.startswith("admin_match_"))
async def admin_cb_match_detail(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    match_id = callback.data.replace("admin_match_", "")
    matches = get_matches()
    m = matches.get(match_id)
    if not m:
        await callback.answer("Матч не найден", show_alert=True)
        return
    t1 = get_team_name(m["team1_id"])
    t2 = get_team_name(m["team2_id"])
    if m["status"] == "finished":
        text = f"⚔️ <b>{m['round']}</b>\n\n{t1} {m['score1']} : {m['score2']} {t2} ✅"
    else:
        text = f"⚔️ <b>{m['round']}</b>\n\n{t1} vs {t2}\n⏳ Счёт не введён"
    await callback.message.edit_text(text, reply_markup=admin_match_detail_kb(match_id))
    await callback.answer()


@admin_router.callback_query(F.data.startswith("admin_setscore_"))
async def admin_cb_setscore_start(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        return
    match_id = callback.data.replace("admin_setscore_", "")
    matches = get_matches()
    m = matches.get(match_id)
    if not m:
        await callback.answer("Матч не найден", show_alert=True)
        return
    t1 = get_team_name(m["team1_id"])
    t2 = get_team_name(m["team2_id"])
    await state.set_state(AdminMatch.waiting_score)
    await state.update_data(match_id=match_id)
    await callback.message.edit_text(
        f"✏️ Введи счёт матча в формате <code>X-Y</code>\n\n"
        f"{t1} (X) vs {t2} (Y)\n\nПример: <code>16-12</code>"
    )
    await callback.answer()


@admin_router.message(AdminMatch.waiting_score)
async def admin_msg_setscore(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    raw = message.text.strip().replace(" ", "")
    if "-" not in raw:
        await message.answer("⚠️ Неверный формат. Введи как <code>16-12</code>:")
        return
    parts = raw.split("-")
    if len(parts) != 2 or not all(p.isdigit() for p in parts):
        await message.answer("⚠️ Неверный формат. Введи как <code>16-12</code>:")
        return
    score1, score2 = int(parts[0]), int(parts[1])

    data = await state.get_data()
    match_id = data["match_id"]
    set_match_score(match_id, score1, score2)
    await state.clear()

    matches = get_matches()
    m = matches[match_id]
    t1 = get_team_name(m["team1_id"])
    t2 = get_team_name(m["team2_id"])

    await message.answer(
        f"✅ Счёт сохранён:\n{t1} {score1} : {score2} {t2}",
        reply_markup=admin_menu_kb(),
    )


@admin_router.callback_query(F.data == "admin_new_match")
async def admin_cb_new_match_start(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        return
    teams = get_active_teams()
    if len(teams) < 2:
        await callback.answer("Нужно минимум 2 активные команды", show_alert=True)
        return
    await callback.message.edit_text(
        "➕ <b>Новый матч</b>\n\nВыбери первую команду:",
        reply_markup=admin_pick_team_kb("newmatch_t1"),
    )
    await callback.answer()


@admin_router.callback_query(F.data.startswith("newmatch_t1_"))
async def admin_cb_new_match_team1(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        return
    team1_id = callback.data.replace("newmatch_t1_", "")
    await state.update_data(new_match_team1=team1_id)
    await callback.message.edit_text(
        f"Первая команда: <b>{get_team_name(team1_id)}</b>\n\nВыбери вторую команду:",
        reply_markup=admin_pick_team_kb("newmatch_t2", exclude_id=team1_id),
    )
    await callback.answer()


@admin_router.callback_query(F.data.startswith("newmatch_t2_"))
async def admin_cb_new_match_team2(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        return
    team2_id = callback.data.replace("newmatch_t2_", "")
    fsm_data = await state.get_data()
    team1_id = fsm_data.get("new_match_team1")
    if not team1_id:
        await callback.answer("Сессия истекла, начни заново", show_alert=True)
        await state.clear()
        return

    match_id = add_match(team1_id, team2_id, round_name="Раунд 1")
    await state.clear()

    t1 = get_team_name(team1_id)
    t2 = get_team_name(team2_id)
    await callback.message.edit_text(
        f"✅ Матч создан:\n<b>{t1}</b> vs <b>{t2}</b>",
        reply_markup=admin_menu_kb(),
    )
    await callback.answer()


# ====================== MAIN ======================


async def main() -> None:
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(admin_router)
    dp.include_router(user_router)

    await bot.delete_webhook(drop_pending_updates=True)
    logger.info("Бот ПКС запущен")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
