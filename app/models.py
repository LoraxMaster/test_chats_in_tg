from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime


class LoginRequest(BaseModel):
    telegram_id: int
    password: str

class SendCodeRequest(BaseModel):
    telegram_id: int

class LoginWithCodeRequest(BaseModel):
    telegram_id: int
    code: str

class RegisterRequest(BaseModel):
    telegram_id: int
    username: str
    password: str
    password_confirm: str

class AuthResponse(BaseModel):
    success: bool
    message: str
    session_token: Optional[str] = None
    user_id: Optional[int] = None

class ChatResponse(BaseModel):
    id: int
    name: str
    type: str  # 'private', 'group', 'secret'
    last_message: Optional[str] = None
    last_message_time: Optional[datetime] = None
    unread_count: int = 0
    created_at: datetime
    is_encrypted: bool = True

class MessageResponse(BaseModel):
    id: int
    chat_id: int
    sender_id: int
    content: str
    message_type: str  # 'text', 'image', 'file'
    encrypted: bool = True
    created_at: datetime
    is_read: bool = False


class CreateChatRequest(BaseModel):
    name: str
    chat_type: str = "private"
    participant_ids: List[int] = []


class SendMessageRequest(BaseModel):
    content: str
    message_type: str = "text"