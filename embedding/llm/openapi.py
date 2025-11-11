
from embedding.llm.base import BaseLLM

class ZhipuAPI:
    def __init__(self, config: 'Config'):

        self.__config = config
        from embedding.llm.agent import PsychologicalAgent, HelpAgent

        self.psychological_agent = PsychologicalAgent(config)
        self.help_agent = HelpAgent(config)
        # self.student_info_agent = StudentInfoAgent(config)
    def select_agent(self, query: str) -> BaseLLM:

        """根据用户的问题选择合适的智能体"""
        psychological_keywords = ["烦恼", "压力", "鼓励","焦虑","难受"]
        help_keywords = ["寝室", "卫生", "饮食", "吃穿住行","学习", "考试", "课程",]
        # student_info_keywords = ["个人信息", "信息收集"]  # 新增的关键词
        for keyword in psychological_keywords:
            if keyword in query:
                return self.psychological_agent

        for keyword in help_keywords:
            if keyword in query:
                return self.help_agent
        return self.help_agent

    def ask(self, query: str, context: str) -> str:
        """调用合适的智能体进行问答"""
        agent = self.select_agent(query)
        return agent.ask(query, context)