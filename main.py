import os
from datetime import datetime, timedelta

# # 打补丁，让标准库具备异步能力
# eventlet.monkey_patch()
# 排除 ssl 模块进行打补丁
import eventlet
from werkzeug.utils import secure_filename

eventlet.monkey_patch(all=True)  # 通常建议使用 all=True 来打全量补丁
# eventlet.monkey_patch(all=False, socket=True, select=True, time=True, thread=True, os=True)
import random
import requests
from flask import Flask, request, jsonify, session, render_template
from medical.chatbot_graph import ChatBotGraph
from embedding import Embedding
from base import EMBEDDING
from embedding.llm.openapi import ZhipuAPI
from base import Config

from models import db, ChatMessage, MedicalMessage, CrawledMessage, PrivateMessage, QuestionsMyself, \
    QuestionsOthers, QuestionsThings, Instruction, StudentReply
from web import init_route
from flask_socketio import SocketIO
from minio import Minio
from minio.error import S3Error

app = Flask(__name__, template_folder='web/templates', static_folder='web/static')
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///app.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.secret_key = 'your_secret_key'  # 添加一个密钥用于会话管理
socketio = SocketIO(app)

# 存储大模型生成的代码
generated_code = None

if __name__ == '__main__':
    # 配置相关服务
    config = Config()
    app.config[EMBEDDING] = Embedding()
    app.config['ZhipuAPI'] = ZhipuAPI(config)
    # app.config['StudentInfoAgent'] = StudentInfoAgent(config)  # 初始化新的智能体
    app.config['current_agent'] = app.config['ZhipuAPI']  # 默认智能体
    chatbot = ChatBotGraph(config)

    # 存储已登录学生信息
    app.config['logged_students'] = {}

    # 初始化 SQLAlchemy 实例并传入 app
    db.init_app(app)

    with app.app_context():
        db.create_all()

    init_route(app)


    # 登录页面
    @app.route('/')
    def index():
        return render_template('login.html')


    # 登录路由

    @app.route('/login', methods=['GET', 'POST'])
    def login():
        from models import User
        if request.method == 'GET':
            return render_template('login.html')
        elif request.method == 'POST':
            data = request.get_json()  # 获取 JSON 数据
            role = data.get('role')
            username = data.get('username')
            password = data.get('password')

            user = User.query.filter_by(username=username, password=password, role=role).first()
            print(user)
            if user:
                if role == 'student':
                    session['username'] = username  # 将用户名存储到会话中
                    session['user_id'] = user.id  # 将用户 ID 存储到会话中

                    # 更新最后登录时间
                    user.last_login = datetime.utcnow()
                    db.session.commit()

                    # 查询在最后一次登录之后发布的指令
                    new_instructions = Instruction.query.filter(Instruction.published_at < user.last_login).all()
                    for instruction in new_instructions:
                        instruction_type = instruction.instruction_type
                        instruction_text = instruction.instruction_text

                        # 这里可以根据指令类型简单处理一下显示格式
                        if instruction_type == '投票':
                            content = f"🎫投票通知来啦！\n{instruction_text}"
                        elif instruction_type in ['收集信息', '问卷调查']:
                            content = f"📋{instruction_type}通知：\n{instruction_text}"
                        elif instruction_type == '提交文档':
                            content = f"📄提交文档通知：\n{instruction_text}"
                        else:
                            content = f"📢通知：\n{instruction_text}"

                        # 发送指令给学生
                        socketio.emit('admin_message', {'message': content, 'instruction_id': instruction.id,
                                                        'instruction_type': instruction_type},
                                      room=f'student_{user.id}')

                    return jsonify({"success": True, "message": "学生登录成功"})
                elif role == 'admin':
                    return jsonify({"success": True, "message": "管理员登录成功"})
            else:
                return jsonify({"success": False, "message": "用户名或密码错误"})


    # 处理医药小助手聊天问题路由
    @app.route('/handle_medical_question', methods=['POST'])
    def handle_medical_question():
        data = request.get_json()
        question = data.get('question')
        username = data.get('username')

        if question and username:
            try:
                app.logger.info(f"收到医疗问题: {question}")
                # 添加详细日志
                try:
                    answer = chatbot.chat_main(question)
                    app.logger.info(f"医疗问题回答成功: {answer[:50]}...")
                except Exception as e:
                    import traceback
                    app.logger.error(f"调用chatbot.chat_main时出错: {str(e)}")
                    app.logger.error(traceback.format_exc())  # 打印完整堆栈跟踪
                    return jsonify({'answer': '调用医疗助手API失败，请稍后再试'}), 500

                # 保存单条医疗记录
                new_message = MedicalMessage(
                    username=username,
                    question=question,
                    answer=answer,
                    is_medical=True
                )
                db.session.add(new_message)
                try:
                    db.session.commit()
                    app.logger.info(f"成功保存医疗记录: {question[:20]}...")
                except Exception as e:
                    db.session.rollback()
                    app.logger.error(f"保存医疗记录失败: {str(e)}")
                    return jsonify({'answer': '保存医疗记录失败，请稍后再试'}), 500

                return jsonify({'answer': answer})
            except Exception as e:
                app.logger.error(f"处理医疗问题时出错: {str(e)}")
                return jsonify({'answer': '处理医疗问题时出错，请稍后再试'}), 500
        else:
            return jsonify({'answer': '请输入有效的问题'}), 400


    # 处理普通聊天问题路由
    @app.route('/handle_chat_question', methods=['POST'])
    def handle_chat_question():
        data = request.get_json()
        query = data.get('query')
        context = data.get('context')
        username = data.get('username')
        if query:
            try:
                zhipu_api = app.config.get('current_agent', app.config['ZhipuAPI'])
                # 获取爬虫内容
                crawled_messages = CrawledMessage.query.all()
                crawled_content = ' '.join([message.content for message in crawled_messages])
                # 将爬虫内容添加到上下文
                if context:
                    context = f"{context}\n{crawled_content}"
                else:
                    context = crawled_content

                answer = zhipu_api.ask(query, context)
                # 保存单条聊天记录
                new_message = ChatMessage(
                    username=username,
                    question=query,
                    answer=answer,
                    is_medical=False
                )
                db.session.add(new_message)
                db.session.commit()
                if answer == "抱歉同学！这个问题作为辅导员小助手我不太清楚,我将问题反馈一下，稍后给同学解答！":
                    # 大模型回答不相关，将问题发送到管理员端的私信答疑界面
                    new_question = PrivateMessage(student_name=username, question=query, answer=None, is_processed=0)
                    db.session.add(new_question)
                    db.session.commit()
                return jsonify({'answer': answer, 'need_transfer': False})
            except Exception as e:
                app.logger.error(f"处理聊天问题时出错: {str(e)}")
                return jsonify({'answer': '处理聊天问题时出错，请稍后再试', 'need_transfer': False}), 500
        else:
            return jsonify({'answer': '请输入有效的问题', 'need_transfer': False}), 400


    # 获取所有私信答疑信息（管理员端）
    @app.route('/get_private_messages', methods=['GET'])
    def get_private_messages():
        try:
            messages = PrivateMessage.query.all()
            message_list = []
            for message in messages:
                message_dict = {
                    'id': message.id,
                    'student_name': message.student_name,
                    'question': message.question,
                    'answer': message.answer,
                    'is_processed': message.is_processed
                }
                message_list.append(message_dict)
            return jsonify({'messages': message_list})
        except Exception as e:
            app.logger.error(f"获取私信答疑信息时出错: {str(e)}")
            return jsonify({'error': '获取私信答疑信息时出错，请稍后再试'}), 500


    # 回复私信（管理员端）

    @app.route('/reply_private_message', methods=['POST'])
    def reply_private_message():
        try:
            data = request.get_json()
            message_id = data.get('id')
            answer = data.get('answer')
            if message_id and answer:
                with app.app_context():
                    session = db.session
                    message = session.get(PrivateMessage, message_id)
                    if message:
                        message.answer = answer
                        message.is_processed = True
                        db.session.commit()
                        return jsonify({'success': True})
                    else:
                        return jsonify({'success': False, 'error': '未找到对应的私信'}), 404
            else:
                return jsonify({'success': False, 'error': '参数缺失'}), 400
        except Exception as e:
            app.logger.error(f"回复私信时出错: {str(e)}")
            return jsonify({'success': False, 'error': '回复私信时出错，请稍后再试'}), 500


    # 获取学生的私信答疑信息（学生端）
    @app.route('/get_student_private_messages', methods=['GET'])
    def get_student_private_messages():
        try:
            username = request.args.get('username')
            app.logger.info(f"尝试获取学生 {username} 的私信答疑信息")
            if username:
                messages = PrivateMessage.query.filter_by(student_name=username).all()
                message_list = []
                for message in messages:
                    message_dict = {
                        'question': message.question,
                        'answer': message.answer
                    }
                    message_list.append(message_dict)
                app.logger.info(f"成功获取学生 {username} 的私信答疑信息: {message_list}")
                return jsonify({'messages': message_list})
            else:
                app.logger.warning("缺少用户名参数")
                return jsonify({'error': '缺少用户名参数'}), 400
        except Exception as e:
            app.logger.error(f"获取学生私信答疑信息时出错: {str(e)}")
            return jsonify({'error': '获取学生私信答疑信息时出错，请稍后再试'}), 500


    @app.route('/send_private_message', methods=['POST'])
    def send_private_message():
        try:
            data = request.get_json()
            student_name = data.get('student_name')
            question = data.get('question')
            if student_name and question:
                new_question = PrivateMessage(student_name=student_name, question=question, answer=None,
                                              is_processed=False)
                db.session.add(new_question)
                db.session.commit()
                return jsonify({'success': True})
            else:
                return jsonify({'success': False, 'error': '参数缺失'}), 400
        except Exception as e:
            app.logger.error(f"发送私信时出错: {str(e)}")
            return jsonify({'success': False, 'error': '发送私信时出错，请稍后再试'}), 500


    # 获取历史记录
    @app.route('/get_chat_history', methods=['GET'])
    def get_chat_history():
        is_medical_str = request.args.get('is_medical', 'false')
        is_medical = is_medical_str.lower() == 'true'
        username = session.get('username')

        if not username:
            return jsonify({'history': []})

        try:
            if is_medical:
                messages = MedicalMessage.query.filter_by(username=username).order_by(
                    MedicalMessage.timestamp.desc()).all()
            else:
                messages = ChatMessage.query.filter_by(username=username).order_by(ChatMessage.timestamp.desc()).all()

            history = []
            for message in messages:
                history.append({
                    'question': message.question,
                    'answer': message.answer,
                    'timestamp': message.timestamp.strftime('%Y-%m-%d %H:%M:%S') if message.timestamp else '未知时间'
                })

            return jsonify({'history': history})
        except Exception as e:
            app.logger.error(f"获取聊天历史时出错: {str(e)}")
            return jsonify({'history': []})


    # 在main.py中添加保存历史记录的接口
    @app.route('/save_chat_history', methods=['POST'])
    def save_chat_history():
        data = request.get_json()
        question = data.get('question')
        answer = data.get('answer')
        is_medical = data.get('is_medical', False)
        username = data.get('username')

        if question and answer and username:
            try:
                if is_medical:
                    message = MedicalMessage(
                        username=username,
                        question=question,
                        answer=answer,
                        timestamp=datetime.now()
                    )
                else:
                    message = ChatMessage(
                        username=username,
                        question=question,
                        answer=answer,
                        timestamp=datetime.now()
                    )

                db.session.add(message)
                db.session.commit()
                return jsonify({'success': True})
            except Exception as e:
                app.logger.error(f"保存聊天历史时出错: {str(e)}")
                return jsonify({'success': False}), 500
        else:
            return jsonify({'success': False, 'message': '缺少必要参数'}), 400


    # 修改清除上下文的逻辑，使其不删除历史记录
    @app.route('/chat/clear', methods=['POST'])
    def clear_chat_context():
        data = request.get_json()
        is_medical = data.get('is_medical', False)
        if is_medical:
            session['medical_conversation'] = []
            # 移除删除历史记录的代码
            # MedicalMessage.query.delete()
        else:
            session['chat_conversation'] = []
            # 移除删除历史记录的代码
            # ChatMessage.query.delete()
        db.session.commit()
        return jsonify({'status': 'success'})


    # 路由：获取随机问题
    @app.route('/get_questions/<table_name>', methods=['GET'])
    def get_questions(table_name):
        table_map = {
            'myself': QuestionsMyself,
            'others': QuestionsOthers,
            'things': QuestionsThings
        }
        table = table_map.get(table_name)
        if not table:
            return jsonify({'error': 'Invalid table name'}), 400

        all_questions = table.query.all()
        random_questions = random.sample(all_questions, 5)
        question_list = [{'id': q.id, 'question': q.question} for q in random_questions]
        return jsonify({'questions': question_list})


    # 路由：处理用户回答并获取个性化建议
    @app.route('/get_personalized_suggestion', methods=['POST'])
    def get_personalized_suggestion():
        try:
            data = request.get_json()
            if data is None:
                return jsonify({'error': 'Invalid JSON data'}), 400
            questions = data.get('questions')
            answers = data.get('answers')

            if not questions or not answers:
                return jsonify({'error': 'Questions or answers are missing'}), 400

            # 构造喂给大模型的输入
            input_text = ""
            for q, a in zip(questions, answers):
                input_text += f"问题: {q}\n回答: {a}\n"
            print(input_text)

            # 调用智普 AI 大模型
            config = Config()
            headers = {
                "Authorization": f"Bearer {config.zhipu_api_key}",
                "Content-Type": "application/json"
            }
            messages = [
                {
                    "role": "user",
                    "content": f"你是一个专业的心理咨询师，请根据我回答的以下问题，分析我的性格、或者解答我的疑惑给出个性化的建议，用 '建议：' 开头。回答时要亲切友好，像朋友一样给建议，分析内心，说得多一点，可以适当延伸，段落分明\n{input_text}"
                }
            ]
            payload = {
                "prompt": input_text,
                "model": "glm-4",
                "messages": messages
                # 其他参数根据智普 AI 文档进行调整
            }
            url = "https://open.bigmodel.cn/api/paas/v4/chat/completions"  # 智普的 chat API
            response = requests.post(url, headers=headers, json=payload)
            if response.status_code == 200:
                result = response.json()
                print("原始返回数据:", result)  # 打印原始返回数据，查看格式
                # 解析大模型的输出，提取个性化建议
                choices = result.get('choices', [])
                if choices:
                    message = choices[0].get('message', {})
                    content = message.get('content', '')
                    # 假设 content 格式为：建议：xxx
                    if content.startswith('建议：'):
                        personalized_suggestion = content[3:]
                    else:
                        personalized_suggestion = ''
                else:
                    personalized_suggestion = ''

                return jsonify({
                    'suggestion': personalized_suggestion
                })
            else:
                # 记录智普 AI 调用失败的详细信息
                print(f"Failed to call Zhipu AI: {response.text}")
                return jsonify({'error': 'Failed to get personalized suggestion'}), 500
        except Exception as e:
            # 记录后端处理过程中的异常信息
            import traceback
            traceback.print_exc()
            return jsonify({'error': str(e)}), 500


    # 学业规划指导功能
    @app.route('/study_plan_guide', methods=['POST'])
    def study_plan_guide():
        data = request.get_json()
        grade = data.get('grade')
        mbti = data.get('mbti')
        xingzuo = data.get('xingzuo')
        major = data.get('major')
        interests = data.get('interests')
        headers = {
            "Authorization": f"Bearer {config.zhipu_api_key}",
            "Content-Type": "application/json"
        }
        messages = [
            {
                "role": "user",
                "content": f'你是一个学业规划师，请为一名{grade}的{major}专业学生，根据其兴趣{interests}和星座{xingzuo}和mbti人格{mbti}制定一份详细的学业规划。要结合专业具体情况和发展前景以及星座mbti具体的人格特点综合分析，回答时亲切友好不要太生硬！！！！\n'
                           f'要条理清晰，语言准确亲切，表达关怀和鼓舞，说的有条理一些，'
            }
        ]
        payload = {

            "messages": messages,
            "model": "glm-4"

        }
        response = requests.post(f"{config.zhipu_api_base}/chat/completions", headers=headers, json=payload)
        if response.status_code == 200:
            result = response.json()
            print(result)
            plan = result.get('choices', [{}])[0].get('message', {}).get('content', '')
            # 将换行符 \n 替换为 <br> 标签
            plan = plan.replace('\n', '<br>')
            return jsonify({'plan': plan})
        else:
            return jsonify({'error': '请求失败'}), response.status_code


    # 心理疏导功能
    @app.route('/psychological_counseling', methods=['POST'])
    def psychological_counseling():
        data = request.get_json()
        problem = data.get('problem')

        headers = {
            "Authorization": f"Bearer {config.zhipu_api_key}",
            "Content-Type": "application/json"
        }
        messages = [
            {
                "role": "user",
                "content": f'你是一个心理咨询师，一名学生遇到了{problem}的心理问题或困扰，请提供心理疏导建议。要亲切表达出自己的理解，积极引导对方向上，深入分析内心~像朋友一样亲切友好！！！'
            }
        ]
        payload = {

            "messages": messages,
            "model": "glm-4"

        }
        response = requests.post(f"{config.zhipu_api_base}/chat/completions", headers=headers, json=payload)
        if response.status_code == 200:
            result = response.json()
            advice = result.get('choices', [{}])[0].get('message', {}).get('content', '')
            advice = advice.replace('\n', '<br>')
            return jsonify({'advice': advice})
        else:
            return jsonify({'error': 'Failed to provide psychological counseling'}), 500


    # 调用大模型的函数~~~输入prompt即可
    def call_glm4(prompt):
        url = "https://open.bigmodel.cn/api/paas/v4/chat/completions"  # 智普的 chat API
        headers = {
            "Authorization": f"Bearer {config.zhipu_api_key}",
            "Content-Type": "application/json"
        }
        messages = [
            {
                "role": "user",
                "content": prompt
            }
        ]
        payload = {

            "messages": messages,
            "model": "glm-4"

        }
        response = requests.post(url, headers=headers, json=payload)
        return response.json()["choices"][0]["text"].strip()


    # 发送指令
    @app.route('/admin/send_instruction', methods=['POST'])
    def send_instruction():
        data = request.get_json()
        instruction = data.get('instruction')
        instruction_type = data.get('instruction_type')

        if not instruction:
            return jsonify({'error': '指令不能为空'}), 400

        # 创建新的指令记录
        new_instruction = Instruction(admin_id=session.get('admin_id'), instruction_text=instruction,
                                      instruction_type=instruction_type)
        db.session.add(new_instruction)
        db.session.commit()

        try:
            headers = {
                "Authorization": f"Bearer {config.zhipu_api_key}",
                "Content-Type": "application/json"
            }

            if instruction_type == '投票':
                prompt = f'你是一个友好的班长，请将管理员的投票通知：{instruction}和类型{instruction_type} 整理成在学生端小窗口显示的格式,。投票格式要求：问题\n选项1\n选项2\n... ，并包含表情符号，保持口语化。不要有任何说明，只按照这个格式返回我要求的东西！'
            elif instruction_type in ['收集信息', '问卷调查']:
                prompt = f'你是一个友好的班长，请将管理员的通知：{instruction}和类型{instruction_type} 整理成适合在学生端小窗口显示的格式,如果是收集信息或调查问卷，请追问管理员具体要求，并整理成相应格式。内容要求包含表情符号，保持口语化。不要有任何说明，只按照这个格式返回我要求的东西！'
            elif instruction_type == '提交文档':
                prompt = f'你是一个友好的班长，请将管理员的通知：{instruction}和类型{instruction_type} 整理成适合在学生端小窗口显示的格式,明确说明需要提交的文档类型，要求包含表情符号，保持口语化。不要有任何说明，只按照这个格式返回我要求的东西！'
            elif instruction_type == '下载文件':
                prompt = f'你是一个友好的班长，请将管理员的通知：{instruction}和类型{instruction_type} 整理成适合在学生端小窗口显示的格式,明确说明需要下载的文件名称。要求包含表情符号，保持口语化。不要有任何说明，只按照这个格式返回我要求的东西！'
            else:
                prompt = f'你是一个友好的班长,请将管理员的通知：{instruction} 正确转达给同学们，包含表情符号，保持口语化。不要有任何说明，只按照这个格式返回我要求的东西！'

            messages = [
                {
                    "role": "user",
                    "content": prompt
                }
            ]
            payload = {
                "messages": messages,
                "model": "glm-4"
            }

            # 打印请求信息，便于调试
            app.logger.info(f"调用智普AI API: {config.zhipu_api_base}/chat/completions")
            app.logger.info(f"请求头: {headers}")
            app.logger.info(f"请求体: {payload}")

            response = requests.post(f"{config.zhipu_api_base}/chat/completions", headers=headers, json=payload)

            # 打印响应状态码和内容
            app.logger.info(f"响应状态码: {response.status_code}")
            app.logger.info(f"响应内容: {response.text}")

            if response.status_code == 200:
                result = response.json()
                content = result.get('choices', [{}])[0].get('message', {}).get('content', '')

                # 使用 WebSocket 发送消息给学生
                socketio.emit('admin_message', {
                    'message': content,
                    'instruction_id': new_instruction.id,
                    'instruction_type': instruction_type,
                }, room='students')  # 确认房间名正确
                return jsonify({'result': "好的！已经将您的指令发给学生啦~稍后您将会看到结果"})
            else:
                # 记录详细的错误信息
                app.logger.error(f"调用智普AI失败: {response.status_code}, {response.text}")
                return jsonify({'error': f'Failed to process instruction: {response.status_code}'}), 500

        except Exception as e:
            # 捕获并记录所有异常
            import traceback
            app.logger.error(f"处理指令时发生异常: {str(e)}")
            app.logger.error(traceback.format_exc())
            return jsonify({'error': f'处理指令时发生异常: {str(e)}'}), 500


    # 获取所有指令
    @app.route('/admin/get_all_instructions', methods=['GET'])
    def get_all_instructions():
        from models import Instruction
        instructions = Instruction.query.all()
        instruction_list = []
        for instruction in instructions:
            instruction_dict = {
                'id': instruction.id,
                'instruction_text': instruction.instruction_text
            }
            instruction_list.append(instruction_dict)
        return jsonify({'instructions': instruction_list})


    # 已读指令
    @app.route('/student/mark_instruction_read', methods=['POST'])
    def mark_instruction_read():
        data = request.get_json()
        instruction_id = data.get('instruction_id')
        student_id = session.get('user_id')

        if not student_id:
            return jsonify({"success": False, "message": "未获取到学生 ID"}), 400

        # instruction = Instruction.query.get(instruction_id)
        instruction = db.session.get(Instruction, instruction_id)
        if instruction:
            instruction.mark_received(student_id)
            db.session.commit()
            return jsonify({"success": True, "message": "指令已标记为已读"})
        else:
            return jsonify({"success": False, "message": "未找到该指令的记录"})


    # 学生回复
    @app.route('/student/receive_instruction_reply', methods=['POST'])
    def receive_instruction_reply():
        data = request.get_json()
        instruction_id = data.get('instruction_id')
        reply_text = data.get('reply_text')
        # 从会话中获取学生用户名，需要确保在登录时将用户名存储到会话中
        username = session.get('username')

        if instruction_id and reply_text and username:
            try:
                # 从数据库中获取学生用户
                from models import User, Instruction, StudentReply
                student = User.query.filter_by(username=username).first()
                if not student:
                    return jsonify({'success': False, 'message': '未找到对应的学生用户'}), 404

                # 检查指令是否存在
                instruction = db.session.get(Instruction, instruction_id)
                if not instruction:
                    return jsonify({'success': False, 'message': '未找到对应的指令'}), 404

                # 创建新的学生回复记录
                new_reply = StudentReply(
                    instruction_id=instruction_id,
                    student_id=student.id,
                    reply_text=reply_text
                )
                db.session.add(new_reply)
                db.session.commit()

                return jsonify({'success': True, 'result': "好的~感谢同学的配合~"})
            except Exception as e:
                app.logger.error(f"存储学生回复时出错: {str(e)}")
                return jsonify({'success': False, 'message': '存储学生回复时出错，请稍后再试'}), 500
        else:
            return jsonify({'success': False, 'message': '缺少必要参数'}), 400


    # 返回指令详情
    @app.route('/admin/get_instruction_results/<int:instruction_id>', methods=['GET'])
    def get_instruction_results(instruction_id):
        from models import Instruction, StudentReply, User
        # instruction = Instruction.query.get(instruction_id)
        instruction = db.session.get(Instruction, instruction_id)

        if not instruction:
            return jsonify({'instruction': {}, 'results': []})

        replies = StudentReply.query.filter_by(instruction_id=instruction_id).all()
        results = []
        for reply in replies:
            # 通过 student_id 获取对应的 User 对象
            # user = User.query.get(reply.student_id)
            user = db.session.get(User, reply.student_id)

            if user:
                results.append({
                    'username': user.username,  # 获取具体的用户名
                    'reply_text': reply.reply_text
                })
            else:
                results.append({
                    'username': '未知用户',
                    'reply_text': reply.reply_text
                })

        instruction_info = {
            'id': instruction.id,
            'instruction_text': instruction.instruction_text,
            'instruction_type': instruction.instruction_type
        }
        return jsonify({'instruction': instruction_info, 'results': results})


    # 分析结果
    @app.route('/admin/analyze_instruction_results/<int:instruction_id>', methods=['GET'])
    def analyze_instruction_results(instruction_id):
        from models import Instruction, StudentReply
        # 获取指定指令
        instruction = db.session.get(Instruction, instruction_id)
        if not instruction:
            return jsonify({'analysis': '未找到该指令的回复结果。'})

        # 获取该指令下的所有学生回复
        replies = StudentReply.query.filter_by(instruction_id=instruction_id).all()
        reply_texts = [reply.reply_text for reply in replies]

        # 调用大模型进行分析
        headers = {
            "Authorization": f"Bearer {config.zhipu_api_key}",
            "Content-Type": "application/json"
        }
        # 构造大模型输入，结合指令内容和学生回复
        messages = [
            {
                "role": "user",
                "content": f'你是数据分析师，要向管理员老师汇报情况，请分析指令：{instruction.instruction_text} 下的学生回复：{reply_texts}，总结结果，如果是投票直接给出最终结果，如果是其他的分析结果。'
            }
        ]
        payload = {
            "messages": messages,
            "model": "glm-4"
        }
        response = requests.post(f"{config.zhipu_api_base}/chat/completions", headers=headers, json=payload)
        result = response.json()

        if response.status_code == 200:
            analysis = result.get('choices', [{}])[0].get('message', {}).get('content', '')
            analysis = analysis.replace('\n', '<br>')
            return jsonify({'analysis': analysis})
        else:
            return jsonify({'analysis': '分析结果时出错，请稍后再试。'})


    # Minio 配置
    minio_client = Minio(
        '127.0.0.1:9000',
        access_key='root',
        secret_key='abc123456',
        secure=False
    )

    # 确保桶存在
    buckets = ['mediafiles', 'bilibili']
    for bucket in buckets:
        if not minio_client.bucket_exists(bucket):
            minio_client.make_bucket(bucket)

    from tempfile import NamedTemporaryFile


    # 学生上传文件
    @app.route('/student/upload_document', methods=['POST'])
    def upload_document():
        file = request.files.get('file')
        instruction_id = request.form.get('instruction_id')
        student_id = session.get('user_id')

        app.logger.info(f"收到文件上传请求. instruction_id: {instruction_id}, student_id: {student_id}")

        if not student_id:
            app.logger.error("未获取到学生ID")
            return jsonify({"success": False, "message": "未获取到学生 ID"}), 400

        if not file:
            app.logger.error("未提供文件")
            return jsonify({"success": False, "message": "未提供文件"}), 400

        temp_file_path = None
        try:
            # 生成安全的文件名
            secure_file = secure_filename(file.filename)
            object_name = f"{student_id}/{instruction_id}/{secure_file}"  # 使用目录结构

            # 创建临时文件
            temp_file = NamedTemporaryFile(delete=False)
            temp_file_path = temp_file.name
            file.save(temp_file.name)
            temp_file.close()  # 关闭文件句柄
            app.logger.debug(f"文件已保存到临时位置: {temp_file_path}")

            # 上传到 MinIO
            minio_client.fput_object(
                "mediafiles",  # 存储桶名称
                object_name,  # 对象名称（包含路径）
                temp_file_path  # 本地文件路径
            )
            app.logger.info(f"文件已成功上传到 MinIO: {object_name}")

            # 保存到数据库
            new_reply = StudentReply(
                instruction_id=instruction_id,
                student_id=student_id,
                reply_text="文件已上传",
                file_path=object_name  # 存储完整的对象名称
            )
            db.session.add(new_reply)
            db.session.commit()
            app.logger.info("学生回复已保存到数据库")

            # 清理临时文件
            os.remove(temp_file_path)
            app.logger.debug(f"临时文件已删除: {temp_file_path}")

            return jsonify({"success": True, "message": "文件上传成功"})

        except Exception as e:
            app.logger.error(f"文件上传过程中发生未知错误: {str(e)}")
            if temp_file_path and os.path.exists(temp_file_path):
                try:
                    os.remove(temp_file_path)
                    app.logger.debug(f"错误发生后，临时文件已删除: {temp_file_path}")
                except Exception as remove_err:
                    app.logger.error(f"删除临时文件时出错: {str(remove_err)}")
            if db.session.is_active:
                db.session.rollback()
            return jsonify({"success": False, "message": f"发生未知错误: {str(e)}"}), 500


    # 已有接口：获取学生文件列表
    from models import User


    @app.route('/admin/get_student_files', methods=['GET'])
    def get_student_files():
        try:
            files = []
            objects = minio_client.list_objects("mediafiles", recursive=True)

            for obj in objects:
                if not obj.is_dir:
                    try:
                        # 生成预签名URL（有效期10分钟）
                        download_url = minio_client.presigned_get_object(
                            "mediafiles",
                            obj.object_name,
                            expires=timedelta(minutes=10)
                        )

                        # 从对象名称解析元数据
                        parts = obj.object_name.split('/')
                        student_id = parts[0] if len(parts) > 0 else "未知"
                        instruction_id = parts[1] if len(parts) > 1 else "未知"
                        file_name = parts[-1] if len(parts) > 0 else obj.object_name

                        # 根据学生 ID 查询学生姓名
                        student = User.query.filter_by(id=student_id).first()
                        student_name = student.username if student else "未知"

                        files.append({
                            'student_name': student_name,
                            'instruction_id': instruction_id,
                            'file_name': file_name,
                            'file_path': obj.object_name,
                            'upload_time': obj.last_modified.strftime('%Y-%m-%d %H:%M:%S'),
                            'size': obj.size,
                            'download_url': download_url
                        })
                    except S3Error as e:
                        app.logger.error(f"获取文件 {obj.object_name} 下载链接失败: {str(e)}")
                        continue

            if not files:
                return jsonify({"success": True, "files": [], "message": "没有找到学生提交的文件"})

            return jsonify({"success": True, "files": files})

        except Exception as e:
            app.logger.error(f"获取学生文件列表失败: {str(e)}")
            return jsonify({"success": False, "message": f"获取学生文件列表失败: {str(e)}"}), 500


    # 已有接口：下载单个文件
    @app.route('/admin/download_file/<path:object_name>', methods=['GET'])
    def download_file(object_name):
        try:
            # 验证管理员权限
            if not session.get('is_admin'):
                return jsonify({"success": False, "message": "权限不足"}), 403

            # 生成预签名URL
            download_url = minio_client.presigned_get_object(
                "mediafiles",
                object_name,
                expires=timedelta(minutes=10)
            )

            return jsonify({
                "success": True,
                "file_path": object_name,
                "download_url": download_url
            })

        except Exception as e:
            app.logger.error(f"获取文件下载链接失败: {str(e)}")
            return jsonify({"success": False, "message": f"获取文件下载链接失败: {str(e)}"}), 500


    # 新增接口：批量下载文件
    @app.route('/admin/download_files', methods=['POST'])
    def download_files():
        try:
            # 验证管理员权限
            if not session.get('is_admin'):
                return jsonify({"success": False, "message": "权限不足"}), 403

            # 获取要下载的文件路径列表
            file_paths = request.json.get('file_paths', [])
            if not file_paths:
                return jsonify({"success": False, "message": "未提供文件路径"}), 400

            download_urls = []
            for path in file_paths:
                try:
                    download_url = minio_client.presigned_get_object(
                        "mediafiles",
                        path,
                        expires=timedelta(minutes=10)
                    )
                    download_urls.append({
                        'file_path': path,
                        'download_url': download_url
                    })
                except S3Error as e:
                    app.logger.error(f"生成文件 {path} 下载链接失败: {str(e)}")
                    continue

            if not download_urls:
                return jsonify({"success": False, "message": "没有生成任何下载链接"}), 404

            return jsonify({"success": True, "download_urls": download_urls})

        except Exception as e:
            app.logger.error(f"批量生成下载链接失败: {str(e)}")
            return jsonify({"success": False, "message": f"批量生成下载链接失败: {str(e)}"}), 500


    @socketio.on('connect')
    def handle_connect(auth=None):
        sid = request.sid
        print('Client connected:', sid)

        # 检查URL参数确定用户角色
        if 'student' in request.args:
            room = 'students'
            socketio.server.enter_room(sid, room)
            print(f"Student client {sid} joined room {room}")
        elif 'admin' in request.args:
            room = 'admins'
            socketio.server.enter_room(sid, room)
            print(f"Admin client {sid} joined room {room}")


    # 添加处理加入房间的事件
    @socketio.on('join_room')
    def handle_join_room(data):
        room = data.get('room')
        if room:
            socketio.server.enter_room(request.sid, room)
            print(f"Client {request.sid} joined room {room}")


    socketio.run(app, debug=True, use_reloader=True, host='127.0.0.1', port=7001)
