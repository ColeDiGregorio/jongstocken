// /research/market: US market status and top headlines (context/REDESIGN_PLAN.md §5F RD6).
import { useMarket } from "../../api/research";
import { Badge, Card, Empty, ErrorNote, Skeleton, SkeletonRows } from "../../components/ui";
import { marketState } from "../../lib/research";
import { Fresh, linkable, NewsRow, ResearchFooter, ShowMore } from "./parts";

export default function Market() {
  const q = useMarket();
  return (
    <>
      <div className="page-head">
        <div className="stack" style={{ gap: 2 }}>
          <span className="micro">US equities · live session & headlines</span>
          <h1 className="page-title">Market</h1>
        </div>
      </div>
      <div className="broadsheet-8-4">
        <div className="broadsheet-main">
          {q.isPending ? (
            <Card flat label="Top headlines"><SkeletonRows n={6} /></Card>
          ) : q.isError ? (
            <Card flat label="Top headlines"><ErrorNote error={q.error} retry={() => q.refetch()} /></Card>
          ) : (
            <HeadlinesCard />
          )}
        </div>
        <aside className="broadsheet-rail" aria-label="US market status">
          {q.isPending ? (
            <Card label="US market">
              <div className="stack" style={{ gap: 10 }}>
                <Skeleton h={22} w="40%" />
                <Skeleton h={12} w="75%" />
              </div>
            </Card>
          ) : q.isError ? null : (
            <StatusCard />
          )}
        </aside>
      </div>
      <ResearchFooter />
    </>
  );
}

function StatusCard() {
  const { data } = useMarket();
  if (!data) return null;
  const s = marketState(data.status);
  return (
    <Card hero label="US market" right={<Fresh f={data.freshness} />}>
      <div className="stack" style={{ gap: 8 }}>
        <span>
          <Badge kind={s.kind} pulse={s.kind === "good"}>{s.label}</Badge>
        </span>
        <p className="meta" style={{ margin: 0 }}>{s.note}</p>
      </div>
    </Card>
  );
}

function HeadlinesCard() {
  const { data } = useMarket();
  if (!data) return null;
  const items = linkable(data.news);
  return (
    <Card flat label="Top headlines" right={<Fresh f={data.freshness} />}>
      {items.length === 0 ? (
        <Empty>No headlines right now.</Empty>
      ) : (
        <ShowMore items={items} n={10}>
          {(n) => <NewsRow key={n.url} n={n} />}
        </ShowMore>
      )}
    </Card>
  );
}
