"""Sample content for tests: one of each challenge type, independent of the real game.py."""

from skorbord.schema import (
    BestByDeadlineChallenge,
    Content,
    FirstCorrectChallenge,
    GuessChallenge,
    ItemChallenge,
    ItemCheck,
    ItemFact,
    PriceHuntChallenge,
    QuizChallenge,
    Round,
)

SAMPLE = Content(
    title="Store Showdown",
    rounds=(
        Round(
            id="warmup",
            title="Warm-up",
            minutes=20,
            challenges=(
                QuizChallenge(
                    reveal="now",
                    id="warmup-quiz-1",
                    prompt="Which aisle sells the cheapest umbrella?",
                    answer="aisle 7",
                    accepted=("7", "seven"),
                ),
                GuessChallenge(
                    reveal="now",
                    id="warmup-guess-1",
                    prompt="How many items are on the top shelf of the front display?",
                    answer=42,
                ),
                FirstCorrectChallenge(
                    id="warmup-photo-1",
                    prompt="Team selfie with the most expensive item in the store.",
                    judge="none",  # the model can't know what's most expensive: count it
                    points_split=(1, 1),
                ),
                QuizChallenge(
                    reveal="now",
                    id="warmup-quiz-2",
                    prompt="What colour are the shopping baskets?",
                    answer="red",
                ),
                FirstCorrectChallenge(
                    id="warmup-photo-keyboard",
                    prompt="Take a photo of a keyboard.",
                    criteria="Any real computer keyboard counts, laptop keyboards too.",
                    points_split=(1, 1),
                ),
            ),
        ),
        Round(
            id="scavenger",
            title="Scavenger Hunt",
            minutes=30,
            challenges=(
                FirstCorrectChallenge(
                    id="scavenger-photo-1",
                    prompt="Find something red that costs under 5 euros.",
                    criteria="A red item and its price tag (under 5 euros) must both be visible.",
                ),
                BestByDeadlineChallenge(
                    id="scavenger-tower",
                    prompt="Build the tallest stable tower from store products (in cm).",
                    rank="highest",
                    kind="number",
                ),
                FirstCorrectChallenge(
                    id="scavenger-photo-2",
                    prompt="Photograph a product with a palindrome in its name.",
                ),
                QuizChallenge(
                    reveal="now",
                    id="scavenger-quiz-1",
                    prompt="How many checkout lanes does the store have?",
                    answer="4",
                    accepted=("four",),
                ),
                ItemChallenge(
                    id="scavenger-item-1",
                    prompt="Find a soft toy under £5 that's in stock. Enter its item number.",
                    check=ItemCheck(max_price=5, type_contains="soft toy"),
                ),
                QuizChallenge(
                    reveal="now",
                    id="scavenger-quiz-2",
                    prompt="Which self-serve aisle holds the white BILLY bookcase?",
                    answer=ItemFact(item_no="00263850", field="aisle"),
                ),
                PriceHuntChallenge(
                    id="scavenger-cheapest",
                    prompt="Photograph the price tag of the cheapest thing you can find.",
                ),
            ),
        ),
        Round(
            id="finale",
            title="Grand Finale",
            minutes=25,
            double_points=True,
            challenges=(
                BestByDeadlineChallenge(
                    id="finale-creative",
                    prompt="Create the best team slogan photo. The admin judges.",
                ),
                QuizChallenge(
                    reveal="now",
                    id="finale-quiz-1",
                    prompt="What year was the store founded?",
                    answer="1998",
                    points=5,
                ),
            ),
        ),
    ),
)
