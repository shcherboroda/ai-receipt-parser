import json


ALLOWED_RENOVATION_CATEGORIES = [
    "materiały widoczne",
    "materiały niewidoczne",
    "usługi",
    "robocizna",
    "inne",
]

VISIBLE_FINISH_ITEM_KEYWORDS = [
    "pufa",
    "sofa",
    "kanapa",
    "fotel",
    "krzes",
    "stol",
    "stół",
    "lustro",
    "lampa",
]

RENOVATION_CATEGORY_EXAMPLES = [
    {"name": "gniazdo podwójne białe", "category": "materiały widoczne"},
    {"name": "gips szpachlowy", "category": "materiały niewidoczne"},
    {"name": "zasilacz LED", "category": "materiały niewidoczne"},
    {"name": "taśma LED", "category": "materiały widoczne"},
    {"name": "kołki montażowe", "category": "materiały niewidoczne"},
    {"name": "dostawa z rozładunkiem", "category": "usługi"},
    {"name": "montaż wykonany przez ekipę", "category": "robocizna"},
    {"name": "lustro łazienkowe", "category": "materiały widoczne"},
    {"name": "grunt", "category": "materiały niewidoczne"},
    {"name": "pufa różowa", "category": "materiały widoczne"},
]


def buildRenovationCategoryGuidance() -> str:
    return (
        "Podejmij decyzję według tej sekwencji pytań. "
        "Krok 1: Czy produkt pozostaje widoczny po zakończeniu remontu jako finalny element wnętrza lub wyposażenia? Jeśli tak, wybierz 'materiały widoczne'. "
        "Krok 2: Jeśli nie, czy produkt służy do montażu, przygotowania, łączenia, mocowania, uszczelnienia, zasilania, podkładu, konstrukcji albo jest ukryty w ścianie, suficie, podłodze, zabudowie lub instalacji? Jeśli tak, wybierz 'materiały niewidoczne'. "
        "Krok 3: Jeśli to dostawa, transport lub usługa dodatkowa, wybierz 'usługi'. "
        "Krok 4: Jeśli to praca wykonawcy, montaż lub robocizna, wybierz 'robocizna'. "
        "Krok 5: Jeśli dalej nie da się sensownie ocenić, wybierz 'inne'. "
        "Twarde reguły: nie wybieraj 'materiały widoczne' tylko dlatego, że produkt ma własną nazwę handlową. "
        "Nie wybieraj 'materiały widoczne', jeśli produkt jest tylko elementem montażowym, łączeniowym, przygotowawczym lub instalacyjnym. "
        "Jeśli produkt nie jest finalnie widoczny po remoncie, preferuj 'materiały niewidoczne'. "
        "Visible finished furnishings and decor such as pufa, sofa, chair, table, mirror, or lamp should usually be 'materiały widoczne'. "
    )


def buildRenovationCategoryExamplesJson() -> str:
    return json.dumps(
        RENOVATION_CATEGORY_EXAMPLES,
        ensure_ascii=False,
    )


def buildAllowedRenovationCategoriesJson() -> str:
    return json.dumps(
        ALLOWED_RENOVATION_CATEGORIES,
        ensure_ascii=False,
    )
