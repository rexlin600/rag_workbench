"""第三方库良性 UserWarning 静默过滤的回归测试。"""
import warnings

from rag_workbench.core.logger.logging import _filter_third_party_warnings


class TestThirdPartyWarningFilter:
    def test_token_usage_none_warning_is_suppressed(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.resetwarnings()
            _filter_third_party_warnings()
            warnings.warn(
                "Unexpected type for token usage: <class 'NoneType'>", UserWarning
            )
        assert caught == []

    def test_other_warnings_still_pass_through(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.resetwarnings()
            _filter_third_party_warnings()
            warnings.warn("some unrelated warning", UserWarning)
        assert len(caught) == 1

    def test_repeated_install_is_harmless(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.resetwarnings()
            _filter_third_party_warnings()
            _filter_third_party_warnings()
            warnings.warn(
                "Unexpected type for token usage: <class 'NoneType'>", UserWarning
            )
        assert caught == []
