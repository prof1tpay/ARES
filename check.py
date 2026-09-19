#!/usr/bin/env python3
"""
ПОЛНАЯ ПРОВЕРКА БОТА
Запусти: python3 check.py
"""

import asyncio
import aiohttp
import sys
from datetime import datetime
from telethon import TelegramClient, events
from telethon.errors import FloodWaitError

# ============================================================
# КОНФИГУРАЦИЯ
# ============================================================
API_ID = 2040
API_HASH = "b18441a1ff607e10a989891a5462e627"
PHONE = "+79955364689"

LLM_KEY = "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"
LLM_BASE = "https://openrouter.ai/api/v1"

ADMIN_PASSWORD = "admin123"
DATABASE_URL = "sqlite+aiosqlite:///./data/funnel.db"

# ============================================================
# 1. ПРОВЕРКА LLM
# ============================================================
async def check_llm():
    print("\n" + "="*50)
    print("🔍 ПРОВЕРКА 1: LLM (OpenRouter)")
    print("="*50)
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{LLM_BASE}/chat/completions",
                headers={
                    "Authorization": f"Bearer {LLM_KEY}",
                    "Content-Type": "application/json",
                    "HTTP-Referer": "https://localhost",
                    "X-Title": "Valeria Bot"
                },
                json={
                    "model": "deepseek/deepseek-chat",
                    "messages": [{"role": "user", "content": "Привет! Ответь одним словом."}],
                    "max_tokens": 10
                },
                timeout=aiohttp.ClientTimeout(total=10)
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                    print(f"✅ LLM РАБОТАЕТ! Ответ: {content}")
                    return True
                else:
                    print(f"❌ LLM ошибка: статус {resp.status}")
                    return False
    except Exception as e:
        print(f"❌ LLM ошибка: {e}")
        return False

# ============================================================
# 2. ПРОВЕРКА TELEGRAM USERBOT
# ============================================================
async def check_telegram():
    print("\n" + "="*50)
    print("🔍 ПРОВЕРКА 2: Telegram Userbot")
    print("="*50)
    
    try:
        client = TelegramClient("session/valeria", API_ID, API_HASH)
        await client.start(phone=PHONE)
        me = await client.get_me()
        print(f"✅ Telegram АВТОРИЗОВАН!")
        print(f"   Имя: {me.first_name}")
        print(f"   Юзернейм: @{me.username}")
        print(f"   ID: {me.id}")
        await client.disconnect()
        return True
    except Exception as e:
        print(f"❌ Telegram ошибка: {e}")
        return False

# ============================================================
# 3. ПРОВЕРКА ПОЛУЧЕНИЯ СООБЩЕНИЙ
# ============================================================
async def check_receive_message():
    print("\n" + "="*50)
    print("🔍 ПРОВЕРКА 3: Получение сообщений")
    print("="*50)
    print("👉 Напиши сообщение этому аккаунту в Telegram!")
    print("👉 Жду 30 секунд...")
    
    message_received = False
    
    client = TelegramClient("session/valeria", API_ID, API_HASH)
    await client.start(phone=PHONE)
    me = await client.get_me()
    
    @client.on(events.NewMessage(incoming=True))
    async def handler(event):
        nonlocal message_received
        if event.sender_id != me.id:
            text = event.text or ""
            print(f"📩 ПОЛУЧЕНО СООБЩЕНИЕ!")
            print(f"   От: {event.sender_id}")
            print(f"   Текст: {text[:100]}")
            message_received = True
    
    print("👀 Слушаю...")
    await asyncio.sleep(30)
    await client.disconnect()
    
    if message_received:
        print("✅ Бот видит входящие сообщения!")
        return True
    else:
        print("❌ Сообщений не получено. Проверь:")
        print("   1. Пишешь ли ты с ДРУГОГО аккаунта?")
        print("   2. Правильный ли номер аккаунта?")
        return False

# ============================================================
# 4. ПРОВЕРКА ОТПРАВКИ СООБЩЕНИЙ
# ============================================================
async def check_send_message():
    print("\n" + "="*50)
    print("🔍 ПРОВЕРКА 4: Отправка сообщений")
    print("="*50)
    
    try:
        client = TelegramClient("session/valeria", API_ID, API_HASH)
        await client.start(phone=PHONE)
        me = await client.get_me()
        
        # Получаем последний диалог
        dialogs = await client.get_dialogs()
        if dialogs:
            target = dialogs[0]
            print(f"📤 Отправляю тестовое сообщение в: {target.name}")
            await client.send_message(target.id, "✅ Тест от бота! Если ты это читаешь — бот работает!")
            print("✅ Сообщение ОТПРАВЛЕНО!")
        else:
            print("❌ Нет диалогов для отправки")
            return False
            
        await client.disconnect()
        return True
    except Exception as e:
        print(f"❌ Ошибка отправки: {e}")
        return False

# ============================================================
# 5. ПРОВЕРКА ПОРТА
# ============================================================
async def check_port():
    print("\n" + "="*50)
    print("🔍 ПРОВЕРКА 5: Веб-сервер (порт 8080)")
    print("="*50)
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get("http://localhost:8080/health", timeout=aiohttp.ClientTimeout(total=5)) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    print(f"✅ Веб-сервер РАБОТАЕТ!")
                    print(f"   Статус: {data}")
                    return True
                else:
                    print(f"⚠️ Веб-сервер отвечает, но статус: {resp.status}")
                    return True
    except Exception as e:
        print(f"❌ Веб-сервер НЕ ДОСТУПЕН: {e}")
        print("   Возможно бот не запущен через systemd")
        return False

# ============================================================
# 6. ПРОВЕРКА БАЗЫ ДАННЫХ
# ============================================================
def check_database():
    print("\n" + "="*50)
    print("🔍 ПРОВЕРКА 6: База данных")
    print("="*50)
    
    import sqlite3
    import os
    
    db_path = "/root/tg-neuro-bot/data/funnel.db"
    
    if not os.path.exists(db_path):
        print(f"❌ База данных не найдена: {db_path}")
        return False
    
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # Проверяем таблицы
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
        tables = [row[0] for row in cursor.fetchall()]
        
        required = ["users", "dialogs", "postback_events", "bot_state"]
        missing = [t for t in required if t not in tables]
        
        if missing:
            print(f"❌ Отсутствуют таблицы: {missing}")
            return False
        
        # Считаем записи
        for table in required:
            cursor.execute(f"SELECT COUNT(*) FROM {table}")
            count = cursor.fetchone()[0]
            print(f"   {table}: {count} записей")
        
        conn.close()
        print("✅ База данных КОРРЕКТНА!")
        return True
    except Exception as e:
        print(f"❌ Ошибка БД: {e}")
        return False

# ============================================================
# 7. ПРОВЕРКА SYSTEMD
# ============================================================
def check_systemd():
    print("\n" + "="*50)
    print("🔍 ПРОВЕРКА 7: Systemd сервис")
    print("="*50)
    
    import subprocess
    
    try:
        result = subprocess.run(
            ["systemctl", "status", "funnel-bot"],
            capture_output=True,
            text=True,
            timeout=5
        )
        
        if "active (running)" in result.stdout:
            print("✅ Systemd сервис ЗАПУЩЕН!")
            return True
        elif "inactive" in result.stdout or "dead" in result.stdout:
            print("❌ Systemd сервис НЕ ЗАПУЩЕН")
            print("   Запусти: systemctl start funnel-bot")
            return False
        else:
            print("⚠️ Systemd статус неизвестен")
            return False
    except Exception as e:
        print(f"⚠️ Не удалось проверить systemd: {e}")
        return None

# ============================================================
# ГЛАВНАЯ ФУНКЦИЯ
# ============================================================
async def main():
    print("\n" + "="*60)
    print("   🚀 ПОЛНАЯ ПРОВЕРКА БОТА")
    print("="*60)
    print(f"   Время: {datetime.now().strftime('%H:%M:%S')}")
    print("="*60)
    
    results = {}
    
    # Проверки
    results["llm"] = await check_llm()
    results["telegram"] = await check_telegram()
    results["receive"] = await check_receive_message()
    results["send"] = await check_send_message()
    results["port"] = await check_port()
    results["database"] = check_database()
    results["systemd"] = check_systemd()
    
    # Итог
    print("\n" + "="*60)
    print("   📊 ИТОГОВЫЙ РЕЗУЛЬТАТ")
    print("="*60)
    
    passed = 0
    total = 0
    
    for name, status in results.items():
        total += 1
        if status:
            passed += 1
            print(f"   ✅ {name}: РАБОТАЕТ")
        else:
            print(f"   ❌ {name}: НЕ РАБОТАЕТ")
    
    print("="*60)
    print(f"   Успешно: {passed}/{total}")
    print("="*60)
    
    if passed == total:
        print("\n🎉 ВСЁ РАБОТАЕТ! БОТ ГОТОВ К ЗАПУСКУ!")
    else:
        print("\n⚠️ ЕСТЬ ПРОБЛЕМЫ. Проверь:")
        for name, status in results.items():
            if not status:
                print(f"   - {name}")

if __name__ == "__main__":
    asyncio.run(main())#!/usr/bin/env python3
"""
ПОЛНАЯ ПРОВЕРКА БОТА
Запусти: python3 check.py
"""

import asyncio
import aiohttp
import sys
from datetime import datetime
from telethon import TelegramClient, events
from telethon.errors import FloodWaitError

# ============================================================
# КОНФИГУРАЦИЯ
# ============================================================
API_ID = 2040
API_HASH = "b18441a1ff607e10a989891a5462e627"
PHONE = "+79955364689"

LLM_KEY = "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"
LLM_BASE = "https://openrouter.ai/api/v1"

ADMIN_PASSWORD = "admin123"
DATABASE_URL = "sqlite+aiosqlite:///./data/funnel.db"

# ============================================================
# 1. ПРОВЕРКА LLM
# ============================================================
async def check_llm():
    print("\n" + "="*50)
    print("🔍 ПРОВЕРКА 1: LLM (OpenRouter)")
    print("="*50)
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{LLM_BASE}/chat/completions",
                headers={
                    "Authorization": f"Bearer {LLM_KEY}",
                    "Content-Type": "application/json",
                    "HTTP-Referer": "https://localhost",
                    "X-Title": "Valeria Bot"
                },
                json={
                    "model": "deepseek/deepseek-chat",
                    "messages": [{"role": "user", "content": "Привет! Ответь одним словом."}],
                    "max_tokens": 10
                },
                timeout=aiohttp.ClientTimeout(total=10)
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                    print(f"✅ LLM РАБОТАЕТ! Ответ: {content}")
                    return True
                else:
                    print(f"❌ LLM ошибка: статус {resp.status}")
                    return False
    except Exception as e:
        print(f"❌ LLM ошибка: {e}")
        return False

# ============================================================
# 2. ПРОВЕРКА TELEGRAM USERBOT
# ============================================================
async def check_telegram():
    print("\n" + "="*50)
    print("🔍 ПРОВЕРКА 2: Telegram Userbot")
    print("="*50)
    
    try:
        client = TelegramClient("session/valeria", API_ID, API_HASH)
        await client.start(phone=PHONE)
        me = await client.get_me()
        print(f"✅ Telegram АВТОРИЗОВАН!")
        print(f"   Имя: {me.first_name}")
        print(f"   Юзернейм: @{me.username}")
        print(f"   ID: {me.id}")
        await client.disconnect()
        return True
    except Exception as e:
        print(f"❌ Telegram ошибка: {e}")
        return False

# ============================================================
# 3. ПРОВЕРКА ПОЛУЧЕНИЯ СООБЩЕНИЙ
# ============================================================
async def check_receive_message():
    print("\n" + "="*50)
    print("🔍 ПРОВЕРКА 3: Получение сообщений")
    print("="*50)
    print("👉 Напиши сообщение этому аккаунту в Telegram!")
    print("👉 Жду 30 секунд...")
    
    message_received = False
    
    client = TelegramClient("session/valeria", API_ID, API_HASH)
    await client.start(phone=PHONE)
    me = await client.get_me()
    
    @client.on(events.NewMessage(incoming=True))
    async def handler(event):
        nonlocal message_received
        if event.sender_id != me.id:
            text = event.text or ""
            print(f"📩 ПОЛУЧЕНО СООБЩЕНИЕ!")
            print(f"   От: {event.sender_id}")
            print(f"   Текст: {text[:100]}")
            message_received = True
    
    print("👀 Слушаю...")
    await asyncio.sleep(30)
    await client.disconnect()
    
    if message_received:
        print("✅ Бот видит входящие сообщения!")
        return True
    else:
        print("❌ Сообщений не получено. Проверь:")
        print("   1. Пишешь ли ты с ДРУГОГО аккаунта?")
        print("   2. Правильный ли номер аккаунта?")
        return False

# ============================================================
# 4. ПРОВЕРКА ОТПРАВКИ СООБЩЕНИЙ
# ============================================================
async def check_send_message():
    print("\n" + "="*50)
    print("🔍 ПРОВЕРКА 4: Отправка сообщений")
    print("="*50)
    
    try:
        client = TelegramClient("session/valeria", API_ID, API_HASH)
        await client.start(phone=PHONE)
        me = await client.get_me()
        
        # Получаем последний диалог
        dialogs = await client.get_dialogs()
        if dialogs:
            target = dialogs[0]
            print(f"📤 Отправляю тестовое сообщение в: {target.name}")
            await client.send_message(target.id, "✅ Тест от бота! Если ты это читаешь — бот работает!")
            print("✅ Сообщение ОТПРАВЛЕНО!")
        else:
            print("❌ Нет диалогов для отправки")
            return False
            
        await client.disconnect()
        return True
    except Exception as e:
        print(f"❌ Ошибка отправки: {e}")
        return False

# ============================================================
# 5. ПРОВЕРКА ПОРТА
# ============================================================
async def check_port():
    print("\n" + "="*50)
    print("🔍 ПРОВЕРКА 5: Веб-сервер (порт 8080)")
    print("="*50)
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get("http://localhost:8080/health", timeout=aiohttp.ClientTimeout(total=5)) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    print(f"✅ Веб-сервер РАБОТАЕТ!")
                    print(f"   Статус: {data}")
                    return True
                else:
                    print(f"⚠️ Веб-сервер отвечает, но статус: {resp.status}")
                    return True
    except Exception as e:
        print(f"❌ Веб-сервер НЕ ДОСТУПЕН: {e}")
        print("   Возможно бот не запущен через systemd")
        return False

# ============================================================
# 6. ПРОВЕРКА БАЗЫ ДАННЫХ
# ============================================================
def check_database():
    print("\n" + "="*50)
    print("🔍 ПРОВЕРКА 6: База данных")
    print("="*50)
    
    import sqlite3
    import os
    
    db_path = "/root/tg-neuro-bot/data/funnel.db"
    
    if not os.path.exists(db_path):
        print(f"❌ База данных не найдена: {db_path}")
        return False
    
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # Проверяем таблицы
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
        tables = [row[0] for row in cursor.fetchall()]
        
        required = ["users", "dialogs", "postback_events", "bot_state"]
        missing = [t for t in required if t not in tables]
        
        if missing:
            print(f"❌ Отсутствуют таблицы: {missing}")
            return False
        
        # Считаем записи
        for table in required:
            cursor.execute(f"SELECT COUNT(*) FROM {table}")
            count = cursor.fetchone()[0]
            print(f"   {table}: {count} записей")
        
        conn.close()
        print("✅ База данных КОРРЕКТНА!")
        return True
    except Exception as e:
        print(f"❌ Ошибка БД: {e}")
        return False

# ============================================================
# 7. ПРОВЕРКА SYSTEMD
# ============================================================
def check_systemd():
    print("\n" + "="*50)
    print("🔍 ПРОВЕРКА 7: Systemd сервис")
    print("="*50)
    
    import subprocess
    
    try:
        result = subprocess.run(
            ["systemctl", "status", "funnel-bot"],
            capture_output=True,
            text=True,
            timeout=5
        )
        
        if "active (running)" in result.stdout:
            print("✅ Systemd сервис ЗАПУЩЕН!")
            return True
        elif "inactive" in result.stdout or "dead" in result.stdout:
            print("❌ Systemd сервис НЕ ЗАПУЩЕН")
            print("   Запусти: systemctl start funnel-bot")
            return False
        else:
            print("⚠️ Systemd статус неизвестен")
            return False
    except Exception as e:
        print(f"⚠️ Не удалось проверить systemd: {e}")
        return None

# ============================================================
# ГЛАВНАЯ ФУНКЦИЯ
# ============================================================
async def main():
    print("\n" + "="*60)
    print("   🚀 ПОЛНАЯ ПРОВЕРКА БОТА")
    print("="*60)
    print(f"   Время: {datetime.now().strftime('%H:%M:%S')}")
    print("="*60)
    
    results = {}
    
    # Проверки
    results["llm"] = await check_llm()
    results["telegram"] = await check_telegram()
    results["receive"] = await check_receive_message()
    results["send"] = await check_send_message()
    results["port"] = await check_port()
    results["database"] = check_database()
    results["systemd"] = check_systemd()
    
    # Итог
    print("\n" + "="*60)
    print("   📊 ИТОГОВЫЙ РЕЗУЛЬТАТ")
    print("="*60)
    
    passed = 0
    total = 0
    
    for name, status in results.items():
        total += 1
        if status:
            passed += 1
            print(f"   ✅ {name}: РАБОТАЕТ")
        else:
            print(f"   ❌ {name}: НЕ РАБОТАЕТ")
    
    print("="*60)
    print(f"   Успешно: {passed}/{total}")
    print("="*60)
    
    if passed == total:
        print("\n🎉 ВСЁ РАБОТАЕТ! БОТ ГОТОВ К ЗАПУСКУ!")
    else:
        print("\n⚠️ ЕСТЬ ПРОБЛЕМЫ. Проверь:")
        for name, status in results.items():
            if not status:
                print(f"   - {name}")

if __name__ == "__main__":
    asyncio.run(main())
