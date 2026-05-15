"""Unit tests for EvaluationService.get_feedback_stats."""

import asyncio
from datetime import datetime
from unittest.mock import MagicMock

import pytest

from src.services.workflow.evaluation_service import EvaluationService


@pytest.fixture
def svc(mock_session):
    return EvaluationService(mock_session)


def _scalar_result(value):
    r = MagicMock()
    r.scalar.return_value = value
    return r


# ---------------------------------------------------------------------------
# get_feedback_stats
# ---------------------------------------------------------------------------

class TestGetFeedbackStats:
    def test_returns_zeros_when_no_messages(self, svc, mock_session):
        mock_session.execute.side_effect = [
            _scalar_result(0),
            _scalar_result(0),
            _scalar_result(0),
            _scalar_result(0),
        ]

        stats = asyncio.run(svc.get_feedback_stats())

        assert stats.total_messages == 0
        assert stats.rated_messages == 0
        assert stats.thumb_up_count == 0
        assert stats.thumb_down_count == 0
        assert stats.satisfaction_rate is None

    def test_calculates_satisfaction_rate(self, svc, mock_session):
        mock_session.execute.side_effect = [
            _scalar_result(100),
            _scalar_result(40),
            _scalar_result(30),
            _scalar_result(10),
        ]

        stats = asyncio.run(svc.get_feedback_stats())

        assert stats.total_messages == 100
        assert stats.rated_messages == 40
        assert stats.thumb_up_count == 30
        assert stats.thumb_down_count == 10
        assert stats.satisfaction_rate == round(30 / 40, 4)

    def test_satisfaction_rate_is_none_when_no_rated(self, svc, mock_session):
        mock_session.execute.side_effect = [
            _scalar_result(50),
            _scalar_result(0),
            _scalar_result(0),
            _scalar_result(0),
        ]

        stats = asyncio.run(svc.get_feedback_stats())

        assert stats.total_messages == 50
        assert stats.satisfaction_rate is None

    def test_satisfaction_rate_at_100_percent(self, svc, mock_session):
        mock_session.execute.side_effect = [
            _scalar_result(20),
            _scalar_result(20),
            _scalar_result(20),
            _scalar_result(0),
        ]

        stats = asyncio.run(svc.get_feedback_stats())

        assert stats.satisfaction_rate == 1.0

    def test_executes_four_queries(self, svc, mock_session):
        mock_session.execute.side_effect = [
            _scalar_result(10),
            _scalar_result(5),
            _scalar_result(3),
            _scalar_result(2),
        ]

        asyncio.run(svc.get_feedback_stats())

        assert mock_session.execute.call_count == 4

    def test_date_filters_applied(self, svc, mock_session):
        mock_session.execute.side_effect = [
            _scalar_result(5),
            _scalar_result(3),
            _scalar_result(2),
            _scalar_result(1),
        ]

        start = datetime(2025, 1, 1)
        end = datetime(2025, 12, 31)
        stats = asyncio.run(svc.get_feedback_stats(start_date=start, end_date=end))

        assert mock_session.execute.call_count == 4
        assert stats.total_messages == 5
        assert stats.thumb_up_count == 2

    def test_handles_none_scalar_as_zero(self, svc, mock_session):
        mock_session.execute.side_effect = [
            _scalar_result(None),
            _scalar_result(None),
            _scalar_result(None),
            _scalar_result(None),
        ]

        stats = asyncio.run(svc.get_feedback_stats())

        assert stats.total_messages == 0
        assert stats.satisfaction_rate is None
