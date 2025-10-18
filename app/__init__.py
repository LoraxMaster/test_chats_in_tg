def __init__(self, db_path: str = "secret_chat.db"):
    self.db_path = db_path
    self.init_database()
    self.create_chat_tables()