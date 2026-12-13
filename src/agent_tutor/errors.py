class TutorError(Exception):
    """可向学习者解释的失败；code 用于测试和运行记录。"""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
