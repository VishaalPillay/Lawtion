"""Hesitation sounds out, every other word kept."""

import pytest

from lawtion.speech.tidy import tidy


@pytest.mark.parametrize(
    ("heard", "tidied"),
    [
        (
            "um, so. uh, I got a case today and, um, my my client is Arvind.",
            "So. I got a case today and my client is Arvind.",
        ),
        (
            "Uhm, my client paid 2,000. Hmm. Next date 14th January, umm",
            "My client paid 2,000. Next date 14th January,",
        ),
        ("So, and, hmm, we we will file.", "So, and we will file."),
        ("हाँ um Ramesh का केस", "हाँ Ramesh का केस"),
        ("um uh", ""),
    ],
)
def test_hesitations_and_stumbles_go(heard: str, tidied: str) -> None:
    assert tidy(heard) == tidied


@pytest.mark.parametrize(
    "said",
    [
        "HM OP 156 of 2025, uh-huh, Umar and Uma came.",
        "adjourned to 14th January.",
        "It was a very very old matter, 500 500 each.",
        "ரேவதி case ஜனவரி 20க்கு",
    ],
)
def test_everything_else_is_left_as_heard(said: str) -> None:
    assert tidy(said) == said
