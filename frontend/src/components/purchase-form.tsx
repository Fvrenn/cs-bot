"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api, type Schemas, unwrap } from "@/lib/api";
import { formatSignedEuros, parseEuros, trendClass } from "@/lib/format";

export function PurchaseForm({ exemplaire, index }: { exemplaire: Schemas["ExemplaireOut"]; index: number }) {
  const queryClient = useQueryClient();
  const [price, setPrice] = useState(
    exemplaire.purchase_price_cents === null ? "" : (exemplaire.purchase_price_cents / 100).toFixed(2),
  );
  const [date, setDate] = useState(exemplaire.purchase_date ?? "");
  const cents = parseEuros(price);
  const invalid = Number.isNaN(cents);

  const save = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.PATCH("/exemplaires/{exemplaire_id}", {
          params: { path: { exemplaire_id: exemplaire.id } },
          body: { purchase_price_cents: cents, purchase_date: date || null },
        }),
      ),
    onSuccess: () => queryClient.invalidateQueries(),
  });

  return (
    <form
      className="flex flex-wrap items-center gap-2 text-sm"
      onSubmit={(event) => {
        event.preventDefault();
        if (!invalid) save.mutate();
      }}
    >
      <span className="w-6 text-muted">#{index}</span>
      <input
        inputMode="decimal"
        placeholder="Prix € "
        value={price}
        onChange={(e) => setPrice(e.target.value)}
        aria-invalid={invalid}
        className="tabular w-28 rounded-md border border-border bg-surface px-2 py-1 aria-invalid:border-down"
      />
      <input
        type="date"
        value={date}
        onChange={(e) => setDate(e.target.value)}
        className="rounded-md border border-border bg-surface px-2 py-1"
      />
      <button
        type="submit"
        disabled={invalid || save.isPending}
        className="rounded-md bg-accent px-3 py-1 text-white disabled:opacity-50"
      >
        Enregistrer
      </button>
      <span className={`tabular ${trendClass(exemplaire.net_gain_cents)}`}>
        {exemplaire.net_gain_cents !== null && `plus-value nette ${formatSignedEuros(exemplaire.net_gain_cents)}`}
      </span>
      {save.isError && <span className="text-down">{(save.error as Error).message}</span>}
      {save.isSuccess && <span className="text-up">enregistré</span>}
    </form>
  );
}
