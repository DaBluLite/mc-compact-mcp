"""Translate recipe inputs into the account editor's v3 write format."""

from typing import Annotated, Literal, Self

from monsieur_cuisine_cli.api.recipe_validation import validate_recipe_options
from monsieur_cuisine_cli.recipe_validation_data import LOCALE_VALIDATION_DATA
from pydantic import BaseModel, ConfigDict, Field, model_validator

COMPACT_ID = 776
Locale = Literal[
    "cs-CZ",
    "de-DE",
    "el-GR",
    "en-US",
    "fr-FR",
    "it-IT",
    "nl-NL",
    "pl-PL",
    "pt-PT",
    "ro-RO",
    "sk-SK",
    "es-ES",
]
Name = Annotated[str, Field(min_length=1, max_length=80)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)


class Ingredient(Input):
    name: Name
    amount: str = Field(
        default="", max_length=30, description="Quantity as text, e.g. '150' or '½'"
    )
    unit: str = Field(default="", max_length=40, description="Localized unit or empty for a count")


class Scale(Input):
    weight_g: int = Field(ge=1, le=3000)


class Mix(Input):
    seconds: int = Field(ge=1, le=5400, description="Maximum 600 seconds above speed 6")
    speed: int = Field(ge=1, le=10, description="Maximum 3 with heat or reverse")
    temperature_c: int = Field(
        default=0, description="0 for no heating, 37, or 40–130 in steps of 5"
    )
    reverse: bool = False

    @model_validator(mode="after")
    def check_settings(self) -> Self:
        if self.temperature_c not in (0, 37, *range(40, 131, 5)):
            raise ValueError("Temperature must be 0, 37 or 40–130 °C in 5 °C increments")
        if self.speed > 3 and (self.temperature_c or self.reverse):
            raise ValueError("Heat and reverse require speed 1–3")
        if self.speed > 6 and self.seconds > 600:
            raise ValueError("Speeds 7–10 are limited to 600 seconds")
        return self


class Step(Input):
    instruction: Annotated[str, Field(min_length=1, max_length=240)]
    title: Name | None = None
    settings: Scale | Mix | None = Field(default=None, description="Omit for a manual step")

    def payload(self, number: int) -> dict:
        item = {"title": self.title or str(number), "description": self.instruction}
        s = self.settings
        if s is None:
            return item
        if isinstance(s, Scale):
            program, values = "scale", {"weight": s.weight_g}
        else:
            program = "customized"
            values = {
                "time": s.seconds,
                "speed": s.speed,
                "temperature": s.temperature_c,
                "clockwise": not s.reverse,
            }
        item["mode"] = {
            "type": program,
            "modeSetting": None,
            "deviceSettings": [{"order": 0, **values}],
        }
        return item


class Recipe(Input):
    title: Name
    locale: Locale = "en-US"
    description: str = Field(default="", max_length=240)
    servings: int = Field(ge=1, le=99)
    serving_unit: Name | None = None
    preparation_minutes: int = Field(ge=1, le=10080)
    total_minutes: int = Field(ge=1, le=10080)
    ingredients: list[Ingredient] = Field(min_length=1, max_length=100)
    steps: list[Step] = Field(min_length=1, max_length=100)
    group_name: Name = "Ingredients"
    category_ids: list[int] = Field(default_factory=list, max_length=20)
    complexity_id: int | None = None

    def payload(self) -> dict:
        if self.total_minutes < self.preparation_minutes:
            raise ValueError("Total time must include preparation time")
        units = LOCALE_VALIDATION_DATA[self.locale]["serving_units"]
        unit = self.serving_unit or units[int(self.servings > 1)]["unit_name"]
        group = {
            "name": self.group_name,
            "isDefault": True,
            "order": 0,
            "ingredients": [{"order": i, **x.model_dump()} for i, x in enumerate(self.ingredients)],
        }
        serving = {
            "isDefault": True,
            "amount": self.servings,
            "unit": unit,
            "instruction": "",
            "preparationTime": self.preparation_minutes,
            "readyInTime": self.total_minutes,
            "ingredientGroups": [group],
            "steps": [s.payload(i) for i, s in enumerate(self.steps, 1)],
        }
        body = {
            "source": "member",
            "status": "draft",
            "allowSocialSharing": False,
            "deviceTypeIds": [COMPACT_ID],
            "languageLocale": self.locale,
            "title": self.title,
            "description": self.description,
            "categoryIds": self.category_ids,
            "servingSizes": [serving],
        }
        if self.complexity_id is not None:
            body["complexityId"] = self.complexity_id
        validate_recipe_options(body, self.locale)
        return body


def options(locale: Locale) -> dict:
    guide = LOCALE_VALIDATION_DATA[locale]
    return {
        "locale": locale,
        "ingredient_units": sorted(
            {x["unit_short_name"] or x["unit_name"] for x in guide["ingredient_units"]}
        ),
        "serving_units": [x["unit_name"] for x in guide["serving_units"]],
        "categories": {str(x["id"]): x["name"] for x in guide["category_options"]},
        "complexities": {str(x["id"]): x["name"] for x in guide["level_options"]},
    }
