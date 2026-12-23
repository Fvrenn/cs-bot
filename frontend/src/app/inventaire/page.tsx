"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { PurchaseForm } from "@/components/purchase-form";
import { Card, ErrorBox, Loading, PriceFreshness, SkinIcon, Stat } from "@/components/ui";
import { api, type Schemas, unwrap } from "@/lib/api";
import { formatAgo, formatEuros, formatPct, formatSignedEuros, trendClass } from "@/lib/format";

export default function InventairePage() {
  const queryClient = useQueryClient();
  const inventory = useQuery({
    queryKey: ["inventory"],
    queryFn: async () => unwrap(await api.GET("/inventory")),
  });
  const refresh = useMutation({
    mutationFn: async () => unwrap(await api.POST("/inventory/refresh")),
    onSuccess: () => queryClient.invalidateQueries(),
  });

  if (inventory.isPending) return <Loading />;
  if (inventory.isError) return <ErrorBox error={inventory.error} />;
  const data = inventory.data;

  if (data.synced_at === null) {
    return (
      <Card>
        <p>
          Aucun inventaire importé. Renseigne ton Steam ID dans ton{" "}
          <Link href="/profil" className="text-accent">profil</Link>.
        </p>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <h1 className="text-2xl font-semibold">Inventaire</h1>
        <div className="flex items-center gap-3 text-sm text-muted">
          Importé {formatAgo(data.synced_at)}
          <button
            type="button"
            onClick={() => refresh.mutate()}
            disabled={refresh.isPending}
            className="rounded-lg border border-border bg-surface px-3 py-1.5 text-foreground disabled:opacity-60"
          >
            {refresh.isPending ? "Actualisation…" : "Actualiser"}
          </button>
        </div>
      </div>
      {refresh.isError && <ErrorBox error={refresh.error} />}

      <Card className="grid grid-cols-2 gap-4 sm:grid-cols-3">
        <Stat label="Valeur totale" value={formatEuros(data.total_value_cents)} />
        <Stat
          label="Plus-value nette"
          value={formatSignedEuros(data.net_gain_cents)}
          valueClass={trendClass(data.net_gain_cents)}
          hint="frais de vente CSFloat déduits"
        />
        <Stat
          label="Skins suivis"
          value={data.skins.reduce((n, s) => n + s.count, 0)}
          hint={data.excluded_count ? `${data.excluded_count} objets sous 0,50 € ou sans prix masqués` : undefined}
        />
      </Card>

      {data.skins.length === 0 ? (
        <Card>
          <p className="text-sm text-muted">
            Aucun skin valorisé pour l&apos;instant. Après un import, les prix arrivent en moins de 10 minutes.
          </p>
        </Card>
      ) : (
        <div className="overflow-hidden rounded-xl border border-border bg-surface">
          {data.skins.map((holding) => (
            <HoldingRow key={holding.skin_id} holding={holding} />
          ))}
        </div>
      )}
    </div>
  );
}

function HoldingRow({ holding }: { holding: Schemas["HoldingOut"] }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="border-b border-border last:border-b-0">
      <div className="flex items-center gap-3 px-4 py-3">
        <SkinIcon url={holding.icon_url} name={holding.name} />
        <div className="min-w-0 flex-1">
          <Link href={`/skins/${holding.skin_id}`} className="block truncate font-medium hover:text-accent">
            {holding.name}
            {holding.count > 1 && <span className="ml-1.5 text-muted">×{holding.count}</span>}
          </Link>
          <div className="flex flex-wrap gap-x-3 text-xs text-muted">
            <span className="tabular">{formatEuros(holding.unit_value_cents)} / u.</span>
            <PriceFreshness value={holding} />
          </div>
        </div>
        <div className={`tabular hidden w-20 text-right text-sm sm:block ${trendClass(holding.variation_7d)}`}>
          {formatPct(holding.variation_7d)}
          <div className="text-xs text-muted">7 j</div>
        </div>
        <div className="tabular w-28 text-right">
          <div className="font-medium">{formatEuros(holding.total_value_cents)}</div>
          <div className={`text-xs ${trendClass(holding.net_gain_cents)}`}>
            {formatSignedEuros(holding.net_gain_cents)}
          </div>
        </div>
        <button
          type="button"
          onClick={() => setOpen(!open)}
          aria-expanded={open}
          className="rounded-md px-2 py-1 text-sm text-muted hover:text-foreground"
          title="Prix d'achat"
        >
          {open ? "▴" : "▾"}
        </button>
      </div>
      {open && (
        <div className="space-y-2 bg-background px-4 py-3">
          <div className="text-xs text-muted">Prix et date d&apos;achat, exemplaire par exemplaire</div>
          {holding.exemplaires.map((exemplaire, index) => (
            <PurchaseForm key={exemplaire.id} exemplaire={exemplaire} index={index + 1} />
          ))}
        </div>
      )}
    </div>
  );
}
