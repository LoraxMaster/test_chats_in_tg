from fastapi import APIRouter, HTTPException
from datetime import datetime, timedelta
import secrets

from app.models import LoginRequest, SendCodeRequest, LoginWithCodeRequest, RegisterRequest, AuthResponse
from app.database_manager import DatabaseManager

router = APIRouter(prefix="/api", tags=["Authentication"])

# In-memory хранилище для кодов (временное)
bot_codes = {}

# Инициализируем менеджер БД
db_manager = DatabaseManager()

@router.post("/login", response_model=AuthResponse)
async def login(request: LoginRequest):
    """
    Вход по паролю
    """
    try:
        # Проверяем существование пользователя
        user = db_manager.get_user_by_telegram_id(request.telegram_id)
        if not user:
            return AuthResponse(
                success=False,
                message="Пользователь не найден. Зарегистрируйтесь."
            )

        # Проверяем пароль
        if not db_manager.verify_password(request.password, user['password_hash']):
            return AuthResponse(
                success=False,
                message="Неверный пароль"
            )

        # Создаем сессию
        session_token = db_manager.create_session(user['id'])

        return AuthResponse(
            success=True,
            message="Вход выполнен успешно",
            session_token=session_token,
            user_id=user['id']
        )

    except Exception as e:
        return AuthResponse(
            success=False,
            message=f"Ошибка входа: {str(e)}"
        )

@router.post("/send-code", response_model=AuthResponse)
async def send_code(request: SendCodeRequest):
    """
    Отправка кода для входа
    """
    try:
        # Проверяем существование пользователя
        user = db_manager.get_user_by_telegram_id(request.telegram_id)
        if not user:
            return AuthResponse(
                success=False,
                message="Пользователь не найден. Зарегистрируйтесь."
            )

        # Генерируем 6-значный код
        code = str(secrets.randbelow(1000000)).zfill(6)

        # Сохраняем код во временное хранилище
        bot_codes[request.telegram_id] = {
            'code': code,
            'created_at': datetime.utcnow(),
            'attempts': 0
        }

        # В реальности здесь будет отправка через Telegram Bot API
        print(f"🔐 Код для пользователя {request.telegram_id}: {code}")
        print(f"💬 Для тестирования используйте этот код для входа")

        return AuthResponse(
            success=True,
            message="Код отправлен! Проверьте чат с ботом."
        )

    except Exception as e:
        return AuthResponse(
            success=False,
            message=f"Ошибка отправки кода: {str(e)}"
        )

@router.post("/login-with-code", response_model=AuthResponse)
async def login_with_code(request: LoginWithCodeRequest):
    """
    Вход по коду
    """
    try:
        # Проверяем, запрашивал ли пользователь код
        code_data = bot_codes.get(request.telegram_id)
        if not code_data:
            return AuthResponse(
                success=False,
                message="Сначала запросите код для входа"
            )

        # Проверяем срок действия кода (10 минут)
        if datetime.utcnow() - code_data['created_at'] > timedelta(minutes=10):
            del bot_codes[request.telegram_id]
            return AuthResponse(
                success=False,
                message="Код устарел. Запросите новый."
            )

        # Проверяем количество попыток
        if code_data['attempts'] >= 3:
            del bot_codes[request.telegram_id]
            return AuthResponse(
                success=False,
                message="Слишком много неверных попыток. Запросите новый код."
            )

        # Проверяем код
        if request.code != code_data['code']:
            code_data['attempts'] += 1
            remaining_attempts = 3 - code_data['attempts']
            return AuthResponse(
                success=False,
                message=f"Неверный код. Осталось попыток: {remaining_attempts}"
            )

        # Код верный - получаем пользователя
        user = db_manager.get_user_by_telegram_id(request.telegram_id)
        if not user:
            return AuthResponse(
                success=False,
                message="Пользователь не найден"
            )

        # Создаем сессию и очищаем код
        session_token = db_manager.create_session(user['id'])
        del bot_codes[request.telegram_id]

        return AuthResponse(
            success=True,
            message="Вход по коду выполнен успешно!",
            session_token=session_token,
            user_id=user['id']
        )

    except Exception as e:
        return AuthResponse(
            success=False,
            message=f"Ошибка входа по коду: {str(e)}"
        )

@router.post("/register", response_model=AuthResponse)
async def register(request: RegisterRequest):
    """
    Регистрация нового пользователя
    """
    try:
        # Проверяем, не занят ли telegram_id
        existing_user = db_manager.get_user_by_telegram_id(request.telegram_id)
        if existing_user:
            return AuthResponse(
                success=False,
                message="Этот Telegram ID уже зарегистрирован"
            )

        # Проверяем username
        existing_username = db_manager.get_user_by_username(request.username)
        if existing_username:
            return AuthResponse(
                success=False,
                message="Имя пользователя уже занято"
            )

        # Проверяем совпадение паролей
        if request.password != request.password_confirm:
            return AuthResponse(
                success=False,
                message="Пароли не совпадают"
            )

        # Проверяем длину пароля
        if len(request.password) < 6:
            return AuthResponse(
                success=False,
                message="Пароль должен быть не менее 6 символов"
            )

        # Создаем пользователя
        user_id = db_manager.create_user(
            telegram_id=request.telegram_id,
            username=request.username,
            password=request.password
        )

        # Создаем сессию
        session_token = db_manager.create_session(user_id)

        return AuthResponse(
            success=True,
            message="Регистрация завершена успешно",
            session_token=session_token,
            user_id=user_id
        )

    except Exception as e:
        return AuthResponse(
            success=False,
            message=f"Ошибка регистрации: {str(e)}"
        )

@router.get("/check-telegram-id/{telegram_id}")
async def check_telegram_id(telegram_id: int):
    """
    Проверка, зарегистрирован ли Telegram ID
    """
    user = db_manager.get_user_by_telegram_id(telegram_id)
    return {
        "exists": user is not None,
        "username": user['username'] if user else None
    }

@router.get("/cleanup-codes")
async def cleanup_codes():
    """
    Очистка устаревших кодов (для админа)
    """
    try:
        current_time = datetime.utcnow()
        expired_count = 0

        # Удаляем коды старше 10 минут
        for telegram_id in list(bot_codes.keys()):
            code_data = bot_codes[telegram_id]
            if current_time - code_data['created_at'] > timedelta(minutes=10):
                del bot_codes[telegram_id]
                expired_count += 1

        return {
            "success": True,
            "message": f"Очищено {expired_count} устаревших кодов",
            "active_codes": len(bot_codes)
        }
    except Exception as e:
        return {
            "success": False,
            "message": f"Ошибка очистки: {str(e)}"
        }