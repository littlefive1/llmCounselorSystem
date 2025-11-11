from base.config import Config
from flask_sqlalchemy import SQLAlchemy

EMBEDDING = "embedding"

# 数据库配置
DB_URI = 'sqlite:///users.db'  # 使用 SQLite 数据库，可根据需要更换为其他数据库
