"""THE game content file. Edit this to change the rounds and challenges.

Teams are not content: the host creates them at runtime in the app.

How to edit:
  * Rounds: ordered list; `minutes` is the round length, `double_points` doubles its scores.
  * Challenges: pick a type -- `guess` (closest number wins), `first_correct` (first team
    to submit a correct answer gets `points_split[0]`, others `points_split[1]`),
    `best_by_deadline` (best submission at the deadline; `rank` "lowest"/"highest" or None
    for admin judging), `quiz` (text `answer`, plus optional `accepted` alternates).
  * IKEA catalogue (catalogue.py): a quiz `answer` can be `ItemFact(item_no=..., field=...)`
    (price, aisle, aisle_bin, quantity, name, type, design, measure), looked up in the loaded
    snapshot so it follows a refresh. An `item` challenge takes an item number from the price
    tag and checks it against `ItemCheck` (max/min price, in stock, self-serve, name regex,
    type, category). Without a catalogue, or for unknown items, the host decides.
  * `kind` is what teams hand in: "text", "number" or "photo" (the app shows an icon).
    quiz is always text and guess always a number; first_correct and best_by_deadline default
    to "photo" (best_by_deadline can be "number", e.g. a measured height).
  * Challenge ids must be unique across the whole game and slug-like (a-z, 0-9, - or _).
  * The content is validated at startup; a mistake here fails fast with a clear message.
"""

from skorbord.schema import (
    BestByDeadlineChallenge,
    Content,
    FirstCorrectChallenge,
    GuessChallenge,
    ItemChallenge,
    ItemCheck,
    ItemFact,
    QuizChallenge,
    Round,
)

CONTENT = Content(
    title="Store Showdown",
    rounds=(
        Round(
            id="warmup",
            title="Warm-up",
            minutes=20,
            challenges=(
                QuizChallenge(
                    id="warmup-quiz-1",
                    prompt="Which aisle sells the cheapest umbrella?",
                    answer="aisle 7",
                    accepted=("7", "seven"),
                ),
                GuessChallenge(
                    id="warmup-guess-1",
                    prompt="How many items are on the top shelf of the front display?",
                    answer=42,
                ),
                FirstCorrectChallenge(
                    id="warmup-photo-1",
                    prompt="Team selfie with the most expensive item in the store.",
                ),
                QuizChallenge(
                    id="warmup-quiz-2",
                    prompt="What colour are the shopping baskets?",
                    answer="red",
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
                    id="scavenger-quiz-2",
                    prompt="Which self-serve aisle holds the white BILLY bookcase?",
                    answer=ItemFact(item_no="00263850", field="aisle"),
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
                    id="finale-quiz-1",
                    prompt="What year was the store founded?",
                    answer="1998",
                    points=5,
                ),
            ),
        ),
    ),
)
