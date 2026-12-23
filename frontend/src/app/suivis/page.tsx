"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useState } from "react";

import { FollowButton } from "@/components/follow-button";
import { Card, ErrorBox, Loading, PriceFreshness, SkinIcon } from "@/components/ui";
import { api, unwrap } from "@/lib/api";
import { formatEuros, formatPct, trendClass } from "@/lib/format";

const SEARCH_DELAY_MS = 300;

export default function SuivisPage() {
  const suivis = useQuery({ queryKey: ["suivis"], queryFn: async () => unwrap(await api.GET("/suivis")) });

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Suivis</h1>
      <Search followed={new Set(suivis.data?.map((s) => s.skin_id))} />
      <Card title="Skins suivis">
        {suivis.isPending ? (
          <Loading />
        ) : suivis.isError ? (
          <ErrorBox error={suivis.error} />
        ) : suivis.data.length === 0 ? (
          <p className="text-sm text-muted">
            Aucun skin suivi. Cherche un skin ci-dessus pour suivre son cours sans le posséder.
          </p>
        ) : (
          <ul className="divide-y divide-border">
            {suivis.data.map((suivi) => (
              <li key={suivi.skin_id} className="flex flex-wrap items-center gap-3 py-2">
                <SkinIcon url={suivi.icon_url} name={suivi.name} size={40} />
                <div className="min-w-0 flex-1 basis-48">
                  <Link href={`/skins/${suivi.skin_id}`} className="block truncate text-sm hover:text-accent">
                    {suivi.name}
                  </Link>
                  <div className="flex items-center gap-2">
                    <PriceFreshness value={suivi} />
                    {suivi.owned && <span className="text-xs text-muted">· dans ton inventaire</span>}
                  </div>
                </div>
                <span className="tabular text-sm font-medium">{formatEuros(suivi.unit_value_cents)}</span>
                <span className={`tabular w-16 text-right text-sm ${trendClass(suivi.variation_7d)}`}>
                  {formatPct(suivi.variation_7d)}
                </span>
                <FollowButton skinId={suivi.skin_id} followed />
              </li>
            ))}
          </ul>
        )}
        <p className="mt-3 text-xs text-muted">
          Un skin suivi est relevé dans les minutes qui suivent, puis toutes les heures. Son historique
          commence au premier relevé.
        </p>
      </Card>
    </div>
  );
}

function Search({ followed }: { followed: Set<number> }) {
  const [text, setText] = useState("");
  const [query, setQuery] = useState("");
  useEffect(() => {
    const timer = setTimeout(() => setQuery(text.trim()), SEARCH_DELAY_MS);
    return () => clearTimeout(timer);
  }, [text]);

  const results = useQuery({
    queryKey: ["catalogue", query],
    queryFn: async () => unwrap(await api.GET("/catalogue", { params: { query: { q: query } } })),
    enabled: query.length >= 2,
  });

  return (
    <Card title="Ajouter un skin">
      <input
        type="search"
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder="Ex. : asiimov field, redline mw, karambit fade…"
        className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
      />
      {query.length >= 2 && (
        <div className="mt-3">
          {results.isPending ? (
            <Loading />
          ) : results.isError ? (
            <ErrorBox error={results.error} />
          ) : results.data.length === 0 ? (
            <p className="text-sm text-muted">Aucun skin trouvé.</p>
          ) : (
            <ul className="divide-y divide-border">
              {results.data.map((skin) => (
                <li key={skin.skin_id} className="flex items-center gap-3 py-1.5">
                  <span className="min-w-0 flex-1 truncate text-sm">{skin.name}</span>
                  {followed.has(skin.skin_id) ? (
                    <Link href={`/skins/${skin.skin_id}`} className="text-sm text-muted hover:text-foreground">
                      suivi
                    </Link>
                  ) : (
                    <FollowButton skinId={skin.skin_id} followed={false} />
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </Card>
  );
}
