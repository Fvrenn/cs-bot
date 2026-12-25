"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { AlertList } from "@/components/alerts";
import { PriceChart } from "@/components/price-chart";
import { Card, ErrorBox, Loading, PERIODES, type Periode, SkinIcon, Stat, Tabs } from "@/components/ui";
import { api, type Schemas, unwrap } from "@/lib/api";
import { formatAgo, formatDateTime, formatEuros, formatPct, formatSignedEuros, trendClass } from "@/lib/format";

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
      {data.alertes_declenchees.length > 0 && (
        <Card title="Alertes déclenchées">
          <AlertList alertes={data.alertes_declenchees} showSkin />
        </Card>
      )}
      <Card className="grid grid-cols-2 gap-4">
        <Stat label="Valeur de l'inventaire" value={formatEuros(data.total_value_cents)} />
        <Stat
          label="Plus-value nette"
          value={formatSignedEuros(data.net_gain_cents)}
          valueClass={trendClass(data.net_gain_cents)}
          hint="sur les exemplaires dont le prix d'achat est saisi"
        />
      </Card>

      <InventoryVariations />

      <div className="grid gap-6 lg:grid-cols-2">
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
        <Mouvements mouvements={data.derniers_mouvements} />
      </div>
    </div>
  );
}

function InventoryVariations() {
  const [periode, setPeriode] = useState<Periode>("24h");
  const variations = useQuery({
    queryKey: ["variations", periode],
    queryFn: async () => unwrap(await api.GET("/dashboard/variations", { params: { query: { periode } } })),
    placeholderData: (previous) => previous,
  });

  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-medium text-muted">Ce qui a fait bouger mon inventaire</h2>
        <Tabs options={PERIODES} value={periode} onChange={setPeriode} />
      </div>
      {variations.isPending ? (
        <Loading />
      ) : variations.isError ? (
        <ErrorBox error={variations.error} />
      ) : (
        <VariationsBody data={variations.data} />
      )}
    </Card>
  );
}

function VariationsBody({ data }: { data: Schemas["VariationsInventaire"] }) {
  if (data.hausses.length === 0 && data.baisses.length === 0) {
    return (
      <p className="text-sm text-muted">
        {data.sans_historique > 0
          ? "Pas encore assez d'historique du cours pour cette période."
          : "Aucun skin n'a bougé sur cette période."}
      </p>
    );
  }
  return (
    <div className="space-y-4">
      <p className="text-sm">
        Variation due au cours :{" "}
        <span className={`tabular font-semibold ${trendClass(data.contribution_totale_cents)}`}>
          {formatSignedEuros(data.contribution_totale_cents)}
        </span>
        {data.sans_historique > 0 && (
          <span className="text-muted"> · {data.sans_historique} skins sans cours assez ancien</span>
        )}
      </p>
      <div className="grid gap-6 md:grid-cols-2">
        <VariationList title="Hausses" items={data.hausses} />
        <VariationList title="Baisses" items={data.baisses} />
      </div>
    </div>
  );
}

function VariationList({ title, items }: { title: string; items: Schemas["VariationSkin"][] }) {
  return (
    <div>
      <h3 className="mb-2 text-xs font-medium uppercase tracking-wide text-muted">{title}</h3>
      {items.length === 0 ? (
        <p className="text-sm text-muted">Aucune.</p>
      ) : (
        <ul className="space-y-2">
          {items.map((v) => (
            <li key={v.skin_id} className="flex items-center gap-3">
              <SkinIcon url={v.icon_url} name={v.name} size={32} />
              <div className="min-w-0 flex-1">
                <Link href={`/skins/${v.skin_id}`} className="block truncate text-sm hover:text-accent">
                  {v.count > 1 && <span className="text-muted">{v.count} × </span>}
                  {v.name}
                </Link>
                <div className="tabular text-xs text-muted">
                  {formatEuros(v.prix_reference_cents)} → {formatEuros(v.prix_cents)}
                </div>
              </div>
              <div className="text-right">
                <div className={`tabular text-sm font-medium ${trendClass(v.contribution_cents)}`}>
                  {formatSignedEuros(v.contribution_cents)}
                </div>
                <div className={`tabular text-xs ${trendClass(v.variation)}`}>{formatPct(v.variation)}</div>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Mouvements({ mouvements }: { mouvements: Schemas["MouvementOut"][] }) {
  return (
    <Card title="Derniers mouvements">
      {mouvements.length === 0 ? (
        <p className="text-sm text-muted">
          Aucun pour l&apos;instant. Dès qu&apos;un skin que tu possèdes ou suis bouge d&apos;un palier,
          il apparaît ici et sur Discord.{" "}
          <Link href="/profil" className="text-accent hover:underline">Régler le palier</Link>
        </p>
      ) : (
        <ul className="space-y-2">
          {mouvements.map((m) => (
            <li key={m.id} className="flex items-center gap-3">
              <SkinIcon url={m.icon_url} name={m.name} size={32} />
              <div className="min-w-0 flex-1">
                <Link href={`/skins/${m.skin_id}`} className="block truncate text-sm hover:text-accent">
                  {m.name}
                </Link>
                <div className="tabular text-xs text-muted" title={formatDateTime(m.created_at)}>
                  {formatEuros(m.prix_avant_cents)} → {formatEuros(m.prix_apres_cents)} · {formatAgo(m.created_at)}
                </div>
              </div>
              <span className={`tabular text-sm font-medium ${trendClass(m.variation)}`}>
                {formatPct(m.variation)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
