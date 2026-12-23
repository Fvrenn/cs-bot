"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { AlertList } from "@/components/alerts";
import { Card, ErrorBox, Loading } from "@/components/ui";
import { api, unwrap } from "@/lib/api";

export default function AlertesPage() {
  const alertes = useQuery({ queryKey: ["alertes"], queryFn: async () => unwrap(await api.GET("/alertes")) });
  const me = useQuery({ queryKey: ["me"], queryFn: async () => unwrap(await api.GET("/me")) });

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Alertes</h1>
      {me.data && !me.data.discord_configured && (
        <Card>
          <p className="text-sm">
            Les alertes s&apos;affichent ici et sur le dashboard. Pour les recevoir sur Discord, ajoute un
            webhook dans ton <Link href="/profil" className="text-accent underline">profil</Link>.
          </p>
        </Card>
      )}
      <Card>
        {alertes.isPending ? (
          <Loading />
        ) : alertes.isError ? (
          <ErrorBox error={alertes.error} />
        ) : (
          <AlertList alertes={alertes.data} showSkin />
        )}
        <p className="mt-3 text-xs text-muted">
          Pour créer une alerte, ouvre la page d&apos;un skin de ton inventaire ou de tes suivis. Le
          contrôle a lieu après chaque relevé, toutes les heures. Une alerte prévient une fois, puis se
          réarme seule quand le prix est revenu de 5 % de l&apos;autre côté du seuil.
        </p>
      </Card>
    </div>
  );
}
