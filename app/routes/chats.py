"""
Маршруты для работы с чатами и сообщениями
"""

from fastapi import APIRouter, HTTPException
from typing import List

from app.models import ChatResponse, MessageResponse, CreateChatRequest, SendMessageRequest
from app.database_manager import DatabaseManager

router = APIRouter(prefix="/api", tags=["Chats"])

# Инициализируем менеджер БД
db_manager = DatabaseManager()


@router.get("/chats", response_model=List[ChatResponse])
async def get_user_chats(session_token: str):
    """
    Получить все чаты пользователя
    """
    try:
        # Проверяем сессию
        session_data = db_manager.validate_session(session_token)
        if not session_data:
            raise HTTPException(status_code=401, detail="Невалидная сессия")

        user_id = session_data['user_id']
        chats = db_manager.get_user_chats(user_id)

        return chats

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка получения чатов: {str(e)}")


@router.post("/chats/{chat_id}/messages")
async def send_message(
        chat_id: int,
        request: SendMessageRequest,
        session_token: str
):
    """
    Отправить сообщение в чат
    """
    try:
        session_data = db_manager.validate_session(session_token)
        if not session_data:
            return {"success": False, "message": "Невалидная сессия"}

        user_id = session_data['user_id']

        # Проверяем доступ к чату
        if not db_manager.check_chat_access(user_id, chat_id):
            return {"success": False, "message": "Доступ запрещен"}

        # Создаем сообщение
        message_id = db_manager.create_message(
            chat_id=chat_id,
            sender_id=user_id,
            content=request.content,
            message_type=request.message_type
        )

        return {
            "success": True,
            "message": "Сообщение отправлено",
            "message_id": message_id
        }

    except Exception as e:
        return {"success": False, "message": f"Ошибка отправки: {str(e)}"}


@router.post("/chats")
async def create_chat(request: CreateChatRequest, session_token: str):
    """
    Создать новый чат
    """
    try:
        session_data = db_manager.validate_session(session_token)
        if not session_data:
            return {"success": False, "message": "Невалидная сессия"}

        user_id = session_data['user_id']

        # Проверяем существование участников
        invalid_users = []
        for participant_id in request.participant_ids:
            user = db_manager.get_user_by_id(participant_id)
            if not user:
                invalid_users.append(participant_id)

        if invalid_users:
            return {
                "success": False,
                "message": f"Пользователи с ID {invalid_users} не найдены в системе"
            }

        # Создаем чат
        chat_id = db_manager.create_chat(
            name=request.name,
            chat_type=request.chat_type,
            creator_id=user_id,
            participant_ids=request.participant_ids
        )

        return {
            "success": True,
            "message": "Чат создан",
            "chat_id": chat_id
        }

    except Exception as e:
        return {"success": False, "message": f"Ошибка создания чата: {str(e)}"}


@router.get("/check-user/{user_id}")
async def check_user_exists(user_id: int):
    """
    Проверить существование пользователя по ID
    """
    try:
        user = db_manager.get_user_by_id(user_id)
        return {
            "success": True,
            "exists": user is not None,
            "user": {
                "id": user['id'],
                "username": user['username'],
                "telegram_id": user['telegram_id']
            } if user else None
        }
    except Exception as e:
        return {
            "success": False,
            "message": f"Ошибка проверки пользователя: {str(e)}"
        }


@router.post("/chats/{chat_id}/messages")
async def send_message(
        chat_id: int,
        request: SendMessageRequest,
        session_token: str
):
    """
    Отправить сообщение в чат
    """
    try:
        session_data = db_manager.validate_session(session_token)
        if not session_data:
            return {"success": False, "message": "Невалидная сессия"}

        user_id = session_data['user_id']

        # Проверяем доступ к чату
        if not db_manager.check_chat_access(user_id, chat_id):
            return {"success": False, "message": "Доступ запрещен"}

        # Создаем сообщение
        message_id = db_manager.create_message(
            chat_id=chat_id,
            sender_id=user_id,
            content=request.content,
            message_type=request.message_type
        )

        return {
            "success": True,
            "message": "Сообщение отправлено",
            "message_id": message_id
        }

    except Exception as e:
        return {"success": False, "message": f"Ошибка отправки: {str(e)}"}


# Отладочные эндпоинты
@router.get("/debug/users")
async def debug_users():
    """Временный эндпоинт для просмотра всех пользователей"""
    with db_manager.get_connection() as conn:
        cursor = conn.execute('SELECT id, telegram_id, username FROM users')
        users = [dict(row) for row in cursor.fetchall()]
        return {"users": users}


@router.get("/debug/db-status")
async def debug_db_status():
    """Статус базы данных"""
    with db_manager.get_connection() as conn:
        cursor = conn.execute("PRAGMA journal_mode")
        journal_mode = cursor.fetchone()[0]

        return {
            "journal_mode": journal_mode,
            "message": "База данных работает в WAL режиме" if journal_mode == "wal" else "Обычный режим"
        }


@router.get("/chats/{chat_id}/messages-all")
async def get_all_chat_messages(
        chat_id: int,
        session_token: str
):
    """
    Получить ВСЮ историю сообщений чата (без пагинации)
    """
    try:
        session_data = db_manager.validate_session(session_token)
        if not session_data:
            return {"success": False, "message": "Невалидная сессия"}

        user_id = session_data['user_id']

        if not db_manager.check_chat_access(user_id, chat_id):
            return {"success": False, "message": "Доступ запрещен"}

        # Получаем ВСЕ сообщения (без пагинации)
        with db_manager.get_connection() as conn:
            cursor = conn.execute('''
                SELECT 
                    m.id, m.chat_id, m.sender_id, m.content, 
                    m.message_type, m.encrypted, m.created_at, m.is_read,
                    u.username as sender_name
                FROM messages m
                JOIN users u ON m.sender_id = u.id
                WHERE m.chat_id = ? AND m.is_active = TRUE
                ORDER BY m.created_at ASC  -- Важно: хронологический порядок!
            ''', (chat_id,))

            messages = [dict(row) for row in cursor.fetchall()]

        return {
            "success": True,
            "messages": messages,
            "total_count": len(messages)
        }

    except Exception as e:
        return {"success": False, "message": f"Ошибка загрузки сообщений: {str(e)}"}


