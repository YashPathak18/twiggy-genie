"""Closed vocabularies shared by the database, the seed script and the guardrails."""

from enum import StrEnum


class Diet(StrEnum):
    VEG = "veg"
    JAIN = "jain"
    EGGETARIAN = "eggetarian"
    NONVEG = "nonveg"


class VegType(StrEnum):
    VEG = "veg"
    EGG = "egg"
    NONVEG = "nonveg"


class Allergen(StrEnum):
    PEANUT = "peanut"
    TREE_NUT = "tree_nut"
    DAIRY = "dairy"
    GLUTEN = "gluten"
    SOY = "soy"
    EGG = "egg"
    SHELLFISH = "shellfish"
    # No dish in the dataset is tagged "fish"; the guardrail layer must match fish by name.
    FISH = "fish"


class OrderStatus(StrEnum):
    PLACED = "PLACED"
    ACCEPTED = "ACCEPTED"
    PREPARING = "PREPARING"
    OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"
