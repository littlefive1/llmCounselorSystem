# 使用已有的SQLAlchemy实例
from datetime import datetime

from flask_sqlalchemy import SQLAlchemy


db = SQLAlchemy()


# 定义用户模型
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password = db.Column(db.String(120), nullable=False)
    role = db.Column(db.String(20), nullable=False)
    last_login = db.Column(db.DateTime)  # 新增字段记录最后登录时间

    def __repr__(self):
        return f'<User {self.username}>'


# 消息发布
class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    content = db.Column(db.Text, nullable=False)
    published_at = db.Column(db.DateTime, default=db.func.current_timestamp())

    def __repr__(self):
        return f"<Message {self.title}>"

# 聊天历史记录
class ChatMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50))  # 添加用户名
    question = db.Column(db.Text)         # 添加问题字段
    answer = db.Column(db.Text)           # 添加回答字段
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)  # 添加时间戳
    is_medical = db.Column(db.Boolean, default=False)  # 区分普通聊天和医药助手

# 医药小助手历史记录
class MedicalMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50))
    question = db.Column(db.Text)
    answer = db.Column(db.Text)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    is_medical = db.Column(db.Boolean, default=True)

# 爬虫内容数据库
class CrawledMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    url = db.Column(db.String(255))
    content = db.Column(db.Text)


# 私信答疑
class PrivateMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_name = db.Column(db.String(80), nullable=False)
    question = db.Column(db.Text, nullable=False)
    answer = db.Column(db.Text)
    is_processed = db.Column(db.Boolean, default=False)


# 学生个人信息


# 自己的问题表
class QuestionsMyself(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    question = db.Column(db.Text, nullable=False)


# 他人的问题表
class QuestionsOthers(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    question = db.Column(db.Text, nullable=False)


# 事物的问题表
class QuestionsThings(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    question = db.Column(db.Text, nullable=False)


class UserAnswer(db.Model):
    __tablename__ = 'user_answers'
    id = db.Column(db.Integer, primary_key=True)
    question = db.Column(db.Text, nullable=False)
    answers = db.Column(db.Text)


# 指令

class Instruction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    admin_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    instruction_text = db.Column(db.Text)
    instruction_type = db.Column(db.String(20))
    status = db.Column(db.String(20), default='pending')
    result = db.Column(db.Text)
    received_students = db.Column(db.String(255), default='')
    published_at = db.Column(db.DateTime, default=datetime.utcnow)  # 新增字段记录发布时间

    def has_received(self, student_id):
        # 检查 received_students 是否为 None
        if self.received_students is None:
            student_ids = []
        else:
            student_ids = self.received_students.split(',')
        return str(student_id) in student_ids

    def mark_received(self, student_id):
        if not self.has_received(student_id):
            if self.received_students:
                self.received_students += f',{student_id}'
            else:
                self.received_students = str(student_id)



# models.py
class StudentReply(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    instruction_id = db.Column(db.Integer, db.ForeignKey('instruction.id'))
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    reply_text = db.Column(db.Text)
    instruction_text = db.Column(db.Text)
    file_path = db.Column(db.String(255))  # 格式改为: documents/studentID_instructionID_filename
    is_read = db.Column(db.Boolean, default=False)
