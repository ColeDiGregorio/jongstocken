"""Admin commands for Cole (context/PLAN.md: open the first week, recompute, refetch,
rename or delist a ticker), plus a few for running and checking jobs by hand.

Docker:  docker compose exec worker python -m app.cli <command> ...
Local:   cd backend && uv run python -m app.cli <command> ...

Commands:
  open-first-week DATE         load the ticker list and open the week containing DATE
  sync-tickers                 reload the allowed-ticker list
  weeks                        list weeks and their status
  run JOB                      run one job now (snapshot_live, lock_week, fetch_prices,
                               reconcile, finalize_week, spin_wheel, score_wheel,
                               draw_wildcard, score_wildcard, settle_kalshi)
  flags                        stocks that failed their last two trading days
  rename OLD NEW               the stock changed ticker; positions follow it
  delist TICKER LAST_DAY       the stock stopped trading after LAST_DAY (YYYY-MM-DD)
  refetch TICKER FIRST [LAST]  download prices again and overwrite what is stored
  recompute                    rebuild every final week's results (and the Wheel's and
                               the Wildcard's) from stored prices
  spin WEEK_ID                 spin the Wheel by hand for a locked or final week it missed
  wildcard reroll WEEK_ID      draw a new Wildcard rule (week open, no Wildcard picks yet)
  kalshi-import FILE --player NAME [--check]
                               once: a player's earlier Kalshi paper bets (KX-D14), all or
                               nothing; --check lists them and saves nothing

Uses PRICE_PROVIDER and the same rate caps as the worker (counted separately per process).

Dev only (ENV=dev): `--now 2026-12-07T16:00-05:00` runs a command as if it were that moment,
to walk through a week by hand with the fake provider.
"""

import argparse
import sys
from collections.abc import Sequence
from datetime import UTC, date, datetime

from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import repositories as repo
from app.db.session import get_engine
from app.domain.calendar import EASTERN, last_closed_session, to_eastern
from app.jobs.runner import JOBS, run_job
from app.providers import get_provider
from app.providers.base import PriceProvider, ProviderError
from app.services import admin, kalshi_import, results, wheel, wildcard
from app.services.errors import InvalidInputError, NotFoundError, ServiceError
from app.services.fetching import find_flags
from app.services.lifecycle import open_first_week
from app.services.prices import refetch_prices
from app.services.tickers import sync_supported_tickers


def _day(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a date (YYYY-MM-DD): {text!r}") from None


def _moment(text: str) -> datetime:
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a time (ISO 8601): {text!r}") from None
    if moment.tzinfo is None:
        raise argparse.ArgumentTypeError("give a UTC offset, e.g. 2026-12-07T16:00-05:00")
    return moment


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m app.cli", description="jongstocken admin")
    p.add_argument("--now", type=_moment, help="dev only: act as if it were this time (ISO)")
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("open-first-week", help="load tickers and open the game's first week")
    s.add_argument("date", type=_day, help="any day in the week, e.g. its Tuesday")
    sub.add_parser("sync-tickers", help="reload the allowed-ticker list")
    sub.add_parser("weeks", help="list weeks and their status")
    s = sub.add_parser("run", help="run one job now")
    s.add_argument("job", choices=sorted(JOBS))
    sub.add_parser("flags", help="stocks that failed their last two trading days")
    s = sub.add_parser("rename", help="a stock changed ticker")
    s.add_argument("old")
    s.add_argument("new")
    s = sub.add_parser("delist", help="a stock stopped trading")
    s.add_argument("ticker")
    s.add_argument("last_day", type=_day, help="its last trading day (YYYY-MM-DD)")
    s = sub.add_parser("refetch", help="download prices again and overwrite them")
    s.add_argument("ticker")
    s.add_argument("first", type=_day)
    s.add_argument("last", type=_day, nargs="?")
    sub.add_parser("recompute", help="rebuild every final week's results")
    s = sub.add_parser("spin", help="spin the Wheel by hand for a week it missed")
    s.add_argument("week_id", type=int)
    s = sub.add_parser("wildcard", help="the Wildcard")
    wsub = s.add_subparsers(dest="wildcard_command", required=True)
    r = wsub.add_parser("reroll", help="draw a new rule for an open week with no Wildcard picks")
    r.add_argument("week_id", type=int)
    s = sub.add_parser("kalshi-import", help="once: a player's earlier Kalshi paper bets")
    s.add_argument("file", help='JSON file: {"picks": [...]}, the upload\'s fields')
    s.add_argument("--player", required=True, help="whose bets, e.g. jon")
    s.add_argument("--check", action="store_true", help="list what would be added; save nothing")
    return p


def _run(args, session: Session, provider: PriceProvider, now: datetime) -> str:
    today = to_eastern(now).date()
    match args.command:
        case "open-first-week":
            synced = sync_supported_tickers(session, provider, today)
            week = open_first_week(session, args.date, now)
            return (
                f"tickers: {synced.allowed} allowed of {synced.listed} listed\n"
                f"opened week {week.id}: {week.start_date}..{week.end_date}, picks lock "
                f"{to_eastern(week.lock_at):%a %b %-d, %-I:%M %p} ET"
            )
        case "sync-tickers":
            synced = sync_supported_tickers(session, provider, today)
            return f"tickers: {synced.allowed} allowed of {synced.listed} listed"
        case "weeks":
            weeks = repo.list_weeks(session)
            if not weeks:
                return "no weeks yet (open-first-week)"
            return "\n".join(
                f"{w.id:>4}  {w.start_date}..{w.end_date}  {w.status:<6}  locks "
                f"{to_eastern(w.lock_at):%a %b %-d %-I:%M %p} ET"
                for w in weeks
            )
        case "run":
            result = run_job(args.job, session=session, provider=provider, now=now)
            return "nothing to do now" if result is None else str(result)
        case "flags":
            flags = find_flags(session, provider, now)
            return "\n".join(map(str, flags)) or "no flags"
        case "rename":
            new = admin.rename_ticker(session, args.old, args.new)
            return f"{args.old.upper()} → {new.ticker}; positions follow the stock"
        case "delist":
            done = admin.delist_ticker(session, provider, args.ticker, args.last_day)
            out = f"{done.security.ticker} delisted after {args.last_day} at {done.final_price}"
            for week_id, name in done.must_repick:
                out += f"\n{name} must pick again for week {week_id} before the lock"
            return out + "\nrun `recompute` if a final week held it after that day"
        case "refetch":
            security = repo.get_active_security(session, args.ticker.upper())
            if security is None:
                raise NotFoundError("unknown_ticker", f"No active stock {args.ticker.upper()}.")
            last = args.last or last_closed_session(now)
            n = refetch_prices(session, provider, security, args.first, last)
            return f"{n} bar(s) stored for {security.ticker}; run `recompute` to apply them"
        case "recompute":
            return (
                f"{results.recompute_all(session)}\n{wheel.rescore_all(session)}\n"
                f"{wildcard.rescore_all(session)}"
            )
        case "spin":
            row = wheel.spin_by_hand(session, provider, args.week_id, now)
            ticker = repo.get_security(session, row.security_id).ticker
            return (
                f"week {row.week_id}: the Wheel landed on {ticker} "
                f"(1 of {row.pool_size}, try {row.tries}); score_wheel scores it once the "
                "week is final"
            )
        case "wildcard":
            row = wildcard.reroll(session, args.week_id, now, finnhub=wildcard.finnhub_configured())
            return f"week {row.week_id}: the Wildcard is now “{row.label}”"
        case "kalshi-import":
            return _kalshi_import(args, session, now)
    raise AssertionError(args.command)


def _kalshi_import(args, session: Session, now: datetime) -> str:
    try:
        with open(args.file, encoding="utf-8") as f:
            text = f.read()
    except OSError as exc:
        raise InvalidInputError("unreadable_file", f"Can't read {args.file}: {exc}") from None
    except UnicodeDecodeError:
        raise InvalidInputError(
            "unreadable_file", f"{args.file} isn't UTF-8 text; save it as UTF-8 JSON"
        ) from None
    player = kalshi_import.player_named(session, args.player)
    run = kalshi_import.import_bets(
        session, player, kalshi_import.read_file(text), now, save=not args.check
    )
    if run.problems:
        raise InvalidInputError(
            "import_refused",
            "nothing saved; fix these and run it again:\n  " + "\n  ".join(run.problems),
        )
    lines = [f"{'would add' if args.check else 'added'} {len(run.new)} bet(s) for {player.name}"]
    lines += [f"  {b.starts_at.astimezone(EASTERN):%b %-d} {b.game} {b.bet}" for b in run.new]
    if run.already_had:
        lines.append(f"already saved, skipped: {len(run.already_had)}")
    if args.check:
        lines.append("--check: nothing saved")
    return "\n".join(lines)


def main(
    argv: Sequence[str] | None = None,
    *,
    session: Session | None = None,
    provider: PriceProvider | None = None,
    now: datetime | None = None,
) -> int:
    args = _parser().parse_args(argv)
    if args.now is not None:
        if get_settings().env != "dev":
            print("error: --now only works with ENV=dev", file=sys.stderr)
            return 2
        now = args.now
    now = now or datetime.now(UTC)
    provider = provider or get_provider()
    own = session is None
    session = session or Session(get_engine(), expire_on_commit=False)
    try:
        out = _run(args, session, provider, now)
        session.commit()
    except (ServiceError, ProviderError) as exc:
        session.rollback()
        code = getattr(exc, "code", "provider_error")
        print(f"error {code}: {exc}", file=sys.stderr)
        return 1
    finally:
        if own:
            session.close()
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
