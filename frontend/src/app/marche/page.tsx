"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { FollowButton } from "@/components/follow-button";
import { Card, ErrorBox, Loading, PERIODES, type Periode, SkinIcon, Stat, Tabs } from "@/components/ui";
import { api, type Schemas, unwrap } from "@/lib/api";
import { formatEuros, formatPct, trendClass } from "@/lib/format";

const shortDay = new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "long" });

function formatDay(day: string | null): string {
  return day ? shortDay.format(new Date(`${day}T00:00:00Z`)) : "—";
}

export default function MarchePage() {
  const [periode, setPeriode] = useState<Periode>("24h");
  const marche = useQuery({
    queryKey: ["marche", periode],
    queryFn: async () => unwrap(await api.GET("/marche", { params: { query: { periode } } })),
    placeholderData: (previous) => previous,
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">Marché</h1>
        <Tabs options={PERIODES} value={periode} onChange={setPeriode} />
      </div>
      {marche.isPending ? (
        <Loading />
      ) : marche.isError ? (
        <ErrorBox error={marche.error} />
      ) : (
        <MarcheBody data={marche.data} />
      )}
    </div>
  );
}

function MarcheBody({ data }: { data: Schemas["Marche"] }) {
  if (data.jour_reference === null) {
    return (
      <Card>
        <p className="text-sm text-muted">
          {data.historique_depuis
            ? `Le cours de tout le marché est enregistré depuis le ${formatDay(data.historique_depuis)} : il faut encore quelques jours pour cette période.`
            : "Le cours de tout le marché sera enregistré au prochain relevé."}
        </p>
      </Card>
    );
  }
  const share = data.total > 0 ? Math.round((data.en_hausse / data.total) * 100) : null;
  return (
    <>
      <Card className="grid grid-cols-2 gap-4 sm:grid-cols-3">
        <Stat
          label="Skins en hausse"
          value={share === null ? "—" : `${share} %`}
          hint={`${data.en_hausse} en hausse, ${data.en_baisse} en baisse sur ${data.total}`}
        />
        <Stat
          label="Variation médiane"
          value={formatPct(data.variation_mediane)}
          valueClass={trendClass(data.variation_mediane)}
        />
        <Stat label="Comparé au" value={formatDay(data.jour_reference)} hint={`jusqu'au ${formatDay(data.jour)}`} />
      </Card>
      <div className="grid gap-6 lg:grid-cols-2">
        <MarcheList title="Plus fortes hausses" items={data.hausses} />
        <MarcheList title="Plus fortes baisses" items={data.baisses} />
      </div>
      <p className="text-xs text-muted">
        Cours Skinport (médiane des ventes sur 7 jours). Skins à moins de 1 € ou à moins de 10 ventes sur 7 jours
        écartés : leurs variations ne sont que du bruit.
      </p>
    </>
  );
}

function MarcheList({ title, items }: { title: string; items: Schemas["MarcheSkin"][] }) {
  return (
    <Card title={title}>
      {items.length === 0 ? (
        <p className="text-sm text-muted">Aucun.</p>
      ) : (
        <ul className="space-y-2">
          {items.map((m) => (
            <li key={m.skin_id} className="flex items-center gap-3">
              <SkinIcon url={m.icon_url} name={m.name} size={32} />
              <div className="min-w-0 flex-1">
                <Link href={`/skins/${m.skin_id}`} className="block truncate text-sm hover:text-accent">
                  {m.name}
                </Link>
                <div className="tabular text-xs text-muted">
                  {formatEuros(m.prix_reference_cents)} → {formatEuros(m.prix_cents)} · {m.volume_7d ?? "—"} ventes/7 j
                  {m.owned && <span className="ml-1 rounded bg-border px-1.5 py-0.5">possédé</span>}
                </div>
              </div>
              <span className={`tabular w-16 text-right text-sm font-medium ${trendClass(m.variation)}`}>
                {formatPct(m.variation)}
              </span>
              {!m.owned && <FollowButton skinId={m.skin_id} followed={m.suivi} />}
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
