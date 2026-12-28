"""The place is never guessed: the live test of 28 December 2026, from the model's answer to the case."""

import httpx
import pytest

from fairshare.ai_assistant import AiAssistant
from tests.u1.helpers import account
from tests.u1.test_ai_assistant import INSIDE, ROOF, reply
from tests.u1.world import World

ME = account(4)


@pytest.fixture
def world():
    return World()


def let_the_model_answer(world, *answers):
    """The real AiAssistant with recorded answers takes the place of the ready-made readings."""
    replies = [reply(answer) for answer in answers]
    world.reader = AiAssistant("invented-key", "some-model", httpx.MockTransport(lambda _: replies.pop(0)))
    world.restart()


def test_fr4_2_ac6_two_messages_give_one_case_on_the_roof(world):
    guessed = {**INSIDE, "apartment": 4, "placeWords": None}
    on_the_roof = {**ROOF, "placeWords": "on the roof", "isFault": False, "fault": "unknown"}
    let_the_model_answer(world, guessed, on_the_roof)
    world.write(ME, "There's a leak")
    assert world.case() is None
    assert len(world.messages("askPlace")) == 1
    world.write(ME, "on the roof")
    assert (world.case().place, world.case().fault, world.proposal().ruleId) == ("roof", "leak", "R01")
    assert world.case(2) is None


def test_fr4_1_a_report_about_the_own_kitchen_needs_no_question(world):
    let_the_model_answer(world, {**INSIDE, "placeWords": "my kitchen", "ownApartment": True})
    world.write(ME, "leak in my kitchen")
    assert (world.case().place, world.case().placeApartment) == ("insideApartment", 4)
    assert world.messages("askPlace") == []


def test_fr4_2_my_apartment_answers_the_question(world):
    nothing = {**ROOF, "place": "unknown", "placeWords": None}
    let_the_model_answer(world, nothing, {**INSIDE, "placeWords": "my apartment", "ownApartment": True})
    world.write(ME, "There's a leak")
    world.write(ME, "my apartment")
    assert (world.case().place, world.case().placeApartment) == ("insideApartment", 4)
