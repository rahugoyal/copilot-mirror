
import pytest
from dotenv import load_dotenv

from copilot_mirror.model import create_model
from copilot_mirror.intent import classify_intent

load_dotenv(override=True)


@pytest.fixture
def model():
    return create_model(temperature=0.0)


@pytest.mark.llm
@pytest.mark.parametrize(
    (
            "user_request",
            "expected_intent",
            "expected_workspace",
            "expected_risk"
    ),
    [
        (
                "what is dependency injection?",
                "general_question",
                False,
                "read_only",
        ),
        (
                "where is transfer validation implemented?",
                "code_question",
                True,
                "read_only",
        ),
        (
                "add retry logic to TransferRepository",
                "code_changes",
                True,
                "write",
        ),
        (
                "how would you add retry logic to TransferRepository?",
                "code_question",
                True,
                "read_only",
        )
    ]
)
def test_intent_classifier(model, user_request, expected_intent, expected_workspace, expected_risk):
    decision = classify_intent(model, user_request)
    assert decision.intent == expected_intent
    assert decision.needs_workspace == expected_workspace
    assert decision.risk == expected_risk
