"""Optional live test and offline contract tests for the legacy Exercise 10 agent."""

import os

import pytest
from pydantic import BaseModel, ConfigDict, Field, ValidationError


class Analysis(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    is_insecure: bool
    reason: str = Field(min_length=1)


def test_analysis_contract():
    assert Analysis.model_validate_json('{"is_insecure":true,"reason":"Missing ownership check."}').is_insecure
    with pytest.raises(ValidationError):
        Analysis.model_validate_json('{"is_insecure":"true","reason":"Wrong JSON type."}')


@pytest.mark.integration
@pytest.mark.skipif(os.getenv("ABSAPPSEC_LIVE_TESTS") != "1", reason="Requires an explicit Bedrock opt-in")
def test_analyze_code_insecure():
    from langsmith import tracing_context
    from agentic_basic import analyze_code

    input_code = """
@login_required
@user_passes_test(can_create_project)
def update_user_active(request):
    user_id = request.GET.get('user_id')
    User.objects.filter(id=user_id).update(is_active=False)
"""
    with tracing_context(enabled=False):
        response = analyze_code(input_code)
    assert Analysis.model_validate_json(response["messages"][-1].text).is_insecure
