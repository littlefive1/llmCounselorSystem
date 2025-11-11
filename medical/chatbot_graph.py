from base import config
from embedding.llm.base import BaseLLM
from medical.question_classifier import *
from medical.question_parser import *
from medical.answer_search import *
import requests


#医药小助手
class ChatBotGraph(BaseLLM):
    def __init__(self,config:'Config'):
        self.classifier = QuestionClassifier()
        self.parser = QuestionPaser()
        self.searcher = AnswerSearcher()
        self.__config = config
        self.api_base = self.__config.zhipu_api_base.rstrip("/")  # 确保结尾没有 "/"
        self.api_key = self.__config.zhipu_api_key  # 从 Config 读取 API Key
        self.__context = []

    def chat_main(self, sent):
        #问题分类
        res_classify = self.classifier.classify(sent)
        if not res_classify:
            return self.enhance_with_gpt(sent,None)
        #问题解析
        res_sql = self.parser.parser_main(res_classify)
        #知识图谱查询
        final_answers = self.searcher.search_main(res_sql)
        # if not final_answers:
        #     return "很遗憾，暂时没有找到和您问题相关的答案呢。您可以换个问法再问问看。"
        # 将知识图谱查询结果拼接成字符串
        knowledge_info = '\n'.join(final_answers)
        # 大模型增强
        enhanced_answer = self.enhance_with_gpt(sent, knowledge_info)
        return enhanced_answer

    def enhance_with_gpt(self, question, knowledge_info):
        url = f"{self.api_base}/chat/completions"  # 智普的 chat API
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        messages = [
            {"role": "system",
             "content": "你是一名专业且亲切的医药助手，结合提供的知识信息，用通俗易懂的语言回答用户的问题。"},
            {"role": "user", "content": f"问题：{question}\n知识信息：{knowledge_info}"}
        ]
        payload = {
            "model": "glm-4",  # 使用 Zhipu 最新的 glm-4 模型
            "messages": messages
        }
        response = requests.post(url, json=payload, headers=headers)
        response_data = response.json()

        return response_data['choices'][0]['message']['content']