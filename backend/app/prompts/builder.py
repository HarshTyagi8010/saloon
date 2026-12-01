import re
from typing import Any, Dict, List
from .analysis import analyze_photo_set
from ..services import is_service_allowed_for_gender

FORBIDDEN_IDENTIFIERS = [
    "celebrity", "look like", "resemble", "taylor swift", "brad pitt", "elon musk",
    "kardashian", "tom cruise", "zendaya", "beyonce", "leonardo dicaprio", "rihanna"
]

FORBIDDEN_SEXUAL = [
    "nude", "nudity", "naked", "nsfw", "sexual", "erotic", "topless", "bikini bottom",
    "cleavage reveal", "underwear only", "lingerie"
]

FORBIDDEN_UNDERAGE = [
    "minor", "child", "children", "kid", "kids", "baby", "infant", "toddler",
    "underage", "teenager", "young boy", "young girl", "schoolchild"
]

TEMPLATES = {
    "hairstyle": "Apply a natural {haircut_style} haircut harmonized with the subject's {face_shape} face shape and {hair_density} hair density.",
    "beard": "Apply a natural {beard_style} beard contoured to the subject's {face_shape} jawline and balanced with {hair_density} hair density.",
    "face glow": "Apply a subtle, radiant {glow_tone} face glow delicately blended to match the subject's natural skin undertone.",
    "lipstick shade": "Apply a refined {lipstick_shade} lipstick with smooth edge definition and a natural texture.",
    "eyebrow shade": "Apply a natural {eyebrow_shade} eyebrow shade, softly defining and enhancing the brow arch.",
    "makeup": "Apply a tasteful, elegant {makeup_look} makeup look with natural blending.",
    "tailored clothes": "Replace clothing with a tailored {clothing_style} outfit that preserves the subject's natural pose and posture.",
}


def validate_safety(options: Dict[str, Any], photo_analysis: Dict[str, Any] | None = None) -> None:
    # 1. Reject underage-looking subjects
    analysis_text = str(photo_analysis).lower() if photo_analysis else ""
    options_text = " ".join(str(v).lower() for v in options.values())
    combined = f"{analysis_text} {options_text}"

    for term in FORBIDDEN_UNDERAGE:
        pattern = rf"\b{re.escape(term)}\b"
        if re.search(pattern, combined):
            raise ValueError("Underage-looking subjects are strictly prohibited.")

    if photo_analysis and photo_analysis.get("is_adult") is False:
        raise ValueError("Underage-looking subjects are strictly prohibited.")

    # 2. Never generate sexual or nude content
    for term in FORBIDDEN_SEXUAL:
        pattern = rf"\b{re.escape(term)}\b"
        if re.search(pattern, combined):
            raise ValueError("Sexual or nude content generation is strictly prohibited.")

    # 3. Refuse requests to make a person resemble a specific real identifiable individual
    for term in FORBIDDEN_IDENTIFIERS:
        pattern = rf"\b{re.escape(term)}\b"
        if re.search(pattern, combined):
            raise ValueError("Requests to replicate or resemble specific real identifiable individuals are not permitted.")


def build_prompt(
    gender: str,
    services: List[str],
    options: Dict[str, Any],
    photo_set: Dict[str, bool],
    photo_analysis: Dict[str, Any] | None = None,
) -> str:
    valid_genders = {"men", "women", "both"}
    if gender.lower() not in valid_genders:
        raise ValueError("Invalid gender. Choose men, women, or both.")

    # Run safety checks on inputs and analysis
    validate_safety(options, photo_analysis)

    # Use photo analysis attributes or defaults
    analysis = photo_analysis or analyze_photo_set()
    face_shape = analysis.get("face_shape", "oval")
    hair_density = analysis.get("hair_density", "natural density")

    # Shared identity preservation rules
    parts = [
        "Create a photorealistic beauty try-on preview.",
        "Keep the exact same person, identity, face shape, natural skin tone, expression, pose, and background.",
        "Change only the explicitly selected attributes. Never alter race, age, or identity.",
        "Use natural lighting and realistic hair, skin, and fabric detail.",
        "Strict compliance: no nudity, no sexualized content, and no resemblance to any specific real identifiable person.",
    ]

    for service in services:
        if not is_service_allowed_for_gender(service, gender):
            continue
        template = TEMPLATES.get(service)
        if template:
            parts.append(
                template.format(
                    haircut_style=options.get("haircut_style", "modern textured"),
                    beard_style=options.get("beard_style", "neatly trimmed"),
                    glow_tone=options.get("glow_tone", "soft gold"),
                    lipstick_shade=options.get("lipstick_shade", "rose"),
                    eyebrow_shade=options.get("eyebrow_shade", "soft brown"),
                    makeup_look=options.get("makeup_look", "natural glam"),
                    clothing_style=options.get("clothing_style", "classic"),
                    face_shape=face_shape,
                    hair_density=hair_density,
                )
            )

    # Hair and beard consistency across angles
    if photo_set.get("side") or photo_set.get("back"):
        parts.append(
            "Use the provided side and/or back reference angles to maintain consistent hair geometry, volume, neckline transition, and colour across every perspective."
        )

    return " ".join(parts)
