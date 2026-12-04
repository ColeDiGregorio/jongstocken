// The game rules in plain words; keep in step with context/PLAN.md ("Game rules", "Scoring").
import { Card } from "../components/ui";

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
          <h2>Time</h2>
          <p>Everything runs on New York time and the NYSE calendar, holidays included.</p>
        </div>
      </Card>
    </>
  );
}
