import os

try:
    from dotenv import load_dotenv

    load_dotenv()  # lee .env de la raíz del proyecto
except ImportError:
    pass


class Settings:
    # MySQL (XAMPP por defecto: root sin contraseña)
    DB_HOST: str = os.getenv("DB_HOST", "127.0.0.1")
    DB_PORT: int = int(os.getenv("DB_PORT", "3306"))
    DB_USER: str = os.getenv("DB_USER", "root")
    DB_PASSWORD: str = os.getenv("DB_PASSWORD", "")
    DB_NAME: str = os.getenv("DB_NAME", "tienda_lazo")
    # Opcional: URL completa (tiene prioridad). Se usa en las pruebas con SQLite.
    DATABASE_URL: str = os.getenv("DATABASE_URL", "")
    SECRET_KEY: str = os.getenv("SECRET_KEY", "dev-clave-insegura-cambiar")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_MINUTES: int = int(os.getenv("ACCESS_TOKEN_MINUTES", "60"))
    ADMIN_EMAIL: str = os.getenv("ADMIN_EMAIL", "admin@supertiendalazo.com")
    ADMIN_PASSWORD: str = os.getenv("ADMIN_PASSWORD", "Admin12345")
    SMTP_HOST: str = os.getenv("SMTP_HOST", "")
    SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USERNAME: str = os.getenv("SMTP_USERNAME", "")
    SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "")
    SMTP_FROM: str = os.getenv("SMTP_FROM", "")
    SMTP_USE_TLS: bool = os.getenv("SMTP_USE_TLS", "true").lower() in {"1", "true", "yes"}
    PASSWORD_RESET_MINUTES: int = int(os.getenv("PASSWORD_RESET_MINUTES", "30"))
    FRONTEND_URL: str = os.getenv("FRONTEND_URL", "http://127.0.0.1:5500").rstrip("/")
    CORS_ORIGINS: list[str] = [
        o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()
    ]
    AVG_SPEED_KMH: float = float(os.getenv("AVG_SPEED_KMH", "25"))
    MAX_DELIVERY_DISTANCE_M: float = float(os.getenv("MAX_DELIVERY_DISTANCE_M", "0"))


settings = Settings()
