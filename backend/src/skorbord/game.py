"""THE game content file. Edit this to change the rounds and challenges.

Teams are not content: the host creates them at runtime in the app.

How to edit:
  * Rounds: ordered list; `minutes` is the round length, `double_points` doubles its scores.
  * Challenges: pick a type -- `guess` (closest number wins), `first_correct` (first team
    to submit a correct answer gets `points_split[0]`, others `points_split[1]`),
    `best_by_deadline` (best submission at the deadline; `rank` "lowest"/"highest" or None
    for admin judging), `quiz` (text `answer`, plus optional `accepted` alternates).
  * Challenge ids must be unique across the whole game and slug-like (a-z, 0-9, - or _).
  * The content is validated at startup; a mistake here fails fast with a clear message.
"""

from skorbord.schema import (
    BestByDeadlineChallenge,
    Content,
    FirstCorrectChallenge,
    GuessChallenge,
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
                    prompt="Build the tallest stable tower from store products.",
                    rank="highest",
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
