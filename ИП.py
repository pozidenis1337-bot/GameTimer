#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Game Timer — трекер игрового времени с конвертацией часов в эквивалент реальных навыков.

Индивидуальный проект: «Разработка десктоп-приложения для автоматического учёта
игрового времени и визуализации его альтернативной ценности в виде освоенных навыков».

Модули:
  1. Фоновый мониторинг процессов  — psutil, опрос каждые 2 секунды.
  2. Настраиваемый секундомер      — tkinter, окно поверх всех окон (topmost).
  3. Локальная база статистики     — SQLite (~/.game_time_tracker/stats.db).
  4. Справочник достижений         — ACHIEVEMENTS и COUNTERS, перевод часов в достижения.
  5. Темы и настройки внешнего вида — settings.json.
  6. Вкладка «Сессии»              — подробный список игровых сессий с удалением ошибочных.
  7. Иконка в трее и хоткей         — pystray / keyboard (необязательные модули, без них — без трея).

Запуск:  pip install psutil   →   python game_time_tracker.py
"""

import colorsys
import ctypes
import hashlib
import json
import math
import os
import re
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
import shutil
import sqlite3
import struct
import subprocess
import threading
import sys
import time
import wave
import tkinter as tk
from datetime import date, datetime, time as dtime, timedelta
from tkinter import colorchooser, filedialog, messagebox, ttk
from tkinter import font as tkfont

import psutil

# ----------------------------------------------------------------------------
# Настройки
# ----------------------------------------------------------------------------
def resource_path(*parts: str) -> str:
    """Путь к ресурсу в исходном запуске и внутри сборки PyInstaller."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return str(base.joinpath(*parts))


APP_ICON_PNG_PATH = resource_path("assets", "GameTimer.png")
APP_ICON_ICO_PATH = resource_path("assets", "GameTimer.ico")

APP_DIR = os.path.join(os.path.expanduser("~"), ".game_time_tracker")
DB_PATH = os.path.join(APP_DIR, "stats.db")
CFG_PATH = os.path.join(APP_DIR, "games.json")
SETTINGS_PATH = os.path.join(APP_DIR, "settings.json")
POLL_MS = 2000        # интервал опроса процессов (точность учёта ≈ 2 с)
CONFIRM_POLLS = 2     # сколько опросов подряд процесс должен быть виден, чтобы начать сессию
MIN_SESSION_SEC = 30  # сессии короче этого времени считаются ложными и удаляются
REQUIRE_WINDOW = True  # считать игрой только процесс с видимым окном (Windows)

APP_VERSION = "1.0.0"
GITHUB_REPOSITORY = "YOUR_GITHUB_USERNAME/GameTimer"  # замените на owner/repository
UPDATE_CHECK_INTERVAL_SEC = 6 * 60 * 60
GAME_CATALOG_VERSION = 2
GAME_CATALOG_MIGRATION_ADDITIONS = {
    'rainbowsix.exe', 'rainbowsix_vulkan.exe', 'escapefromtarkov.exe', 'warthunder.exe', 'destiny2.exe', 'warframe.x64.exe', 'ffxiv_dx11.exe', 'wow.exe', 'diablo iv.exe', 'pathofexile.exe', 'pathofexile_x64.exe', 'bg3.exe', 'bg3_dx11.exe', 'skyrimse.exe', 'fallout4.exe', 'fallout76.exe', 'starfield.exe', 'cyberpunk2077.exe', 'rdr2.exe', 'witcher3.exe', 'hogwartslegacy.exe', 'forzahorizon5.exe', 'forzahorizon4.exe', 'acvalhalla.exe', 'acmirage.exe', 'monsterhunterworld.exe', 'monsterhunterrise.exe', 'sekiro.exe', 'darksoulsiii.exe', 'armoredcore6.exe', 'liesofp.exe', 'hades.exe', 'hades2.exe', 'deadcells.exe', 'hollow_knight.exe', 'stardew valley.exe', 'terraria.exe', 'valheim.exe', 'rustclient.exe', 'dayz_x64.exe', '7daystodie.exe', 'lethal company.exe', 'phasmophobia.exe', 'among us.exe', 'content warning.exe', 'sonsoftheforest.exe', 'theforest.exe', 'subnautica.exe', 'nomanssky.exe', 'arkascended.exe', 'palworld-win64-shipping.exe', 'enshrouded.exe', 'projectzomboid64.exe', "don't starve together.exe", 'factorio.exe', 'factorygame-win64-shipping.exe', 'dspgame.exe', 'cities.exe', 'cities2.exe', 'civilizationvi.exe', 'civilizationvii.exe', 'stellaris.exe', 'eu4.exe', 'hoi4.exe', 'victoria3.exe', 'warhammer3.exe', 'bannerlord.exe', 'anno1800.exe', 'rimworldwin64.exe', 'oxygennotincluded.exe', 'eurotrucks2.exe', 'snowrunner.exe', 'beamng.drive.x64.exe', 'ts4_x64.exe', 'planetzoo.exe', 'planetcoaster2.exe', 'deadbydaylight-win64-shipping.exe', 'paladins.exe', 'smite.exe', 'left4dead2.exe', 'garrysmod.exe', 'unturned.exe'
}
LEGACY_DEFAULT_GAMES = ['cs2.exe', 'csgo.exe', 'dota2.exe', 'valorant-win64-shipping.exe', 'robloxplayerbeta.exe', 'fortniteclient-win64-shipping.exe', 'gta5.exe', 'leagueoflegends.exe', 'league of legends.exe', 'genshinimpact.exe', 'rocketleague.exe', 'r5apex.exe', 'worldoftanks.exe', 'minecraft.windows.exe', 'eldenring.exe', 'overwatch.exe', 'pubg.exe', 'tlauncher.exe']

GAME_NAMES = {
    'cs2.exe': 'Counter-Strike 2',
    'csgo.exe': 'CS:GO',
    'dota2.exe': 'Dota 2',
    'valorant-win64-shipping.exe': 'VALORANT',
    'robloxplayerbeta.exe': 'Roblox',
    'fortniteclient-win64-shipping.exe': 'Fortnite',
    'gta5.exe': 'GTA V',
    'leagueoflegends.exe': 'League of Legends',
    'league of legends.exe': 'League of Legends',
    'genshinimpact.exe': 'Genshin Impact',
    'rocketleague.exe': 'Rocket League',
    'r5apex.exe': 'Apex Legends',
    'worldoftanks.exe': 'World of Tanks',
    'minecraft.windows.exe': 'Minecraft',
    'eldenring.exe': 'Elden Ring',
    'overwatch.exe': 'Overwatch',
    'pubg.exe': 'PUBG: Battlegrounds',
    'tlauncher.exe': 'Minecraft (TLauncher)',
    'rainbowsix.exe': 'Tom Clancy’s Rainbow Six Siege',
    'rainbowsix_vulkan.exe': 'Tom Clancy’s Rainbow Six Siege',
    'escapefromtarkov.exe': 'Escape from Tarkov',
    'warthunder.exe': 'War Thunder',
    'destiny2.exe': 'Destiny 2',
    'warframe.x64.exe': 'Warframe',
    'ffxiv_dx11.exe': 'Final Fantasy XIV',
    'wow.exe': 'World of Warcraft',
    'diablo iv.exe': 'Diablo IV',
    'pathofexile.exe': 'Path of Exile',
    'pathofexile_x64.exe': 'Path of Exile',
    'bg3.exe': 'Baldur’s Gate 3',
    'bg3_dx11.exe': 'Baldur’s Gate 3',
    'skyrimse.exe': 'The Elder Scrolls V: Skyrim Special Edition',
    'fallout4.exe': 'Fallout 4',
    'fallout76.exe': 'Fallout 76',
    'starfield.exe': 'Starfield',
    'cyberpunk2077.exe': 'Cyberpunk 2077',
    'rdr2.exe': 'Red Dead Redemption 2',
    'witcher3.exe': 'The Witcher 3: Wild Hunt',
    'hogwartslegacy.exe': 'Hogwarts Legacy',
    'forzahorizon5.exe': 'Forza Horizon 5',
    'forzahorizon4.exe': 'Forza Horizon 4',
    'acvalhalla.exe': 'Assassin’s Creed Valhalla',
    'acmirage.exe': 'Assassin’s Creed Mirage',
    'monsterhunterworld.exe': 'Monster Hunter: World',
    'monsterhunterrise.exe': 'Monster Hunter Rise',
    'sekiro.exe': 'Sekiro: Shadows Die Twice',
    'darksoulsiii.exe': 'Dark Souls III',
    'armoredcore6.exe': 'Armored Core VI',
    'liesofp.exe': 'Lies of P',
    'hades.exe': 'Hades',
    'hades2.exe': 'Hades II',
    'deadcells.exe': 'Dead Cells',
    'hollow_knight.exe': 'Hollow Knight',
    'stardew valley.exe': 'Stardew Valley',
    'terraria.exe': 'Terraria',
    'valheim.exe': 'Valheim',
    'rustclient.exe': 'Rust',
    'dayz_x64.exe': 'DayZ',
    '7daystodie.exe': '7 Days to Die',
    'lethal company.exe': 'Lethal Company',
    'phasmophobia.exe': 'Phasmophobia',
    'among us.exe': 'Among Us',
    'content warning.exe': 'Content Warning',
    'sonsoftheforest.exe': 'Sons Of The Forest',
    'theforest.exe': 'The Forest',
    'subnautica.exe': 'Subnautica',
    'nomanssky.exe': 'No Man’s Sky',
    'arkascended.exe': 'ARK: Survival Ascended',
    'palworld-win64-shipping.exe': 'Palworld',
    'enshrouded.exe': 'Enshrouded',
    'projectzomboid64.exe': 'Project Zomboid',
    "don't starve together.exe": 'Don’t Starve Together',
    'factorio.exe': 'Factorio',
    'factorygame-win64-shipping.exe': 'Satisfactory',
    'dspgame.exe': 'Dyson Sphere Program',
    'cities.exe': 'Cities: Skylines',
    'cities2.exe': 'Cities: Skylines II',
    'civilizationvi.exe': 'Sid Meier’s Civilization VI',
    'civilizationvii.exe': 'Sid Meier’s Civilization VII',
    'stellaris.exe': 'Stellaris',
    'eu4.exe': 'Europa Universalis IV',
    'hoi4.exe': 'Hearts of Iron IV',
    'victoria3.exe': 'Victoria 3',
    'warhammer3.exe': 'Total War: Warhammer III',
    'bannerlord.exe': 'Mount & Blade II: Bannerlord',
    'anno1800.exe': 'Anno 1800',
    'rimworldwin64.exe': 'RimWorld',
    'oxygennotincluded.exe': 'Oxygen Not Included',
    'eurotrucks2.exe': 'Euro Truck Simulator 2',
    'snowrunner.exe': 'SnowRunner',
    'beamng.drive.x64.exe': 'BeamNG.drive',
    'ts4_x64.exe': 'The Sims 4',
    'planetzoo.exe': 'Planet Zoo',
    'planetcoaster2.exe': 'Planet Coaster 2',
    'deadbydaylight-win64-shipping.exe': 'Dead by Daylight',
    'paladins.exe': 'Paladins',
    'smite.exe': 'SMITE',
    'left4dead2.exe': 'Left 4 Dead 2',
    'garrysmod.exe': 'Garry’s Mod',
    'unturned.exe': 'Unturned',
}
DEFAULT_GAMES = list(GAME_NAMES)



def pretty_name(exe: str) -> str:
    """dota2.exe -> Dota 2; неизвестные файлы: my_game-win64.exe -> My Game."""
    key = exe.lower()
    if key in GAME_NAMES:
        return GAME_NAMES[key]
    # Для игр, найденных по папке установки Steam/Epic, в БД хранится готовое имя.
    if not key.endswith(".exe"):
        return exe
    name = key[:-4] if key.endswith(".exe") else key
    for tail in ("-win64-shipping", "-win64", "_win64", "-win32", "_x64", "-x64"):
        name = name.replace(tail, "")
    name = name.replace("-", " ").replace("_", " ").replace(".", " ").strip()
    return name.title() if name else exe


# ----------------------------------------------------------------------------
# Справочник достижений
# ----------------------------------------------------------------------------
# 1) Большие цели: (часов нужно, категория, что можно сделать или освоить).
#    Список отсортирован по возрастанию времени — от 1 часа до 10 000 часов.
ACHIEVEMENTS = [
    (1, "Здоровье", "Пройти базовый курс первой помощи или провести полноценную тренировку."),
    (3, "Логика", "Научиться собирать кубик Рубика 3×3 по базовому алгоритму."),
    (5, "Творчество", "Освоить базовую ретушь и цветокоррекцию фотографий."),
    (8, "Чтение", "Прочитать одну полноценную книгу (300–350 страниц)."),
    (10, "Продуктивность", "Освоить слепую печать на клавиатуре (250+ знаков в минуту)."),
    (15, "IT", "Сверстать свой первый адаптивный сайт-лендинг на HTML и CSS."),
    (20, "Быт / Медиа", "Научиться готовить 15 полноценных блюд без рецепта или освоить базовый видеомонтаж."),
    (25, "Спорт", "Поставить правильную технику базовых упражнений и втянуться в регулярный режим."),
    (35, "Практика", "Пройти теорию и вождение в автошколе для получения водительских прав."),
    (40, "IT", "Освоить базовый Python и написать первого консольного бота или парсер."),
    (50, "3D-графика", "Разобраться в интерфейсе Blender и собрать первую 3D-сцену."),
    (60, "Финансы", "Освоить личное бюджетирование и базовые принципы инвестирования."),
    (80, "Музыка", "Научиться уверенно играть 5–10 любимых песен на гитаре или фортепиано."),
    (100, "Спорт / Навыки", "Пробежать первые 10 км без остановки или научиться уверенно выступать на публике."),
    (120, "Логика", "Освоить шахматную тактику и поднять рейтинг до 1200–1300 на Lichess / Chess.com."),
    (150, "Языки / IT", "Выучить язык до базового разговорного уровня (A2) или написать десктоп-приложение с БД."),
    (200, "Геймдев", "Разработать и выпустить собственную простую 2D-игру на Unity или Godot."),
    (250, "Рисунок", "Освоить базу академического рисунка: перспективу, пропорции и светотень."),
    (300, "Спорт", "Год регулярных тренировок (3 раза в неделю): заметно улучшить рельеф и выносливость."),
    (400, "Языки / IT", "Дойти до уровня B1 в английском (сериалы в оригинале) или собрать 3 проекта в портфолио."),
    (500, "Творчество", "Написать черновик собственной книги или повести (около 50 000 слов)."),
    (750, "Языки", "Выучить английский до уровня B2 — свободно общаться и проходить собеседования."),
    (1000, "Спорт / Музыка", "Пробежать полумарафон (21,1 км) или научиться писать собственную электронную музыку."),
    (1200, "Языки", "Освоить иностранный язык с нуля до свободного владения (уровень C1)."),
    (1500, "IT", "Выйти на уровень коммерческого Junior+/Middle-разработчика."),
    (2000, "Дизайн", "Стать востребованным фрилансером в 3D-моделировании, графике или моушн-дизайне."),
    (2500, "Карьера", "Собрать профессиональное портфолио концепт-художника или инди-разработчика."),
    (3600, "Языки", "Выучить сразу три иностранных языка до свободного разговорного уровня."),
    (4000, "Спорт", "Выполнить норматив кандидата в мастера спорта (КМС) в выбранной дисциплине."),
    (5000, "Образование / IT", "Пройти полный объем обучения бакалавриата в вузе или вырасти до Senior-инженера."),
    (10000, "Мастерство", "Достичь уровня признанного эксперта мирового класса в сложной профессии."),
]

# Значок по категории (для составных, вроде «Языки / IT», берётся первое слово).
CATEGORY_ICONS = {
    "Здоровье": "🩺", "Логика": "🧩", "Творчество": "🎨", "Чтение": "📖",
    "Продуктивность": "⌨️", "IT": "💻", "Быт": "🍳", "Спорт": "🏃", "Практика": "🚗",
    "3D-графика": "🧊", "Финансы": "💰", "Музыка": "🎸", "Языки": "🌍", "Геймдев": "🕹️",
    "Рисунок": "✏️", "Карьера": "💼", "Дизайн": "🎯", "Образование": "🎓", "Мастерство": "👑",
}

# 2) Повторяемые достижения — «копятся» вместе с часами и растут без предела.
#    (значок, название, сколько набегает за 1 час, единица, режим, пояснение).
#    Режим «count» — штучные дела (есть полоска до следующего), «flow» — плавный счётчик.
COUNTERS = [
    ("💪", "Тренировки", 1.0, "", "count", "1 тренировка = 1 час"),
    ("📖", "Прочитано книг", 1 / 8, "", "count", "1 книга ≈ 8 часов чтения"),
    ("🎬", "Научпоп-фильмов", 1 / 1.5, "", "count", "1 фильм ≈ 1,5 часа"),
    ("🚶", "Пройдено пешком", 5.0, "км", "flow", "≈ 5 км за час ходьбы"),
    ("🔤", "Выучено иностранных слов", 10.0, "", "flow", "≈ 10 слов за час занятий"),
    ("⌨️", "Написано строк кода", 25.0, "", "flow", "≈ 25 строк рабочего кода за час"),
]


def category_icon(cat: str) -> str:
    key = cat.split("/")[0].strip()
    return CATEGORY_ICONS.get(key, "⭐")


def fmt_int(n: float) -> str:
    """12345 -> «12 345»."""
    return f"{int(n):,}".replace(",", " ")


def fmt_counter(value: float, unit: str, kind: str) -> str:
    if kind == "count":
        txt = fmt_int(value)
    elif value < 10 and unit == "км":   # километры — с десятыми, слова и строки — целые
        txt = f"{value:.1f}"
    else:
        txt = fmt_int(value)
    return f"{txt} {unit}".strip()


PERIODS = ["Сегодня", "7 дней", "30 дней", "Всё время"]

# ----------------------------------------------------------------------------
# Темы оформления
# ----------------------------------------------------------------------------
THEMES = {
    "Тёмно-синяя": dict(bg="#0f172a", panel="#1e293b", panel2="#334155", text="#e2e8f0",
                        muted="#94a3b8", accent="#38bdf8", good="#4ade80", bad="#f87171",
                        border="#334155", on="#0b1220"),
    "Графитовая": dict(bg="#18181b", panel="#27272a", panel2="#3f3f46", text="#f4f4f5",
                       muted="#a1a1aa", accent="#60a5fa", good="#4ade80", bad="#f87171",
                       border="#3f3f46", on="#0b0b0d"),
    "Ночной фиолет": dict(bg="#17132a", panel="#241e3f", panel2="#3a3163", text="#ede9fe",
                          muted="#a79fcf", accent="#c084fc", good="#5eead4", bad="#fb7185",
                          border="#3a3163", on="#120e24"),
    "Космос": dict(bg="#000000", panel="#121212", panel2="#262626", text="#fafafa",
                          muted="#8a8a8a", accent="#22d3ee", good="#4ade80", bad="#f87171",
                    border="#262626", on="#000000"),
    "Океан": dict(bg="#06232b", panel="#0c3641", panel2="#14515f", text="#e0fbff",
                  muted="#8bc3cf", accent="#2dd4bf", good="#86efac", bad="#fda4af",
                  border="#14515f", on="#04181d"),
    "Изумруд": dict(bg="#0b1f1a", panel="#12302a", panel2="#1d4a40", text="#e6fff5",
                    muted="#8fbfae", accent="#34d399", good="#a3e635", bad="#fb7185",
                    border="#1d4a40", on="#06130f"),
    "Закат": dict(bg="#1f1410", panel="#32211a", panel2="#4d3226", text="#fff1e6",
                  muted="#c9a58f", accent="#fb923c", good="#a3e635", bad="#f87171",
                  border="#4d3226", on="#1a0f0a"),
    "Рубин": dict(bg="#1c0f14", panel="#2d1820", panel2="#4a2632", text="#ffe9ee",
                  muted="#c79aa8", accent="#fb7185", good="#4ade80", bad="#fbbf24",
                  border="#4a2632", on="#1c0f14"),
    "Светлая": dict(bg="#f1f5f9", panel="#ffffff", panel2="#e2e8f0", text="#0f172a",
                    muted="#64748b", accent="#2563eb", good="#16a34a", bad="#dc2626",
                    border="#cbd5e1", on="#ffffff"),
}
DEFAULT_THEME = "Тёмно-синяя"
THEME_ALIASES = {"Чёрный AMOLED": "Космос"}  # старые названия из сохранённых настроек
FONTS = ["Consolas", "Segoe UI", "Courier New", "Arial", "Verdana", "Impact"]

DEFAULT_SETTINGS = {
    "theme": DEFAULT_THEME,
    "font": "Consolas",
    "win_w": 210,          # ширина и высота окошка секундомера, px — независимо
    "win_h": 150,
    "text_scale": 1.0,     # размер подписей (игра, «Сегодня», лимит): 0.8 … 2.5
    "alpha": 0.95,
    "timer_color": None,   # None = цвет из темы
    "show_game": True,
    "show_today": True,
    "show_seconds": True,
    "topmost": True,
    "locked": False,
    "x": 30,
    "y": 30,
    # лимиты игрового времени (0 минут = этот лимит не используется)
    "limit_enabled": False,
    "limit_session_min": 60,   # на одну игровую сессию
    "limit_day_min": 180,      # на день
    "limit_sound": False,      # звуковой сигнал при превышении
    "limit_volume": 0.7,       # громкость сигнала, 0..1 (1 = максимум без искажений)
    "limit_sound_name": "soft",  # встроенный звук (см. SOUNDS)
    "limit_sound_file": None,  # свой .wav (если задан — важнее встроенного)
    "limit_alt": "books",      # чем «измерять» превышенное время (см. ALT_UNITS)
    "onboarded": False,        # показано ли приветственное окно первого запуска
}
WIN_MIN_W, WIN_MIN_H = 95, 30   # минимальный размер окошка секундомера, px
GRAD_W = 440                   # ширина полоски-превью градиента, px
LIMIT_WARN_SEC = 10 * 60       # за сколько секунд до лимита цвет начинает меняться


# ----------------------------------------------------------------------------
# Вспомогательные функции
# ----------------------------------------------------------------------------
def fmt_clock(sec: float, seconds: bool = True) -> str:
    sec = int(max(sec, 0))
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h:02d}:{m:02d}:{s:02d}" if seconds else f"{h:02d}:{m:02d}"


def fmt_hm(sec: float) -> str:
    sec = int(max(sec, 0))
    h, m = sec // 3600, sec % 3600 // 60
    return f"{h} ч {m:02d} мин"


def pids_with_visible_windows():
    """PID процессов, у которых есть видимое окно с заголовком (только Windows).
    Фоновые лаунчеры и службы окон не имеют — так отсеиваются ложные срабатывания.
    На других ОС возвращает None (проверка окна пропускается)."""
    if os.name != "nt":
        return None
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    pids = set()
    enum_proc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def callback(hwnd, _):
        if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) > 0:
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            pids.add(pid.value)
        return True

    user32.EnumWindows(enum_proc(callback), 0)
    return pids


# ----------------------------------------------------------------------------
# Автоматическое обнаружение установленных игр Steam и Epic Games
# ----------------------------------------------------------------------------
_AUTO_PROCESS_EXCLUDES = (
    "crash", "report", "unins", "setup", "redist", "vcredist", "dxsetup",
    "easyanticheat", "battleye", "eac_launcher", "updater", "patcher",
    "installer", "cef", "overlay", "service", "shader", "benchmark",
)


def _manifest_value(text: str, key: str):
    match = re.search(r'"' + re.escape(key) + r'"\s+"([^"\r\n]*)"', text, re.I)
    return match.group(1) if match else None


def _steam_install_roots():
    roots = set()
    candidates = []
    if os.name == "nt":
        for env_name in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
            base = os.environ.get(env_name)
            if base:
                candidates.extend((os.path.join(base, "Steam"), os.path.join(base, "Programs", "Steam")))
        try:
            import winreg
            for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                for key_name in (r"Software\Valve\Steam", r"Software\WOW6432Node\Valve\Steam"):
                    try:
                        with winreg.OpenKey(hive, key_name) as key:
                            for value_name in ("SteamPath", "InstallPath"):
                                try:
                                    value, _ = winreg.QueryValueEx(key, value_name)
                                    if value:
                                        candidates.append(value)
                                except OSError:
                                    pass
                    except OSError:
                        pass
        except OSError:
            pass
    for candidate in candidates:
        if candidate and os.path.isdir(candidate):
            roots.add(os.path.normcase(os.path.abspath(candidate)))
    libraries = set(roots)
    for steam_root in list(roots):
        vdf = os.path.join(steam_root, "steamapps", "libraryfolders.vdf")
        try:
            raw = Path(vdf).read_text(encoding="utf-8", errors="ignore")
            for path_value in re.findall(r'"path"\s+"([^"]+)"', raw, re.I):
                path_value = path_value.replace("\\\\", "\\")
                if os.path.isdir(path_value):
                    libraries.add(os.path.normcase(os.path.abspath(path_value)))
        except OSError:
            pass
    return libraries


def discover_installed_game_dirs():
    """Возвращает [(папка установки, название), ...] из Steam и Epic manifests."""
    found = {}
    if os.name != "nt":
        return []

    for library in _steam_install_roots():
        manifests = os.path.join(library, "steamapps", "appmanifest_*.acf")
        import glob
        for manifest in glob.glob(manifests):
            try:
                raw = Path(manifest).read_text(encoding="utf-8", errors="ignore")
                title = _manifest_value(raw, "name")
                install_dir = _manifest_value(raw, "installdir")
                if not title or not install_dir:
                    continue
                folder = os.path.join(library, "steamapps", "common", install_dir)
                if os.path.isdir(folder):
                    found[os.path.normcase(os.path.abspath(folder))] = title
            except OSError:
                continue

    program_data = os.environ.get("PROGRAMDATA", r"C:\ProgramData")
    epic_manifests = os.path.join(
        program_data, "Epic", "EpicGamesLauncher", "Data", "Manifests", "*.item"
    )
    import glob
    for manifest in glob.glob(epic_manifests):
        try:
            data = json.loads(Path(manifest).read_text(encoding="utf-8"))
            title = data.get("DisplayName") or data.get("AppName")
            folder = data.get("InstallLocation")
            if title and folder and os.path.isdir(folder):
                found[os.path.normcase(os.path.abspath(folder))] = title
        except (OSError, ValueError, TypeError):
            continue

    return sorted(((folder, title) for folder, title in found.items()),
                  key=lambda item: len(item[0]), reverse=True)


def _installed_game_for_executable(executable: str, game_dirs):
    if not executable or not executable.lower().endswith(".exe"):
        return None
    base = os.path.basename(executable).lower()
    if any(token in base for token in _AUTO_PROCESS_EXCLUDES):
        return None
    try:
        exe_path = os.path.normcase(os.path.abspath(executable))
    except (OSError, TypeError):
        return None
    for folder, title in game_dirs:
        try:
            if os.path.commonpath((exe_path, folder)) == folder:
                return title
        except (ValueError, OSError):
            continue
    return None


CHART_MODES = ["24 часа", "Неделя", "Месяц", "Всё время"]
MONTHS = ["январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август",
          "сентябрь", "октябрь", "ноябрь", "декабрь"]
WEEKDAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]


def fmt_dur(sec: float) -> str:
    """Короткая длительность: «35 мин» или «2 ч 05 мин»."""
    sec = int(max(sec, 0))
    h, m = sec // 3600, sec % 3600 // 60
    if h == 0:
        return f"{m} мин" if (m or sec == 0) else "меньше минуты"
    return f"{h} ч {m:02d} мин"


def nice_step(raw: float) -> float:
    """Округляет шаг сетки до «красивого» (1, 2, 5 × 10^k)."""
    if raw <= 0:
        return 1.0
    exp = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 5, 10):
        if raw <= m * exp:
            return m * exp
    return 10 * exp


def mix_color(c1: str, c2: str, t: float) -> str:
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


# --- цвета по кругу Иттена (красный–жёлтый–синий) ---
# Компьютерный круг (RGB) и круг Иттена (RYB) устроены по-разному: у Иттена красному
# противоположен зелёный, синему — оранжевый, жёлтому — фиолетовый. Поэтому оттенок
# переводится из RGB в RYB, сдвигается там и возвращается обратно.
_RGB_TO_RYB = [(0, 0), (30, 60), (60, 120), (120, 180), (240, 240), (360, 360)]


def _interp(x: float, table, inverse: bool = False) -> float:
    pts = [(b, a) for a, b in table] if inverse else table
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x0 <= x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return x


def itten_shift(color: str, t: float, fallback: str = "#f87171") -> str:
    """Сдвигает цвет по кругу Иттена на долю t от пути к противоположному (0..1).
    t = 1 даёт ровно противоположный цвет. Яркость и насыщенность сохраняются.
    Серые цвета (без оттенка) плавно переходят к запасному цвету fallback."""
    t = min(1.0, max(0.0, t))
    if t <= 0:
        return color
    r, g, b = (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    h, sat, val = colorsys.rgb_to_hsv(r, g, b)
    if sat < 0.2:
        return mix_color(color, fallback, t)
    ryb = _interp(h * 360, _RGB_TO_RYB)
    new_h = _interp((ryb + 180 * t) % 360, _RGB_TO_RYB, inverse=True) % 360
    r, g, b = colorsys.hsv_to_rgb(new_h / 360, sat, val)
    return "#{:02x}{:02x}{:02x}".format(round(r * 255), round(g * 255), round(b * 255))


# --- звуковой сигнал ---
# Встроенные звуки синтезируются кодом (файлы не нужны, авторских прав нет).
# ключ: (название, [(частота Гц, начало с, длительность с)], [(множитель, громкость)], затухание)
SOUNDS = {
    "soft": ("Мягкий сигнал",
             [(880.00, 0.00, 0.22), (659.25, 0.24, 0.22), (523.25, 0.48, 0.60)],
             [(1, 0.62), (2, 0.25), (3, 0.10)], 5.0),
    "bell": ("Колокольчик",
             [(1318.5, 0.00, 0.90), (1760.0, 0.20, 0.90)],
             [(1, 0.60), (2.76, 0.25), (5.40, 0.10)], 4.5),
    "up": ("Бодрый (вверх)",
           [(523.25, 0.00, 0.16), (659.25, 0.16, 0.16), (783.99, 0.32, 0.16),
            (1046.5, 0.48, 0.50)],
           [(1, 0.60), (2, 0.20)], 5.0),
    "alarm": ("Тревога",
              [(988.0, 0.00, 0.13), (988.0, 0.20, 0.13), (988.0, 0.40, 0.13),
               (1318.5, 0.60, 0.35)],
              [(1, 0.55), (3, 0.20), (5, 0.10)], 2.0),
    "gong": ("Гонг",
             [(196.0, 0.00, 1.60)],
             [(1, 0.60), (2.0, 0.30), (3.01, 0.15), (4.2, 0.08)], 2.2),
    "ping": ("Короткий пинг",
             [(1568.0, 0.00, 0.35)],
             [(1, 0.70), (2, 0.20)], 7.0),
}
DEFAULT_SOUND = "soft"


def make_alert_wav(path: str, key: str = DEFAULT_SOUND) -> None:
    """Синтезирует выбранный звук в .wav (моно, 44,1 кГц). Громкость у всех одинаковая."""
    _name, events, partials, decay = SOUNDS.get(key, SOUNDS[DEFAULT_SOUND])
    rate = 44100
    n = int(rate * (max(st + d for _f, st, d in events) + 0.05))
    buf = [0.0] * n
    for freq, start, dur in events:
        i0 = int(start * rate)
        for i in range(int(dur * rate)):
            if i0 + i >= n:
                break
            t = i / rate
            env = (1 - math.exp(-t / 0.004)) * math.exp(-decay * t / dur)
            buf[i0 + i] += env * sum(a * math.sin(2 * math.pi * freq * m * t)
                                     for m, a in partials)
    peak = max(abs(x) for x in buf) or 1.0
    k = 0.6 * 32767 / peak
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(x * k)) for x in buf))


def ensure_sound(key: str):
    """Путь к встроенному звуку (создаётся при первом обращении)."""
    key = key if key in SOUNDS else DEFAULT_SOUND
    folder = os.path.join(APP_DIR, "sounds")
    path = os.path.join(folder, f"{key}.wav")
    if not os.path.exists(path):
        try:
            os.makedirs(folder, exist_ok=True)
            make_alert_wav(path, key)
        except OSError:
            return None
    return path


def scaled_copy(path: str, volume: float) -> str:
    """Копия .wav с нужной громкостью (кэшируется). volume 1.0 = пик 95% без искажений.
    winsound не умеет менять громкость, поэтому она «вшивается» в копию файла.
    Если файл нестандартный (не 16 бит) — возвращается исходный."""
    try:
        tag = hashlib.md5(f"{path}|{int(os.path.getmtime(path))}".encode()).hexdigest()[:8]
        folder = os.path.join(APP_DIR, "sounds", "cache")
        out = os.path.join(folder, f"{tag}_{int(round(volume * 100))}.wav")
        if os.path.exists(out):
            return out
        with wave.open(path, "rb") as r:
            if r.getsampwidth() != 2:
                return path
            params = r.getparams()
            raw = r.readframes(r.getnframes())
        n = len(raw) // 2
        samples = struct.unpack(f"<{n}h", raw[:n * 2])
        k = volume * 0.95 * 32767 / (max(abs(x) for x in samples) or 1)
        data = struct.pack(f"<{n}h", *(max(-32768, min(32767, int(x * k))) for x in samples))
        os.makedirs(folder, exist_ok=True)
        with wave.open(out, "wb") as w:
            w.setparams(params)
            w.writeframes(data)
        return out
    except Exception:
        return path


def play_alert(custom_path=None, key: str = DEFAULT_SOUND, volume: float = 1.0) -> bool:
    """Проигрывает свой .wav (если задан и существует) или встроенный звук key
    с заданной громкостью (0..1). Не блокирует программу. False — если не получилось."""
    if volume <= 0:
        return True  # громкость 0 — тишина
    path = custom_path if custom_path and os.path.exists(custom_path) else ensure_sound(key)
    if not path:
        return False
    path = scaled_copy(path, min(1.0, volume))
    if os.name == "nt":
        try:
            import winsound
            winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
            return True
        except Exception:
            return False
    for cmd in (["paplay"], ["aplay", "-q"], ["afplay"], ["play", "-q"]):
        if shutil.which(cmd[0]):
            subprocess.Popen(cmd + [path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
    return False


# --- чем «измерять» превышенное время ---
# (ключ, подпись в настройках, сколько набегает за час, три формы слова для склонения)
ALT_UNITS = [
    ("books", "📖  Книги", 1 / 8, ("книга", "книги", "книг")),
    ("workouts", "💪  Тренировки", 1.0, ("тренировка", "тренировки", "тренировок")),
    ("films", "🎬  Научпоп-фильмы", 1 / 1.5, ("фильм", "фильма", "фильмов")),
    ("km", "🚶  Километры пешком", 5.0, ("км", "км", "км")),
    ("words", "🔤  Иностранные слова", 10.0, ("слово", "слова", "слов")),
    ("code", "⌨️  Строки кода", 25.0, ("строка кода", "строки кода", "строк кода")),
    ("off", "—  Не показывать", None, None),
]


def ru_plural(n: int, forms) -> str:
    if 11 <= n % 100 <= 14:
        return forms[2]
    if n % 10 == 1:
        return forms[0]
    if 2 <= n % 10 <= 4:
        return forms[1]
    return forms[2]


def alt_phrase(over_sec: float, key: str):
    """«0,2 книги», «12 слов» и т. д. для превышенного времени. None — не показывать."""
    for k, _label, per, forms in ALT_UNITS:
        if k != key or per is None:
            continue
        value = over_sec / 3600 * per
        if k in ("words", "code"):           # слова и строки — только целые
            n = int(value)
            return f"{fmt_int(n)} {ru_plural(n, forms)}" if n >= 1 else None
        if round(value, 1) < 0.1:
            return None
        if value >= 10:
            n = int(round(value))
            return f"{fmt_int(n)} {ru_plural(n, forms)}"
        r = round(value, 1)
        if r == int(r):                      # 1,0 -> «1 книга»
            return f"{int(r)} {ru_plural(int(r), forms)}"
        return f"{r:.1f}".replace(".", ",") + f" {forms[1]}"   # дробное -> род. падеж ед. числа
    return None


def evaluate_limits(st: dict, used_session, used_day):
    """Состояние лимитов. used_session — секунды текущей сессии (None, если игры нет),
    used_day — секунды за сегодня. Возвращает (t, текст, [превышенные лимиты]),
    где t = 0..1 — насколько цвет должен сдвинуться к противоположному."""
    if not st.get("limit_enabled"):
        return 0.0, None, []
    items = []  # (осталось секунд, t, название)
    for name, used, minutes in (("сессии", used_session, st.get("limit_session_min", 0)),
                                ("дня", used_day, st.get("limit_day_min", 0))):
        if used is None or not minutes or minutes <= 0:
            continue
        lim = minutes * 60
        warn = min(LIMIT_WARN_SEC, lim)
        t = min(1.0, max(0.0, (used - (lim - warn)) / warn))
        items.append((lim - used, t, name))
    if not items:
        return 0.0, None, []
    t = max(i[1] for i in items)
    rem, _, name = min(items, key=lambda i: i[0])   # самый «горящий» лимит
    if rem > 0:
        text = f"До лимита {name}: {fmt_dur(rem)}"
    else:
        over = -rem
        text = f"Лимит {name} превышен на {fmt_dur(over)}"
        alt = alt_phrase(over, st.get("limit_alt", "books"))
        if alt:
            text += f" (≈ {alt})"
    return t, text, [i[2] for i in items if i[0] <= 0]


def build_buckets(mode: str, store):
    """Делит период на столбики: [(подпись, полная подпись, начало, конец), ...]."""
    out = []
    now = datetime.now()
    if mode == "24 часа":
        h_now = now.replace(minute=0, second=0, microsecond=0)
        for i in range(23, -1, -1):
            h0 = h_now - timedelta(hours=i)
            h1 = h0 + timedelta(hours=1)
            out.append((h0.strftime("%H"),
                        f"{h0.strftime('%d.%m')}, {h0:%H}:00–{h1:%H}:00",
                        h0.timestamp(), h1.timestamp()))
    elif mode in ("Неделя", "Месяц"):
        n = 7 if mode == "Неделя" else 30
        for i in range(n - 1, -1, -1):
            d = date.today() - timedelta(days=i)
            d0 = datetime.combine(d, dtime.min)
            d1 = d0 + timedelta(days=1)
            short = f"{WEEKDAYS[d.weekday()]}\n{d:%d.%m}" if n == 7 else f"{d:%d.%m}"
            out.append((short, f"{WEEKDAYS[d.weekday()]}, {d:%d.%m.%Y}",
                        d0.timestamp(), d1.timestamp()))
    else:  # всё время
        first = store.first_start()
        if first is None:
            return []
        fd = datetime.fromtimestamp(first).date()
        today = date.today()
        if (today - fd).days <= 120:  # короткая история — по неделям
            d = fd - timedelta(days=fd.weekday())
            while d <= today:
                d0 = datetime.combine(d, dtime.min)
                d1 = d0 + timedelta(days=7)
                out.append((f"{d:%d.%m}",
                            f"Неделя {d:%d.%m}–{(d + timedelta(days=6)):%d.%m}",
                            d0.timestamp(), d1.timestamp()))
                d += timedelta(days=7)
        else:  # длинная — по месяцам
            y, m = fd.year, fd.month
            while (y, m) <= (today.year, today.month):
                d0 = datetime(y, m, 1)
                ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
                d1 = datetime(ny, nm, 1)
                out.append((f"{m:02d}.{y % 100:02d}", f"{MONTHS[m - 1].capitalize()} {y}",
                            d0.timestamp(), d1.timestamp()))
                y, m = ny, nm
        out = out[-36:]
    return out


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "GameTimer"


def _launch_command() -> str:
    """Команда запуска: у собранного exe — путь к нему, иначе python + этот файл."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    exe = sys.executable
    pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")  # без чёрного окна консоли
    if os.path.exists(pyw):
        exe = pyw
    return f'"{exe}" "{os.path.abspath(__file__)}"'


def autostart_supported() -> bool:
    return os.name == "nt"


def autostart_enabled() -> bool:
    if not autostart_supported():
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, RUN_NAME)
            return True
    except OSError:
        return False


def set_autostart(on: bool) -> None:
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, _launch_command())
        else:
            try:
                winreg.DeleteValue(k, RUN_NAME)
            except FileNotFoundError:
                pass


def period_start(name: str) -> float:
    midnight = datetime.combine(date.today(), dtime.min)
    if name == "Сегодня":
        return midnight.timestamp()
    if name == "7 дней":
        return (midnight - timedelta(days=6)).timestamp()
    if name == "30 дней":
        return (midnight - timedelta(days=29)).timestamp()
    return 0.0


# ----------------------------------------------------------------------------
# Локальное хранилище: база сессий, список игр, настройки
# ----------------------------------------------------------------------------
class Storage:
    def __init__(self):
        os.makedirs(APP_DIR, exist_ok=True)
        self.db = sqlite3.connect(DB_PATH)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS sessions ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "game TEXT NOT NULL, start REAL NOT NULL, end REAL NOT NULL)"
        )
        self.db.commit()
        self.games = self._load_games()
        self.settings = self._load_settings()

    # --- настройки внешнего вида ---
    def _load_settings(self):
        data = dict(DEFAULT_SETTINGS)
        try:
            with open(SETTINGS_PATH, encoding="utf-8") as f:
                data.update(json.load(f))
        except (OSError, ValueError):
            pass
        data["theme"] = THEME_ALIASES.get(data["theme"], data["theme"])
        if data["theme"] not in THEMES:
            data["theme"] = DEFAULT_THEME
        return data

    def save_settings(self):
        try:
            with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
                json.dump(self.settings, f, ensure_ascii=False, indent=2)
        except OSError:
            pass

    # --- список игр ---
    def _load_games(self):
        version_path = os.path.join(APP_DIR, "games_catalog_version.txt")
        try:
            with open(CFG_PATH, encoding="utf-8") as f:
                raw = json.load(f)
            games = {str(g).strip().lower() for g in raw if str(g).strip()}
        except (OSError, ValueError, TypeError):
            games = set(DEFAULT_GAMES)
            self.games = sorted(games)
            self.save_games()
            try:
                Path(version_path).write_text(str(GAME_CATALOG_VERSION), encoding="ascii")
            except OSError:
                pass
            return self.games

        try:
            saved_version = int(Path(version_path).read_text(encoding="ascii").strip())
        except (OSError, ValueError):
            saved_version = 1  # games.json старого формата

        if saved_version < GAME_CATALOG_VERSION:
            # Добавляем только новые элементы каталога: удалённые пользователем
            # старые стандартные игры и собственные записи остаются нетронутыми.
            games.update(GAME_CATALOG_MIGRATION_ADDITIONS)
            self.games = sorted(games)
            self.save_games()
            try:
                Path(version_path).write_text(str(GAME_CATALOG_VERSION), encoding="ascii")
            except OSError:
                pass
            return self.games
        return sorted(games)

    def save_games(self):
        with open(CFG_PATH, "w", encoding="utf-8") as f:
            json.dump(sorted(set(self.games)), f, ensure_ascii=False, indent=2)

    # --- сессии ---
    def start_session(self, game: str, ts: float) -> int:
        cur = self.db.execute(
            "INSERT INTO sessions(game, start, end) VALUES (?,?,?)", (game, ts, ts)
        )
        self.db.commit()
        return cur.lastrowid

    def touch_session(self, sid: int, ts: float):
        # «end» обновляется на каждом тике, поэтому при сбое данные не теряются
        self.db.execute("UPDATE sessions SET end=? WHERE id=?", (ts, sid))
        self.db.commit()

    def finish_session(self, sid: int, min_sec: float):
        """Удаляет слишком короткую (ложную) сессию."""
        self.db.execute("DELETE FROM sessions WHERE id=? AND end - start < ?", (sid, min_sec))
        self.db.commit()

    def clear_all(self):
        self.db.execute("DELETE FROM sessions")
        self.db.commit()

    def list_sessions(self, since: float, limit: int = 500):
        """Сессии за период (самые новые первыми): (id, игра, start, end)."""
        return self.db.execute(
            "SELECT id, game, start, end FROM sessions "
            "WHERE end > ? AND end > start ORDER BY start DESC LIMIT ?",
            (since, limit),
        ).fetchall()

    def delete_session(self, sid: int):
        """Удаляет одну сессию (например, ошибочную)."""
        self.db.execute("DELETE FROM sessions WHERE id=?", (sid,))
        self.db.commit()

    def total(self, since: float) -> float:
        row = self.db.execute(
            "SELECT COALESCE(SUM(end - MAX(start, ?)), 0) FROM sessions WHERE end > ?",
            (since, since),
        ).fetchone()
        return row[0] or 0.0

    def by_game(self, since: float):
        return self.db.execute(
            "SELECT game, SUM(end - MAX(start, ?)) AS t, COUNT(*) FROM sessions "
            "WHERE end > ? GROUP BY game ORDER BY t DESC",
            (since, since),
        ).fetchall()

    def active_days(self, t0: float, t1: float) -> set:
        """Множество дат, в которые была хотя бы одна игра."""
        days = set()
        rows = self.db.execute(
            "SELECT start, end FROM sessions WHERE end > ? AND start < ? AND end > start",
            (t0, t1)).fetchall()
        for st, en in rows:
            a, b = max(st, t0), min(en, t1)
            d = datetime.fromtimestamp(a).date()
            last = datetime.fromtimestamp(b - 1).date() if b - a > 1 else d
            while d <= last:
                days.add(d)
                d += timedelta(days=1)
        return days

    def first_start(self):
        row = self.db.execute("SELECT MIN(start) FROM sessions").fetchone()
        return row[0]

    def seconds_between(self, t0: float, t1: float) -> float:
        row = self.db.execute(
            "SELECT COALESCE(SUM(MIN(end, ?) - MAX(start, ?)), 0) FROM sessions "
            "WHERE end > ? AND start < ?", (t1, t0, t0, t1)).fetchone()
        return row[0] or 0.0

    def by_day(self, days: int = 7):
        out = []
        for i in range(days - 1, -1, -1):
            d0 = datetime.combine(date.today() - timedelta(days=i), dtime.min)
            d1 = d0 + timedelta(days=1)
            row = self.db.execute(
                "SELECT COALESCE(SUM(MIN(end, ?) - MAX(start, ?)), 0) FROM sessions "
                "WHERE end > ? AND start < ?",
                (d1.timestamp(), d0.timestamp(), d0.timestamp(), d1.timestamp()),
            ).fetchone()
            out.append((d0.strftime("%d.%m"), row[0] or 0.0))
        return out

    def session_count(self, since: float) -> int:
        return self.db.execute(
            "SELECT COUNT(*) FROM sessions WHERE end > ? AND end > start", (since,)
        ).fetchone()[0]


# ----------------------------------------------------------------------------
# Оформление ttk под выбранную тему
# ----------------------------------------------------------------------------
def apply_ttk_style(root, th):
    st = ttk.Style(root)
    if st.theme_use() != "clam":
        st.theme_use("clam")
    bg, panel, panel2 = th["bg"], th["panel"], th["panel2"]
    text, muted, accent, on = th["text"], th["muted"], th["accent"], th["on"]
    border = th["border"]
    base = ("Segoe UI", 10)

    st.configure(".", background=bg, foreground=text, fieldbackground=panel,
                 bordercolor=border, troughcolor=panel, focuscolor=bg, font=base)
    st.configure("TFrame", background=bg)
    st.configure("TLabel", background=bg, foreground=text)
    st.configure("Muted.TLabel", foreground=muted)
    st.configure("Title.TLabel", foreground=accent, font=("Segoe UI", 17, "bold"))
    st.configure("Big.TLabel", font=("Segoe UI", 11, "bold"))
    st.configure("Head.TLabel", foreground=accent, font=("Segoe UI", 11, "bold"))
    st.configure("Card.TLabel", background=panel)
    st.configure("CardMuted.TLabel", background=panel, foreground=muted)
    st.configure("CardTitle.TLabel", background=panel, font=("Segoe UI", 11, "bold"))

    st.configure("TNotebook", background=bg, borderwidth=0, tabmargins=(0, 4, 0, 0))
    st.configure("TNotebook.Tab", background=panel, foreground=muted, padding=(14, 7),
                 borderwidth=0, font=("Segoe UI", 10, "bold"))
    st.map("TNotebook.Tab", background=[("selected", accent), ("active", panel2)],
           foreground=[("selected", on), ("active", text)])

    st.configure("TButton", background=panel2, foreground=text, borderwidth=0,
                 padding=(12, 6), focuscolor=panel2)
    st.map("TButton", background=[("active", accent)], foreground=[("active", on)])
    st.configure("Danger.TButton", foreground=th["bad"])
    st.configure("Seg.Toolbutton", background=panel, foreground=muted, padding=(14, 6),
                 borderwidth=0, font=("Segoe UI", 10, "bold"), anchor="center")
    st.map("Seg.Toolbutton", background=[("selected", accent), ("active", panel2)],
           foreground=[("selected", on), ("active", text)])

    st.configure("TRadiobutton", background=bg, foreground=text)
    st.map("TRadiobutton", background=[("active", bg)],
           indicatorcolor=[("selected", accent), ("!selected", panel)],
           foreground=[("active", text)])
    st.configure("TCheckbutton", background=bg, foreground=text)
    st.map("TCheckbutton", background=[("active", bg)],
           indicatorcolor=[("selected", accent), ("!selected", panel)],
           foreground=[("active", text)])

    st.configure("TCombobox", fieldbackground=panel, background=panel2, foreground=text,
                 arrowcolor=text, bordercolor=border, lightcolor=panel, darkcolor=panel,
                 selectbackground=panel, selectforeground=text)
    st.map("TCombobox",
           fieldbackground=[("readonly", "focus", panel), ("readonly", panel), ("disabled", panel)],
           foreground=[("readonly", "focus", text), ("readonly", text)],
           selectbackground=[("readonly", "focus", panel), ("readonly", panel)],
           selectforeground=[("readonly", "focus", text), ("readonly", text)])
    root.option_add("*TCombobox*Listbox.background", panel)
    root.option_add("*TCombobox*Listbox.foreground", text)
    root.option_add("*TCombobox*Listbox.selectBackground", accent)
    root.option_add("*TCombobox*Listbox.selectForeground", on)

    st.configure("TSpinbox", fieldbackground=panel, background=panel2, foreground=text,
                 arrowcolor=text, bordercolor=border, lightcolor=panel, darkcolor=panel,
                 insertcolor=text)
    st.configure("TEntry", fieldbackground=panel, foreground=text, bordercolor=border,
                 insertcolor=text, lightcolor=panel, darkcolor=panel)

    st.configure("Horizontal.TProgressbar", troughcolor=bg, background=accent,
                 bordercolor=border, lightcolor=accent, darkcolor=accent, thickness=14)
    st.configure("Good.Horizontal.TProgressbar", troughcolor=bg, background=th["good"],
                 bordercolor=border, lightcolor=th["good"], darkcolor=th["good"], thickness=14)

    st.configure("Vertical.TScrollbar", background=panel2, troughcolor=bg, bordercolor=bg,
                 arrowcolor=text, lightcolor=panel2, darkcolor=panel2)
    st.map("Vertical.TScrollbar", background=[("active", accent)])

    st.configure("Horizontal.TScale", background=bg, troughcolor=panel, bordercolor=border,
                 lightcolor=accent, darkcolor=accent)

    st.configure("Treeview", background=panel, fieldbackground=panel, foreground=text,
                 bordercolor=border, rowheight=28, borderwidth=0)
    st.configure("Treeview.Heading", background=panel2, foreground=text, relief="flat",
                 font=("Segoe UI", 10, "bold"))
    st.map("Treeview", background=[("selected", accent)], foreground=[("selected", on)])
    st.map("Treeview.Heading", background=[("active", panel2)])


# ----------------------------------------------------------------------------
# Окно статистики и настроек
# ----------------------------------------------------------------------------
class StatsWindow(tk.Toplevel):
    TAB_SKILLS, TAB_GAMES, TAB_SESSIONS, TAB_CHART, TAB_LIMITS, TAB_LOOK, TAB_SETTINGS = range(7)

    def __init__(self, app, tab=0, geometry=None, keep=None):
        super().__init__(app.root)
        self.app = app
        self._keep = keep or {}   # что запомнить при пересоздании окна (период, режим графика)
        self.th = app.theme()
        self._vars = []   # держим ссылки на переменные tkinter
        self.scrollers = {}   # вкладка -> canvas, который прокручивается колёсиком
        self.dyn_labels = []  # подписи, у которых перенос строк зависит от ширины окна
        self._win_job = None
        self._pending_win = {}
        self._chart = None    # данные графика (кэш)
        self._hover = None    # столбик под курсором
        self._geom = None
        self._bars = []
        self.title("Game Timer")
        self.geometry(geometry or "720x620")
        self.minsize(560, 460)
        self.configure(bg=self.th["bg"])

        # --- шапка ---
        head = ttk.Frame(self, padding=(16, 14, 16, 4))
        head.pack(fill="x")
        left = ttk.Frame(head)
        left.pack(side="left")
        ttk.Label(left, text="🎮 Game Timer", style="Title.TLabel").pack(anchor="w")
        ttk.Label(left, text="Сколько времени уходит на игры — и что можно было успеть вместо этого",
                  style="Muted.TLabel").pack(anchor="w")
        # период выбирается только на вкладках «Навыки» и «Игры» (см. _period_strip)
        self.period = tk.StringVar(value=self._keep.get("period", "7 дней"))
        self.summary_labels = []

        ttk.Sizegrip(self).pack(side="bottom", anchor="se")   # уголок для растягивания окна
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=12, pady=(12, 0))
        self.nb = nb
        nb.bind("<Configure>", self._on_nb_resize)

        self._build_skills_tab(nb)
        self._build_games_tab(nb)
        self._build_sessions_tab(nb)
        self._build_chart_tab(nb)
        self._build_limits_tab(nb)
        self._build_look_tab(nb)
        self._build_settings_tab(nb)

        self.refresh()
        try:
            nb.select(tab)
        except tk.TclError:
            pass
        self._auto()
        self._live()

    def _period_strip(self, parent):
        """Кнопки выбора периода + итог. Нужны только вкладкам «Навыки» и «Игры»."""
        box = ttk.Frame(parent)
        row = ttk.Frame(box)
        row.pack(anchor="w")
        ttk.Label(row, text="Период:", style="Muted.TLabel").pack(side="left", padx=(0, 8))
        for name in PERIODS:
            ttk.Radiobutton(row, text=name, value=name, variable=self.period,
                            style="Seg.Toolbutton", command=self.refresh
                            ).pack(side="left", padx=(0, 4))
        lbl = ttk.Label(box, style="Big.TLabel")
        lbl.pack(anchor="w", pady=(8, 0))
        self.summary_labels.append(lbl)
        return box

    def _dyn(self, label):
        self.dyn_labels.append(label)
        return label

    def _on_nb_resize(self, e):
        wrap = max(e.width - 110, 220)
        for lbl in self.dyn_labels:
            lbl.config(wraplength=wrap)

    # ------------------------------------------------------------------ Навыки
    def _build_skills_tab(self, nb):
        th = self.th
        self.skills_tab = ttk.Frame(nb)
        nb.add(self.skills_tab, text="Навыки")
        self._period_strip(self.skills_tab).pack(side="top", fill="x", padx=10, pady=(10, 0))
        self.sk_canvas = tk.Canvas(self.skills_tab, highlightthickness=0, bg=th["bg"],
                                   yscrollincrement=30)
        sbar = ttk.Scrollbar(self.skills_tab, orient="vertical", command=self.sk_canvas.yview)
        self.sk_canvas.configure(yscrollcommand=sbar.set)
        sbar.pack(side="right", fill="y")
        self.sk_canvas.pack(side="left", fill="both", expand=True)
        inner = ttk.Frame(self.sk_canvas, padding=(6, 8))
        self.scrollers[str(self.skills_tab)] = self.sk_canvas
        self.sk_win = self.sk_canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: self.sk_canvas.configure(
            scrollregion=self.sk_canvas.bbox("all")))
        self.sk_canvas.bind("<Configure>", self._sk_resize)
        self.bind("<MouseWheel>", lambda e: self._scroll(-1 if e.delta > 0 else 1))
        self.bind("<Button-4>", lambda e: self._scroll(-1))
        self.bind("<Button-5>", lambda e: self._scroll(1))

        self.wrap_labels = []
        self.sk_head = ttk.Label(inner, style="Big.TLabel", justify="left")
        self.sk_head.pack(anchor="w")
        self.sk_sub = ttk.Label(inner, style="Muted.TLabel", justify="left")
        self.sk_sub.pack(anchor="w", pady=(0, 6))
        self.wrap_labels += [self.sk_head, self.sk_sub]

        # --- копится само (повторяемые достижения) ---
        ttk.Label(inner, text="🔁  Копится само — сколько раз ты мог бы это сделать",
                  style="Head.TLabel").pack(anchor="w", pady=(4, 2))
        grid = ttk.Frame(inner)
        grid.pack(fill="x")
        grid.columnconfigure(0, weight=1, uniform="cnt")
        grid.columnconfigure(1, weight=1, uniform="cnt")
        self.counter_rows = []
        for i, (icon, title, per, unit, kind, hint) in enumerate(COUNTERS):
            card = tk.Frame(grid, bg=th["panel"], highlightbackground=th["border"],
                            highlightthickness=1, padx=12, pady=8)
            card.grid(row=i // 2, column=i % 2, sticky="nsew", pady=4,
                      padx=(0, 6) if i % 2 == 0 else (6, 0))
            ttk.Label(card, text=f"{icon}  {title}", style="CardMuted.TLabel").pack(anchor="w")
            big = ttk.Label(card, text="0", style="Card.TLabel", foreground=th["accent"],
                            font=("Segoe UI", 20, "bold"))
            big.pack(anchor="w")
            bar = None
            if kind == "count":
                bar = ttk.Progressbar(card, maximum=100)
                bar.pack(fill="x", pady=4)
            ttk.Label(card, text=hint, style="CardMuted.TLabel").pack(anchor="w")
            self.counter_rows.append((per, unit, kind, big, bar))

        # --- большие цели ---
        ttk.Label(inner, text="🏆  Большие цели — от 1 часа до 10 000 часов",
                  style="Head.TLabel").pack(anchor="w", pady=(16, 2))
        self.skill_rows = []
        for need, cat, text in ACHIEVEMENTS:
            card = tk.Frame(inner, bg=th["panel"], highlightbackground=th["border"],
                            highlightthickness=1, padx=12, pady=8)
            card.pack(fill="x", pady=4)
            ttk.Label(card, text=f"{category_icon(cat)}  {fmt_int(need)} ч  ·  {cat}",
                      style="CardTitle.TLabel").pack(anchor="w")
            d = ttk.Label(card, text=text, style="CardMuted.TLabel", justify="left")
            d.pack(anchor="w")
            bar = ttk.Progressbar(card, maximum=100)
            bar.pack(fill="x", pady=5)
            res = ttk.Label(card, text="", style="Card.TLabel", font=("Segoe UI", 10, "bold"))
            res.pack(anchor="w")
            self.wrap_labels += [d, res]
            self.skill_rows.append((need, cat, bar, res, card))

    def _update_skills(self, hours: float):
        """Обновляет счётчики и большие цели по количеству часов."""
        th = self.th
        for per, unit, kind, big, bar in self.counter_rows:
            value = hours * per
            big.config(text=fmt_counter(value, unit, kind))
            if bar is not None:
                bar["value"] = (value - int(value)) * 100
        achieved, nxt, next_card = 0, None, None
        for need, cat, bar, res, card in self.skill_rows:
            if hours >= need:
                achieved += 1
                bar.config(style="Good.Horizontal.TProgressbar")
                bar["value"] = 100
                res.config(foreground=th["good"], text="✅ Времени хватило бы!")
            else:
                if nxt is None:
                    nxt = (need, cat)
                    next_card = card
                bar.config(style="Horizontal.TProgressbar")
                bar["value"] = hours / need * 100
                res.config(foreground=th["bad"],
                           text=f"⏳ Не хватило {need - hours:.1f} ч  "
                                f"(нужно {fmt_int(need)} ч, у тебя {hours:.1f} ч)")
        # подсветка ближайшей цели: рамка акцентного цвета вместо обычной
        for _need, _cat, _bar, _res, card in self.skill_rows:
            card.config(highlightbackground=th["border"], highlightthickness=1)
        if next_card is not None:
            next_card.config(highlightbackground=th["accent"], highlightthickness=2)
        self.sk_head.config(text=f"Ты потратил на игры {fmt_hm(hours * 3600)}. "
                                 f"Вот что можно было успеть:")
        if hours <= 0:
            sub = "Пока игр не было. Когда поиграешь — здесь появятся альтернативы."
        else:
            sub = f"Больших целей выполнено: {achieved} из {len(ACHIEVEMENTS)}."
            if nxt:
                left = nxt[0] - hours
                sub += f" Ближайшая — «{nxt[1]}» ({fmt_int(nxt[0])} ч): ещё {left:.1f} ч."
                if left / nxt[0] <= 0.1:   # цель почти достигнута — подталкиваем
                    sub += f"  Осталось совсем немного — ≈ {fmt_dur(left * 3600)} игры!"
        self.sk_sub.config(text=sub)

    def _sk_resize(self, e):
        self.sk_canvas.itemconfigure(self.sk_win, width=e.width)
        for lbl in self.wrap_labels:
            lbl.config(wraplength=max(e.width - 70, 200))

    def _scroll(self, n):
        cv = self.scrollers.get(self.nb.select())
        if cv is not None:
            cv.yview_scroll(n, "units")

    def _make_scrollable(self, nb, title, padding=18):
        """Вкладка с прокруткой: возвращает рамку, в которую кладётся содержимое."""
        outer = ttk.Frame(nb)
        nb.add(outer, text=title)
        canvas = tk.Canvas(outer, highlightthickness=0, bg=self.th["bg"], yscrollincrement=30)
        sbar = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=sbar.set)
        sbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        inner = ttk.Frame(canvas, padding=padding)
        win = canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win, width=e.width))
        self.scrollers[str(outer)] = canvas
        return inner

    # ------------------------------------------------------------------- Игры
    def _build_games_tab(self, nb):
        f = ttk.Frame(nb, padding=12)
        nb.add(f, text="Игры")
        self._period_strip(f).pack(fill="x", pady=(0, 8))
        self.tree = ttk.Treeview(f, columns=("game", "time", "n"), show="headings", height=10)
        self.tree.heading("game", text="Игра")
        self.tree.heading("time", text="Время")
        self.tree.heading("n", text="Сессий")
        self.tree.column("game", width=300)
        self.tree.column("time", width=140, anchor="center")
        self.tree.column("n", width=80, anchor="center")
        self.tree.pack(fill="both", expand=True)

    # ---------------------------------------------------------------- Сессии
    def _build_sessions_tab(self, nb):
        """Подробный список игровых сессий: дата, начало–конец, длительность.
        Ошибочную сессию можно выбрать и удалить — кнопкой или клавишей Delete."""
        f = ttk.Frame(nb, padding=12)
        nb.add(f, text="Сессии")
        top = ttk.Frame(f)
        top.pack(fill="x", pady=(0, 8))
        ttk.Label(top, text="Период:", style="Muted.TLabel").pack(side="left", padx=(0, 8))
        self.sess_period = tk.StringVar(value=self._keep.get("sess_period", "7 дней"))
        self._vars.append(self.sess_period)
        for name in PERIODS:
            ttk.Radiobutton(top, text=name, value=name, variable=self.sess_period,
                            style="Seg.Toolbutton", command=self.refresh
                            ).pack(side="left", padx=(0, 4))
        ttk.Button(top, text="🗑  Удалить выбранные…",
                   command=self._delete_selected_sessions).pack(side="right")

        self.sess_tree = ttk.Treeview(f, columns=("game", "day", "span", "dur"),
                                      show="headings", height=10)
        self.sess_tree.heading("game", text="Игра")
        self.sess_tree.heading("day", text="Дата")
        self.sess_tree.heading("span", text="Начало – конец")
        self.sess_tree.heading("dur", text="Длительность")
        self.sess_tree.column("game", width=260)
        self.sess_tree.column("day", width=110, anchor="center")
        self.sess_tree.column("span", width=190, anchor="center")
        self.sess_tree.column("dur", width=120, anchor="center")
        self.sess_tree.pack(fill="both", expand=True)
        self.sess_tree.bind("<Delete>", lambda _e: self._delete_selected_sessions())
        ttk.Label(f, text="Выбери сессию мышкой и нажми Delete, если трекер засёк что-то лишнее "
                          "(лаунчер, случайно открытый процесс).",
                  style="Muted.TLabel").pack(anchor="w", pady=(6, 0))

    def _delete_selected_sessions(self):
        sel = self.sess_tree.selection()
        if not sel:
            messagebox.showinfo("Сессии", "Сначала выбери одну или несколько сессий в таблице.",
                                parent=self)
            return
        word = ru_plural(len(sel), ("сессию", "сессии", "сессий"))
        if messagebox.askyesno("Сессии", f"Удалить {len(sel)} {word}? Это нельзя отменить.",
                               parent=self):
            for iid in sel:
                self.app.store.delete_session(int(iid))
            self.refresh()

    # ----------------------------------------------------------------- График
    def _build_chart_tab(self, nb):
        f = ttk.Frame(nb, padding=12)
        nb.add(f, text="График")
        seg = ttk.Frame(f)
        seg.pack(anchor="w", pady=(0, 8))
        self.chart_mode = tk.StringVar(value=self._keep.get("chart_mode", "Неделя"))
        for name in CHART_MODES:
            ttk.Radiobutton(seg, text=name, value=name, variable=self.chart_mode,
                            style="Seg.Toolbutton", command=self._on_chart_mode
                            ).pack(side="left", padx=(0, 4))
        self.chart_info = self._dyn(ttk.Label(f, style="Muted.TLabel", justify="left"))
        self.chart_info.pack(anchor="w", pady=(0, 6))
        self.canvas = tk.Canvas(f, height=300, bg=self.th["panel"], highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda e: self.draw_chart())
        self.canvas.bind("<Motion>", self._on_chart_motion)
        self.canvas.bind("<Leave>", self._on_chart_leave)

    def _on_chart_mode(self):
        self._hover = None
        self.reload_chart()

    def _on_chart_motion(self, e):
        idx = None
        if self._geom:
            ml, slot, n, mt, ph = self._geom
            if ml <= e.x < ml + slot * n and mt <= e.y <= mt + ph + 30:
                idx = int((e.x - ml) / slot)
        if idx != self._hover:
            self._hover = idx
            self.draw_chart()

    def _on_chart_leave(self, _e):
        if self._hover is not None:
            self._hover = None
            self.draw_chart()

    def reload_chart(self):
        """Пересчитывает данные графика из базы (при смене режима и раз в 5 секунд)."""
        store = self.app.store
        mode = self.chart_mode.get()
        data = [(short, full, store.seconds_between(t0, t1))
                for short, full, t0, t1 in build_buckets(mode, store)]
        total = sum(d[2] for d in data)
        avg = None  # среднее время за ИГРОВОЙ день (дни без игр не учитываются)
        if total <= 0:
            txt = "За этот период игр не было."
        else:
            best = max(data, key=lambda d: d[2])
            parts = []
            if mode in ("Неделя", "Месяц"):
                active = sum(1 for d in data if d[2] > 0)
                avg = total / active
                parts = [f"Всего: {fmt_hm(total)}",
                         f"Игровых дней: {active} из {len(data)}",
                         f"В среднем за игровой день: {fmt_dur(avg)} (пунктир на графике)"]
            elif mode == "Всё время":
                all_total = store.total(0)
                active = len(store.active_days(0, time.time() + 1))
                parts = [f"Всего: {fmt_hm(all_total)}",
                         f"Игровых дней: {active}",
                         f"В среднем за игровой день: {fmt_dur(all_total / max(active, 1))}"]
            else:
                parts = [f"Всего: {fmt_hm(total)}"]
            txt = "   •   ".join(parts) + f"\nБольше всего: {best[1]} — {fmt_dur(best[2])}"
        self._chart = {"mode": mode, "data": data, "total": total, "avg": avg}
        self.chart_info.config(text=txt)
        self.draw_chart()

    def draw_chart(self):
        if not self._chart:
            return
        th, c = self.th, self.canvas
        c.delete("all")
        data, mode, total = self._chart["data"], self._chart["mode"], self._chart["total"]
        w, h = max(c.winfo_width(), 360), max(c.winfo_height(), 220)
        n = len(data)
        self._bars = []
        self._geom = None
        if n == 0 or total <= 0:
            c.create_text(w / 2, h / 2, text="За этот период игр не было 🎉",
                          fill=th["muted"], font=("Segoe UI", 13))
            return

        ml, mr, mt, mb = 58, 18, 16, 50
        pw, ph = w - ml - mr, h - mt - mb
        max_sec = max(d[2] for d in data)
        in_min = max_sec <= 3600
        div, unit = (60, "мин") if in_min else (3600, "ч")
        max_val = max_sec / div
        step = nice_step(max_val / 4)
        ticks = max(1, math.ceil(max_val / step - 1e-9))
        top = step * ticks

        # сетка и подписи оси Y
        for k in range(ticks + 1):
            val = step * k
            y = mt + ph - ph * k / ticks
            opts = {} if k == 0 else {"dash": (2, 4)}
            c.create_line(ml, y, w - mr, y, fill=th["border"], **opts)
            c.create_text(ml - 8, y, text=f"{val:g} {unit}", anchor="e",
                          fill=th["muted"], font=("Segoe UI", 9))

        slot = pw / n
        bw = max(min(slot * 0.64, 56), 3)
        self._geom = (ml, slot, n, mt, ph)
        max_i = max(range(n), key=lambda i: data[i][2])
        max_labels = max(2, int(pw // 52))
        lab_step = max(1, math.ceil(n / max_labels))
        y_base = mt + ph

        # пунктир — среднее за игровой день (только для режимов по дням)
        avg = self._chart.get("avg")
        if avg:
            ya = y_base - ph * (avg / div) / top
            c.create_line(ml, ya, w - mr, ya, fill=th["muted"], dash=(6, 4))

        for i, (short, full, sec) in enumerate(data):
            cx = ml + slot * (i + 0.5)
            x0, x1 = cx - bw / 2, cx + bw / 2
            hh = ph * (sec / div) / top if sec > 0 else 0
            y0 = y_base - hh
            last = i == n - 1
            base = th["good"] if last else th["accent"]
            col = mix_color(base, "#ffffff", 0.3) if i == self._hover else base
            if sec > 0:
                c.create_rectangle(x0, y0, x1, y_base, fill=col, outline="")
                if (n <= 14 or i == max_i) and i != self._hover:
                    txt = f"{round(sec / 60)} мин" if in_min else f"{sec / 3600:.1f} ч"
                    c.create_text(cx, y0 - 9, text=txt, fill=th["text"],
                                  font=("Segoe UI", 9, "bold"))
            if i % lab_step == (n - 1) % lab_step:
                c.create_text(cx, y_base + 16, text=short, justify="center",
                              fill=th["text"] if last else th["muted"], font=("Segoe UI", 9))
            self._bars.append((x0, x1, y0, full, sec))

        # подсказка при наведении
        if self._hover is not None and self._hover < len(self._bars):
            x0, x1, yt, full, sec = self._bars[self._hover]
            cx = (x0 + x1) / 2
            t = c.create_text(cx, yt - 10, anchor="s", justify="center", fill=th["text"],
                              font=("Segoe UI", 9, "bold"), text=f"{full}\n{fmt_dur(sec)}")
            bb = c.bbox(t)
            if bb[1] < 4:  # не влезает сверху — ставим под верхушкой
                c.coords(t, cx, yt + 10)
                c.itemconfigure(t, anchor="n")
                bb = c.bbox(t)
            dx = 4 - bb[0] if bb[0] < 4 else (w - 4 - bb[2] if bb[2] > w - 4 else 0)
            if dx:
                c.move(t, dx, 0)
                bb = c.bbox(t)
            r = c.create_rectangle(bb[0] - 7, bb[1] - 5, bb[2] + 7, bb[3] + 5,
                                   fill=th["panel2"], outline=th["accent"])
            c.tag_raise(t, r)

    # ------------------------------------------------------------ Внешний вид
    def _build_look_tab(self, nb):
        st = self.app.store.settings
        f = self._make_scrollable(nb, "Внешний вид")

        ttk.Label(f, text="Стиль приложения", style="Head.TLabel").pack(anchor="w")
        tiles = ttk.Frame(f)
        tiles.pack(anchor="w", pady=(6, 10))
        for idx, (name, t) in enumerate(THEMES.items()):
            sel = name == st["theme"]
            tile = tk.Frame(tiles, bg=t["bg"], cursor="hand2", padx=8, pady=6,
                            highlightthickness=2,
                            highlightbackground=self.th["accent"] if sel else self.th["border"])
            tile.grid(row=idx // 3, column=idx % 3, padx=(0, 8), pady=(0, 8))
            sw = tk.Frame(tile, bg=t["bg"])
            sw.pack(anchor="w")
            parts = [sw]
            for col in (t["panel"], t["accent"], t["good"]):
                chip = tk.Frame(sw, bg=col, width=24, height=12)
                chip.pack(side="left", padx=(0, 3))
                parts.append(chip)
            lbl = tk.Label(tile, text=("✓ " if sel else "") + name, bg=t["bg"], fg=t["text"],
                           font=("Segoe UI", 9, "bold"), anchor="w", width=17)
            lbl.pack(anchor="w", pady=(4, 0))
            for w in (tile, lbl, *parts):
                w.bind("<Button-1>", lambda e, n=name: self._on_theme(n))

        ttk.Label(f, text="Секундомер (окошко на экране)", style="Head.TLabel").pack(anchor="w")
        self._dyn(ttk.Label(f, text="Все изменения видно сразу. Перетащи секундомер мышью "
                                    "в удобное место — позиция запомнится.",
                            style="Muted.TLabel", justify="left")).pack(anchor="w", pady=(0, 8))

        grid = ttk.Frame(f)
        grid.pack(fill="x")
        grid.columnconfigure(1, weight=1)

        # шрифт
        ttk.Label(grid, text="Шрифт цифр").grid(row=0, column=0, sticky="w", pady=5)
        self.font_var = tk.StringVar(value=st["font"])
        fcb = ttk.Combobox(grid, textvariable=self.font_var, values=FONTS,
                           state="readonly", width=18)
        fcb.grid(row=0, column=1, sticky="w", padx=10)
        fcb.bind("<<ComboboxSelected>>", lambda e: (self.focus_set(),
                                                     self._set("font", self.font_var.get())))

        # размер окошка: ширина и высота независимо — можно сделать тонкую длинную полоску
        ttk.Label(grid, text="Ширина окошка").grid(row=1, column=0, sticky="w", pady=5)
        self.w_lbl = ttk.Label(grid, text=f'{int(st["win_w"])} px', width=7)
        self.w_scale = ttk.Scale(grid, from_=WIN_MIN_W, to=700, value=st["win_w"],
                                 orient="horizontal",
                                 command=lambda v: self._on_win("win_w", v, self.w_lbl))
        self.w_scale.grid(row=1, column=1, sticky="we", padx=10)
        self.w_scale.bind("<ButtonRelease-1>", lambda e: self._finish_win())
        self.w_lbl.grid(row=1, column=2)

        ttk.Label(grid, text="Высота окошка").grid(row=2, column=0, sticky="w", pady=5)
        self.h_lbl = ttk.Label(grid, text=f'{int(st["win_h"])} px', width=7)
        self.h_scale = ttk.Scale(grid, from_=WIN_MIN_H, to=400, value=st["win_h"],
                                 orient="horizontal",
                                 command=lambda v: self._on_win("win_h", v, self.h_lbl))
        self.h_scale.grid(row=2, column=1, sticky="we", padx=10)
        self.h_scale.bind("<ButtonRelease-1>", lambda e: self._finish_win())
        self.h_lbl.grid(row=2, column=2)

        # размер подписей (игра, «Сегодня», лимит) — для тех, кому нужен крупный шрифт
        ts0 = float(st.get("text_scale", 1.0))
        ttk.Label(grid, text="Размер подписей").grid(row=3, column=0, sticky="w", pady=5)
        self.ts_lbl = ttk.Label(grid, text=f"{int(round(ts0 * 100))}%", width=7)
        ts = ttk.Scale(grid, from_=80, to=250, value=ts0 * 100, orient="horizontal",
                       command=self._on_text_scale)
        ts.grid(row=3, column=1, sticky="we", padx=10)
        ts.bind("<ButtonRelease-1>", lambda e: self._finish_win())
        self.ts_lbl.grid(row=3, column=2)

        # прозрачность
        ttk.Label(grid, text="Прозрачность").grid(row=4, column=0, sticky="w", pady=5)
        self.alpha_lbl = ttk.Label(grid, text=f"{int(st['alpha'] * 100)}%", width=4)
        sc2 = ttk.Scale(grid, from_=40, to=100, value=st["alpha"] * 100, orient="horizontal",
                        command=self._on_alpha)
        sc2.grid(row=4, column=1, sticky="we", padx=10)
        sc2.bind("<ButtonRelease-1>", lambda e: self.app.store.save_settings())
        self.alpha_lbl.grid(row=4, column=2)

        # цвет цифр
        ttk.Label(grid, text="Цвет цифр в игре").grid(row=5, column=0, sticky="w", pady=5)
        crow = ttk.Frame(grid)
        crow.grid(row=5, column=1, sticky="w", padx=10)
        self.swatch = tk.Label(crow, width=4, bg=st["timer_color"] or self.th["good"])
        self.swatch.pack(side="left", padx=(0, 8))
        ttk.Button(crow, text="Выбрать…", command=self._pick_color).pack(side="left")
        ttk.Button(crow, text="Сбросить",
                   command=lambda: self._set("timer_color", None)).pack(side="left", padx=6)

        # галочки
        checks = ttk.Frame(f)
        checks.pack(fill="x", pady=(12, 0))
        self._check(checks, "Показывать название игры", "show_game")
        self._check(checks, "Показывать «Сегодня: …»", "show_today")
        self._check(checks, "Показывать секунды", "show_seconds")
        self._check(checks, "Держать поверх всех окон", "topmost")
        self._check(checks, "Закрепить (не перетаскивать случайно)", "locked")

        ttk.Button(f, text="Вернуть настройки по умолчанию",
                   command=self._reset_look).pack(anchor="w", pady=(16, 0))

    def _set(self, key, val, save=True):
        st = self.app.store.settings
        if st.get(key) == val:
            return
        st[key] = val
        if key == "timer_color":
            self.swatch.config(bg=val or self.th["good"])
            if getattr(self, "limit_canvas", None):
                self._refresh_limit_preview()
        self.app.apply_change(key)
        if save:
            self.app.store.save_settings()

    def _check(self, parent, text, key):
        var = tk.BooleanVar(value=self.app.store.settings[key])
        self._vars.append(var)
        ttk.Checkbutton(parent, text=text, variable=var,
                        command=lambda: self._set(key, var.get())).pack(anchor="w", pady=2)

    def _on_theme(self, name):
        if name == self.app.store.settings["theme"]:
            return
        self._set("theme", name)
        # окно перестраиваем уже в новой теме и остаёмся на этой же вкладке
        self.app.root.after(50, lambda: self.app.open_stats(self.TAB_LOOK, force_new=True))

    def _on_win(self, key, v, lbl):
        val = int(float(v))
        lbl.config(text=f"{val} px")
        self._pending_win[key] = val
        if self._win_job is None:  # пересборка окошка — не чаще раза в ~80 мс
            self._win_job = self.after(80, self._flush_win)

    def _on_text_scale(self, v):
        val = int(round(float(v) / 10) * 10)   # шаг 10%
        self.ts_lbl.config(text=f"{val}%")
        self._pending_win["text_scale"] = val / 100
        if self._win_job is None:
            self._win_job = self.after(80, self._flush_win)

    def _flush_win(self):
        self._win_job = None
        pending, self._pending_win = self._pending_win, {}
        for key, val in pending.items():
            self._set(key, val, save=False)

    def _finish_win(self):
        if self._win_job is not None:
            self.after_cancel(self._win_job)
            self._win_job = None
        self._flush_win()
        self.app.store.save_settings()

    def sync_size(self):
        """Подтягивает ползунки к реальному размеру (после растягивания мышью)."""
        st = self.app.store.settings
        if not hasattr(self, "w_scale"):
            return
        for sc, lbl, key in ((self.w_scale, self.w_lbl, "win_w"), (self.h_scale, self.h_lbl, "win_h")):
            sc.set(st[key])
            lbl.config(text=f"{int(st[key])} px")

    def _on_alpha(self, v):
        v = round(float(v) / 100, 2)
        self.alpha_lbl.config(text=f"{int(v * 100)}%")
        self._set("alpha", v, save=False)

    def _pick_color(self):
        cur = self.app.store.settings["timer_color"] or self.th["good"]
        _rgb, hx = colorchooser.askcolor(color=cur, parent=self, title="Цвет цифр секундомера")
        if hx:
            self._set("timer_color", hx)

    def _reset_look(self):
        st = self.app.store.settings
        # сбрасываем только внешний вид: позиция и лимиты остаются как были
        keep = {k: v for k, v in st.items() if k in ("x", "y") or k.startswith("limit_")}
        st.update(DEFAULT_SETTINGS)
        st.update(keep)
        self.app.store.save_settings()
        self.app.apply_settings()
        self.app.root.after(50, lambda: self.app.open_stats(self.TAB_LOOK, force_new=True))

    # -------------------------------------------------------------- Настройки
    def _limit_row(self, grid, row, text, key):
        """Строка «название  [ч] ч [мин] мин» для одного лимита."""
        total = int(self.app.store.settings[key])
        vh, vm = tk.StringVar(value=str(total // 60)), tk.StringVar(value=str(total % 60))
        self._vars += [vh, vm]

        def apply(_e=None):
            try:
                h, m = int(vh.get()), int(vm.get())
            except ValueError:
                return  # пока вводится — не трогаем
            self._set(key, max(0, min(h, 23)) * 60 + max(0, min(m, 59)))

        ttk.Label(grid, text=text).grid(row=row, column=0, sticky="w", pady=4, padx=(0, 14))
        sh = ttk.Spinbox(grid, from_=0, to=23, width=4, textvariable=vh, command=apply)
        sh.grid(row=row, column=1)
        ttk.Label(grid, text="ч").grid(row=row, column=2, padx=(4, 12))
        sm = ttk.Spinbox(grid, from_=0, to=59, width=4, textvariable=vm, command=apply)
        sm.grid(row=row, column=3)
        ttk.Label(grid, text="мин").grid(row=row, column=4, padx=(4, 0))
        for sp in (sh, sm):
            sp.bind("<KeyRelease>", apply)
            sp.bind("<FocusOut>", apply)

    def _build_limits_tab(self, nb):
        th = self.th
        f = self._make_scrollable(nb, "Лимиты")
        ttk.Label(f, text="Лимиты игрового времени", style="Head.TLabel").pack(anchor="w")
        self._dyn(ttk.Label(
            f, style="Muted.TLabel", justify="left",
            text="Задай, сколько можно играть: за один раз и за день (0 — этот лимит не "
                 "используется). Значения сохраняются и действуют при следующих запусках.")
                  ).pack(anchor="w", pady=(0, 8))
        self._check(f, "Включить лимиты", "limit_enabled")
        lim = ttk.Frame(f)
        lim.pack(anchor="w", pady=(6, 2))
        self._limit_row(lim, 0, "Одна сессия (подряд)", "limit_session_min")
        self._limit_row(lim, 1, "День (всего за сутки)", "limit_day_min")
        self._check(f, "Звуковой сигнал при превышении лимита", "limit_sound")
        ttk.Label(f, text="Звук сигнала", style="Head.TLabel").pack(anchor="w", pady=(10, 2))
        self.sound_var = tk.StringVar(value=self.app.store.settings.get("limit_sound_name", DEFAULT_SOUND))
        self._vars.append(self.sound_var)
        sgrid = ttk.Frame(f)
        sgrid.pack(anchor="w")
        for i, (key, (label, *_rest)) in enumerate(SOUNDS.items()):
            col = (i % 2) * 3
            ttk.Radiobutton(sgrid, text=label, value=key, variable=self.sound_var,
                            command=self._choose_sound).grid(row=i // 2, column=col,
                                                             sticky="w", pady=3)
            ttk.Button(sgrid, text="▶", width=3,
                       command=lambda k=key: play_alert(None, k, self._volume())
                       ).grid(row=i // 2, column=col + 1, padx=(6, 32), pady=3)
        srow = ttk.Frame(f)
        srow.pack(anchor="w", pady=(6, 0))
        ttk.Button(srow, text="▶  Проверить выбранный", command=self._test_sound).pack(side="left")
        ttk.Button(srow, text="Свой звук (.wav)…", command=self._pick_sound).pack(side="left", padx=6)
        vrow = ttk.Frame(f)
        vrow.pack(anchor="w", pady=(10, 0))
        ttk.Label(vrow, text="Громкость").pack(side="left", padx=(0, 10))
        vol0 = int(round(self.app.store.settings.get("limit_volume", 0.7) * 100))
        self.vol_lbl = ttk.Label(vrow, text=f"{vol0}%", width=5)
        vs = ttk.Scale(vrow, from_=0, to=100, value=vol0, orient="horizontal", length=260,
                       command=self._on_volume)
        vs.pack(side="left")
        self.vol_lbl.pack(side="left", padx=(8, 0))
        vs.bind("<ButtonRelease-1>", self._finish_volume)
        ttk.Label(f, style="Muted.TLabel",
                  text="100% — максимум без искажений. Общая громкость системы тоже влияет."
                  ).pack(anchor="w", pady=(2, 0))
        self.sound_lbl = ttk.Label(f, style="Muted.TLabel")
        self.sound_lbl.pack(anchor="w", pady=(4, 0))
        self._update_sound_label()

        # --- чем «измерять» превышенное время ---
        ttk.Separator(f).pack(fill="x", pady=14)
        ttk.Label(f, text="Чем могло быть превышенное время", style="Head.TLabel").pack(anchor="w")
        self._dyn(ttk.Label(
            f, style="Muted.TLabel", justify="left",
            text="Когда лимит превышен, под секундомером пишется, сколько ты мог бы успеть "
                 "вместо этого. Выбери, что тебе важнее.")).pack(anchor="w", pady=(0, 6))
        self.alt_var = tk.StringVar(value=self.app.store.settings.get("limit_alt", "books"))
        self._vars.append(self.alt_var)
        agrid = ttk.Frame(f)
        agrid.pack(anchor="w")
        for i, (key, label, _per, _forms) in enumerate(ALT_UNITS):
            ttk.Radiobutton(agrid, text=label, value=key, variable=self.alt_var,
                            command=lambda: self._set("limit_alt", self.alt_var.get())
                            ).grid(row=i // 2, column=i % 2, sticky="w", padx=(0, 28), pady=3)

        # --- плавный градиент цвета ---
        ttk.Separator(f).pack(fill="x", pady=14)
        ttk.Label(f, text="Как будет меняться цвет секундомера", style="Head.TLabel").pack(anchor="w")
        self._dyn(ttk.Label(
            f, style="Muted.TLabel", justify="left",
            text="За 10 минут до лимита цвет цифр, точки и рамки плавно сдвигается по кругу "
                 "Иттена и на отметке лимита становится противоположным.")).pack(anchor="w", pady=(0, 6))
        self.limit_canvas = tk.Canvas(f, width=GRAD_W, height=50, bg=th["bg"],
                                      highlightthickness=0)
        self.limit_canvas.pack(anchor="w")
        self._refresh_limit_preview()

    def _refresh_limit_preview(self):
        """Плавная полоска: от обычного цвета цифр к противоположному по кругу Иттена."""
        th, st = self.th, self.app.store.settings
        base = st["timer_color"] or th["good"]
        c = self.limit_canvas
        c.delete("all")
        for x in range(GRAD_W):
            c.create_line(x, 0, x, 28, fill=itten_shift(base, x / (GRAD_W - 1), th["bad"]))
        c.create_rectangle(0, 0, GRAD_W - 1, 27, outline=th["border"])
        c.create_text(2, 40, anchor="w", fill=th["muted"], font=("Segoe UI", 9),
                      text="за 10 мин до лимита")
        c.create_text(GRAD_W - 2, 40, anchor="e", fill=th["muted"], font=("Segoe UI", 9),
                      text="лимит")

    # ----- звук -----
    def _update_sound_label(self):
        st = self.app.store.settings
        path = st.get("limit_sound_file")
        if path and os.path.exists(path):
            self.sound_lbl.config(text=f"Сейчас: свой файл «{os.path.basename(path)}»")
        else:
            label = SOUNDS.get(st.get("limit_sound_name"), SOUNDS[DEFAULT_SOUND])[0]
            self.sound_lbl.config(text=f"Сейчас: {label}")

    def _volume(self) -> float:
        return float(self.app.store.settings.get("limit_volume", 0.7))

    def _on_volume(self, v):
        val = int(round(float(v) / 5) * 5)   # шаг 5% — меньше копий в кэше
        self.vol_lbl.config(text=f"{val}%")
        self._set("limit_volume", val / 100, save=False)

    def _finish_volume(self, _e=None):
        self.app.store.save_settings()
        self._test_sound()   # сразу проигрываем образец на новой громкости

    def _choose_sound(self):
        """Выбор встроенного звука: сбрасывает свой файл и сразу проигрывает образец."""
        self._set("limit_sound_name", self.sound_var.get())
        self._set("limit_sound_file", None)
        self._update_sound_label()
        play_alert(None, self.sound_var.get(), self._volume())

    def _test_sound(self):
        st = self.app.store.settings
        if not play_alert(st.get("limit_sound_file"), st.get("limit_sound_name", DEFAULT_SOUND),
                          self._volume()):
            self.app.root.bell()

    def _pick_sound(self):
        path = filedialog.askopenfilename(parent=self, title="Выбери звук (.wav)",
                                          filetypes=[("Звук WAV", "*.wav")])
        if path:
            self._set("limit_sound_file", path)
            self._update_sound_label()
            self._test_sound()

    def _build_settings_tab(self, nb):
        f = ttk.Frame(nb, padding=18)   # без прокрутки: содержимого немного
        nb.add(f, text="Настройки")

        ttk.Label(f, text="Какие программы считаются играми", style="Head.TLabel").pack(anchor="w")
        self._dyn(ttk.Label(f, justify="left", style="Muted.TLabel",
                            text="Приложение отслеживает программы из списка, если у них открыто окно. "
                                 "Каталог содержит около 100 популярных игр. Установленные игры Steam "
                                 "и Epic Games также обнаруживаются автоматически по манифестам и "
                                 "папкам установки. Для остальных игр можно добавить EXE вручную.")
                  ).pack(anchor="w", pady=(0, 6))
        box = ttk.Frame(f)
        box.pack(fill="both", expand=True, pady=4)
        self.lb = tk.Listbox(box, height=6, bg=self.th["panel"], fg=self.th["text"],
                             selectbackground=self.th["accent"], selectforeground=self.th["on"],
                             highlightthickness=0, bd=0, activestyle="none",
                             font=("Segoe UI", 10))
        sb = ttk.Scrollbar(box, command=self.lb.yview)
        self.lb.configure(yscrollcommand=sb.set)
        self.lb.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        row = ttk.Frame(f)
        row.pack(fill="x", pady=(6, 0))
        self.entry = ttk.Entry(row)
        self.entry.pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Добавить", command=self.add_game).pack(side="left", padx=6)
        ttk.Button(row, text="Удалить", command=self.del_game).pack(side="left")
        ttk.Button(f, text="Выбрать из запущенных процессов…",
                   command=self.pick_process).pack(anchor="w", pady=8)
        ttk.Label(f, text="Для проверки добавь, например, notepad.exe (Блокнот)",
                  style="Muted.TLabel").pack(anchor="w")

        if autostart_supported():
            self.auto_var = tk.BooleanVar(value=autostart_enabled())
            ttk.Checkbutton(f, text="Запускать вместе с Windows (учёт будет идти сам)",
                            variable=self.auto_var, command=self.toggle_autostart
                            ).pack(anchor="w", pady=(14, 0))
        ttk.Label(f, style="Muted.TLabel", justify="left",
                  text="Быстрые клавиши: Ctrl+Shift+G — скрыть / показать секундомер "
                       "(нужен модуль keyboard: pip install keyboard).\n"
                       "Иконка в трее появится при установленных pystray и Pillow: "
                       "pip install pystray pillow.").pack(anchor="w", pady=(10, 0))
        ttk.Button(f, text="Очистить всю статистику…", style="Danger.TButton",
                   command=self.clear_stats).pack(anchor="w", pady=(14, 0))
        self.fill_list()

    def toggle_autostart(self):
        try:
            set_autostart(self.auto_var.get())
        except OSError as err:
            self.auto_var.set(autostart_enabled())
            messagebox.showerror("Автозапуск", f"Не удалось изменить настройку:\n{err}",
                                 parent=self)

    def clear_stats(self):
        if messagebox.askyesno("Очистка", "Удалить ВСЮ накопленную статистику? "
                                          "Это нельзя отменить.", parent=self):
            self.app.store.clear_all()
            self.refresh()

    def fill_list(self):
        self.lb.delete(0, "end")
        for g in sorted(set(self.app.store.games)):
            self.lb.insert("end", g)

    def add_game(self, name=None):
        name = (name or self.entry.get()).strip().lower()
        if name and name not in self.app.store.games:
            self.app.store.games.append(name)
            self.app.store.save_games()
            self.fill_list()
        self.entry.delete(0, "end")

    def del_game(self):
        for i in reversed(self.lb.curselection()):
            g = self.lb.get(i)
            if g in self.app.store.games:
                self.app.store.games.remove(g)
        self.app.store.save_games()
        self.fill_list()

    def pick_process(self):
        th = self.th
        win = tk.Toplevel(self)
        win.title("Запущенные процессы")
        win.geometry("340x440")
        win.configure(bg=th["bg"])
        lb = tk.Listbox(win, bg=th["panel"], fg=th["text"], selectbackground=th["accent"],
                        selectforeground=th["on"], highlightthickness=0, bd=0,
                        selectmode="extended", font=("Segoe UI", 10))
        lb.pack(fill="both", expand=True, padx=10, pady=10)
        names = set()
        for p in psutil.process_iter(["name"]):
            if p.info["name"]:
                names.add(p.info["name"])
        for n in sorted(names, key=str.lower):
            lb.insert("end", n)

        def ok():
            for i in lb.curselection():
                self.add_game(lb.get(i))
            win.destroy()

        ttk.Button(win, text="Добавить выбранные", command=ok).pack(pady=(0, 10))

    # ------------------------------------------------------ обновление данных
    def refresh(self):
        store = self.app.store
        th = self.th
        since = period_start(self.period.get())
        total = store.total(since)
        summary = f"Всего за период: {fmt_hm(total)}   •   сессий: {store.session_count(since)}"
        for lbl in self.summary_labels:
            lbl.config(text=summary)

        self._update_skills(total / 3600)

        self.tree.delete(*self.tree.get_children())
        # разные файлы одной игры (например, два exe лиги) объединяем под одним названием
        merged = {}
        for game, t, n in store.by_game(since):
            name = pretty_name(game)
            old_t, old_n = merged.get(name, (0.0, 0))
            merged[name] = (old_t + t, old_n + n)
        for name, (t, n) in sorted(merged.items(), key=lambda kv: -kv[1][0]):
            self.tree.insert("", "end", values=(name, fmt_hm(t), n))

        # --- вкладка «Сессии»: подробный список с возможностью удалить ошибочную ---
        self.sess_tree.delete(*self.sess_tree.get_children())
        for sid, game, st, en in self.app.store.list_sessions(period_start(self.sess_period.get())):
            d0, d1 = datetime.fromtimestamp(st), datetime.fromtimestamp(en)
            span = f"{d0:%H:%M}–{d1:%H:%M}" if d0.date() == d1.date() \
                else f"{d0:%d.%m %H:%M} – {d1:%d.%m %H:%M}"
            self.sess_tree.insert("", "end", iid=str(sid),
                                  values=(pretty_name(game), f"{d0:%d.%m.%Y}", span, fmt_dur(en - st)))
        self.reload_chart()

    def _live(self):
        """Счётчики на вкладке «Навыки» обновляются каждую секунду, пока вкладка открыта."""
        if not self.winfo_exists():
            return
        try:
            if self.nb.select() == str(self.skills_tab):
                since = period_start(self.period.get())
                self._update_skills(self.app.store.total(since) / 3600)
        except tk.TclError:
            pass
        self.after(1000, self._live)

    def _auto(self):
        if self.winfo_exists():
            self.refresh()
            self.after(5000, self._auto)


# ----------------------------------------------------------------------------
# Главное приложение: секундомер + фоновый трекер
# ----------------------------------------------------------------------------
class App:
    def __init__(self):
        self.store = Storage()
        self._installed_game_dirs = discover_installed_game_dirs()
        self._last_install_scan = time.monotonic()
        self._update_check_running = False
        self.active = {}   # имя игры/процесса -> (id сессии, время старта)
        self.pending = {}  # кандидаты на старт сессии: имя -> (время, число подтверждений)
        self.stats_win = None
        self.today_total = 0.0
        self._poll_time = time.time()
        self._notified = set()   # лимиты, о которых уже просигналили
        self._border_now = None
        self.limit_lbl = None
        self.popup = None        # открытое всплывающее меню
        self._menu_timer = None
        self.menu_btn = None
        self.blink = False
        self.today = None

        self.root = tk.Tk()
        self.root.title("Game Timer")
        self._app_icon_image = None
        self._apply_app_icon()
        self.root.overrideredirect(True)  # без рамки

        st = self.store.settings
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        x, y = st["x"], st["y"]
        if not (0 <= x < sw - 60 and 0 <= y < sh - 40):
            x, y = 30, 30
        self.root.geometry(f"+{x}+{y}")

        self.apply_settings()
        self._setup_tray()
        self._setup_hotkey()
        # приветственное окно — только для совсем нового пользователя
        # (нет ни файла настроек, ни накопленной статистики)
        fresh_user = self.store.first_start() is None and not os.path.exists(SETTINGS_PATH)
        if fresh_user:
            self.root.after(400, self._show_onboarding)
        self.poll()
        self.tick()
        self.root.after(5000, self.check_for_updates)

    # ----- фирменная иконка приложения -----
    def _apply_app_icon(self):
        """Ставит одну и ту же иконку на главное окно и дочерние окна Tk."""
        try:
            if os.path.isfile(APP_ICON_PNG_PATH):
                self._app_icon_image = tk.PhotoImage(file=APP_ICON_PNG_PATH)
                self.root.iconphoto(True, self._app_icon_image)
            elif os.name == "nt" and os.path.isfile(APP_ICON_ICO_PATH):
                self.root.iconbitmap(APP_ICON_ICO_PATH)
        except (tk.TclError, OSError):
            self._app_icon_image = None

    # ----- оформление -----
    def theme(self):
        return THEMES.get(self.store.settings["theme"], THEMES[DEFAULT_THEME])

    def apply_settings(self):
        st = self.store.settings
        apply_ttk_style(self.root, self.theme())
        self.root.attributes("-topmost", bool(st["topmost"]))
        self.root.attributes("-alpha", float(st["alpha"]))
        self.build_widget()
        self.update_widget(time.time())

    def apply_change(self, key):
        """Применяет одну настройку «по-лёгкому», без перерисовки всего интерфейса."""
        st = self.store.settings
        if key == "alpha":
            self.root.attributes("-alpha", float(st["alpha"]))
        elif key == "font":
            if getattr(self, "_digits_font", None) is not None:
                self._digits_font.configure(family=st["font"])
                self._fit_key = None
                self._fit_digits()
        elif key == "timer_color":
            self.update_widget(time.time())
        elif key == "topmost":
            self.root.attributes("-topmost", bool(st["topmost"]))
        elif key == "locked":
            pass
        elif key in ("show_game", "show_today", "show_seconds", "limit_enabled",
                     "win_w", "win_h", "text_scale"):
            self._notified.clear()
            self.build_widget()
            self.update_widget(time.time())
        elif key.startswith("limit_"):
            self._notified.clear()
            self.update_widget(time.time())
        else:  # тема и всё остальное — полная перерисовка
            self.apply_settings()

    def build_widget(self):
        st, th = self.store.settings, self.theme()
        self.close_menu()
        # удаляем только свой контейнер: окно статистики — тоже «ребёнок» root,
        # его трогать нельзя, иначе оно закрывается при любом изменении настроек
        if getattr(self, "view", None) is not None:
            self.view.destroy()
        W = max(WIN_MIN_W, int(st.get("win_w", 210)))
        H = max(WIN_MIN_H, int(st.get("win_h", 150)))
        self.root.geometry(f"{W}x{H}")   # размер задан явно — окно не подстраивается под содержимое
        self.root.configure(bg=th["border"])
        box = self.view = tk.Frame(self.root, bg=th["bg"])
        box.pack(padx=2, pady=2, fill="both", expand=True)   # рамка 2 px — она же индикатор игры
        iw, ih = W - 4, H - 4
        self.dot = None   # точки больше нет: состояние показывает рамка окошка

        # широкое низкое окно — подписи справа от цифр; обычное — подписи сверху и снизу
        horizontal = W / H >= 2.2
        # базовый размер подписей — не меньше 10 pt (читаемость), дальше множитель из настроек
        base = max(10, min(13, round(min(iw / 20, ih / 11))))
        small_pt = max(8, min(40, round(base * float(st.get("text_scale", 1.0)))))
        small = ("Segoe UI", small_pt)
        fsmall = tkfont.Font(family="Segoe UI", size=small_pt)
        line_px = fsmall.metrics("linespace") + 2
        # ширина типичных строк — по ней считаем ширину колонки и сколько строк займёт текст
        w_status = fsmall.measure("Игра не запущена")
        w_today = fsmall.measure("Сегодня: 7 ч 18 мин")
        w_limit = fsmall.measure("Лимит дня превышен на 4 ч 18 мин (≈ 107 строк кода)")
        if horizontal:
            info_w = int(min(iw * 0.5, max(110, max(w_status, w_today) + 20)))
            wrap = info_w - 12
        else:
            info_w = 0
            wrap = max(iw - 16, 60)

        def lines_for(width):
            return max(1, math.ceil(width / wrap))

        # какие строки помещаются (приоритет: игра, лимит, «сегодня»); цифры остаются главными
        if horizontal:
            budget = ih - 8
        else:
            budget = ih - min(ih * 0.62, iw / 3.6 + 4) - 8
        cands = []
        if st["show_game"]:
            cands.append(("status", lines_for(w_status)))
        if st["limit_enabled"]:
            cands.append(("limit", lines_for(w_limit)))
        if st["show_today"]:
            cands.append(("today", lines_for(w_today)))
        chosen, used = set(), 0.0
        for name, cost in cands:
            if used + cost * line_px <= budget:
                chosen.add(name)
                used += cost * line_px

        drag_widgets = [box]
        if horizontal and chosen:
            info = tk.Frame(box, bg=th["bg"], width=info_w)
            info.pack(side="right", fill="y", padx=(0, 6))
            info.pack_propagate(False)
            parent = tk.Frame(info, bg=th["bg"])
            parent.pack(expand=True, anchor="w", fill="x")
            drag_widgets += [info, parent]
        else:
            parent = box

        def label(color):
            return tk.Label(parent, text="", fg=color, bg=th["bg"], font=small, anchor="w",
                            justify="left", wraplength=wrap)

        self.status = label(th["muted"])
        self.today = label(th["accent"]) if st["show_today"] else None
        self.limit_lbl = label(th["muted"]) if st["limit_enabled"] else None
        if horizontal:
            for name, lbl in (("status", self.status), ("limit", self.limit_lbl), ("today", self.today)):
                if name in chosen:
                    lbl.pack(fill="x", pady=1)
        else:
            if "status" in chosen:
                self.status.pack(side="top", fill="x", padx=8, pady=(4, 0))
            if "limit" in chosen:
                self.limit_lbl.pack(side="bottom", fill="x", padx=8, pady=(0, 4))
            if "today" in chosen:
                self.today.pack(side="bottom", fill="x", padx=8)

        # маленькая иконка меню в углу — размер подстраивается под высоту окна
        btn_pt = max(7, min(11, ih // 3))
        self.menu_btn = self._mk_btn(box, "☰", self.show_menu, th, btn_pt)
        self.menu_btn.place(relx=1.0, x=-4, y=2, anchor="ne")

        # если над цифрами нет верхней подписи и справа нет колонки текста,
        # резервируем справа место под кнопку ☰, чтобы она не перекрывала секунды
        need_btn_pad = not (horizontal and chosen) and ("status" not in chosen)
        pad_r = (self.menu_btn.winfo_reqwidth() + 6) if need_btn_pad else 4

        # цифры занимают всё оставшееся место; размер шрифта подбирается автоматически
        self._digits_font = tkfont.Font(family=st["font"], size=-24, weight="bold")
        self.timer = tk.Label(box, text="00:00:00", fg=th["muted"], bg=th["bg"],
                              font=self._digits_font, bd=0, padx=0, pady=0)
        if horizontal:
            self.timer.pack(side="left", fill="both", expand=True,
                            padx=(4, pad_r if not chosen else 0))
        else:
            self.timer.pack(fill="both", expand=True, padx=(4, pad_r), pady=2)
        self.menu_btn.lift()
        self._fit_key = None
        self.timer.bind("<Configure>", self._fit_digits)
        self._border_now = th["border"]

        # перетаскивание окна мышью
        for w in (*drag_widgets, self.status, self.timer, self.today, self.limit_lbl):
            if w is not None:
                w.bind("<ButtonPress-1>", self._drag_start)
                w.bind("<B1-Motion>", self._drag_move)
                w.bind("<ButtonRelease-1>", self._drag_end)
                w.bind("<Button-3>", self.show_menu)  # правая кнопка мыши — то же меню
        self._add_resize_handles(box, th)

    def _fit_digits(self, _e=None):
        """Подбирает самый крупный шрифт, при котором цифры целиком помещаются в свою область."""
        t, st = self.timer, self.store.settings
        w, h = t.winfo_width() - 4, t.winfo_height() - 6
        if w < 20 or h < 10:
            return
        key = (w, h, st["font"], bool(st["show_seconds"]))
        if key == getattr(self, "_fit_key", None):
            return
        self._fit_key = key
        text = "00:00:00" if st["show_seconds"] else "00:00"
        probe = getattr(self, "_probe_font", None)
        if probe is None:
            probe = self._probe_font = tkfont.Font(family=st["font"], size=-100, weight="bold")
        else:
            probe.configure(family=st["font"], size=-100)
        mw, mh = max(probe.measure(text), 1), max(probe.metrics("linespace"), 1)
        lo = max(6, min(h, 600, int(min(w * 100 / mw, h * 100 / mh))))
        probe.configure(size=-lo)
        while lo > 6 and (probe.measure(text) > w or probe.metrics("linespace") > h):
            lo -= 1
            probe.configure(size=-lo)
        if self._digits_font.cget("size") != -lo:
            self._digits_font.configure(size=-lo)

    # ----- растягивание секундомера (у окна без рамки нет своих краёв) -----
    # Ширина и высота меняются независимо: правый край — ширина, нижний — высота,
    # угол — обе сразу. Можно сделать тонкую длинную полоску.
    def _add_resize_handles(self, box, th):
        nt = os.name == "nt"
        cur_e = "size_we" if nt else "sb_h_double_arrow"
        cur_s = "size_ns" if nt else "sb_v_double_arrow"
        cur_se = "size_nw_se" if nt else "bottom_right_corner"
        right = tk.Frame(box, bg=th["bg"], width=4, cursor=cur_e)
        right.place(relx=1.0, rely=0.0, relheight=1.0, anchor="ne")
        bottom = tk.Frame(box, bg=th["bg"], height=4, cursor=cur_s)
        bottom.place(relx=0.0, rely=1.0, relwidth=1.0, anchor="sw")
        corner = tk.Label(box, text="◢", fg=th["muted"], bg=th["bg"], bd=0, padx=0, pady=0,
                          font=("Segoe UI", 6), cursor=cur_se)
        corner.place(relx=1.0, rely=1.0, anchor="se")
        for w, mode in ((right, "e"), (bottom, "s"), (corner, "se")):
            w.bind("<ButtonPress-1>", lambda ev, m=mode: self._rs_start(ev, m))
            w.bind("<B1-Motion>", self._rs_move)
            w.bind("<ButtonRelease-1>", self._rs_end)

    def _rs_start(self, e, mode):
        self._rs = {"mode": mode, "x": e.x_root, "y": e.y_root,
                    "w": self.root.winfo_width(), "h": self.root.winfo_height(),
                    "job": None, "target": None}

    def _rs_move(self, e):
        r = getattr(self, "_rs", None)
        if not r:
            return
        w, h = r["w"], r["h"]
        if r["mode"] in ("e", "se"):
            w += e.x_root - r["x"]
        if r["mode"] in ("s", "se"):
            h += e.y_root - r["y"]
        w = max(WIN_MIN_W, min(self.root.winfo_screenwidth(), w))
        h = max(WIN_MIN_H, min(self.root.winfo_screenheight(), h))
        r["target"] = (int(w), int(h))
        if r["job"] is None:   # событий мыши очень много — применяем не чаще ~60 раз в секунду
            r["job"] = self.root.after(16, self._rs_apply)

    def _rs_apply(self):
        r = getattr(self, "_rs", None)
        if r:
            r["job"] = None
            if r["target"]:
                self.root.geometry("%dx%d" % r["target"])   # цифры подгонит _fit_digits

    def _rs_end(self, _e):
        r = getattr(self, "_rs", None)
        if not r:
            return
        self._rs = None
        if r["job"] is not None:
            self.root.after_cancel(r["job"])
        if r["target"]:
            st = self.store.settings
            st["win_w"], st["win_h"] = r["target"]
            self.store.save_settings()
            # один раз пересобираем окошко: раскладка могла смениться (широкая / обычная)
            self.root.after(10, lambda: (self.build_widget(), self.update_widget(time.time())))
            sw = self.stats_win
            if sw is not None and sw.winfo_exists():
                sw.sync_size()

    def _mk_btn(self, parent, text, cmd, th, pt=9):
        b = tk.Label(parent, text=text, fg=th["muted"], bg=th["bg"], padx=4, cursor="hand2",
                     font=("Segoe UI", max(7, pt)))
        b.bind("<Button-1>", cmd)
        b.bind("<Enter>", lambda e: b.config(bg=th["accent"], fg=th["on"]))
        b.bind("<Leave>", lambda e: b.config(bg=th["bg"], fg=th["muted"]))
        return b

    # ----- меню (кнопка ☰ или правая кнопка мыши) -----
    # Собственное всплывающее меню вместо tk.Menu: стандартное меню на Linux
    # закрывается при отпускании кнопки мыши, и пункты приходится выбирать «с зажатием».
    def show_menu(self, e):
        if self.popup is not None:  # повторный клик по ☰ закрывает меню
            self.close_menu()
            return
        th, st = self.theme(), self.store.settings
        pop = tk.Toplevel(self.root)
        pop.overrideredirect(True)
        pop.attributes("-topmost", True)
        pop.configure(bg=th["border"])
        box = tk.Frame(pop, bg=th["panel"])
        box.pack(padx=1, pady=1)
        items = [
            ("📊  Статистика и навыки", lambda: self.open_stats(StatsWindow.TAB_SKILLS)),
            ("⏱  Лимиты времени", lambda: self.open_stats(StatsWindow.TAB_LIMITS)),
            ("🎨  Внешний вид секундомера", lambda: self.open_stats(StatsWindow.TAB_LOOK)),
            ("⚙  Настройки и список игр", lambda: self.open_stats(StatsWindow.TAB_SETTINGS)),
            None,
            ("🔓  Открепить секундомер" if st["locked"] else "🔒  Закрепить секундомер",
             self.toggle_lock),
            ("👁  Скрыть секундомер (Ctrl+Shift+G)", self.toggle_widget),
            None,
            ("✕  Выйти", self.quit),
        ]
        for it in items:
            if it is None:
                tk.Frame(box, bg=th["border"], height=1).pack(fill="x", pady=3)
                continue
            text, cmd = it
            lb = tk.Label(box, text=text, anchor="w", padx=14, pady=6, bg=th["panel"],
                          fg=th["text"], font=("Segoe UI", 10), cursor="hand2")
            lb.pack(fill="x")
            lb.bind("<Enter>", lambda ev, l=lb: l.config(bg=th["accent"], fg=th["on"]))
            lb.bind("<Leave>", lambda ev, l=lb: l.config(bg=th["panel"], fg=th["text"]))
            lb.bind("<Button-1>", lambda ev, c=cmd: self._menu_pick(c))

        pop.update_idletasks()
        w, h = pop.winfo_reqwidth(), pop.winfo_reqheight()
        btn = self.menu_btn
        if btn is not None and e.widget is btn:   # под кнопкой ☰
            x, y = btn.winfo_rootx(), btn.winfo_rooty() + btn.winfo_height() + 4
        else:                                      # рядом с курсором (правая кнопка)
            x, y = e.x_root + 6, e.y_root + 6
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        x, y = max(0, min(x, sw - w - 4)), max(0, min(y, sh - h - 4))
        pop.geometry(f"+{x}+{y}")
        pop.bind("<Escape>", lambda ev: self.close_menu())
        pop.bind("<Enter>", lambda ev: self._menu_timer_cancel())
        pop.bind("<Leave>", lambda ev: self._menu_timer_start(1200))
        self.popup = pop
        self._menu_timer_start(4000)  # если курсор так и не зашёл в меню — закрыть
        pop.focus_set()

    def _menu_pick(self, cmd):
        self.close_menu()
        self.root.after(10, cmd)

    def _menu_timer_start(self, ms):
        self._menu_timer_cancel()
        self._menu_timer = self.root.after(ms, self.close_menu)

    def _menu_timer_cancel(self):
        if self._menu_timer is not None:
            self.root.after_cancel(self._menu_timer)
            self._menu_timer = None

    def close_menu(self):
        self._menu_timer_cancel()
        if self.popup is not None:
            try:
                self.popup.destroy()
            except tk.TclError:
                pass
            self.popup = None

    def toggle_lock(self):
        st = self.store.settings
        st["locked"] = not st["locked"]
        self.store.save_settings()
        # если окно настроек открыто — перестроим его, чтобы галочка совпала
        if self.stats_win is not None and self.stats_win.winfo_exists():
            self.root.after(50, lambda: self.open_stats(StatsWindow.TAB_LOOK, force_new=True))

    # ----- скрытие / показ секундомера (меню ☰, трей, хоткей) -----
    def toggle_widget(self):
        if self.root.winfo_viewable():
            self.root.withdraw()
        else:
            self.root.deiconify()
            self.root.lift()

    # ----- иконка в трее (необязательная зависимость pystray + Pillow) -----
    def _setup_tray(self):
        self.tray_icon = None
        try:
            import pystray
            from PIL import Image, ImageDraw
        except ImportError:
            return   # модули не установлены — обходимся без трея

        def make_image():
            # Используем тот же фирменный знак, что и у EXE/ярлыка Windows.
            if os.path.isfile(APP_ICON_PNG_PATH):
                try:
                    with Image.open(APP_ICON_PNG_PATH) as source:
                        return source.convert("RGBA").resize(
                            (64, 64), Image.Resampling.LANCZOS
                        )
                except Exception:
                    pass
            # Резервный значок на случай отсутствия файла ресурсов.
            im = Image.new("RGBA", (64, 64), (15, 23, 42, 255))
            d = ImageDraw.Draw(im)
            d.rounded_rectangle([2, 2, 61, 61], radius=14,
                                outline=(56, 189, 248, 255), width=3)
            d.polygon([(18, 12), (46, 12), (35, 29), (29, 29)],
                      fill=(125, 211, 252, 255))
            d.polygon([(29, 35), (35, 35), (47, 52), (17, 52)],
                      fill=(34, 211, 238, 255))
            return im

        def on_menu(fn):
            # pystray работает в своём потоке — всё tkinter перебрасываем в главный
            return lambda _icon, _item: self.root.after(0, fn)

        menu = pystray.Menu(
            pystray.MenuItem("📊  Статистика и навыки",
                             on_menu(lambda: self.open_stats(StatsWindow.TAB_SKILLS))),
            pystray.MenuItem("👁  Скрыть / показать секундомер",
                             on_menu(self.toggle_widget)),
            pystray.MenuItem("✕  Выйти", on_menu(self.quit)),
        )
        try:
            self.tray_icon = pystray.Icon("gametimer", make_image(), "Game Timer", menu)
            threading.Thread(target=self.tray_icon.run, daemon=True).start()
        except Exception:
            self.tray_icon = None   # трей недоступен (например, нет сервера в Linux) — не страшно

    # ----- глобальный хоткей (необязательная зависимость keyboard) -----
    def _setup_hotkey(self):
        self._hotkey_ok = False
        try:
            import keyboard
            keyboard.add_hotkey("ctrl+shift+g",
                                lambda: self.root.after(0, self.toggle_widget))
            self._hotkey_ok = True
        except Exception:
            pass   # модуль не установлен или нет прав — хоткей просто не будет работать

    # ----- приветственное окно первого запуска -----
    def _show_onboarding(self):
        th = self.theme()
        win = tk.Toplevel(self.root)
        win.title("Добро пожаловать!")
        win.configure(bg=th["bg"])
        win.attributes("-topmost", True)
        win.resizable(False, False)
        box = tk.Frame(win, bg=th["bg"], padx=24, pady=18)
        box.pack()
        tk.Label(box, text="👋  Добро пожаловать в Game Timer!", fg=th["accent"], bg=th["bg"],
                 font=("Segoe UI", 14, "bold")).pack(anchor="w", pady=(0, 10))
        steps = [
            "1.  Просто запусти игру из списка — секундомер засечёт её сам.",
            "2.  Маленькое окошко на экране показывает время сессии и «Сегодня».",
            "3.  Кнопка ☰ в углу — статистика, навыки, лимиты и внешний вид.",
            "4.  Ctrl+Shift+G — скрыть / показать секундомер в любой момент.",
            "5.  Иконка в трее (рядом с часами) держит программу под рукой.",
        ]
        for s in steps:
            tk.Label(box, text=s, fg=th["text"], bg=th["bg"], font=("Segoe UI", 10),
                     justify="left", anchor="w").pack(anchor="w", pady=2)
        tk.Label(box, text="💡  Включи автозапуск в настройках — учёт пойдёт всегда сам.",
                 fg=th["muted"], bg=th["bg"], font=("Segoe UI", 9),
                 justify="left", anchor="w").pack(anchor="w", pady=(8, 0))

        def ok():
            self.store.settings["onboarded"] = True
            self.store.save_settings()
            win.destroy()

        ttk.Button(box, text="Понятно, поехали!", command=ok).pack(pady=(14, 0))
        win.bind("<Escape>", lambda _e: ok())
        win.update_idletasks()
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        win.geometry(f"+{(sw - win.winfo_reqwidth()) // 2}+{(sh - win.winfo_reqheight()) // 2}")

    # ----- перетаскивание -----
    def _drag_start(self, e):
        self.close_menu()
        self._dx, self._dy = e.x_root - self.root.winfo_x(), e.y_root - self.root.winfo_y()

    def _drag_move(self, e):
        if not self.store.settings["locked"]:
            self.root.geometry(f"+{e.x_root - self._dx}+{e.y_root - self._dy}")

    def _drag_end(self, _e):
        if not self.store.settings["locked"]:
            self.store.settings["x"] = self.root.winfo_x()
            self.store.settings["y"] = self.root.winfo_y()
            self.store.save_settings()

    # ----- фоновый мониторинг -----
    def running_games(self) -> set:
        games = set(self.store.games)
        if time.monotonic() - self._last_install_scan > 10 * 60:
            self._installed_game_dirs = discover_installed_game_dirs()
            self._last_install_scan = time.monotonic()
        windowed = pids_with_visible_windows() if REQUIRE_WINDOW else None
        found = set()
        for p in psutil.process_iter(["name", "pid", "exe"]):
            try:
                name = (p.info.get("name") or "").lower()
                if windowed is not None and p.info.get("pid") not in windowed:
                    continue
                if name in games:
                    found.add(name)
                    continue
                # Для Steam/Epic проверяем полный путь EXE внутри каталога конкретной игры.
                title = _installed_game_for_executable(p.info.get("exe") or "",
                                                       self._installed_game_dirs)
                if title:
                    found.add(title)
            except (psutil.NoSuchProcess, psutil.AccessDenied, OSError):
                continue
        return found

    def poll(self):
        now = time.time()
        # Защита от сна/зависания ПК: если между опросами прошло больше POLL_MS
        # (комп уснул, программа подвисла), стенные часы «перепрыгнули» — ограничиваем
        # прирост, чтобы сон не превратился в часы «игры». Каждый следующий тик
        # снова добавляет свои POLL_MS, так что после пробуждения учёт идёт как обычно.
        now = min(now, self._poll_time + POLL_MS)
        running = self.running_games()
        for g in running:
            if g in self.active:
                self.store.touch_session(self.active[g][0], now)
                continue
            # подтверждение: процесс должен быть виден несколько опросов подряд
            first, cnt = self.pending.get(g, (now, 0))
            cnt += 1
            if cnt >= CONFIRM_POLLS:
                self.pending.pop(g, None)
                self.active[g] = (self.store.start_session(g, first), first)
                self.store.touch_session(self.active[g][0], now)
            else:
                self.pending[g] = (first, cnt)
        for g in list(self.pending):
            if g not in running:
                del self.pending[g]
        for g in list(self.active):
            if g not in running:
                sid, _ = self.active.pop(g)
                self.store.finish_session(sid, MIN_SESSION_SEC)
        self.today_total = self.store.total(period_start("Сегодня"))
        self._poll_time = now
        self.root.after(POLL_MS, self.poll)

    def tick(self):
        """Обновление секундомера раз в секунду (отдельно от опроса процессов)."""
        self.update_widget(time.time())
        self.root.after(1000, self.tick)

    def update_widget(self, now: float):
        st, th = self.store.settings, self.theme()
        soft = mix_color(th["muted"], th["text"], 0.55)   # «приглушённый», но хорошо читаемый
        playing = bool(self.active)
        used_session, session_key = None, None
        used_day = self.today_total
        if playing:
            game, (_, t0) = next(iter(self.active.items()))
            used_session, session_key = now - t0, t0
            used_day = self.today_total + max(0.0, now - self._poll_time)

        # лимиты: t = 0..1 — насколько цвет сдвинут к противоположному по кругу Иттена
        t, limit_text, exceeded = evaluate_limits(st, used_session, used_day)
        if not playing:
            t = 0.0  # цвет меняется только во время игры, а текст про лимит виден всегда

        if playing:
            base = st["timer_color"] or th["good"]
            color = itten_shift(base, t, th["bad"])
            self.status.config(text=pretty_name(game) if st["show_game"] else "", fg=th["text"])
            self.timer.config(text=fmt_clock(used_session, st["show_seconds"]), fg=color)
            border = color   # пока идёт игра, рамка светится цветом цифр (и меняется с лимитом)
        else:
            color = th["muted"]
            self.status.config(text="Игра не запущена" if st["show_game"] else "", fg=soft)
            self.timer.config(text=fmt_clock(0, st["show_seconds"]), fg=th["muted"])
            border = th["border"]
        if border != self._border_now:
            self._border_now = border
            self.root.configure(bg=border)

        if self.today is not None:
            self.today.config(text="Сегодня: " + fmt_hm(self.today_total))
        if self.limit_lbl is not None:
            shown = limit_text or "Лимиты: не заданы"
            hot = limit_text is not None and (playing and t > 0 or (exceeded and not playing))
            lim_color = itten_shift(st["timer_color"] or th["good"], 1.0 if not playing else t,
                                    th["bad"]) if hot else soft
            self.limit_lbl.config(text=shown, fg=lim_color)

        # звуковой сигнал — один раз при превышении (не чаще раза на сессию / на день)
        if playing and exceeded:
            for name in exceeded:
                key = (name, session_key if name == "сессии" else date.today())
                if key not in self._notified:
                    self._notified.add(key)
                    if st["limit_sound"] and not play_alert(
                            st.get("limit_sound_file"), st.get("limit_sound_name", DEFAULT_SOUND),
                            st.get("limit_volume", 0.7)):
                        self.root.bell()  # запасной вариант: системный писк

    # ----- окна -----
    def open_stats(self, tab=None, force_new=False):
        alive = self.stats_win is not None and self.stats_win.winfo_exists()
        if alive and not force_new:
            if tab is not None:
                self.stats_win.nb.select(tab)
            self.stats_win.lift()
            return
        # пересоздаём окно на том же месте, с тем же размером и выбранными периодами
        old, geom, keep = None, None, None
        if alive:
            old = self.stats_win
            geom = old.geometry()
            keep = {"period": old.period.get(), "chart_mode": old.chart_mode.get()}
            if getattr(old, "sess_period", None) is not None:
                keep["sess_period"] = old.sess_period.get()
        self.stats_win = StatsWindow(self, tab or 0, geom, keep)
        if old is not None:
            try:
                if old.state() == "zoomed":
                    self.stats_win.state("zoomed")
            except tk.TclError:
                pass
            old.destroy()

    def quit(self):
        if messagebox.askyesno("Выход", "Закрыть трекер? Учёт времени остановится."):
            try:
                if getattr(self, "tray_icon", None) is not None:
                    self.tray_icon.stop()
            except Exception:
                pass
            try:
                import keyboard
                keyboard.unhook_all()
            except Exception:
                pass
            self.store.db.close()
            self.root.destroy()

    # ----- проверка обновлений с уведомлением -----
    def _schedule_update_check(self):
        try:
            if self.root.winfo_exists():
                self.root.after(UPDATE_CHECK_INTERVAL_SEC * 1000, self.check_for_updates)
        except tk.TclError:
            pass

    def check_for_updates(self):
        repo = GITHUB_REPOSITORY.strip().strip("/")
        if (not repo or "YOUR_GITHUB_USERNAME" in repo or "/" not in repo
                or self._update_check_running):
            self._schedule_update_check()
            return
        self._update_check_running = True

        def worker():
            result = None
            error = None
            try:
                url = f"https://api.github.com/repos/{repo}/releases/latest"
                req = urllib.request.Request(url, headers={
                    "Accept": "application/vnd.github+json",
                    "User-Agent": "GameTimer-Updater",
                })
                with urllib.request.urlopen(req, timeout=12) as response:
                    release = json.loads(response.read().decode("utf-8"))
                tag = str(release.get("tag_name", "")).lstrip("vV")
                if self._version_key(tag) > self._version_key(APP_VERSION):
                    assets = release.get("assets", [])
                    setup = next((a for a in assets
                                  if a.get("name", "").lower() == "gametimersetup.exe"), None)
                    checksum = next((a for a in assets
                                     if a.get("name", "").lower() == "gametimersetup.exe.sha256"), None)
                    if setup and checksum:
                        result = {
                            "version": tag,
                            "name": release.get("name") or f"Game Timer {tag}",
                            "body": release.get("body") or "",
                            "setup_url": setup.get("browser_download_url"),
                            "checksum_url": checksum.get("browser_download_url"),
                        }
            except Exception as exc:
                error = str(exc)
            try:
                self.root.after(0, lambda: self._update_check_finished(result, error))
            except tk.TclError:
                pass

        threading.Thread(target=worker, daemon=True).start()

    @staticmethod
    def _version_key(value):
        parts = re.findall(r"\d+", str(value))
        return tuple(int(part) for part in parts) if parts else (0,)

    def _update_check_finished(self, release, error):
        self._update_check_running = False
        if release:
            body = release["body"].strip()
            details = f"Доступна версия {release['version']}.\n\n"
            if body:
                details += body[:1200] + "\n\n"
            details += "Скачать и запустить установщик обновления? Ваши статистика и настройки сохранятся."
            if messagebox.askyesno("Доступно обновление Game Timer", details, parent=self.root):
                self._download_update(release)
                return
        self._schedule_update_check()

    def _download_update(self, release):
        messagebox.showinfo("Обновление Game Timer",
                            "Установщик загружается. Приложение сообщит, когда он будет готов.",
                            parent=self.root)

        def worker():
            result_path, error = None, None
            try:
                headers = {"User-Agent": "GameTimer-Updater"}
                req = urllib.request.Request(release["checksum_url"], headers=headers)
                with urllib.request.urlopen(req, timeout=30) as response:
                    checksum_text = response.read(4096).decode("utf-8", errors="replace")
                match = re.search(r"\b([0-9a-fA-F]{64})\b", checksum_text)
                if not match:
                    raise RuntimeError("В GitHub Release отсутствует корректная SHA-256 сумма установщика.")
                expected = match.group(1).lower()

                req = urllib.request.Request(release["setup_url"], headers=headers)
                with urllib.request.urlopen(req, timeout=90) as response:
                    payload = response.read()
                actual = hashlib.sha256(payload).hexdigest()
                if actual != expected:
                    raise RuntimeError("Контрольная сумма установщика не совпала. Обновление отменено.")
                result_path = os.path.join(tempfile.gettempdir(),
                                           f"GameTimerSetup-{release['version']}.exe")
                with open(result_path, "wb") as f:
                    f.write(payload)
            except Exception as exc:
                error = str(exc)
            try:
                self.root.after(0, lambda: self._update_download_finished(result_path, error))
            except tk.TclError:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def _update_download_finished(self, path, error):
        if error or not path:
            messagebox.showerror("Ошибка обновления", error or "Не удалось скачать установщик.",
                                 parent=self.root)
            self._schedule_update_check()
            return
        if os.name != "nt":
            messagebox.showinfo("Установщик готов", f"Файл сохранён: {path}", parent=self.root)
            self._schedule_update_check()
            return
        try:
            os.startfile(path)
            # Установка заменяет EXE, поэтому корректно закрываем приложение перед её запуском.
            try:
                if getattr(self, "tray_icon", None) is not None:
                    self.tray_icon.stop()
            except Exception:
                pass
            try:
                import keyboard
                keyboard.unhook_all()
            except Exception:
                pass
            try:
                self.store.db.close()
            except Exception:
                pass
            self.root.destroy()
        except Exception as exc:
            messagebox.showerror("Ошибка запуска установщика", str(exc), parent=self.root)
            self._schedule_update_check()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    App().run()
