from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional

class Settings(BaseSettings):
    app_name: str = "Arquitect Assistant"
    debug: bool = True
    version: str = "1.0.0"
    
    # Database
    database_url: str = "sqlite:///./arquitect_assistant.db"
    
    # File upload
    max_file_size: int = 10 * 1024 * 1024  # 10MB
    allowed_extensions: list[str] = [".pdf", ".jpg", ".jpeg", ".png"]
    
    # OCR Settings
    tesseract_cmd: Optional[str] = None
    
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

settings = Settings()
