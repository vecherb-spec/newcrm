import os

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://medialive:medialive@localhost:5432/medialive_v2_test")
os.environ.setdefault("SECRET_KEY", "test-secret-key-change-me-32chars!!")
os.environ.setdefault("ADMIN_EMAIL", "owner@medialive.ru")
os.environ.setdefault("ADMIN_LOGIN", "owner")
os.environ.setdefault("ADMIN_PASSWORD", "change-me-now-12")
os.environ.setdefault("STORAGE_DIR", "/tmp/medialive-v2-test-storage")
os.environ.setdefault("CBR_RATE_OVERRIDE", "83.7995")
os.environ.setdefault("ENVIRONMENT", "development")
