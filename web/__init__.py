from datetime import datetime

from bs4 import BeautifulSoup
import requests
from flask import Flask, request, Response, render_template, session, jsonify
import json
from embedding import Embedding
from base import EMBEDDING, config, Config

import chardet
from flask import request

from models import Message, db, CrawledMessage, Instruction

# 初始化flaskAPP
app = Flask(__name__, template_folder='web/templates')


def init_route(app):
    # 注册路由
    @app.route('/register', methods=['POST'])
    def register():
        data = request.get_json()  # 获取 JSON 数据
        role = data.get('role')
        username = data.get('username')
        password = data.get('password')
        from models import User
        # 检查用户名是否已存在
        existing_user = User.query.filter_by(username=username).first()
        if existing_user:
            return jsonify({"success": False, "message": "用户名已存在"})

        # 创建新用户
        new_user = User(username=username, password=password, role=role)
        db.session.add(new_user)
        db.session.commit()

        return jsonify({"success": True, "message": "注册成功"})

    # 学生页面
    @app.route('/student.html')
    def student_page():
        username = session.get('username', '未知用户')  # 从会话中获取用户名
        return render_template('student.html', username=username)

    # 管理员页面
    @app.route('/admin.html')
    def admin_page():
        return render_template('admin.html')

    # 管理员端：添加消息
    @app.route('/admin/push_message', methods=['POST'])
    def push_message():
        data = request.get_json()
        title = data.get('title')
        content = data.get('content')
        if title and content:
            new_message = Message(title=title, content=content)
            db.session.add(new_message)
            db.session.commit()
            return jsonify({'success': True, 'message': '消息推送成功'})
        else:
            return jsonify({'success': False, 'message': '标题和内容不能为空'}), 400

    # 管理员端：获取消息列表
    @app.route('/admin/messages', methods=['GET'])
    def get_admin_messages():
        messages = Message.query.all()
        message_list = []
        for message in messages:
            message_list.append({
                'id': message.id,
                'title': message.title,
                'content': message.content,
                'published_at': message.published_at.strftime('%Y-%m-%d %H:%M:%S')
            })
        return jsonify({'messages': message_list})

    # 管理员端：修改消息
    @app.route('/admin/update_message/<int:message_id>', methods=['PUT'])
    def update_message(message_id):
        data = request.get_json()
        title = data.get('title')
        content = data.get('content')
        message = Message.query.get(message_id)
        if message:
            if title:
                message.title = title
            if content:
                message.content = content
            message.published_at = datetime.datetime.now()
            db.session.commit()
            return jsonify({'success': True, 'message': '消息更新成功'})
        else:
            return jsonify({'success': False, 'message': '消息不存在'}), 404

    # 管理员端：删除消息
    @app.route('/admin/delete_message/<int:message_id>', methods=['DELETE'])
    def delete_message(message_id):
        message = Message.query.get(message_id)
        if message:
            db.session.delete(message)
            db.session.commit()
            return jsonify({'success': True, 'message': '消息删除成功'})
        else:
            return jsonify({'success': False, 'message': '消息不存在'}), 404

    # 学生端：获取消息列表
    @app.route('/student/messages', methods=['GET'])
    def get_student_messages():
        messages = Message.query.all()
        message_list = []
        for message in messages:
            message_list.append({
                'id': message.id,
                'title': message.title,
                'content': message.content,
                'published_at': message.published_at.strftime('%Y-%m-%d %H:%M:%S')
            })
        return jsonify({'messages': message_list})

    # 返回JSON字符串
    def return_json(data):
        return Response(json.dumps(data, ensure_ascii=False), mimetype='application/json')

    # 网页爬取
    @app.route('/content/web', methods=['POST'])
    def content_web():
        try:
            data = request.get_json()
            # 获取网页内容
            response = requests.get(data['url'])

            # 检测网页的编码
            detected_encoding = chardet.detect(response.content)['encoding']

            # 设置响应的编码
            response.encoding = detected_encoding

            # 创建 BeautifulSoup 对象
            content = BeautifulSoup(response.text, 'html.parser')

            # 如果指定了 id，则提取对应 id 的内容
            if data.get("id"):
                content = content.find(id=data['id'])

            # 提取文本内容
            text_content = content.get_text() if content else ""
            url = data.get('url')
            content = data.get('content')
            # 保存到数据库
            new_message = CrawledMessage(url=url, content=content)
            db.session.add(new_message)
            db.session.commit()

            # 返回 JSON 类型字符串
            return return_json({"content": text_content})
        except Exception as e:
            # 打印错误信息
            print(f"Error in content_web: {e}")
            # 返回错误信息给前端
            return return_json({"error": str(e)}), 500

    # 添加文本
    @app.route('/content/text', methods=['POST'])
    def content_text():
        embedding: Embedding = app.config[EMBEDDING]
        data = request.get_json()
        embedding.add_text(data["content"], data["url"])
        content = data.get('content')
        # 保存到数据库
        new_message = CrawledMessage(content=content)
        db.session.add(new_message)
        db.session.commit()
        # 返回json类型字符串
        return return_json(data)

    # 查询数据
    @app.route('/db/query', methods=['GET'])
    def db_query():
        embedding: Embedding = app.config[EMBEDDING]
        query = request.args.get('query')
        try:
            size = int(str(request.args.get('size')))
        except (ValueError, TypeError):
            size = 1
        if query is None or query == "":
            return return_json({
                "msg": "请输入query"
            })
        # 返回json类型字符串
        return return_json(embedding.query_text(query, size))

    # 查询数据
    @app.route('/db/get', methods=['GET'])
    def db_get():
        embedding: Embedding = app.config[EMBEDDING]
        try:
            no = int(str(request.args.get('page')))
            size = int(str(request.args.get('limit')))
        except (ValueError, TypeError):
            no = 1
            size = 20
        data = embedding.get_data(no, size)
        data["code"] = 0
        # 返回json类型字符串
        return return_json(data)

    # 查询数据
    @app.route('/db/delete', methods=['GET'])
    def db_delete():
        embedding: Embedding = app.config[EMBEDDING]
        embedding.delete_data(str(request.args.get('id')))
        # 返回json类型字符串
        return return_json({})

    # 询问问题
    @app.route('/chat/ask', methods=['POST'])
    def ask_question():
        embedding: Embedding = app.config[EMBEDDING]
        data = request.get_json()
        # 返回json类型字符串
        return return_json({
            "answer": embedding.ask_question(data["question"])
        })

    return app
