"""Unlock codes: short words that give wardrobe items as gifts.

Only a hash of each code is kept here, so reading the source doesn't give
the codes away. A code is matched ignoring case, spaces and dashes, so
"Mew-mew", "mew mew" and "MEWMEW" are the same code. Don't write a real
code anywhere in the repository, tests included.

To add a code, pick the word, run

    python -c "import unlock_codes; print(unlock_codes.code_hash('YOUR CODE'))"

and map the printed hash to the item IDs it gives, or to ``EVERY_ITEM`` for
the whole wardrobe (redeeming it again picks up items added since). Code-only
items use the ``"code"`` metric in ``cat_accessories.py`` and stay hidden until
redeemed.
"""

from __future__ import annotations

import hashlib
import re

from cat_accessories import ACCESSORIES

# Long enough for any code we hand out; longer input is never a code.
MAX_CODE_LENGTH = 32
_SALT = "cat-type:"

# Every wardrobe item there is, secret rewards and gifts included.
EVERY_ITEM = tuple(item.id for item in ACCESSORIES)

# sha256("cat-type:" + normalized code) -> the item IDs it unlocks.
CODES: dict[str, tuple[str, ...]] = {
    "9f16995655250c6cfd3f2a1af76a872d31a38cb1f21354d73ed235876d5d625c": ("paw-print-tee",),
    "010327560cf70999dd59bf351b2e587a592f3d2ba14db434c08b654c0c4d1002": ("flower-crown",),
    "042f3d92b6072f81d52fee43ca2f7238f4f04fff305bdd1f0c234a28c2192425": ("monocle",),
    "2fe172755cbe1f069081e8161c6887875a7f87d9f95cc87d1c37bb09fb9e76f3": EVERY_ITEM,
}


def normalize_code(code: object) -> str:
    """Upper case with spaces, dashes and underscores removed."""
    if not isinstance(code, str):
        return ""
    return re.sub(r"[\s\-_]+", "", code).upper()


def code_hash(code: str) -> str:
    return hashlib.sha256((_SALT + normalize_code(code)).encode("utf-8")).hexdigest()


def items_for_code(code: object) -> tuple[str, ...]:
    """The item IDs ``code`` unlocks; empty for anything that isn't a code."""
    normalized = normalize_code(code)
    if not normalized or len(normalized) > MAX_CODE_LENGTH:
        return ()
    return CODES.get(code_hash(normalized), ())
