import os
from flask_sqlalchemy import SQLAlchemy

from bucket import Bucket


class Config:
    def __init__(self):
        self.zhipu_api_base = "https://open.bigmodel.cn/api/paas/v4/"
        self.zhipu_api_key = "xxx"#需替换为自己的api

    SQLALCHEMY_DATABASE_URI = 'sqlite:///users.db'
    SQLALCHEMY_TRACK_MODIFICATIONS = False

# 其他配置
EMBEDDING = 'embedding'
# 本地minio登录IP地址和账号密码
minio_address = "xxx"
minio_admin = "xxx"
minio_password = "xxxxx"
bucket = Bucket(minio_address=minio_address,
                minio_admin=minio_admin,
                minio_password=minio_password)
