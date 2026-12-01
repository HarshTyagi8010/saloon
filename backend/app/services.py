from typing import Any, Dict, List

MEN_SERVICES = ["beard", "hairstyle", "tailored clothes"]
WOMEN_SERVICES = ["hairstyle", "face glow", "lipstick shade", "makeup", "eyebrow shade", "tailored clothes"]
BOTH_SERVICES = ["hairstyle", "beard", "face glow", "lipstick shade", "makeup", "eyebrow shade", "tailored clothes"]

SERVICE_RULES: Dict[str, List[str]] = {
    "men": MEN_SERVICES,
    "women": WOMEN_SERVICES,
    "both": BOTH_SERVICES,
}

SERVICES_CATALOG: List[Dict[str, Any]] = [
    {
        "id": "hairstyle",
        "name": "Haircut",
        "num": "01",
        "description": "Layers, fringe, bob, crop, or fade, matched to your face shape.",
        "genders": ["men", "women", "both"],
        "options": [
            {"id": "fade", "label": "Textured Fade", "gender": "men"},
            {"id": "crop", "label": "Classic Crop", "gender": "men"},
            {"id": "layers", "label": "Soft Layers", "gender": "women"},
            {"id": "bob", "label": "Sharp Bob", "gender": "women"},
        ],
    },
    {
        "id": "beard",
        "name": "Beard",
        "num": "02",
        "description": "Stubble, boxed, full, or goatee, shaped to your jawline.",
        "genders": ["men", "both"],
        "options": [
            {"id": "stubble", "label": "Clean Stubble"},
            {"id": "boxed", "label": "Short Boxed"},
            {"id": "full", "label": "Full Groomed"},
            {"id": "goatee", "label": "Classic Goatee"},
        ],
    },
    {
        "id": "lipstick shade",
        "name": "Lipstick shade",
        "num": "03",
        "description": "Matte, satin, or gloss in shades that suit your skin tone.",
        "genders": ["women", "both"],
        "options": [
            {"id": "Rose", "label": "Rose", "color": "#b5395f"},
            {"id": "Berry", "label": "Berry", "color": "#8c2a3e"},
            {"id": "Terracotta", "label": "Terracotta", "color": "#c46a58"},
            {"id": "Plum", "label": "Plum", "color": "#7a3b5c"},
        ],
    },
    {
        "id": "eyebrow shade",
        "name": "Eyebrow shade",
        "num": "04",
        "description": "Brow colour and shape chosen for your eye and hair colour.",
        "genders": ["women", "both"],
        "options": [
            {"id": "Espresso", "label": "Espresso", "color": "#3a2a22"},
            {"id": "Taupe", "label": "Taupe", "color": "#6b4a36"},
            {"id": "Soft brown", "label": "Soft brown", "color": "#9a7b62"},
        ],
    },
    {
        "id": "face glow",
        "name": "Skin glow",
        "num": "05",
        "description": "Glow shades from soft shimmer to bronze, blended to your undertone.",
        "genders": ["women", "both"],
        "is_alt": True,
        "options": [
            {"id": "soft shimmer", "label": "Soft Shimmer"},
            {"id": "dewy radiant", "label": "Dewy Radiant"},
            {"id": "sunlit bronze", "label": "Sunlit Bronze"},
        ],
    },
    {
        "id": "makeup",
        "name": "Makeup",
        "num": "06",
        "description": "A polished makeup look selected for the occasion.",
        "genders": ["women", "both"],
        "options": [
            {"id": "natural everyday", "label": "Natural Everyday"},
            {"id": "evening glam", "label": "Evening Glam"},
            {"id": "editorial glow", "label": "Editorial Glow"},
        ],
    },
    {
        "id": "tailored clothes",
        "name": "Tailored clothes",
        "num": "07",
        "description": "A refined outfit fitted to the person's proportions.",
        "genders": ["men", "women", "both"],
        "options": [
            {"id": "sharp charcoal suit", "label": "Sharp Charcoal Suit", "gender": "men"},
            {"id": "tailored blazer", "label": "Tailored Blazer & Trousers", "gender": "women"},
            {"id": "smart casual linen", "label": "Smart Casual Linen", "gender": "both"},
        ],
    },
]


def get_services_for_gender(gender: str) -> List[Dict[str, Any]]:
    g = gender.lower().strip()
    allowed = set(SERVICE_RULES.get(g, BOTH_SERVICES))
    return [s for s in SERVICES_CATALOG if s["id"] in allowed]


def is_service_allowed_for_gender(service: str, gender: str) -> bool:
    g = gender.lower().strip()
    allowed = set(SERVICE_RULES.get(g, []))
    return service.lower().strip() in allowed
