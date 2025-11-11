import requests
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from embedding.llm.templates import GREETING_TEMPLATE, WHO_AM_I_TEMPLATE  # 导入模板


class BaseLLM:
    # 把文本编码为特征向量数据
    def embedding(self, text: str) -> list:
        """
        获取文本的向量表示（需要在子类中实现具体逻辑）
        :param text: 输入的文本
        :return: 文本的向量表示
        """
        raise NotImplementedError("Subclasses should implement this method")

    # 询问ai问题并获得解答
    def ask(self, query: str, context: str) -> str:
        """
        询问AI问题并获得解答（需要在子类中实现具体逻辑）
        :param query: 用户的问题
        :param context: 上下文信息
        :return: 回答内容
        """
        # 判断是否是打招呼或询问身份的问题
        if "你好" in query or "打招呼" in query:
            return self.polish_template(GREETING_TEMPLATE)
        elif "你是谁" in query or "怎么称呼你" in query:
            return self.polish_template(WHO_AM_I_TEMPLATE)
        else:
            try:
                # 尝试调用子类的实现
                raise NotImplementedError("Subclasses should implement this method")
            except NotImplementedError:
                return "抱歉，我无法回答这个问题，已将问题反馈，会尽快处理。"

    # 清除上下文
    def clear(self):
        """
        清除上下文（需要在子类中实现具体逻辑）
        """
        raise NotImplementedError("Subclasses should implement this method")

    # 大模型润色模板
    def polish_template(self, template: str) -> str:
        """
        使用大模型对模板进行润色
        :param template: 模板内容
        :return: 润色后的内容
        """
        url = f"{self.api_base}/chat/completions"  # 智普的 chat API
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        messages = [
            {
                "role": "system",
                "content": f"请以和蔼可亲、平易近人的辅导员语气对以下内容进行润色，如果是内容是问题的话，自行判断需不需要进一步追问了解具体情况，不需要就不说话，需要就进一步追问：{template}"
            }
        ]
        payload = {
            "model": "glm-4",  # 使用 Zhipu 最新的 glm-4 模型
            "messages": messages
        }
        response = requests.post(url, json=payload, headers=headers)
        response_data = response.json()
        if "choices" in response_data:
            answer = response_data["choices"][0]["message"]["content"]
            return answer
        else:
            raise Exception(f"Chat API error: {response_data}")
