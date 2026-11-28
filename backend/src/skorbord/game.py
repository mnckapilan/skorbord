"""THE game content file. Edit this to change the rounds and challenges.

Teams are not content: the host creates them at runtime in the app.

How to edit:
  * Rounds: ordered list; `minutes` is the round length, `double_points` doubles its scores.
  * Points are in tens: a plain challenge is worth 10 (`points`), so harder ones can be worth
    20, 30, 50 and hunts rank smoothly.
  * Challenges: pick a type -- `guess` (closest number wins: `places`, default (30, 10), so the
    closest team gets 30, the next 10, ties share; `answer` a number or an `ItemFact`),
    `first_correct` (a race: `points_split`, default (30, 20, 10), gives the first team to
    submit a correct answer 30, the second 20, everyone after 10; ties share),
    `best_by_deadline` (best submission at the deadline; `rank` "lowest"/"highest" or None
    for admin judging), `quiz` (text `answer`, plus optional `accepted` alternates).
  * Quiz answers: an exact (normalized) match with `answer`/`accepted` counts instantly.
    Anything else is judged by an LLM when `judge="llm"` (the default), so fuzzy answers count
    ("the 7th aisle" = "aisle 7"); `judge="exact"` never calls the model, so only exact
    matches score. `criteria` (optional, private) is extra guidance for the judge, e.g.
    "any answer naming aisle 7 counts; the aisle number matters". Both stay out of the
    public view, like the answer.
  * Photo challenges (`first_correct` / `best_by_deadline` with kind "photo") are answered with
    an upload. `judge` decides how: "llm" (default for first_correct) asks the vision model,
    with the optional private `criteria` as guidance ("the price tag must be visible"); unsure
    goes to the host. "none" (default for best_by_deadline) counts on upload; "host" waits for
    the host. The host can always overrule, and a rejected photo can be retried.
  * IKEA catalogue (catalogue.py; see scripts/ikea/README.md):
      - a quiz `answer` can be `ItemFact(item_no=..., field=...)` (price, aisle, aisle_bin,
        quantity, name, type, design, measure). A match with the loaded catalogue counts at
        once; otherwise the LLM judges with the catalogue's value as the expected answer.
      - `item` challenges: teams type an item number from the price tag (kind "text") or
        photograph the tag (kind "photo", read by the model); the item is checked against
        `ItemCheck` (max/min price, in stock, self-serve, set or single, name regex, type,
        category). `points_split` makes it a race (points by finishing order).
      - `price_hunt`: teams photograph a price tag; the model reads it, the catalogue confirms
        the item and price, `rank` "lowest" (cheapest wins) or "highest". Points are relative
        to the best team (`points`, default 50, then points x best / theirs, at least 1) and
        teams may send a better tag while the round runs. A tag the model can't read asks
        the team to retake it. `measure="saving"` ranks by the catalogue's previous price
        minus the price instead (an item without one goes to the host).
      Unknown items or no catalogue loaded: the host decides.
  * Several photos: `photos=("Price tag", "Someone sitting on it")` asks for one photo per
    label, in order. The model sees them all (with `criteria`); a price tag is always first.
  * Changing answers: every challenge can be answered again while its round runs (the latest
    counts, every attempt is kept). `locks` says when that stops: "never" (default; questions
    and hunts), "when_correct" (default for item and first_correct: a find locks once it counts)
    or "on_submit" (one try). `reveal` says when teams see if they're right: "end" (default for
    quiz and guess, so answers can't be brute-forced) or "now" (default for the rest).
  * Solutions: `solution="KIVIK"` (private) is what the results show as the answer once the
    round is over. Quiz and guess answers show without it; finds and hunts need it (otherwise
    the results show only what teams found). Facts that come from the catalogue can change
    when it's refreshed: re-check them on game morning.
  * Hints: `hint="..."` (private) with `hint_cost` (default 10). A team that asks for it sees
    it and loses `hint_cost` points, whatever happens to their answer.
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
    GameFact,
    GuessChallenge,
    ItemChallenge,
    ItemCheck,
    ItemFact,
    PriceHuntChallenge,
    QuizChallenge,
    Round,
)

# Facts below were checked against the Croydon snapshot of 2026-11-28 (store 144). ItemFact
# answers follow the loaded catalogue; refresh it on game morning (see the roadmap).
FRAKTA_LARGE = "20611108"  # FRAKTA carrier bag, large, blue: ~21,000 in stock
BILLY_WHITE = "00263850"  # BILLY bookcase 80x28x202 white: ~120 in stock
KALLAX_WHITE = "00275848"  # KALLAX shelving unit 42x147 white: aisle 00, bin 03
MALM_HIGH_DOUBLE = "29006978"  # MALM bed frame, high, white/Luröy, Standard Double: 3 packages
NOJIG = "60477037"  # NOJIG organiser: £0.25, the cheapest thing in the store

CONTENT = Content(
    title="Skorbord: IKEA Croydon",
    rounds=(
        # A quick check that every phone can join, type, guess and send a photo.
        Round(
            id="warmup",
            title="Warm-up",
            minutes=10,
            challenges=(
                GuessChallenge(
                    id="warmup-players",
                    prompt="How many players are in the game right now? The Board tab lists them.",
                    answer=GameFact(game="players"),  # counted when it's scored
                    places=(10,),  # every guess that's closest scores; it's a phone check
                    reveal="now",
                ),
                QuizChallenge(
                    id="warmup-store",
                    prompt="Which IKEA are you in right now?",
                    answer="Croydon",
                    accepted=("IKEA Croydon",),
                    criteria="Any answer naming the Croydon store counts.",
                    reveal="now",
                ),
                FirstCorrectChallenge(
                    id="warmup-logo",
                    prompt="Take a photo of the IKEA logo.",
                    criteria="Any IKEA logo counts: a sign, a bag, a price tag, a catalogue.",
                    points_split=(10,),  # no race: every team gets 10
                ),
                BestByDeadlineChallenge(
                    id="warmup-selfie",
                    prompt="Take a team selfie.",
                    points=10,
                ),
            ),
        ),
        Round(
            id="main",
            title="The Hunt",
            minutes=75,
            challenges=(
                GuessChallenge(
                    id="frakta-stock",
                    prompt="How many big blue FRAKTA bags does this store have in stock right "
                    "now? Closest team wins.",
                    answer=ItemFact(item_no=FRAKTA_LARGE, field="quantity"),
                    places=(40, 20),  # thousands in stock: a wild guess
                ),
                ItemChallenge(
                    id="palindrome",
                    prompt="Only one product name in the whole IKEA catalogue is a palindrome. "
                    "Find it and photograph its price tag.",
                    kind="photo",
                    check=ItemCheck(name_pattern=r"^KIVIK\b", in_stock=None),
                    solution="KIVIK (the sofa range)",
                    points_split=(40, 25, 15),
                    hint="You can sit on it!",
                ),
                ItemChallenge(
                    id="starts-with-z",
                    prompt="Find a product whose name starts with Z and photograph its price "
                    "tag. There are only 2 in the store. Good luck.",
                    kind="photo",
                    check=ItemCheck(name_pattern="^Z"),
                    solution="ZEBRASÄV pendant lamp or ZAMIOCULCAS potted plant",
                    points_split=(50, 30, 20),  # only 2 in the store
                    hint="One is a houseplant, the other hangs from the ceiling.",
                ),
                FirstCorrectChallenge(
                    id="kapilans-house",
                    prompt="Team photo with an item Kapilan definitely has in his house.",
                    judge="host",  # only Kapilan knows
                    points_split=(20, 15, 10),  # a fun one, not a hard one
                ),
                GuessChallenge(
                    id="billy-stock",
                    prompt="How many white BILLY bookcases (80x28x202 cm) are in stock here "
                    "right now? Closest team wins.",
                    answer=ItemFact(item_no=BILLY_WHITE, field="quantity"),
                ),
                PriceHuntChallenge(
                    id="dearest-seat",
                    prompt="The most expensive thing you can sit on: photograph its price tag, "
                    "then a teammate sitting on it. Dearest wins.",
                    rank="highest",
                    photos=("Price tag", "Teammate sitting on it"),
                    criteria="Photo 2 must show a person sitting on the item whose tag is in "
                    "photo 1: a sofa, chair, stool, bench, bed and so on. For a set (e.g. a "
                    "table and chairs), sitting on one of its chairs counts.",
                    points=40,
                ),
                PriceHuntChallenge(
                    id="biggest-saving",
                    prompt="Find the biggest saving: photograph a price tag with a new lower "
                    "price. The more money saved, the more points.",
                    rank="highest",
                    measure="saving",
                    solution="SEGERÖN outdoor table and 6 chairs: £300 off",
                ),
                PriceHuntChallenge(
                    id="cheapest-lamp",
                    prompt='Photograph the price tag of the cheapest item with "lamp" in its '
                    "product type.",
                    check=ItemCheck(in_stock=None, type_contains="lamp"),
                    solution="FÖRUT pendant/ceiling lamp hook, £0.75",
                    points=40,
                ),
                ItemChallenge(
                    id="soft-toy",
                    prompt="Find a soft toy under £5 and photograph its price tag.",
                    kind="photo",
                    check=ItemCheck(max_price=5, type_contains="soft toy"),
                    points=20,  # easy, near the exit
                ),
                QuizChallenge(
                    id="kallax-aisle",
                    prompt="Which aisle and bin hold the white KALLAX shelving unit (42x147 cm)?",
                    answer=ItemFact(item_no=KALLAX_WHITE, field="aisle_bin"),
                    criteria="Both the aisle and the bin number must be right.",
                    points=30,  # needs a walk to the self-serve area
                ),
                GuessChallenge(
                    id="malm-packages",
                    prompt="How many packages does a white MALM high bed frame (double) come "
                    "in? Closest team wins.",
                    answer=ItemFact(item_no=MALM_HIGH_DOUBLE, field="packages"),
                    places=(20, 10),  # small numbers: easy to get close
                ),
                ItemChallenge(
                    id="long-name",
                    prompt="Find a product whose name is at least 20 characters long (spaces "
                    "count). Photograph its price tag, then a teammate trying to say it.",
                    kind="photo",
                    check=ItemCheck(name_pattern=r"^[^/]{20,}$", in_stock=None),
                    points_split=(30, 20, 10),
                    photos=("Price tag", "Teammate saying the name"),
                    criteria="Photo 2 must show a person with the product from photo 1; any "
                    "pose counts.",
                    hint="Have a look at the houseplants.",
                ),
                PriceHuntChallenge(
                    id="cheapest-christmas",
                    prompt="Find the cheapest thing in the Christmas Shop. Photograph its price "
                    "tag, then your team in a festive pose with it.",
                    check=ItemCheck(in_stock=None, category="Christmas Shop"),
                    solution="VINTERSAGA chocolate tablet, £1.95, if it's on sale here; else a "
                    "VINTERFINT children's hat or SMÅLOM LED candle, £2.00",
                    photos=("Price tag", "Festive team photo"),
                    criteria="Photo 2 must show people with the item from photo 1.",
                ),
                GuessChallenge(
                    id="vinterfint-count",
                    prompt="How many different VINTERFINT Christmas products does IKEA UK sell "
                    "(colours don't count separately)? Closest team wins.",
                    answer=204,  # the 2026-11-28 snapshot, colour variants not counted
                ),
                GuessChallenge(
                    id="cheapest-price",
                    prompt="What does the cheapest thing for sale in this store cost, in "
                    "pounds? Closest team wins.",
                    answer=ItemFact(item_no=NOJIG, field="price"),
                ),
            ),
        ),
    ),
)
