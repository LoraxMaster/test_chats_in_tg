"""
Главный файл FastAPI приложения для Secret Chat.
Упрощенная логика входа по коду без проверки пароля.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routes import auth, chats

# Инициализируем приложение
app = FastAPI(
    title="Secret Chat Auth",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# Настройка CORS
'''app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)'''

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://telegram.org",
        "https://*.loca.lt"
        "https://web.telegram.org",
        "http://localhost:8000",  # для разработки
        "*"  # временно для тестирования
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Подключаем роутеры
app.include_router(auth.router)
app.include_router(chats.router)


@app.get("/")
async def root():
    return {"message": "Secret Chat API работает!"}

@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "Secret Chat Auth"}


# Запуск приложения
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )