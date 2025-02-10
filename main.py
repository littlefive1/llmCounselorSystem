# 新建文件夹/main.py
from web import app
from embedding import Embedding
from base import EMBEDDING
from embedding.llm.openapi import ZhipuAPI
from base import Config
from flask import request, jsonify

if __name__ == '__main__':
    # 配置相关服务
    config = Config()
    app.config[EMBEDDING] = Embedding()
    app.config['ZhipuAPI'] = ZhipuAPI(config)

    # 添加聊天路由
    @app.route('/chat', methods=['POST'])
    def chat():
        data = request.get_json()
        query = data.get('query')
        context = data.get('context')

        zhipu_api = app.config['ZhipuAPI']
        answer = zhipu_api.ask(query, context)

        return jsonify({'answer': answer})

    # 运行flask
    app.run(host='0.0.0.0', port=7001)