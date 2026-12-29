// The game rules in plain words; keep in step with context/PLAN.md ("Game rules", "Scoring"),
// context/WHEEL_PLAN.md (the Wheel), context/WILDCARD_PLAN.md (the Wildcard), RD-D6 (silent Wheel benchmark),
// and context/KALSHI_PLAN.md (the Kalshi page).
import { KALSHI_NAME } from "../lib/kalshi";
import { WHEEL_NAME, WHEEL_REF } from "../lib/wheel";
import { WILDCARD_NAME } from "../lib/wildcard";

export default function Rules() {
  return (
    <article className="rules-article">
      <header className="page-head">
        <div className="stack" style={{ gap: 2 }}>
          <span className="micro">House charter & scoring</span>
          <h1 className="page-title">Rules</h1>
        </div>
      </header>

      <div className="prose">
        <h2>Each week</h2>
        <ul>
          <li>Everyone picks one US-listed common stock. No ETFs, funds, crypto or OTC.</li>
          <li>No duplicates: if someone already has your stock, pick another.</li>
          <li>Picks show as soon as they're in, and you can change yours until the lock.</li>
          <li>Picks lock at the market close on the last trading day before the week starts, normally Monday at 4:00 PM ET.</li>
        </ul>

        <h2>Scoring a week</h2>
        <ul>
          <li>Your return is the % change from the week's first open to its last close, normally Tuesday's open to Monday's close, adjusted for splits. Dividends are ignored.</li>
          <li>The highest return wins. Ties share the win.</li>
          <li>Miss a pick and you get that week's worst return, and you can't win it. If all three miss, the week is void.</li>
        </ul>

        <h2>Standings</h2>
        <ul>
          <li>Three scores, monthly and all-time: the sum of your weekly %, your number of weekly wins (ties broken by sum of %), and picks value.</li>
          <li>Picks value is what $1 in every stock you've picked is worth now, against the dollars put in. A missed pick is credited with $1 in that week's worst pick for scoring only. A week counts in the month it ends in.</li>
        </ul>

        <h2>Portfolios</h2>
        <ul>
          <li>Personal: $1 in each stock you picked, held forever.</li>
          <li>Shared: the real holdings, $1 from each of you ($3 total) in every stock someone actually picked (missed-pick credits are for scoring only).</li>
          <li>If a ticker changes, the position follows the stock. If a stock stops trading, it's frozen as cash at its last close, and its picker can roll that cash into a new stock at the next open.</li>
        </ul>

        <h2>{WHEEL_NAME}</h2>
        <ul>
          <li>Are we better than random? Right after picks lock, {WHEEL_REF} silently draws a random stock: any stock you could have picked, except the ones picked that week. It buys at the same first open as everyone.</li>
          <li>It's a benchmark, not a player: it never wins a week and isn't ranked in Standings. Each week you beat it, lose to it or tie it, by your return (a missed pick counts with its worst-return penalty).</li>
          <li>It appears inline across Today, Standings, Portfolios, and History as a dashed benchmark reference, without a separate Wheel tab.</li>
          <li>It doesn't change the game: winners, the missed-pick rule and your portfolios work the same. It's never part of Shared.</li>
          <li>It tracks a read-only $1/spin benchmark portfolio, held forever. If its stock stops trading, that stays cash; nobody rolls it over.</li>
          <li>A drawn stock must have traded on each of the 5 trading days before the lock, or it draws again. In a void week, or a week it couldn't draw, nobody has a result against it.</li>
        </ul>

        <h2>The {WILDCARD_NAME}</h2>
        <ul>
          <li>An optional side game each week. When a week opens, the site draws a rule: tickers starting with a letter, tickers of a length, a sector, or a company size. It's never the same kind of rule two weeks running.</li>
          <li>Make your regular pick first. Then you may pick one stock that fits the rule and wager 0 to 5 points. It can be the same stock as any regular pick, but not someone else's {WILDCARD_NAME}.</li>
          <li>{WILDCARD_NAME} picks and wagers show as soon as they're in, and you can change them until the lock, with your regular pick.</li>
          <li>Places go by return over the same week as the regular picks. 1st wins its wager, last loses its wager, anyone between gets 0. Ties share the higher place (so a 2-way tie for 2nd of 3 isn't last and scores 0). With only one entrant, nobody wins or loses. A wager of 0 still takes a place.</li>
          <li>No {WILDCARD_NAME} pick means 0. If your regular pick counts as missed, or your {WILDCARD_NAME} stock stops trading before the week starts, you're not entered: 0, nothing lost.</li>
          <li>Sector and company-size rules are checked against Finnhub's company profile when you save your pick. That check is kept and is final, even if the company's size moves during the week.</li>
          <li>Its page has two season tables, by the calendar year a week ends in: {WILDCARD_NAME} points, and Regular points (+5, +3 and +1 by your place each week, a missed pick 0). They're never added together, and Standings, winners and portfolios don't change.</li>
        </ul>

        <h2>{KALSHI_NAME}</h2>
        <ul>
          <li>Not part of the game. The {KALSHI_NAME} page shows the paper bets Jon's NBA model makes: game winners and player props, at the price on offer when it picked, fees included. No real money moves.</li>
          <li>His trader sends each game's bets before tipoff, and a bet can't be changed once it's in. Results come from Kalshi once it settles the market.</li>
          <li>A bet counts in the record only if the site had it before the game's start on Kalshi. Later ones show as Late and are left out. Until a game's start has been checked, an hour after tipoff, its bets are Unchecked and left out too.</li>
          <li>A market Kalshi settles between 0 and $1 shows its price ("Settled at 50¢") and counts in profit and loss, but as neither won nor lost.</li>
          <li>Jon's bets from before uploads began are added once, tagged Imported, and summed on their own line, never in the record.</li>
        </ul>

        <h2>Time</h2>
        <p>Everything runs on New York time and the NYSE calendar, holidays included.</p>
      </div>
    </article>
  );
}
