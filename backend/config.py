import os
from dotenv import load_dotenv

# Load environment variables from .env file
dotenv_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env')
load_dotenv(dotenv_path)

class Config:
    SECRET_KEY = os.getenv('SECRET_KEY')

    if not SECRET_KEY:
        raise RuntimeError("SECRET_KEY must be configured.")
    # Database Configuration (MySQL with PyMySQL driver)
    DATABASE_URL = os.getenv('DATABASE_URL')

    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL must be configured.")

    SQLALCHEMY_DATABASE_URI = DATABASE_URL
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Flask-Mail SMTP Configuration (Dedicated PRMES Gmail Account)
    MAIL_SERVER = os.getenv('MAIL_SERVER', 'smtp.gmail.com')
    MAIL_PORT = int(os.getenv('MAIL_PORT', 587))
    MAIL_USE_TLS = os.getenv('MAIL_USE_TLS', 'True').lower() in ['true', 'on', '1']
    MAIL_USE_SSL = os.getenv('MAIL_USE_SSL', 'False').lower() in ['true', 'on', '1']
    MAIL_USERNAME = os.getenv('MAIL_USERNAME', '')
    MAIL_PASSWORD = os.getenv('MAIL_PASSWORD', '')
    MAIL_DEFAULT_SENDER = os.getenv('MAIL_DEFAULT_SENDER', f"PRMES Team <{os.getenv('MAIL_USERNAME', 'prmes.gndec@gmail.com')}>")

    # Guide & Coordinator Self-Registration Security Secret Codes
    GUIDE_REGISTRATION_CODE = os.getenv('GUIDE_REGISTRATION_CODE')
    COORDINATOR_REGISTRATION_CODE = os.getenv('COORDINATOR_REGISTRATION_CODE')
    # Document Upload Size Limits (20 MB per document)
    MAX_DOCUMENT_UPLOAD_MB = int(os.getenv('MAX_DOCUMENT_UPLOAD_MB', 20))
    MAX_DOCUMENT_UPLOAD_BYTES = MAX_DOCUMENT_UPLOAD_MB * 1024 * 1024
    MAX_CONTENT_LENGTH = int(os.getenv('MAX_CONTENT_LENGTH', 25 * 1024 * 1024))

