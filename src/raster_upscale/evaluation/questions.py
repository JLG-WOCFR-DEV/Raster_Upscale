from __future__ import annotations

from raster_upscale.evaluation.schema import EvaluationQuestion


_QUESTIONS: dict[str, dict[str, tuple[str, str]]] = {
    "fr": {
        "fidelity": (
            "Fidélité",
            "Quel résultat respecte le mieux les structures et informations visibles dans la source ?",
        ),
        "detail": (
            "Détail perçu",
            "Quel résultat paraît le plus détaillé sans tenir compte de sa fidélité ?",
        ),
        "artifacts": (
            "Artefacts",
            "Quel résultat contient le moins de halos, textures incohérentes, coutures ou déformations ?",
        ),
        "overall": (
            "Préférence globale",
            "Quel résultat choisiriez-vous pour un export final dans ce cas précis ?",
        ),
    },
    "en": {
        "fidelity": (
            "Fidelity",
            "Which result best preserves structures and information visible in the source?",
        ),
        "detail": (
            "Perceived detail",
            "Which result appears more detailed, independently of source fidelity?",
        ),
        "artifacts": (
            "Artifacts",
            "Which result contains fewer halos, incoherent textures, seams, or deformations?",
        ),
        "overall": (
            "Overall preference",
            "Which result would you choose for final export in this specific case?",
        ),
    },
}

DEFAULT_QUESTION_IDS = ("fidelity", "detail", "artifacts", "overall")


def build_questions(locale: str, question_ids: list[str] | None = None) -> list[EvaluationQuestion]:
    if locale not in _QUESTIONS:
        raise ValueError(f"Unsupported evaluation locale: {locale}")
    requested = question_ids or list(DEFAULT_QUESTION_IDS)
    unknown = [question_id for question_id in requested if question_id not in _QUESTIONS[locale]]
    if unknown:
        raise ValueError("Unknown evaluation question(s): " + ", ".join(unknown))
    if len(set(requested)) != len(requested):
        raise ValueError("Evaluation question ids must be unique")
    return [
        EvaluationQuestion(
            id=question_id,
            label=_QUESTIONS[locale][question_id][0],
            description=_QUESTIONS[locale][question_id][1],
        )
        for question_id in requested
    ]
