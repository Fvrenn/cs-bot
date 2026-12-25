"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { AlertForm, AlertList } from "@/components/alerts";
import { FollowButton } from "@/components/follow-button";
import { type ChartSeries, PriceChart } from "@/components/price-chart";
import { PurchaseForm } from "@/components/purchase-form";
import { Card, ErrorBox, Loading, PriceFreshness, SkinIcon, Stat, Tabs } from "@/components/ui";
import { api, unwrap } from "@/lib/api";
import { formatDateTime, formatEuros, formatPct, trendClass } from "@/lib/format";

const PERIODS = [
  { value: "7d", label: "7 j" },
  { value: "30d", label: "30 j" },
  { value: "90d", label: "90 j" },
  { value: "all", label: "Tout" },
] as const;
type Period = (typeof PERIODS)[number]["value"];

const COLORS = {
  cours: "var(--accent)",
  skinport: "#e0a030",
  marketCsgo: "#9b6bd6",
  estimate: "var(--muted)",
  csfloat: "#3fa66b",
};

const HISTORY_RANGES = [
  { value: "90", label: "90 j" },
  { value: "365", label: "1 an" },
  { value: "all", label: "Tout" },
] as const;
type HistoryRange = (typeof HISTORY_RANGES)[number]["value"];

function since(points: { t: string; v: number | null }[], range: HistoryRange) {
  if (range === "all") return points;
  const cutoff = Date.now() - Number(range) * 86_400_000;
  return points.filter((p) => new Date(p.t).getTime() >= cutoff);
}

export function SkinView({ skinId }: { skinId: number }) {
  const [period, setPeriod] = useState<Period>("30d");
  const [historyRange, setHistoryRange] = useState<HistoryRange>("365");
  const skin = useQuery({
    queryKey: ["skin", skinId, period],
    queryFn: async () =>
      unwrap(
        await api.GET("/skins/{skin_id}", {
          params: { path: { skin_id: skinId }, query: { period } },
        }),
      ),
    placeholderData: (previous) => previous,
  });
  const alertes = useQuery({ queryKey: ["alertes"], queryFn: async () => unwrap(await api.GET("/alertes")) });

  if (skin.isPending) return <Loading />;
  if (skin.isError) return <ErrorBox error={skin.error} />;
  const data = skin.data;
  const stats = data.stats;

  const series: ChartSeries[] = [
    { name: "Cours (ventes Skinport, médiane 7 j)", points: data.curves.cours, color: COLORS.cours },
    { name: "Annonces Skinport", points: data.curves.annonces_skinport, color: COLORS.skinport },
    { name: "Annonces Market.CSGO", points: data.curves.annonces_market_csgo, color: COLORS.marketCsgo },
    ...data.estimates.map((estimate, index) => ({
      name: "Tracé estimé depuis l'achat",
      points: estimate.points,
      color: COLORS.estimate,
      dashed: true,
      hideInLegend: index > 0,
    })),
  ];

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-4">
        <SkinIcon url={data.icon_url} name={data.name} size={72} />
        <div className="min-w-0 flex-1">
          <h1 className="truncate text-2xl font-semibold">{data.name}</h1>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className="tabular text-lg font-medium">{formatEuros(data.unit_value_cents)}</span>
            <PriceFreshness value={data} />
          </div>
        </div>
        {!data.owned && <FollowButton skinId={data.skin_id} followed={data.suivi} />}
      </div>

      <Card className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <Stat label="Variation 7 j" value={formatPct(stats.variation_7d)} valueClass={trendClass(stats.variation_7d)} />
        <Stat label="Variation 30 j" value={formatPct(stats.variation_30d)} valueClass={trendClass(stats.variation_30d)} />
        <Stat
          label="Écart au pic"
          value={formatPct(stats.drawdown_pct)}
          valueClass={trendClass(stats.drawdown_pct)}
          hint={stats.peak_cents ? `pic ${formatEuros(stats.peak_cents)} le ${formatDateTime(stats.peak_at)}` : undefined}
        />
        <Stat
          label="Ventes Skinport sur 7 j"
          value={stats.sales_volume_7d ?? "—"}
          hint={stats.tracked_since ? `suivi depuis le ${formatDateTime(stats.tracked_since)}` : "pas encore de cours"}
        />
      </Card>

      <Card>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-medium text-muted">Courbes</h2>
          <div className="flex gap-1">
            {PERIODS.map((p) => (
              <button
                key={p.value}
                type="button"
                onClick={() => setPeriod(p.value)}
                className={`rounded-md px-2.5 py-1 text-sm ${
                  period === p.value ? "bg-accent text-white" : "text-muted hover:text-foreground"
                }`}
              >
                {p.label}
              </button>
            ))}
          </div>
        </div>
        <PriceChart series={series} />
        <p className="mt-2 text-xs text-muted">
          Les chiffres ci-dessus portent sur tout l&apos;historique du cours et ne dépendent pas de la
          période affichée. Le tracé estimé n&apos;entre dans aucun calcul.
        </p>
      </Card>

      <Card>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-medium text-muted">Historique long</h2>
          <Tabs options={HISTORY_RANGES} value={historyRange} onChange={setHistoryRange} />
        </div>
        <div className="mb-3 grid grid-cols-2 gap-4 sm:grid-cols-3">
          <Stat
            label="CSFloat sur 90 j"
            value={formatPct(data.historique.variation_csfloat_90d)}
            valueClass={trendClass(data.historique.variation_csfloat_90d)}
          />
          <Stat
            label="CSFloat sur 1 an"
            value={formatPct(data.historique.variation_csfloat_365d)}
            valueClass={trendClass(data.historique.variation_csfloat_365d)}
          />
          <Stat
            label="Historique CSFloat"
            value={data.historique.csfloat_depuis ? `depuis ${data.historique.csfloat_depuis.slice(0, 4)}` : "—"}
            hint={data.historique.csfloat_depuis ? undefined : "import dans le quart d'heure si tu suis ce skin"}
          />
        </div>
        <PriceChart
          series={[
            {
              name: "CSFloat (moyenne des ventes, médiane 7 j)",
              points: since(data.historique.csfloat, historyRange),
              color: COLORS.csfloat,
            },
            {
              name: "Cours journalier Skinport",
              points: since(data.historique.cours_journalier, historyRange),
              color: COLORS.cours,
            },
          ]}
        />
        <p className="mt-2 text-xs text-muted">
          CSFloat publie la moyenne des ventes de chaque jour, convertie ici en euros au taux du jour et
          lissée sur 7 jours. Une vente chère pour ses stickers, son float ou sa phase la tire vers le haut,
          et chaque place a son niveau de prix : regarde la forme de la courbe, pas son niveau. Pour le prix,
          fie-toi au cours.
        </p>
      </Card>

      <Card title="Alertes">
        <div className="space-y-3">
          {alertes.isError ? (
            <ErrorBox error={alertes.error} />
          ) : (
            alertes.data && <AlertList alertes={alertes.data.filter((a) => a.skin_id === data.skin_id)} />
          )}
          <AlertForm skinId={data.skin_id} />
        </div>
      </Card>

      {data.exemplaires.length > 0 && (
        <Card title="Mes exemplaires">
          <div className="space-y-2">
            {data.exemplaires.map((exemplaire, index) => (
              <PurchaseForm key={exemplaire.id} exemplaire={exemplaire} index={index + 1} />
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
