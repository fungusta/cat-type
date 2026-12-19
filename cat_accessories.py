"""Shared accessory catalog; independent of rendering and saved progression."""

import random
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Accessory:
    id: str
    name: str
    slot: str
    achievement: str
    metric: str
    target: int
    hidden: bool = False


# Wardrobe order. Each slot holds one kind of thing: "neck" is worn around
# the neck (collars, scarves, ties), "body" is clothing over the chest.
ACCESSORY_SLOTS = ("hat", "glasses", "neck", "body", "back", "ears")
SLOT_LABELS = {
    "hat": "Hats", "glasses": "Glasses", "neck": "Neckwear", "body": "Outfits",
    "back": "Back accessories", "ears": "Ear accessories",
}


ACCESSORIES = (
    # Total typing milestones, from the first session to long-term goals.
    Accessory("ribbon-clip", "Ribbon clip", "ears", "A Little Flair", "keystrokes", 250),
    Accessory("round-glasses", "Round glasses", "glasses", "First Steps", "keystrokes", 1_000),
    Accessory("bell-collar", "Bell collar", "neck", "Bells and Whiskers", "keystrokes", 2_500),
    Accessory("striped-tee", "Striped tee", "body", "Earned Your Stripes", "keystrokes", 4_000),
    Accessory("bow-tie", "Bow tie", "neck", "Helping Paw", "keystrokes", 5_000),
    Accessory("headphones", "Headphones", "ears", "In the Zone", "keystrokes", 7_500),
    Accessory("beanie", "Beanie", "hat", "Getting Comfortable", "keystrokes", 10_000),
    Accessory("leaf-sprout", "Leaf sprout", "ears", "Growing Together", "keystrokes", 15_000),
    Accessory("heart-glasses", "Heart glasses", "glasses", "Love Letters", "keystrokes", 20_000),
    Accessory("star-glasses", "Star glasses", "glasses", "Star Typist", "keystrokes", 25_000),
    Accessory("fish-necklace", "Fish necklace", "neck", "Catch of the Day", "keystrokes", 35_000),
    Accessory("frog-hat", "Frog hat", "hat", "Hop To It", "keystrokes", 40_000),
    Accessory("party-hat", "Party hat", "hat", "Cause for Celebration", "keystrokes", 50_000),
    Accessory("raincoat", "Raincoat", "body", "Come Rain or Shine", "keystrokes", 60_000),
    Accessory("travel-satchel", "Travel satchel", "back", "Packed for Adventure", "keystrokes", 75_000),
    Accessory("crown", "Crown", "hat", "Keyboard Royalty", "keystrokes", 100_000),
    Accessory("chef-hat", "Chef's hat", "hat", "Cooking Up Words", "keystrokes", 125_000),
    Accessory("pixel-glasses", "Pixel glasses", "glasses", "Pixel Purrfect", "keystrokes", 150_000),
    Accessory("suit-and-tie", "Suit and tie", "body", "Business Casual", "keystrokes", 200_000),
    Accessory("wizard-hat", "Wizard hat", "hat", "Spellbound", "keystrokes", 250_000),
    Accessory("balloon-bunch", "Balloon bunch", "back", "Super Typist", "keystrokes", 350_000),
    Accessory("dragon-wings", "Dragon wings", "back", "Here Be Dragons", "keystrokes", 500_000),
    Accessory("tuxedo", "Tuxedo", "body", "Black Tie Affair", "keystrokes", 750_000),
    Accessory("golden-wings", "Golden wings", "back", "Million Meows", "keystrokes", 1_000_000),
    Accessory("rainbow", "Rainbow", "back", "Legendary Companion", "keystrokes", 2_000_000),
    # Active days are cumulative, never a consecutive-day streak.
    Accessory("daisy-clip", "Daisy clip", "ears", "Budding Friendship", "days", 3),
    Accessory("sunglasses", "Sunglasses", "glasses", "Regular Companion", "days", 7),
    Accessory("cozy-sweater", "Cozy sweater", "body", "Sweater Weather", "days", 10),
    Accessory("aviator-goggles", "Aviator goggles", "glasses", "Taking Flight", "days", 14),
    Accessory("flower-lei", "Flower lei", "neck", "Island Time", "days", 21),
    Accessory("red-bandana", "Red bandana", "neck", "Daily Purr", "days", 30),
    Accessory("fishing-hat", "Fishing hat", "hat", "Gone Fishing", "days", 45),
    Accessory("overalls", "Overalls", "body", "Hard at Work", "days", 50),
    Accessory("sailor-hat", "Sailor hat", "hat", "Steady Sailing", "days", 60),
    Accessory("fishing-rod", "Fishing rod", "back", "Reel Dedication", "days", 75),
    Accessory("paper-parasol", "Paper parasol", "back", "Faithful Feline", "days", 100),
    Accessory("cowboy-hat", "Cowboy hat", "hat", "Saddle Up", "days", 150),
    Accessory("laurel-wreath", "Laurel wreath", "hat", "A Year of Purrs", "days", 365),
    # Christmas: different days typed during any December, across years.
    Accessory("santa-hat", "Santa hat", "hat", "Ho Ho Ho", "december_days", 1),
    Accessory("holly-sprig", "Holly sprig", "ears", "Deck the Halls", "december_days", 3),
    Accessory("holiday-sweater", "Holiday sweater", "body", "Jolly Jumper", "december_days", 5),
    Accessory("candy-cane-scarf", "Candy cane scarf", "neck", "Candy Cane Lane", "december_days", 7),
    Accessory("reindeer-antlers", "Reindeer antlers", "hat", "Twelve Days of Typing", "december_days", 12),
    Accessory("gift-sack", "Gift sack", "back", "Special Delivery", "december_days", 20),
    # Discoveries are omitted from both tabs until earned.
    Accessory("angel-wings", "Angel wings", "back", "Nine Lives", "days", 9, hidden=True),
    Accessory("moon-pendant", "Moon pendant", "neck", "Night Owl", "night_keystrokes", 1_000, hidden=True),
    Accessory("sunflower-clip", "Sunflower clip", "ears", "Early Bird", "early_keystrokes", 1_000, hidden=True),
    Accessory("cozy-scarf", "Cozy scarf", "neck", "Welcome Back", "return_gap", 7, hidden=True),
    Accessory("beta-bandana", "Beta bandana", "neck", "Beta Buddy", "beta", 1, hidden=True),
    Accessory("shooting-star-clip", "Shooting star clip", "ears", "Written in the Stars", "night_keystrokes", 10_000, hidden=True),
    Accessory("sunrise-scarf", "Sunrise scarf", "neck", "Rise and Shine", "early_keystrokes", 10_000, hidden=True),
    Accessory("butterfly-wings", "Butterfly wings", "back", "Metamorphosis", "days", 42, hidden=True),
    # Gifts: only an unlock code (see unlock_codes.py) earns these, so they
    # stay out of sight until redeemed.
    Accessory("paw-print-tee", "Paw print tee", "body", "Paws for Thought", "code", 1, hidden=True),
    Accessory("flower-crown", "Flower crown", "hat", "In Full Bloom", "code", 1, hidden=True),
    Accessory("monocle", "Monocle", "glasses", "Quite Distinguished", "code", 1, hidden=True),
)
ACCESSORY_BY_ID = {item.id: item for item in ACCESSORIES}

# Items that changed slot, and the slot saved settings may still hold them in.
FORMER_SLOTS = {"suit-and-tie": "neck", "tuxedo": "neck"}

# One short line per accessory for its wardrobe tile, in the calm product
# voice with the occasional dry cat aside.
ACCESSORY_BLURBS = {
    "ribbon-clip": "A small bow for big ideas.",
    "round-glasses": "For reading the fine print.",
    "bell-collar": "Announces every arrival.",
    "bow-tie": "Dressed for the meeting.",
    "beanie": "Warm ears, cool head.",
    "leaf-sprout": "It's growing on you.",
    "star-glasses": "Only sees the bright side.",
    "party-hat": "Celebrates on cue.",
    "travel-satchel": "Packed with snacks, mostly.",
    "crown": "Rules the keyboard kindly.",
    "pixel-glasses": "Rendered in crisp 8-bit.",
    "wizard-hat": "Casts typing spells.",
    "dragon-wings": "Mostly for show. Mostly.",
    "golden-wings": "A million keys, gilded.",
    "rainbow": "Every colour, well earned.",
    "daisy-clip": "Picked on day three.",
    "sunglasses": "Too cool to blink.",
    "aviator-goggles": "Cleared for takeoff.",
    "red-bandana": "A month of good habits.",
    "sailor-hat": "Smooth sailing ahead.",
    "paper-parasol": "Shade for the long haul.",
    "laurel-wreath": "A year, well typed.",
    "angel-wings": "Nine lives, all yours.",
    "moon-pendant": "Glows after midnight.",
    "sunflower-clip": "Up before the sun.",
    "cozy-scarf": "Glad you're back.",
    "beta-bandana": "Tried it first.",
    "shooting-star-clip": "Make a wish.",
    "sunrise-scarf": "Wrapped in first light.",
    "butterfly-wings": "Changed, for the better.",
    "headphones": "Tuned in, tuned out.",
    "heart-glasses": "Sees everything fondly.",
    "fish-necklace": "Dinner, worn proudly.",
    "frog-hat": "Ribbit, but make it cozy.",
    "chef-hat": "Cooks up a fresh draft.",
    "suit-and-tie": "Dressed for the big pitch.",
    "balloon-bunch": "Up, up and away. Almost.",
    "tuxedo": "Black tie, white paws.",
    "flower-lei": "Three weeks of aloha.",
    "fishing-hat": "Gone fishing. Back soon.",
    "fishing-rod": "Patience, on a string.",
    "cowboy-hat": "Rides the home row.",
    "santa-hat": "Checked the list twice.",
    "holly-sprig": "Festive, but prickly.",
    "candy-cane-scarf": "Striped, and slightly minty.",
    "reindeer-antlers": "Leads the sleigh, then naps.",
    "gift-sack": "Mostly yarn, oddly enough.",
    "striped-tee": "Horizontal, like a good nap.",
    "cozy-sweater": "Knitted for long sessions.",
    "overalls": "Pockets for every snack.",
    "raincoat": "Ready for any forecast.",
    "holiday-sweater": "Itchy, but festive.",
    "paw-print-tee": "A gift, with paws.",
    "flower-crown": "Freshly picked, never wilts.",
    "monocle": "Inspects every keystroke.",
}


def visible_accessories(unlocked: set[str]) -> tuple[Accessory, ...]:
    return tuple(item for item in ACCESSORIES if not item.hidden or item.id in unlocked)


def mixed_outfit(
    unlocked: set[str],
    outfit: dict[str, str],
    choice: Callable[[list[str]], str] = random.choice,
) -> dict[str, str]:
    """One unlocked accessory per slot; a slot with nothing unlocked keeps its value."""
    visible = visible_accessories(unlocked)
    mixed = dict(outfit)
    for slot in ACCESSORY_SLOTS:
        choices = [item.id for item in visible if item.slot == slot and item.id in unlocked]
        if choices:
            mixed[slot] = choice(choices)
    return mixed


def normalize_accessory(value: object, slot: str) -> str:
    item = ACCESSORY_BY_ID.get(value) if isinstance(value, str) else None
    return item.id if item is not None and item.slot == slot else "none"
