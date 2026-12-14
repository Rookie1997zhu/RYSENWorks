from django.test.runner import DiscoverRunner
from django.test.utils import override_settings


class NoAiKeyTestRunner(DiscoverRunner):
    """清空 .env 带进来的 AI 密钥，未打桩的代码路径不会发出真实请求；需要密钥的测试自行 override_settings。"""

    def setup_test_environment(self, **kwargs):
        super().setup_test_environment(**kwargs)
        self._noAiKeys = override_settings(KIMI_API_KEY="", GEMINI_API_KEY="")
        self._noAiKeys.enable()

    def teardown_test_environment(self, **kwargs):
        self._noAiKeys.disable()
        super().teardown_test_environment(**kwargs)
