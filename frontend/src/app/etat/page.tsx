"use client";

import { useQuery } from "@tanstack/react-query";

import { Card, ErrorBox, Loading } from "@/components/ui";
import { api, unwrap } from "@/lib/api";
import { formatAgo, formatDateTime } from "@/lib/format";

const SOURCE_NAMES: Record<string, string> = {
  skinport: "Skinport",
  market_csgo: "Market.CSGO",
};

export default function EtatPage() {
  const status = useQuery({
    queryKey: ["status"],
    queryFn: async () => unwrap(await api.GET("/status")),
    refetchInterval: 60_000,
  });

  if (status.isPending) return <Loading />;
  if (status.isError) return <ErrorBox error={status.error} />;

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">État de la collecte</h1>
      <p className="text-sm text-muted">
        {status.data.tracked_skins} skins suivis. Un relevé par heure et par source.
      </p>
      <div className="grid gap-4 md:grid-cols-2">
        {status.data.sources.map((source) => {
          const healthy = source.last_run_ok === true;
          return (
            <Card key={source.source}>
              <div className="mb-3 flex items-center justify-between">
                <h2 className="font-medium">{SOURCE_NAMES[source.source] ?? source.source}</h2>
                <span
                  className={`rounded-full px-2 py-0.5 text-xs ${
                    source.last_run_ok === null
                      ? "bg-border text-muted"
                      : healthy
                        ? "bg-up/15 text-up"
                        : "bg-down/15 text-down"
                  }`}
                >
                  {source.last_run_ok === null ? "jamais relevé" : healthy ? "OK" : "en erreur"}
                </span>
              </div>
              <dl className="tabular grid grid-cols-2 gap-y-1 text-sm">
                <dt className="text-muted">Dernier relevé réussi</dt>
                <dd title={formatDateTime(source.last_success_at)}>{formatAgo(source.last_success_at)}</dd>
                <dt className="text-muted">Points sur 24 h</dt>
                <dd>{source.points_24h}</dd>
                <dt className="text-muted">Erreurs sur 24 h</dt>
                <dd className={source.errors_24h ? "text-down" : ""}>{source.errors_24h}</dd>
                <dt className="text-muted">Points au total</dt>
                <dd>{source.total_points}</dd>
              </dl>
              {!healthy && source.last_error && (
                <p className="mt-3 break-words rounded bg-background p-2 font-mono text-xs text-down">
                  {source.last_error}
                </p>
              )}
            </Card>
          );
        })}
      </div>
    </div>
  );
}
