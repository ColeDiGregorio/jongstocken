// /research/market: is the US market open, and the top headlines (context/RESEARCH_PLAN.md, R3).
import { useMarket } from "../../api/research";
import { Badge, Card, Empty, ErrorNote, Skeleton, SkeletonRows } from "../../components/ui";
import { marketState } from "../../lib/research";
import { Fresh, linkable, NewsRow, ResearchFooter, ResearchTabs, ShowMore } from "./parts";

export default function Market() {
  const q = useMarket();
  return (
    <>
      <ResearchTabs />
      <div className="page-head">
        <h1 className="page-title">Market</h1>
      </div>
      <div className="grid">
        {q.isPending ? (
          <>
            <Card label="US market">
              <div className="stack" style={{ gap: 10 }}>
                <Skeleton h={22} w="30%" />
                <Skeleton h={12} w="60%" />
              </div>
            </Card>
            <Card label="Top headlines">
              <SkeletonRows n={6} />
            </Card>
          </>
        ) : q.isError ? (
          <Card label="US market">
            <ErrorNote error={q.error} retry={() => q.refetch()} />
          </Card>
        ) : (
          <>
            <StatusCard />
            <HeadlinesCard />
          </>
        )}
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
    <Card label="US market" right={<Fresh f={data.freshness} />}>
      <div className="stack" style={{ gap: 8 }}>
        <span>
          <Badge kind={s.kind}>{s.label}</Badge>
        </span>
        <p className="meta" style={{ margin: 0 }}>
          {s.note}
        </p>
      </div>
    </Card>
  );
}

function HeadlinesCard() {
  const { data } = useMarket();
  if (!data) return null;
  const items = linkable(data.news);
  return (
    <Card label="Top headlines">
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
