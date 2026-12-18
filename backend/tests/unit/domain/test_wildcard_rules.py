"""The Wildcard's restriction catalog (context/WILDCARD_PLAN.md): the draw and `fits`."""

import json
from collections import Counter
from decimal import Decimal
from pathlib import Path
from random import Random

import pytest

from app.domain import wildcard as wc
from app.domain.wildcard import Profile

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "finnhub"


def counts(**letters):
    """starts from letter=count; lengths all comfortably above the floor."""
    return {k.upper(): v for k, v in letters.items()}, {2: 400, 3: 2000, 4: 3000}


# --- the catalog ----------------------------------------------------------------------------


def test_ticker_letters_ignore_the_class_dash():
    assert wc.ticker_letters("BRK-B") == "BRK"
    assert wc.ticker_letters("aapl") == "AAPL"


def test_count_tickers_counts_letters_before_the_dash():
    starts, lengths = wc.count_tickers(["BRK-B", "BA", "AAPL", "MSFT"])
    assert starts == {"B": 2, "A": 1, "M": 1}
    assert lengths == {3: 1, 2: 1, 4: 2}


def test_ticker_rules_need_150_stocks():
    starts, lengths = {"A": 150, "Q": 149}, {2: 149, 3: 150, 4: 900}
    rules = wc.candidate_rules(starts, lengths, finnhub=False)
    labels = [r.label for r in rules]
    assert labels == ["Tickers starting with A", "Three-letter tickers", "Four-letter tickers"]


def test_finnhub_rules_only_with_finnhub():
    starts, lengths = counts(a=500)
    without = {r.kind for r in wc.candidate_rules(starts, lengths, finnhub=False)}
    with_key = {r.kind for r in wc.candidate_rules(starts, lengths, finnhub=True)}
    assert without == {wc.TICKER_STARTS, wc.TICKER_LENGTH}
    assert with_key == set(wc.KINDS)


def test_labels():
    assert wc.sector_rule("technology").label == "Technology stocks only"
    assert wc.market_cap_rule("under_2b").label == "Companies worth under $2 billion"
    assert wc.ticker_length_rule(4).label == "Four-letter tickers"


# --- the draw -------------------------------------------------------------------------------


def test_draw_never_repeats_last_weeks_kind():
    rules = wc.candidate_rules(*counts(a=500, b=500), finnhub=True)
    for seed in range(200):
        assert wc.draw(rules, wc.SECTOR, Random(seed)).kind != wc.SECTOR


def test_draw_picks_each_other_kind_about_equally():
    rules = wc.candidate_rules(*counts(a=500, b=500), finnhub=True)
    kinds = Counter(wc.draw(rules, wc.SECTOR, Random(seed)).kind for seed in range(3000))
    assert set(kinds) == {wc.TICKER_STARTS, wc.TICKER_LENGTH, wc.MARKET_CAP}
    assert all(800 < n < 1200 for n in kinds.values())


def test_draw_without_finnhub_is_ticker_rules_only():
    rules = wc.candidate_rules(*counts(a=500), finnhub=False)
    drawn = {wc.draw(rules, None, Random(seed)).kind for seed in range(100)}
    assert drawn == {wc.TICKER_STARTS, wc.TICKER_LENGTH}


def test_draw_repeats_a_kind_only_when_nothing_else_is_left():
    rules = [wc.ticker_starts_rule("A"), wc.ticker_starts_rule("B")]
    assert wc.draw(rules, wc.TICKER_STARTS, Random(1)).kind == wc.TICKER_STARTS


def test_draw_is_the_same_for_a_seed_whatever_the_order():
    rules = wc.candidate_rules(*counts(a=500, b=500, c=500), finnhub=True)
    assert wc.draw(rules, None, Random(7)) == wc.draw(list(reversed(rules)), None, Random(7))


def test_a_reroll_never_draws_the_current_rule_again():
    a, b = wc.ticker_starts_rule("A"), wc.ticker_starts_rule("B")
    for seed in range(50):
        assert wc.draw([a, b], None, Random(seed), exclude=a) == b


def test_nothing_to_draw():
    with pytest.raises(wc.NoRuleError):
        wc.draw([], None, Random(1))
    with pytest.raises(wc.NoRuleError):
        a = wc.ticker_starts_rule("A")
        wc.draw([a], None, Random(1), exclude=a)


# --- fits -----------------------------------------------------------------------------------


def test_ticker_rules():
    a, three, four = wc.ticker_starts_rule("A"), wc.ticker_length_rule(3), wc.ticker_length_rule(4)
    assert wc.fits(a, "AAPL") and not wc.fits(a, "MSFT")
    assert wc.fits(three, "BRK-B") and not wc.fits(four, "BRK-B")
    assert wc.fits(four, "AAPL")
    assert wc.fits(wc.ticker_starts_rule("B"), "BRK-B")


def test_ticker_rules_need_no_profile():
    assert wc.fits(wc.ticker_length_rule(4), "AAPL", None)
    assert not wc.needs_profile(wc.ticker_length_rule(4))
    assert wc.needs_profile(wc.sector_rule("technology"))
    assert wc.needs_profile(wc.market_cap_rule("under_2b"))


def test_sector_and_cap_rules_need_a_profile():
    with pytest.raises(wc.ProfileNeededError):
        wc.fits(wc.sector_rule("technology"), "AAPL", None)


def test_market_cap_bands():
    small = Profile("Technology", Decimal("1999999999"))
    edge = Profile("Technology", Decimal("2000000000"))
    huge = Profile("Technology", Decimal("3000000000000"))
    under_2b, over_200b = wc.market_cap_rule("under_2b"), wc.market_cap_rule("over_200b")
    assert wc.fits(under_2b, "X", small)
    assert not wc.fits(under_2b, "X", edge)
    assert wc.fits(over_200b, "X", huge) and not wc.fits(over_200b, "X", small)
    assert not wc.fits(under_2b, "X", Profile("Technology", None))


def test_unknown_industry_fits_no_sector():
    for group in wc.SECTOR_GROUPS:
        assert not wc.fits(wc.sector_rule(group), "X", Profile(None, None))
        assert not wc.fits(wc.sector_rule(group), "X", Profile("Real Estate", None))


def test_no_industry_is_in_two_groups():
    seen = [i for _, industries in wc.SECTOR_GROUPS.values() for i in industries]
    assert len(seen) == len(set(seen))


def _profile(name: str) -> Profile:
    body = json.loads((FIXTURES / f"profile_{name}.json").read_text())["json"]
    cap = body.get("marketCapitalization")
    return Profile(
        body.get("finnhubIndustry"),
        Decimal(str(cap)) * 1_000_000 if cap is not None else None,
    )


@pytest.mark.parametrize(
    ("name", "group"),
    [
        ("aapl", "technology"),
        ("msft", "technology"),
        ("nvda", "technology"),
        ("t", "technology"),
        ("jnj", "health_care"),
        ("amgn", "health_care"),
        ("jpm", "financials"),
        ("brk_b", "financials"),
        ("xom", "energy_utilities"),
        ("nee", "energy_utilities"),
        ("ko", "consumer"),
        ("amzn", "consumer"),
        ("tsla", "consumer"),
        ("nflx", "consumer"),
        ("cat", "industrials"),
        ("ba", "industrials"),
        ("ups", "industrials"),
        ("dow", "industrials"),
        ("fcx", "industrials"),
        ("pld", None),  # Real Estate: no group
        ("unknown", None),  # Finnhub answered {}
    ],
)
def test_recorded_profiles_map_to_their_group(name, group):
    profile = _profile(name)
    assert wc.sector_group(profile.industry) == group
    for g in wc.SECTOR_GROUPS:
        assert wc.fits(wc.sector_rule(g), name.upper(), profile) == (g == group)


def test_recorded_market_caps():
    assert wc.fits(wc.market_cap_rule("over_200b"), "AAPL", _profile("aapl"))
    assert not wc.fits(wc.market_cap_rule("over_200b"), "DOW", _profile("dow"))
    assert not wc.fits(wc.market_cap_rule("under_10b"), "DOW", _profile("dow"))
