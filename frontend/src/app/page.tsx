"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { AlertList } from "@/components/alerts";
import { PriceChart } from "@/components/price-chart";
import { Card, ErrorBox, Loading, SkinIcon, Stat } from "@/components/ui";
import { api, type Schemas, unwrap } from "@/lib/api";
import { formatEuros, formatPct, formatSignedEuros, trendClass } from "@/lib/format";

export default function DashboardPage() {
  const dashboard = useQuery({
    queryKey: ["dashboard"],
    queryFn: async () => unwrap(await api.GET("/dashboard")),
  });

  if (dashboard.isPending) return <Loading />;
  if (dashboard.isError) return <ErrorBox error={dashboard.error} />;
  const data = dashboard.data;

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Dashboard</h1>
      <Card title="Alertes déclenchées">
        {data.alertes_declenchees.length === 0 ? (
          <p className="text-sm text-muted">
            Rien à décider pour l&apos;instant.{" "}
            <Link href="/alertes" className="text-accent hover:underline">Voir mes alertes</Link>
          </p>
        ) : (
          <AlertList alertes={data.alertes_declenchees} showSkin />
        )}
      </Card>
      <Card className="grid grid-cols-2 gap-4">
        <Stat label="Valeur de l'inventaire" value={formatEuros(data.total_value_cents)} />
        <Stat
          label="Plus-value nette"
          value={formatSignedEuros(data.net_gain_cents)}
          valueClass={trendClass(data.net_gain_cents)}
          hint="sur les exemplaires dont le prix d'achat est saisi"
        />
      </Card>

      <Card title="Valeur totale dans le temps">
        <PriceChart
          height={260}
          series={[
            {
              name: "Valeur de l'inventaire",
              color: "var(--accent)",
              points: data.history.map((s) => ({ t: s.day, v: s.value_cents })),
            },
          ]}
        />
      </Card>

      <div className="grid gap-6 md:grid-cols-2">
        <Movers title="Plus fortes hausses sur 7 j" movers={data.gainers} />
        <Movers title="Plus fortes baisses sur 7 j" movers={data.losers} />
      </div>
    </div>
  );
}

function Movers({ title, movers }: { title: string; movers: Schemas["Mover"][] }) {
  return (
    <Card title={title}>
      {movers.length === 0 ? (
        <p className="text-sm text-muted">Pas encore assez d&apos;historique (7 jours de cours).</p>
      ) : (
        <ul className="space-y-2">
          {movers.map((m) => (
            <li key={m.skin_id} className="flex items-center gap-3">
              <SkinIcon url={m.icon_url} name={m.name} size={32} />
              <Link href={`/skins/${m.skin_id}`} className="min-w-0 flex-1 truncate text-sm hover:text-accent">
                {m.name}
              </Link>
              <span className="tabular text-sm text-muted">{formatEuros(m.unit_value_cents)}</span>
              <span className={`tabular w-16 text-right text-sm font-medium ${trendClass(m.variation_7d)}`}>
                {formatPct(m.variation_7d)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
