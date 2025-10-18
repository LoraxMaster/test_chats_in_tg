import sqlite3
import secrets
import bcrypt
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any, Generator


class DatabaseManager:
    def __init__(self, db_path: str = "secret_chat.db"):
        self.db_path = db_path
        self._lock = threading.Lock()
        self.init_database()
        self.create_chat_tables()

    @contextmanager
    def get_connection(self) -> Generator[sqlite3.Connection, None, None]:
        """
        Контекстный менеджер для безопасной работы с БД
        """
        conn = None
        for attempt in range(3):
            try:
                conn = sqlite3.connect(self.db_path, timeout=30.0)
                conn.row_factory = sqlite3.Row

                # Пробуем установить WAL mode, но если не получается - продолжаем без него
                try:
                    conn.execute("PRAGMA journal_mode = WAL")
                except:
                    pass

                conn.execute("PRAGMA busy_timeout = 5000")
                conn.execute("PRAGMA synchronous = NORMAL")

                yield conn
                conn.commit()
                break

            except sqlite3.OperationalError as e:
                if "locked" in str(e) and attempt < 2:
                    if conn:
                        conn.close()
                        conn = None
                    time.sleep(0.1 * (attempt + 1))
                    continue
                # Если это последняя попытка или другая ошибка - пробрасываем исключение
                if conn:
                    conn.close()
                raise e
            except Exception as e:
                if conn:
                    conn.close()
                raise e
        else:
            # Этот блок выполнится если все попытки закончились
            raise sqlite3.OperationalError("Не удалось подключиться к базе после нескольких попыток")

        # Финальное закрытие соединения
        if conn:
            conn.close()

    def init_database(self):
        """Инициализирует таблицы базы данных"""
        with self.get_connection() as conn:
            # Таблица пользователей
            conn.execute('''
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    telegram_id INTEGER UNIQUE NOT NULL,
                    username TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    encryption_salt TEXT NOT NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    is_active BOOLEAN DEFAULT TRUE
                )
            ''')

            # Таблица сессий
            conn.execute('''
                CREATE TABLE IF NOT EXISTS user_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    session_token TEXT UNIQUE NOT NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    expires_at DATETIME NOT NULL,
                    last_activity DATETIME DEFAULT CURRENT_TIMESTAMP,
                    is_active BOOLEAN DEFAULT TRUE,
                    FOREIGN KEY (user_id) REFERENCES users (id)
                )
            ''')

            # Индексы для ускорения поиска
            conn.execute('CREATE INDEX IF NOT EXISTS idx_users_telegram_id ON users(telegram_id)')
            conn.execute('CREATE INDEX IF NOT EXISTS idx_users_username ON users(username)')
            conn.execute('CREATE INDEX IF NOT EXISTS idx_sessions_token ON user_sessions(session_token)')
            conn.execute('CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON user_sessions(user_id)')

            print("✅ База данных инициализирована успешно")

    def create_chat_tables(self):
        """Создает таблицы для чатов и сообщений"""
        with self.get_connection() as conn:
            # Таблица чатов
            conn.execute('''
                CREATE TABLE IF NOT EXISTS chats (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    type TEXT NOT NULL DEFAULT 'private',
                    created_by INTEGER NOT NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    is_encrypted BOOLEAN DEFAULT TRUE,
                    is_active BOOLEAN DEFAULT TRUE,
                    FOREIGN KEY (created_by) REFERENCES users (id)
                )
            ''')

            # Таблица участников чатов
            conn.execute('''
                CREATE TABLE IF NOT EXISTS chat_participants (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    joined_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    is_active BOOLEAN DEFAULT TRUE,
                    FOREIGN KEY (chat_id) REFERENCES chats (id),
                    FOREIGN KEY (user_id) REFERENCES users (id),
                    UNIQUE(chat_id, user_id)
                )
            ''')

            # Таблица сообщений
            conn.execute('''
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER NOT NULL,
                    sender_id INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    message_type TEXT DEFAULT 'text',
                    encrypted BOOLEAN DEFAULT TRUE,
                    encryption_key TEXT,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    is_read BOOLEAN DEFAULT FALSE,
                    is_active BOOLEAN DEFAULT TRUE,
                    FOREIGN KEY (chat_id) REFERENCES chats (id),
                    FOREIGN KEY (sender_id) REFERENCES users (id)
                )
            ''')

            # Индексы
            conn.execute('CREATE INDEX IF NOT EXISTS idx_messages_chat_id ON messages(chat_id)')
            conn.execute('CREATE INDEX IF NOT EXISTS idx_messages_created_at ON messages(created_at)')
            conn.execute('CREATE INDEX IF NOT EXISTS idx_participants_user_id ON chat_participants(user_id)')

            print("✅ Таблицы чатов созданы успешно")

    def hash_password(self, password: str) -> str:
        """Хеширует пароль с использованием bcrypt"""
        return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

    def verify_password(self, password: str, hashed_password: str) -> bool:
        """Проверяет пароль против хеша"""
        try:
            return bcrypt.checkpw(password.encode('utf-8'), hashed_password.encode('utf-8'))
        except:
            return False

    def generate_encryption_salt(self) -> str:
        """Генерирует соль для шифрования данных"""
        return secrets.token_hex(32)

    def generate_session_token(self) -> str:
        """Генерирует уникальный токен сессии"""
        return secrets.token_hex(32)

    # РАБОТА С ПОЛЬЗОВАТЕЛЯМИ

    def create_user(self, telegram_id: int, username: str, password: str) -> int:
        """Создает нового пользователя"""
        with self.get_connection() as conn:
            password_hash = self.hash_password(password)
            encryption_salt = self.generate_encryption_salt()

            cursor = conn.execute('''
                INSERT INTO users (telegram_id, username, password_hash, encryption_salt)
                VALUES (?, ?, ?, ?)
            ''', (telegram_id, username, password_hash, encryption_salt))

            user_id = cursor.lastrowid
            return user_id

    def get_user_by_telegram_id(self, telegram_id: int) -> Optional[Dict[str, Any]]:
        """Находит пользователя по Telegram ID"""
        with self.get_connection() as conn:
            cursor = conn.execute('''
                SELECT id, telegram_id, username, password_hash, encryption_salt, created_at, is_active
                FROM users WHERE telegram_id = ? AND is_active = TRUE
            ''', (telegram_id,))

            row = cursor.fetchone()
            return dict(row) if row else None

    def get_user_by_username(self, username: str) -> Optional[Dict[str, Any]]:
        """Находит пользователя по имени пользователя"""
        with self.get_connection() as conn:
            cursor = conn.execute('''
                SELECT id, telegram_id, username, password_hash, encryption_salt, created_at, is_active
                FROM users WHERE username = ? AND is_active = TRUE
            ''', (username,))

            row = cursor.fetchone()
            return dict(row) if row else None

    def get_user_by_id(self, user_id: int) -> Optional[Dict[str, Any]]:
        """Находит пользователя по ID"""
        with self.get_connection() as conn:
            cursor = conn.execute('''
                SELECT id, telegram_id, username, password_hash, encryption_salt, created_at, is_active
                FROM users WHERE id = ? AND is_active = TRUE
            ''', (user_id,))

            row = cursor.fetchone()
            return dict(row) if row else None

    # РАБОТА С СЕССИЯМИ

    def create_session(self, user_id: int, expires_hours: int = 24) -> str:
        """Создает новую сессию для пользователя"""
        with self.get_connection() as conn:
            session_token = self.generate_session_token()
            expires_at = datetime.now() + timedelta(hours=expires_hours)

            conn.execute('''
                INSERT INTO user_sessions (user_id, session_token, expires_at)
                VALUES (?, ?, ?)
            ''', (user_id, session_token, expires_at))

            return session_token

    def validate_session(self, session_token: str) -> Optional[Dict[str, Any]]:
        """Проверяет валидность сессии"""
        with self.get_connection() as conn:
            cursor = conn.execute('''
                SELECT us.id, us.user_id, us.expires_at, us.last_activity,
                       u.id as user_id, u.telegram_id, u.username, u.encryption_salt
                FROM user_sessions us
                JOIN users u ON us.user_id = u.id
                WHERE us.session_token = ? 
                AND us.is_active = TRUE 
                AND u.is_active = TRUE
            ''', (session_token,))

            session_data = cursor.fetchone()
            if not session_data:
                return None

            session_data = dict(session_data)

            # Проверяем срок действия
            if datetime.now() > datetime.fromisoformat(session_data['expires_at']):
                self.deactivate_session(session_token)
                return None

            # Обновляем время активности
            conn.execute('''
                UPDATE user_sessions 
                SET last_activity = CURRENT_TIMESTAMP 
                WHERE session_token = ?
            ''', (session_token,))

            return session_data

    def deactivate_session(self, session_token: str) -> bool:
        """Деактивирует сессию"""
        with self.get_connection() as conn:
            cursor = conn.execute('''
                UPDATE user_sessions 
                SET is_active = FALSE 
                WHERE session_token = ?
            ''', (session_token,))

            return cursor.rowcount > 0

    # РАБОТА С ЧАТАМИ

    def get_user_chats(self, user_id: int) -> List[Dict[str, Any]]:
        """Получить все чаты пользователя"""
        with self.get_connection() as conn:
            cursor = conn.execute('''
                SELECT 
                    c.id, c.name, c.type, c.created_at, c.is_encrypted,
                    m.content as last_message,
                    m.created_at as last_message_time,
                    (SELECT COUNT(*) FROM messages m2 
                     WHERE m2.chat_id = c.id AND m2.is_read = FALSE 
                     AND m2.sender_id != ?) as unread_count
                FROM chats c
                JOIN chat_participants cp ON c.id = cp.chat_id
                LEFT JOIN messages m ON m.id = (
                    SELECT id FROM messages 
                    WHERE chat_id = c.id AND is_active = TRUE 
                    ORDER BY created_at DESC LIMIT 1
                )
                WHERE cp.user_id = ? AND cp.is_active = TRUE AND c.is_active = TRUE
                ORDER BY COALESCE(m.created_at, c.created_at) DESC
            ''', (user_id, user_id))

            return [dict(row) for row in cursor.fetchall()]

    def create_chat(self, name: str, chat_type: str, creator_id: int, participant_ids: List[int] = None) -> int:
        """Создать новый чат"""
        if participant_ids is None:
            participant_ids = []

        with self.get_connection() as conn:
            cursor = conn.execute('''
                INSERT INTO chats (name, type, created_by) 
                VALUES (?, ?, ?)
            ''', (name, chat_type, creator_id))

            chat_id = cursor.lastrowid

            # Добавляем создателя как участника
            conn.execute('''
                INSERT INTO chat_participants (chat_id, user_id) 
                VALUES (?, ?)
            ''', (chat_id, creator_id))

            # Добавляем других участников
            for participant_id in participant_ids:
                if participant_id != creator_id:
                    conn.execute('''
                        INSERT INTO chat_participants (chat_id, user_id) 
                        VALUES (?, ?)
                    ''', (chat_id, participant_id))

            return chat_id

    def check_chat_access(self, user_id: int, chat_id: int) -> bool:
        """Проверить доступ пользователя к чату"""
        with self.get_connection() as conn:
            cursor = conn.execute('''
                SELECT 1 FROM chat_participants 
                WHERE chat_id = ? AND user_id = ? AND is_active = TRUE
            ''', (chat_id, user_id))

            return cursor.fetchone() is not None

    def get_chat_messages(self, chat_id: int, page: int = 1, page_size: int = 50) -> List[Dict[str, Any]]:
        """Получить сообщения чата с пагинацией"""
        with self.get_connection() as conn:
            offset = (page - 1) * page_size

            cursor = conn.execute('''
                SELECT 
                    m.id, m.chat_id, m.sender_id, m.content, 
                    m.message_type, m.encrypted, m.created_at, m.is_read,
                    u.username as sender_name
                FROM messages m
                JOIN users u ON m.sender_id = u.id
                WHERE m.chat_id = ? AND m.is_active = TRUE
                ORDER BY m.created_at DESC
                LIMIT ? OFFSET ?
            ''', (chat_id, page_size, offset))

            return [dict(row) for row in cursor.fetchall()]

    def get_chat_message_count(self, chat_id: int) -> int:
        """Получить количество сообщений в чате"""
        with self.get_connection() as conn:
            cursor = conn.execute('''
                SELECT COUNT(*) as count FROM messages 
                WHERE chat_id = ? AND is_active = TRUE
            ''', (chat_id,))

            return cursor.fetchone()['count']

    def create_message(self, chat_id: int, sender_id: int, content: str, message_type: str = "text") -> int:
        """Создать новое сообщение"""
        with self.get_connection() as conn:
            cursor = conn.execute('''
                INSERT INTO messages (chat_id, sender_id, content, message_type) 
                VALUES (?, ?, ?, ?)
            ''', (chat_id, sender_id, content, message_type))

            return cursor.lastrowid

    # АДМИНИСТРАТИВНЫЕ ФУНКЦИИ

    def get_user_count(self) -> int:
        """Возвращает количество пользователей"""
        with self.get_connection() as conn:
            cursor = conn.execute('SELECT COUNT(*) as count FROM users WHERE is_active = TRUE')
            return cursor.fetchone()['count']

    def cleanup_expired_sessions(self):
        """Очищает просроченные сессии"""
        with self.get_connection() as conn:
            conn.execute('''
                UPDATE user_sessions 
                SET is_active = FALSE 
                WHERE expires_at < CURRENT_TIMESTAMP 
                OR last_activity < datetime(CURRENT_TIMESTAMP, '-4 hours')
            ''')