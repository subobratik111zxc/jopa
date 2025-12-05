"""
Скрипт для рассылки сообщений в Telegram
ВАЖНО: Используйте только для легальных целей и с согласия получателей!
"""

import asyncio
import time
from telethon import TelegramClient
from telethon.errors import (
    FloodWaitError, 
    UserPrivacyRestrictedError, 
    PeerFloodError,
    UsernameNotOccupiedError,
    UsernameInvalidError,
    InputUserDeactivatedError,
    ChatWriteForbiddenError
)
from telethon.tl.types import Channel, Chat, User
from telethon.tl.functions.messages import SetTypingRequest
from telethon.tl.types import SendMessageTypingAction
import json
import os
from dotenv import load_dotenv

# Загрузка переменных окружения из .env файла
load_dotenv()

# Конфигурация (для обратной совместимости)
API_ID = os.getenv('TELEGRAM_API_ID', '')
API_HASH = os.getenv('TELEGRAM_API_HASH', '')
PHONE_NUMBER = os.getenv('TELEGRAM_PHONE', '')

# Настройки рассылки
MESSAGES_PER_USER = 2  # Количество сообщений для каждого пользователя
DELAY_BETWEEN_MESSAGES = 5  # Задержка между сообщениями для одного пользователя (секунды)
DELAY_BETWEEN_USERS = 3  # Задержка между разными пользователями (секунды)
DELAY_AFTER_EVERY_N_USERS = 10  # Количество пользователей, после которых делается пауза
DELAY_AFTER_N_USERS = 10  # Задержка после каждых N пользователей (секунды)
TYPING_DURATION = 1.5  # Длительность эффекта печатания перед отправкой сообщения (секунды)

# Максимальное количество сообщений в день (для безопасности)
MAX_MESSAGES_PER_DAY = 200


class TelegramSender:
    def __init__(self, api_id, api_hash, phone_number, account_name=None):
        self.api_id = api_id
        self.api_hash = api_hash
        self.phone_number = phone_number
        self.account_name = account_name or phone_number
        self.client = None
        
    async def connect(self):
        """Подключение к Telegram"""
        # Используем уникальное имя сессии для каждого аккаунта
        session_name = f'session_{self.account_name.replace("+", "").replace("-", "_")}'
        self.client = TelegramClient(session_name, self.api_id, self.api_hash)
        await self.client.start(phone=self.phone_number)
        print(f"✓ Успешно подключено к Telegram (аккаунт: {self.account_name})")
        
    async def check_if_user(self, username):
        """Проверка, является ли сущность пользователем (не каналом/чатом)"""
        try:
            entity = await self.client.get_entity(username)
            # Если это канал или чат, а не пользователь - возвращаем False
            if isinstance(entity, (Channel, Chat)):
                return False
            # Если это пользователь - возвращаем True
            if isinstance(entity, User):
                return True
            return False
        except Exception:
            # Если не удалось получить сущность, попробуем отправить сообщение
            # и обработаем ошибку там
            return None
    
    async def handle_temporary_restriction(self):
        """Обработка временного ограничения Telegram, требующего ручного подтверждения"""
        print("\n" + "="*60)
        print("⚠ ВРЕМЕННОЕ ОГРАНИЧЕНИЕ TELEGRAM")
        print("="*60)
        print("Обнаружено временное ограничение, которое требует ручного подтверждения.")
        print("\nИнструкция:")
        print("1. Подождите 3 минуты (скрипт сделает это автоматически)")
        print("2. Во всплывающем окне Telegram нажмите кнопку 'Подробнее'")
        print("3. После нажатия 'Подробнее' откроется бот с сообщением о временном ограничении")
        print("4. В сообщении от бота нажмите кнопку 'OK' (или другую кнопку подтверждения)")
        print("5. После этого нажмите Enter в этом окне, чтобы продолжить рассылку")
        print("="*60)
        
        # Ждем 3 минуты (180 секунд) с обратным отсчетом
        wait_time = 180
        print(f"\n⏳ Ожидание {wait_time} секунд (3 минуты)...")
        for remaining in range(wait_time, 0, -10):
            print(f"   Осталось: {remaining} секунд", end='\r')
            await asyncio.sleep(10)
        print(f"   Осталось: 0 секунд")
        
        print("\n✓ Время ожидания истекло.")
        print("\nПожалуйста, выполните действия в Telegram:")
        print("  1. Нажмите кнопку 'Подробнее' во всплывающем окне Telegram")
        print("  2. После нажатия 'Подробнее' откроется чат с ботом Telegram")
        print("     Посмотрите, какое сообщение показал бот:")
        print("     - Если сообщение о временном ограничении:")
        print("       → Нажмите кнопку 'OK' в сообщении от бота")
        print("       → Затем введите здесь 'continue' или просто нажмите Enter")
        print("     - Если сообщение 'Ваш аккаунт свободен от каких-либо ограничений':")
        print("       → Введите здесь 'stop' (рассылка будет завершена)")
        print("\nЧто показал бот? (continue/stop или Enter для continue): ", end='')
        
        user_response = input().strip().lower()
        
        # Если пустая строка или Enter - считаем как continue
        if not user_response:
            user_response = 'continue'
        
        if user_response in ['stop', 's', 'стоп', 'завершить', 'exit', 'quit']:
            print("\n" + "="*60)
            print("⚠ АККАУНТ СВОБОДЕН ОТ ОГРАНИЧЕНИЙ")
            print("="*60)
            print("Бот Telegram сообщил, что аккаунт свободен от ограничений.")
            print("Рассылка завершается.")
            print("="*60)
            return 'account_free'
        else:
            print("\n✓ Продолжаю рассылку...\n")
            return 'continue'
    
    async def send_message_to_user(self, username, message):
        """Отправка сообщения конкретному пользователю
        Возвращает: True - успешно, False - ошибка, 'not_exists' - аккаунт не существует, 
                   'is_channel' - это канал/чат, 'requires_stars' - требуется оплата через Telegram Stars,
                   'temp_restriction' - временное ограничение, 'account_free' - аккаунт свободен от ограничений
        """
        # Сначала проверяем, не является ли это каналом/чатом
        is_user = await self.check_if_user(username)
        if is_user is False:
            print(f"⚠ {username} является каналом или чатом, а не пользователем - пропускаю")
            return 'is_channel'
        
        try:
            # Показываем эффект печатания
            try:
                await self.client(SetTypingRequest(
                    peer=username,
                    action=SendMessageTypingAction()
                ))
                # Ждем немного, чтобы эффект был заметен
                await asyncio.sleep(TYPING_DURATION)
            except Exception:
                # Игнорируем ошибки при показе эффекта печатания
                pass
            
            await self.client.send_message(username, message)
            print(f"✓ Сообщение отправлено: {username}")
            return True
        except FloodWaitError as e:
            # Если FloodWait больше или равен 3 минутам, возможно это то самое ограничение
            if e.seconds >= 180:
                print(f"⚠ Обнаружено временное ограничение Telegram ({e.seconds} секунд)")
                restriction_result = await self.handle_temporary_restriction()
                # Если аккаунт свободен от ограничений, завершаем работу
                if restriction_result == 'account_free':
                    return 'account_free'
                # Пытаемся отправить снова после ожидания
                try:
                    await self.client.send_message(username, message)
                    print(f"✓ Сообщение отправлено: {username}")
                    return True
                except Exception as retry_e:
                    print(f"✗ Не удалось отправить после ожидания: {str(retry_e)}")
                    return False
            else:
                print(f"⚠ Ожидание {e.seconds} секунд из-за ограничения Telegram...")
                await asyncio.sleep(e.seconds)
                return await self.send_message_to_user(username, message)
        except (UsernameNotOccupiedError, UsernameInvalidError, InputUserDeactivatedError) as e:
            print(f"⚠ Аккаунт {username} не существует или был удален - пропускаю")
            return 'not_exists'
        except ChatWriteForbiddenError:
            print(f"⚠ {username} является каналом или чатом, куда нельзя отправлять сообщения - пропускаю")
            return 'is_channel'
        except UserPrivacyRestrictedError:
            print(f"✗ Не удалось отправить {username}: пользователь ограничил получение сообщений")
            return False
        except PeerFloodError:
            print(f"✗ Превышен лимит сообщений для {username}")
            return False
        except Exception as e:
            # Проверяем, не является ли ошибка связанной с временным ограничением
            error_msg = str(e).lower()
            error_type = type(e).__name__.lower()
            
            # Проверяем на признаки временного ограничения, требующего ручного подтверждения
            restriction_keywords = [
                'temporary restriction', 'temp restriction', 'wait', 
                'flood', 'too many', 'slow mode', 'rate limit',
                'please wait', 'подождите', 'ограничение', 'restriction',
                'verify', 'verification', 'confirm', 'подтверждение'
            ]
            
            # Проверяем, есть ли в сообщении об ошибке указание на необходимость ручного подтверждения
            if any(keyword in error_msg for keyword in restriction_keywords) or 'flood' in error_type:
                # Проверяем, не является ли это обычным FloodWait (обработан выше)
                # Если это другая ошибка с похожими ключевыми словами, обрабатываем как временное ограничение
                print(f"⚠ Обнаружено временное ограничение Telegram")
                restriction_result = await self.handle_temporary_restriction()
                # Если аккаунт свободен от ограничений, завершаем работу
                if restriction_result == 'account_free':
                    return 'account_free'
                # Пытаемся отправить снова после ожидания
                try:
                    await self.client.send_message(username, message)
                    print(f"✓ Сообщение отправлено: {username}")
                    return True
                except Exception as retry_e:
                    print(f"✗ Не удалось отправить после ожидания: {str(retry_e)}")
                    return False
            
            # Проверяем, не является ли ошибка связанной с Telegram Stars (требуется оплата)
            stars_keywords = [
                'stars', 'star', 'payment required', 'payment', 'pay', 
                'premium', 'monetization', 'monetize', 'paid message',
                'requires payment', 'нужна оплата', 'звезды', 'звезд'
            ]
            if any(keyword in error_msg for keyword in stars_keywords) or 'payment' in error_type:
                print(f"⚠ {username} требует оплату через Telegram Stars - пропускаю")
                return 'requires_stars'
            
            # Проверяем, не является ли ошибка связанной с несуществующим аккаунтом
            if any(keyword in error_msg for keyword in ['not found', 'does not exist', 'invalid', 'deactivated', 'username not occupied']):
                print(f"⚠ Аккаунт {username} не существует или недоступен - пропускаю")
                return 'not_exists'
            # Проверяем, не является ли ошибка связанной с каналом/чатом
            if any(keyword in error_msg for keyword in ['chat', 'channel', 'write forbidden', 'can\'t write']):
                print(f"⚠ {username} является каналом или чатом - пропускаю")
                return 'is_channel'
            print(f"✗ Ошибка при отправке {username}: {str(e)}")
            return False
    
    async def send_bulk_messages(self, users_list, messages_list):
        """Массовая рассылка сообщений
        messages_list - список сообщений для отправки (по порядку)
        """
        if not self.client:
            await self.connect()
            
        total_users = len(users_list)
        total_messages = total_users * MESSAGES_PER_USER
        successful_messages = 0
        failed_messages = 0
        successful_users = 0
        failed_users = 0
        not_existing_accounts = 0
        channels_skipped = 0
        stars_required = 0
        
        print(f"\nНачинаю рассылку...")
        print(f"Пользователей: {total_users}")
        print(f"Сообщений на пользователя: {MESSAGES_PER_USER}")
        print(f"Всего сообщений: {total_messages}")
        print(f"Задержка между сообщениями для одного пользователя: {DELAY_BETWEEN_MESSAGES} сек")
        print(f"Задержка между пользователями: {DELAY_BETWEEN_USERS} сек")
        print(f"Пауза после каждых {DELAY_AFTER_EVERY_N_USERS} пользователей: {DELAY_AFTER_N_USERS} сек\n")
        
        for i, username in enumerate(users_list, 1):
            # Убираем @ если есть
            username = username.strip().lstrip('@')
            
            print(f"\n[{i}/{total_users}] Обработка пользователя: {username}")
            
            user_success = True
            account_not_exists = False
            is_channel = False
            requires_stars = False
            
            # Отправка нескольких сообщений одному пользователю
            for msg_num in range(1, MESSAGES_PER_USER + 1):
                print(f"  → Сообщение {msg_num}/{MESSAGES_PER_USER} для {username}")
                
                # Выбираем сообщение по номеру (msg_num - 1, так как индексация с 0)
                message_index = (msg_num - 1) % len(messages_list)
                message_to_send = messages_list[message_index]
                
                result = await self.send_message_to_user(username, message_to_send)
                
                if result == True:
                    successful_messages += 1
                elif result == 'account_free':
                    # Аккаунт свободен от ограничений - завершаем рассылку
                    print(f"\n{'='*50}")
                    print(f"Рассылка прервана: аккаунт свободен от ограничений")
                    print(f"Обработано пользователей до прерывания: {i-1}/{total_users}")
                    print(f"Успешно отправлено сообщений: {successful_messages}")
                    print(f"{'='*50}")
                    return
                elif result == 'not_exists':
                    # Аккаунт не существует - пропускаем остальные сообщения для этого пользователя
                    failed_messages += 1
                    user_success = False
                    account_not_exists = True
                    not_existing_accounts += 1
                    print(f"  ⚠ Пропускаю остальные сообщения для {username} (аккаунт не существует)")
                    break
                elif result == 'is_channel':
                    # Это канал/чат - пропускаем остальные сообщения для этого пользователя
                    failed_messages += 1
                    user_success = False
                    is_channel = True
                    channels_skipped += 1
                    print(f"  ⚠ Пропускаю остальные сообщения для {username} (это канал/чат)")
                    break
                elif result == 'requires_stars':
                    # Требуется оплата через Telegram Stars - пропускаем остальные сообщения для этого пользователя
                    failed_messages += 1
                    user_success = False
                    requires_stars = True
                    stars_required += 1
                    print(f"  ⚠ Пропускаю остальные сообщения для {username} (требуется оплата через Telegram Stars)")
                    break
                else:
                    failed_messages += 1
                    user_success = False
                
                # Задержка между сообщениями для одного пользователя (кроме последнего сообщения)
                if msg_num < MESSAGES_PER_USER and not account_not_exists and not is_channel and not requires_stars:
                    await asyncio.sleep(DELAY_BETWEEN_MESSAGES)
            
            if user_success:
                successful_users += 1
            else:
                failed_users += 1
            
            # Задержка между пользователями (кроме последнего)
            if i < total_users:
                await asyncio.sleep(DELAY_BETWEEN_USERS)
                
                # Пауза после каждых N пользователей
                if i % DELAY_AFTER_EVERY_N_USERS == 0:
                    print(f"\n⏸ Пауза {DELAY_AFTER_N_USERS} секунд после {i} пользователей...")
                    await asyncio.sleep(DELAY_AFTER_N_USERS)
        
        print(f"\n{'='*50}")
        print(f"Рассылка завершена!")
        print(f"Успешно обработано пользователей: {successful_users}/{total_users}")
        print(f"Ошибок при обработке пользователей: {failed_users}")
        if not_existing_accounts > 0:
            print(f"Несуществующих аккаунтов: {not_existing_accounts}")
        if channels_skipped > 0:
            print(f"Пропущено каналов/чатов: {channels_skipped}")
        if stars_required > 0:
            print(f"Требуют оплату через Telegram Stars: {stars_required}")
        print(f"Успешно отправлено сообщений: {successful_messages}/{total_messages}")
        print(f"Ошибок при отправке сообщений: {failed_messages}")
        print(f"{'='*50}")
        
    async def disconnect(self):
        """Отключение от Telegram"""
        if self.client:
            await self.client.disconnect()
            print(f"✓ Отключено от Telegram (аккаунт: {self.account_name})")


def load_accounts():
    """Загрузка аккаунтов из переменных окружения"""
    accounts = []
    
    # Проверяем старый формат (один аккаунт)
    if API_ID and API_HASH and PHONE_NUMBER:
        users_file = os.getenv('TELEGRAM_USERS_FILE', 'users.txt')
        accounts.append({
            'api_id': API_ID,
            'api_hash': API_HASH,
            'phone': PHONE_NUMBER,
            'name': PHONE_NUMBER,
            'users_file': users_file
        })
    
    # Проверяем новый формат (несколько аккаунтов)
    # Формат: TELEGRAM_ACCOUNT_1_API_ID, TELEGRAM_ACCOUNT_1_API_HASH, TELEGRAM_ACCOUNT_1_PHONE
    account_num = 1
    while True:
        api_id = os.getenv(f'TELEGRAM_ACCOUNT_{account_num}_API_ID', '')
        api_hash = os.getenv(f'TELEGRAM_ACCOUNT_{account_num}_API_HASH', '')
        phone = os.getenv(f'TELEGRAM_ACCOUNT_{account_num}_PHONE', '')
        name = os.getenv(f'TELEGRAM_ACCOUNT_{account_num}_NAME', f'Account_{account_num}')
        # Файл со списком пользователей для этого аккаунта (по умолчанию users{номер}.txt)
        users_file = os.getenv(f'TELEGRAM_ACCOUNT_{account_num}_USERS_FILE', f'users{account_num}.txt')
        
        if api_id and api_hash and phone:
            accounts.append({
                'api_id': api_id,
                'api_hash': api_hash,
                'phone': phone,
                'name': name,
                'users_file': users_file
            })
            account_num += 1
        else:
            break
    
    return accounts


def load_users_from_file(filename):
    """Загрузка списка пользователей из файла"""
    if not os.path.exists(filename):
        return None
    
    with open(filename, 'r', encoding='utf-8') as f:
        users = [line.strip() for line in f if line.strip() and not line.strip().startswith('#')]
    
    return users if users else None


async def main():
    """Основная функция"""
    print("="*50)
    print("Telegram Message Sender")
    print("="*50)
    
    # Загрузка аккаунтов
    accounts = load_accounts()
    
    if not accounts:
        print("\n⚠ ОШИБКА: Необходимо указать хотя бы один аккаунт")
        print("\nСпособы настройки:")
        print("1. Один аккаунт (старый формат):")
        print("   TELEGRAM_API_ID=ваш_api_id")
        print("   TELEGRAM_API_HASH=ваш_api_hash")
        print("   TELEGRAM_PHONE=+1234567890")
        print("\n2. Несколько аккаунтов (новый формат):")
        print("   TELEGRAM_ACCOUNT_1_API_ID=api_id_1")
        print("   TELEGRAM_ACCOUNT_1_API_HASH=api_hash_1")
        print("   TELEGRAM_ACCOUNT_1_PHONE=+1234567890")
        print("   TELEGRAM_ACCOUNT_1_NAME=Account1 (опционально)")
        print("   TELEGRAM_ACCOUNT_2_API_ID=api_id_2")
        print("   TELEGRAM_ACCOUNT_2_API_HASH=api_hash_2")
        print("   TELEGRAM_ACCOUNT_2_PHONE=+0987654321")
        print("   TELEGRAM_ACCOUNT_2_NAME=Account2 (опционально)")
        print("\nКак получить API_ID и API_HASH:")
        print("1. Перейдите на https://my.telegram.org/apps")
        print("2. Войдите в свой аккаунт")
        print("3. Создайте приложение и получите API_ID и API_HASH")
        return
    
    print(f"\n✓ Загружено аккаунтов: {len(accounts)}")
    for i, acc in enumerate(accounts, 1):
        print(f"   Аккаунт {i}: {acc['name']} ({acc['phone']}) - файл пользователей: {acc['users_file']}")
    
    # Загрузка списков пользователей для каждого аккаунта
    accounts_with_users = []
    for acc in accounts:
        users = load_users_from_file(acc['users_file'])
        if users is None:
            # Если файл не существует, создаем пример
            print(f"\n⚠ Файл {acc['users_file']} не найден для аккаунта {acc['name']}!")
            print(f"Создаю пример файла {acc['users_file']}...")
            with open(acc['users_file'], 'w', encoding='utf-8') as f:
                f.write("# Список пользователей (по одному на строку)\n")
                f.write("# Можно использовать @username или просто username\n")
                f.write("# Строки, начинающиеся с #, игнорируются\n")
                f.write("@username1\n")
                f.write("username2\n")
            print(f"✓ Файл создан. Отредактируйте его и добавьте список пользователей.")
            return
        
        if not users:
            print(f"\n⚠ Файл {acc['users_file']} для аккаунта {acc['name']} пуст или содержит только комментарии!")
            continue
        
        accounts_with_users.append({
            'account': acc,
            'users': users
        })
    
    if not accounts_with_users:
        print("\n⚠ Нет аккаунтов с пользователями для рассылки!")
        return
    
    # Загрузка сообщений
    message1_file = 'message1.txt'
    message2_file = 'message2.txt'
    
    messages = []
    
    # Проверка и загрузка первого сообщения
    if not os.path.exists(message1_file):
        print(f"\n⚠ Файл {message1_file} не найден!")
        print(f"Создаю пример файла {message1_file}...")
        with open(message1_file, 'w', encoding='utf-8') as f:
            f.write("Первое сообщение")
        print(f"✓ Файл создан. Отредактируйте его и добавьте текст первого сообщения.")
        return
    
    # Проверка и загрузка второго сообщения
    if not os.path.exists(message2_file):
        print(f"\n⚠ Файл {message2_file} не найден!")
        print(f"Создаю пример файла {message2_file}...")
        with open(message2_file, 'w', encoding='utf-8') as f:
            f.write("Второе сообщение")
        print(f"✓ Файл создан. Отредактируйте его и добавьте текст второго сообщения.")
        return
    
    # Показываем статистику по пользователям для каждого аккаунта
    total_users = sum(len(acc['users']) for acc in accounts_with_users)
    print(f"\n✓ Всего пользователей для рассылки: {total_users}")
    for acc_data in accounts_with_users:
        print(f"   {acc_data['account']['name']}: {len(acc_data['users'])} пользователей")
    
    # Чтение сообщений
    with open(message1_file, 'r', encoding='utf-8') as f:
        message1 = f.read().strip()
    
    with open(message2_file, 'r', encoding='utf-8') as f:
        message2 = f.read().strip()
    
    if not message1:
        print(f"\n⚠ Файл {message1_file} пуст!")
        return
    
    if not message2:
        print(f"\n⚠ Файл {message2_file} пуст!")
        return
    
    messages = [message1, message2]
    
    print(f"\nКоличество сообщений: {len(messages)}")
    print(f"\nПредварительный просмотр сообщений:")
    print("-" * 50)
    for i, msg in enumerate(messages, 1):
        print(f"Сообщение {i}:")
        print(msg[:200] + ("..." if len(msg) > 200 else ""))
        print()
    print("-" * 50)
    
    # Подтверждение
    confirm = input("\nПродолжить рассылку? (yes/no): ").strip().lower()
    if confirm not in ['yes', 'y', 'да', 'д']:
        print("Отменено пользователем.")
        return
    
    # Инициализация и запуск для каждого аккаунта
    senders = []
    for acc_data in accounts_with_users:
        acc = acc_data['account']
        sender = TelegramSender(acc['api_id'], acc['api_hash'], acc['phone'], acc['name'])
        senders.append({
            'sender': sender,
            'users': acc_data['users']
        })
    
    try:
        # Запускаем рассылку для каждого аккаунта последовательно
        total_processed = 0
        for i, sender_data in enumerate(senders):
            sender = sender_data['sender']
            account_users = sender_data['users']
            
            if account_users:
                print(f"\n{'='*60}")
                print(f"Рассылка с аккаунта: {accounts_with_users[i]['account']['name']}")
                print(f"Пользователей в этом аккаунте: {len(account_users)}")
                print(f"{'='*60}")
                await sender.send_bulk_messages(account_users, messages)
                total_processed += len(account_users)
            
            # Задержка между переключением аккаунтов
            if i < len(senders) - 1:
                print(f"\n⏸ Пауза перед переключением на следующий аккаунт...")
                await asyncio.sleep(5)
        
        # Общая статистика
        print(f"\n{'='*60}")
        print(f"ОБЩАЯ СТАТИСТИКА ПО ВСЕМ АККАУНТАМ")
        print(f"{'='*60}")
        print(f"Всего аккаунтов использовано: {len(senders)}")
        print(f"Всего пользователей обработано: {total_processed}")
        print(f"{'='*60}")
        
    except KeyboardInterrupt:
        print("\n\n⚠ Рассылка прервана пользователем")
    except Exception as e:
        print(f"\n✗ Критическая ошибка: {str(e)}")
    finally:
        # Отключаем все аккаунты
        for sender_data in senders:
            await sender_data['sender'].disconnect()


if __name__ == "__main__":
    asyncio.run(main())

