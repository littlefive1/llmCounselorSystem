# 新建文件夹/embedding/llm/openapi.py
from embedding.llm.base import LearningAgent, PsychologicalAgent, LifeAgent, BaseLLM


class ZhipuAPI:
    def __init__(self, config: 'Config'):
        self.__config = config
        self.learning_agent = LearningAgent(config)
        self.psychological_agent = PsychologicalAgent(config)
        self.life_agent = LifeAgent(config)

    def select_agent(self, query: str) -> BaseLLM:
        """根据用户的问题选择合适的智能体"""
        learning_keywords = ["学习", "考试", "课程","实习"]
        psychological_keywords = ["烦恼", "压力", "鼓励"]
        life_keywords = ["寝室", "卫生", "饮食", "吃穿住行"]

        for keyword in learning_keywords:
            if keyword in query:
                return self.learning_agent

        for keyword in psychological_keywords:
            if keyword in query:
                return self.psychological_agent

        for keyword in life_keywords:
            if keyword in query:
                return self.life_agent

        # 默认选择学习智能体
        return self.learning_agent

    def ask(self, query: str, context: str) -> str:
        """调用合适的智能体进行问答"""
        agent = self.select_agent(query)
        return agent.ask(query, context)