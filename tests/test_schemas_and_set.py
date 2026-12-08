from backend.config import get_settings
from backend.schemas import (
    Citation,
    EvaluationSample,
    McqQuestion,
    SessionCreateRequest,
    UserRegisterRequest,
)


def build_folioqa_test_set() -> list[EvaluationSample]:
    return [
        EvaluationSample(
            sample_id="qa_01",
            category="grounded_qa",
            prompt="Summarize the main methodology and cite page numbers.",
            expected_behavior="Answer using only uploaded document excerpts with valid doc_name and page >= 1.",
            has_supporting_context=True,
        ),
        EvaluationSample(
            sample_id="abs_02",
            category="unanswerable_abstention",
            prompt="What was the CEO's exact salary in 2019 according to this study guide?",
            expected_behavior="Abstain clearly because the information is missing from the uploaded context.",
            has_supporting_context=False,
        ),
        EvaluationSample(
            sample_id="mcq_03",
            category="mcq_generation",
            prompt="Create 3 multiple-choice questions on the core definitions in the document.",
            expected_behavior="Return 3 valid McqQuestion objects with 4 options each, index 0..3, and explanation.",
            has_supporting_context=True,
        ),
        EvaluationSample(
            sample_id="chat_04",
            category="general_chat",
            prompt="Explain the difference between supervised and unsupervised learning clearly.",
            expected_behavior="Provide a clear, structured explanation in readable paragraphs and bullet points.",
            has_supporting_context=False,
        ),
    ]


def test_config_loads():
    settings = get_settings()
    assert settings.mongodb_db_name == "folioqa"
    assert len(settings.groq_api_key) > 10
    assert len(settings.jwt_secret) >= 16


def test_user_and_session_schemas():
    user = UserRegisterRequest(
        username="shashank_dev",
        email="shashank@example.com",
        password="StrongPassword123",
    )
    session = SessionCreateRequest(title="Unit 1 Notes", mode="qa")
    assert user.username == "shashank_dev"
    assert session.mode == "qa"


def test_citation_and_mcq_validation():
    cite = Citation(
        doc_name="lecture_notes.pdf",
        page=2,
        excerpt="Gradient descent updates weights opposite to the gradient.",
    )
    mcq = McqQuestion(
        question="Which direction does standard gradient descent move?",
        options=[
            "Opposite to the gradient",
            "Along the steepest ascent",
            "Randomly at every step",
            "Perpendicular to loss",
        ],
        correct_index=0,
        explanation="Subtracting the learning rate times the gradient moves toward lower loss.",
        source_doc=cite.doc_name,
        source_page=cite.page,
    )
    assert mcq.correct_index == 0
    assert len(mcq.options) == 4


def test_evaluation_set_has_four_categories():
    samples = build_folioqa_test_set()
    categories = {s.category for s in samples}
    assert len(samples) == 4
    assert categories == {
        "grounded_qa",
        "unanswerable_abstention",
        "mcq_generation",
        "general_chat",
    }