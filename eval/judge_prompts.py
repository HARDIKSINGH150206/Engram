"""Judge prompts copied verbatim from LongMemEval (MIT licence).

Source: https://github.com/xiaowu0162/LongMemEval/blob/9e0b455f4ef0e2ab8f2e582289761153549043fc/src/evaluation/evaluate_qa.py
(``get_anscheck_prompt``). Only the Scam Shield category mapping is ours: ``multi-hop`` uses the
multi-session template and scam ``abstention`` uses the abstention template. The official judge
answers "yes"/"no"; we parse that (docs/08 §3.3, Q7).
"""

from __future__ import annotations

import hashlib
import json
import re

SOURCE = (
    "https://github.com/xiaowu0162/LongMemEval/blob/"
    "9e0b455f4ef0e2ab8f2e582289761153549043fc/src/evaluation/evaluate_qa.py"
)

_GENERAL = (
    "I will give you a question, a correct answer, and a response from a model. Please answer "
    "yes if the response contains the correct answer. Otherwise, answer no. If the response is "
    "equivalent to the correct answer or contains all the intermediate steps to get the correct "
    "answer, you should also answer yes. If the response only contains a subset of the "
    "information required by the answer, answer no. \n\nQuestion: {}\n\nCorrect Answer: {}\n\n"
    "Model Response: {}\n\nIs the model response correct? Answer yes or no only."
)
_TEMPORAL = (
    "I will give you a question, a correct answer, and a response from a model. Please answer "
    "yes if the response contains the correct answer. Otherwise, answer no. If the response is "
    "equivalent to the correct answer or contains all the intermediate steps to get the correct "
    "answer, you should also answer yes. If the response only contains a subset of the "
    "information required by the answer, answer no. In addition, do not penalize off-by-one "
    "errors for the number of days. If the question asks for the number of days/weeks/months, "
    "etc., and the model makes off-by-one errors (e.g., predicting 19 days when the answer is "
    "18), the model's response is still correct. \n\nQuestion: {}\n\nCorrect Answer: {}\n\n"
    "Model Response: {}\n\nIs the model response correct? Answer yes or no only."
)
_KNOWLEDGE_UPDATE = (
    "I will give you a question, a correct answer, and a response from a model. Please answer "
    "yes if the response contains the correct answer. Otherwise, answer no. If the response "
    "contains some previous information along with an updated answer, the response should be "
    "considered as correct as long as the updated answer is the required answer.\n\nQuestion: "
    "{}\n\nCorrect Answer: {}\n\nModel Response: {}\n\nIs the model response correct? Answer yes "
    "or no only."
)
_PREFERENCE = (
    "I will give you a question, a rubric for desired personalized response, and a response from "
    "a model. Please answer yes if the response satisfies the desired response. Otherwise, "
    "answer no. The model does not need to reflect all the points in the rubric. The response is "
    "correct as long as it recalls and utilizes the user's personal information correctly.\n\n"
    "Question: {}\n\nRubric: {}\n\nModel Response: {}\n\nIs the model response correct? Answer "
    "yes or no only."
)
_ABSTENTION = (
    "I will give you an unanswerable question, an explanation, and a response from a model. "
    "Please answer yes if the model correctly identifies the question as unanswerable. The model "
    "could say that the information is incomplete, or some other information is given but the "
    "asked information is not.\n\nQuestion: {}\n\nExplanation: {}\n\nModel Response: {}\n\nDoes "
    "the model correctly identify the question as unanswerable? Answer yes or no only."
)

TEMPLATES = {
    "single-session-user": _GENERAL,
    "single-session-assistant": _GENERAL,
    "multi-session": _GENERAL,
    "multi-hop": _GENERAL,  # Scam Shield mapping (ours)
    "temporal-reasoning": _TEMPORAL,
    "knowledge-update": _KNOWLEDGE_UPDATE,
    "single-session-preference": _PREFERENCE,
}


def judge_prompt(category: str, question: str, answer: str, response: str, abstention: bool) -> str:
    if abstention or category == "abstention":
        return _ABSTENTION.format(question, answer, response)
    return TEMPLATES[category].format(question, answer, response)


# Forced structured output for the judge: constrained decoding makes the model emit this object
# and nothing else (Llama-3.1 otherwise answers with tool-call JSON such as {"name": ...}).
VERDICT_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {"verdict": {"type": "string", "enum": ["yes", "no"]}},
    "required": ["verdict"],
    "additionalProperties": False,
}
RETRY_REMINDER = (
    'Reply with exactly {"verdict": "yes"} or {"verdict": "no"}. Do not call any function or tool.'
)


def parse_verdict(text: str) -> bool | None:
    """True / False for a clear yes / no, else None (the caller records an error, never "no")."""
    t = text.strip()
    if t.startswith("{"):  # structured output: only {"verdict": "yes"|"no"} counts
        try:
            v = json.loads(t).get("verdict")
        except (json.JSONDecodeError, AttributeError):
            return None
        return {"yes": True, "no": False}.get(v.strip().lower()) if isinstance(v, str) else None
    m = re.match(r"(yes|no)\b", t.lower())  # plain answers (FakeLLM, older runs): "Yes." / "no"
    return None if m is None else m.group(1) == "yes"


def prompt_set_hash() -> str:
    joined = "".join([_GENERAL, _TEMPORAL, _KNOWLEDGE_UPDATE, _PREFERENCE, _ABSTENTION])
    return hashlib.sha256(joined.encode()).hexdigest()[:12]
