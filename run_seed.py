import sys
import os
sys.path.insert(0, 'E:\\Ishraqa\\backend')

from app.core.config import settings
from app.core.database import engine, SessionLocal
from sqlalchemy import create_engine, text

# Use the same database URL as the app
database_url = settings.sqlalchemy_database_url
print(f"Using database URL: {database_url}")

# Create engine with proper connect args
connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
engine = create_engine(database_url, connect_args=connect_args, pool_pre_ping=True)

# Create all tables
print("Creating tables...")
Base = __import__('app.core.database', fromlist=['Base']).Base
Base.metadata.create_all(bind=engine)

from app.seed import seed
seed()