"""What tokens would cost at the makers' public API prices (prices.json). Every request is counted by its own model and
size. A model without a known price is never guessed: its tokens are counted as not priced."""

import json
import re

from . import config

KNOWN = json.loads((config.PACKAGE / "prices.json").read_text(encoding="utf-8"))["models"]
KNOWN |= {name: {"per_million": five} for name, five in config.PLACES["prices"].items()}
LONG, FAST = " long", " fast"


def kind(model, size, fast=False):
    """Under which name a request is kept. size: all it read, which decides the price of some models."""
    name = re.sub(r"-20\d{6}$|\[\w+\]$", "", model or "")
    above = KNOWN.get(name, {}).get("above")
    return name + (LONG if above and size > above["tokens"] else "") + (FAST if fast else "")


def model_of(kind):
    return kind.removesuffix(FAST).removesuffix(LONG)


def price(kind):
    """Dollars for a million tokens: new input, input kept for minutes, for hours, read again, and output."""
    name = kind.removesuffix(FAST)
    known = KNOWN.get(name.removesuffix(LONG))
    if not known or (kind.endswith(FAST) and "fast" not in known):
        return None
    five = known["above"]["per_million"] if name.endswith(LONG) and "above" in known else known["per_million"]
    return [p * known["fast"] for p in five] if kind.endswith(FAST) else five


def worth(bill):
    """Dollars, and how many tokens they are for. bill: five sums of tokens for each kind."""
    dollars = tokens = 0
    for kind, five in bill.items():
        if each := price(kind):
            dollars += sum(n * p for n, p in zip(five, each, strict=True)) / 1e6
            tokens += sum(five)
    return dollars, tokens
