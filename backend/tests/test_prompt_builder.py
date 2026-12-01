import pytest
from app.prompts.builder import build_prompt


def test_builds_identity_preserving_prompt():
    prompt = build_prompt(
        "women",
        ["hairstyle", "lipstick shade"],
        {
            "haircut_style": "soft bob",
            "lipstick_shade": "berry",
        },
        {"front": True, "side": True},
    )
    assert "exact same person" in prompt
    assert "soft bob" in prompt
    assert "berry" in prompt
    assert "side and/or back reference" in prompt
    assert "face shape" in prompt
    assert "hair density" in prompt


def test_hair_and_beard_include_analysis():
    prompt = build_prompt(
        "men",
        ["hairstyle", "beard"],
        {"haircut_style": "low fade", "beard_style": "stubble"},
        {"front": True},
        {"face_shape": "square", "hair_density": "thick", "is_adult": True},
    )
    assert "square face shape" in prompt
    assert "thick hair density" in prompt
    assert "square jawline" in prompt


def test_underage_subject_is_rejected():
    with pytest.raises(ValueError, match="Underage-looking subjects are strictly prohibited"):
        build_prompt("both", ["hairstyle"], {}, {"front": True}, {"subject": "underage child"})


def test_sexual_content_is_rejected():
    with pytest.raises(ValueError, match="Sexual or nude content generation is strictly prohibited"):
        build_prompt("women", ["tailored clothes"], {"clothing_style": "topless revealing"}, {"front": True})


def test_identifiable_individual_is_rejected():
    with pytest.raises(ValueError, match="Requests to replicate or resemble specific real identifiable individuals are not permitted"):
        build_prompt("women", ["hairstyle"], {"haircut_style": "make me look like Taylor Swift"}, {"front": True})
