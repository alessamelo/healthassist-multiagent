"""Prompt templates (R1) and few-shot examples (R2)."""

from langchain_core.messages import SystemMessage
from langchain_core.output_parsers import JsonOutputParser
from langchain_core.prompts import ChatPromptTemplate

from conftest import load

prompts = load("02_Agents.prompts")
schemas = load("04_Schemas")
agent = load("02_Agents.patient_data_agent")


def test_symptom_prompt_is_a_chat_prompt_template_with_variables():
    prompt = prompts.SYMPTOM_EXTRACTION_PROMPT
    assert isinstance(prompt, ChatPromptTemplate)
    assert set(prompt.input_variables) == {"description", "format_instructions"}


def test_symptom_prompt_has_system_role_and_format_instructions():
    parser = JsonOutputParser(pydantic_object=schemas.SymptomExtractionOutput)
    messages = prompts.SYMPTOM_EXTRACTION_PROMPT.format_messages(
        description="Synthetic text", format_instructions=parser.get_format_instructions())
    assert isinstance(messages[0], SystemMessage)
    assert "Output format" in messages[0].content
    assert "SymptomMention" in messages[0].content  # JSON schema injected
    assert "Synthetic text" in messages[-1].content


def test_at_least_three_few_shot_examples():
    assert len(prompts.SYMPTOM_EXTRACTION_EXAMPLES) >= 3


def test_examples_follow_the_rules_they_teach():
    """Every example output is schema-valid and fully grounded in its input,
    so the few-shot examples never demonstrate fabrication."""
    for example in prompts.SYMPTOM_EXTRACTION_EXAMPLES:
        parsed = schemas.SymptomExtractionOutput.model_validate(example["output"])
        result = agent.verify_symptoms(example["output"], example["description"])
        assert result["discarded"] == 0 and result["notes"] == [], example
        assert len(result["items"]) == len(parsed.symptoms)


def test_examples_cover_negation_and_empty_output():
    outputs = [e["output"]["symptoms"] for e in prompts.SYMPTOM_EXTRACTION_EXAMPLES]
    assert any(s["negated"] for out in outputs for s in out)
    assert any(out == [] for out in outputs)
