// The game rules in plain words; keep in step with context/PLAN.md ("Game rules", "Scoring")
// and context/WHEEL_PLAN.md (the Wheel).
import { Card } from "../components/ui";
import { WHEEL_NAME, WHEEL_REF } from "../lib/wheel";

export default function Rules() {
  return (
    <>
      <div className="page-head">
        <h1 className="page-title">Rules</h1>
      </div>
      <Card>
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
            <li>Picks value is what $1 in every stock you've picked is worth now, against the dollars put in. A week counts in the month it ends in.</li>
          </ul>
          <h2>Portfolios</h2>
          <ul>
            <li>Personal: $1 in each stock you picked, held forever.</li>
            <li>Shared: the real holdings, $1 from each of you in every pick.</li>
            <li>If a ticker changes, the position follows the stock. If a stock stops trading, it's frozen as cash at its last close, and its picker can roll that cash into a new stock at the next open.</li>
          </ul>
          <h2>{WHEEL_NAME}</h2>
          <ul>
            <li>Are we better than random? Right after picks lock, {WHEEL_REF} lands on a random stock: any stock you could have picked, except the ones picked that week. It buys at the same first open as everyone.</li>
            <li>It's a benchmark, not a player: it never wins a week and isn't in the standings. Each week you beat it, lose to it or tie it, by your return (a missed pick counts with its worst-return penalty). Standings show each of your records against it.</li>
            <li>It doesn't change the game: winners, the missed-pick rule and your portfolios work the same. It's never part of Shared.</li>
            <li>It has its own portfolio: $1 in every stock it lands on, held forever. If its stock stops trading, that stays cash; nobody rolls it over.</li>
            <li>Its page has a slot machine: it replays this week's spin, and you can pull the lever for a random stock just for fun. A pull never counts for anything.</li>
            <li>A drawn stock must have traded on each of the 5 trading days before the lock, or it spins again. In a void week, or a week it couldn't spin, nobody has a result against it.</li>
          </ul>
          <h2>Time</h2>
          <p>Everything runs on New York time and the NYSE calendar, holidays included.</p>
        </div>
      </Card>
    </>
  );
}
