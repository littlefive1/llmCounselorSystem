import pandas as pd
import logging
import re

from embedding.llm.base import BaseLLM
import requests
from embedding.llm.templates import GREETING_TEMPLATE, WHO_AM_I_TEMPLATE


class HelpAgent(BaseLLM):
    def __init__(self, config: 'Config'):
        self.__config = config
        self.api_base = self.__config.zhipu_api_base.rstrip("/")  # 确保结尾没有 "/"
        self.api_key = self.__config.zhipu_api_key  # 从 Config 读取 API Key
        self.__context = []

    def embedding(self, text: str) -> list:
        """获取文本的向量表示（适配 Zhipu API）"""
        url = f"{self.api_base}/embeddings"  # 智普的 embedding API
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        payload = {"model": "embedding-2", "input": text}  # 确保使用正确的模型

        response = requests.post(url, json=payload, headers=headers)
        response_data = response.json()

        if "data" in response_data:
            return response_data["data"][0]["embedding"]
        else:
            raise Exception(f"Embedding API error: {response_data}")

    def ask(self, query: str, context: str) -> str:
        # 判断是否是打招呼或询问身份的问题
        if "你好" in query or "打招呼" in query:
            return self.polish_template(GREETING_TEMPLATE)
        elif "你是谁" in query or "怎么称呼你" in query:
            return self.polish_template(WHO_AM_I_TEMPLATE)
        else:
            url = f"{self.api_base}/chat/completions"  # 智普的 chat API
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }
            messages = [
                {
                    "role": "system",
                    "content": f'你是一个学习和生活相关的智能辅导员系统，华北电力大学博学多才的辅导员！！！你只能从下文中提取有用的内容解答用户提出的相关的问题，语气不要太生硬，要和蔼可亲，平易近人，拉近距离，积极向上。不能回答不在下文提到的内容，回答请以我是辅导员的视角回答,如果是紧急的事情回答完后建议他直接点击私信答疑去询问老师！！！！！这个一定要说！不是说联系我，是让同学去点击网页里那个私信答疑的模块去咨询真正的人工的老师！！！！\n\n{context}'
                }
            ]
            self.__context.append({"role": "user", "content": query})
            messages.extend(self.__context)
            payload = {
                "model": "glm-4",  # 使用 Zhipu 最新的 glm-4 模型
                "messages": messages
            }
            response = requests.post(url, json=payload, headers=headers)
            response_data = response.json()
            if "choices" in response_data:
                answer = response_data["choices"][0]["message"]["content"]
                self.__context.append({"role": "assistant", "content": answer})
                # 检查回答是否与 context 相关
                context_keywords = re.findall(r'\w+', context)
                for keyword in context_keywords:
                    if keyword in answer:
                        return answer
                # 回答与 context 不相关，保存问题到数据库
                # self.save_question_to_db(query)
                return "我也不清楚,我将问题反馈一下，稍后给同学解答！"
            else:
                raise Exception(f"Chat API error: {response_data}")

    # def save_question_to_db(self, question):
    #     from main import app
    #     from models import PrivateMessage, db
    #
    #     with app.app_context():
    #         new_message = PrivateMessage(question=question)
    #         db.session.add(new_message)
    #         db.session.commit()

    def clear(self):
        """清空聊天上下文"""
        self.__context = []


class PsychologicalAgent(BaseLLM):
    def __init__(self, config: 'Config'):
        self.__config = config
        self.api_base = self.__config.zhipu_api_base.rstrip("/")  # 确保结尾没有 "/"
        self.api_key = self.__config.zhipu_api_key  # 从 Config 读取 API Key
        self.__context = []

    def embedding(self, text: str) -> list:
        """获取文本的向量表示（适配 Zhipu API）"""
        url = f"{self.api_base}/embeddings"  # 智普的 embedding API
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        payload = {"model": "embedding-2", "input": text}  # 确保使用正确的模型

        response = requests.post(url, json=payload, headers=headers)
        response_data = response.json()

        if "data" in response_data:
            return response_data["data"][0]["embedding"]
        else:
            raise Exception(f"Embedding API error: {response_data}")

    def ask(self, query: str, context: str) -> str:
        logging.info(f"Query: {query}, Context: {context}")
        """调用 Zhipu API 进行问答"""
        # 判断是否是打招呼或询问身份的问题
        if "你好" in query or "打招呼" in query:
            return self.polish_template(GREETING_TEMPLATE)
        elif "你是谁" in query or "怎么称呼你" in query:
            return self.polish_template(WHO_AM_I_TEMPLATE)
        else:
            url = f"{self.api_base}/chat/completions"  # 智普的 chat API
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }
            messages = [
                {
                    "role": "system",
                    "content": f'你是一个心理相关的智能辅导员系统，辽宁师范大学博学多才的辅导员！！！你需要倾听学生烦恼、缓解学生压力、给予学生鼓励，你只能从下文中提取有用的内容并润色以老师给学生对话的语气来解答用户提出的心理相关的问题，语气不要太生硬，要和蔼可亲，平易近人，拉近距离，积极向上，，回答请以我是辅导员的视角回答：心理问题可以适当延伸,如果是紧急的事情回答完后建议他直接点击私信答疑去询问老师！！！！！不是说联系我，是让同学去点击网页里那个私信答疑的模块去咨询真正的人工的老师！！！！\n\n{context}'
                }
            ]
            self.__context.append({"role": "user", "content": query})
            messages.extend(self.__context)
            # 打印 messages 列表进行调试
            print("messages:", messages)
            payload = {
                "model": "glm-4",  # 使用 Zhipu 最新的 glm-4 模型

            }
            response = requests.post(url, json=payload, headers=headers)
            if response:
                response_data = response.json()
                answer = response_data.choices[0].message.content
                self.__context.append({"role": "assistant", "content": answer})
                return answer
            else:
                raise Exception(f"Chat API error: {response}")
            # return "抱歉，老师暂时不清楚这个问题，已经将问题发送到邮箱里了稍后老师再回复你哦。"


def clear(self):
    """清空聊天上下文"""
    self.__context = []
