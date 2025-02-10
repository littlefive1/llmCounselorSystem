# 新建文件夹/embedding/llm/base.py
# 默认大模型
import requests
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
            raise NotImplementedError("Subclasses should implement this method")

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
                "content": f"请以和蔼可亲、平易近人的辅导员语气对以下内容进行润色：{template}"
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

# 学习辅导员
class LearningAgent(BaseLLM):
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
                    "content": f'你是一个负责学习相关的智能辅导员系统，你需要从下文中提取有用的内容并且润色后以老师给学生解答问题的语气来解答用户提出的关于学习、考试、课程、实习、就业等相关事务的问题，不要太生硬，要和蔼可亲，平易近人，如果下文中的内容没有你要的答案，可自行回答，回答请以我是辅导员的视角回答：\n\n{context}'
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
                # 根据问题内容判断是否需要追问
                follow_up_question = ""
                if self.need_follow_up(query):
                    follow_up_question = "孩子你再细说说，这样老师可以更好地了解你，帮助你。"
                    self.__context.append({"role": "assistant", "content": follow_up_question})
                return answer + ("\n" + follow_up_question if follow_up_question else "")
            else:
                raise Exception(f"Chat API error: {response_data}")

    def need_follow_up(self, query: str) -> bool:
        """判断是否需要追问"""
        # 这里可以根据具体的问题内容进行判断，例如包含某些关键词的问题需要追问
        keywords = ["怎么办", "如何", "怎么解决"]
        for keyword in keywords:
            if keyword in query:
                return True
        return False

    def clear(self):
        """清空聊天上下文"""
        self.__context = []

# 心理辅导员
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
                    "content": f'你是一个心理相关的智能辅导员系统，你需要倾听学生烦恼、缓解学生压力、给予学生鼓励，从下文中提取有用的内容并润色以老师给学生对话的语气来解答用户提出的心理相关的问题，语气不要太生硬，要和蔼可亲，平易近人，拉近距离，积极向上。如果下文中的内容没有你要的答案，可自行回答，回答请以我是辅导员的视角回答：\n\n{context}'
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
                # 根据问题内容判断是否需要追问
                follow_up_question = ""
                if self.need_follow_up(query):
                    follow_up_question = "孩子你再细说说，这样老师可以更好地了解你，帮助你。"
                    self.__context.append({"role": "assistant", "content": follow_up_question})
                return answer + ("\n" + follow_up_question if follow_up_question else "")
            else:
                raise Exception(f"Chat API error: {response_data}")

    def need_follow_up(self, query: str) -> bool:
        """判断是否需要追问"""
        # 这里可以根据具体的问题内容进行判断，例如包含某些关键词的问题需要追问
        keywords = ["怎么办", "如何", "怎么解决"]
        for keyword in keywords:
            if keyword in query:
                return True
        return False

    def clear(self):
        """清空聊天上下文"""
        self.__context = []

# 生活辅导员
class LifeAgent(BaseLLM):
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
                    "content": f'你是一个生活相关的智能辅导员系统，你需要从下文中提取有用的内容并润色以老师给学生解答的语气来解答用户提出的关于寝室、卫生、内务、生活、饮食、吃穿住行等方面的问题，语气不太要生硬，要和蔼可亲，平易近人，拉近距离，体贴关怀，如果下文中的内容没有你要的答案，可自行回答，回答请以我是辅导员的视角回答：\n\n{context}'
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
                # 根据问题内容判断是否需要追问
                follow_up_question = ""
                if self.need_follow_up(query):
                    follow_up_question = "孩子你再细说说，这样老师可以更好地了解你，帮助你。"
                    self.__context.append({"role": "assistant", "content": follow_up_question})
                return answer + ("\n" + follow_up_question if follow_up_question else "")
            else:
                raise Exception(f"Chat API error: {response_data}")

    def need_follow_up(self, query: str) -> bool:
        """判断是否需要追问"""
        # 这里可以根据具体的问题内容进行判断，例如包含某些关键词的问题需要追问
        keywords = ["怎么办", "如何", "怎么解决"]
        for keyword in keywords:
            if keyword in query:
                return True
        return False

    def clear(self):
        """清空聊天上下文"""
        self.__context = []