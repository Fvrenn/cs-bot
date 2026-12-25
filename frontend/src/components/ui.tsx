import { formatAgo, formatDateTime } from "@/lib/format";
import type { Schemas } from "@/lib/api";

export function Card({ title, children, className = "" }: {
  title?: string;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section className={`rounded-xl border border-border bg-surface p-4 ${className}`}>
      {title && <h2 className="mb-3 text-sm font-medium text-muted">{title}</h2>}
      {children}
    </section>
  );
}

export function Stat({ label, value, hint, valueClass = "" }: {
  label: string;
  value: React.ReactNode;
  hint?: React.ReactNode;
  valueClass?: string;
}) {
  return (
    <div>
      <div className="text-xs text-muted">{label}</div>
      <div className={`tabular mt-1 text-xl font-semibold ${valueClass}`}>{value}</div>
      {hint && <div className="mt-0.5 text-xs text-muted">{hint}</div>}
    </div>
  );
}

export function ErrorBox({ error }: { error: unknown }) {
  const message = error instanceof Error ? error.message : "Une erreur est survenue.";
  return (
    <div className="rounded-lg border border-down/40 bg-down/10 px-3 py-2 text-sm text-down">
      {message}
    </div>
  );
}

export function Loading() {
  return <div className="py-10 text-center text-sm text-muted">Chargement…</div>;
}

/** Date du prix affiché, avec la mention « ancienne » ou « annonce » quand il le faut. */
export function PriceFreshness({ value }: {
  value: { as_of: string | null; stale: boolean; basis: Schemas["Basis"] | null };
}) {
  if (!value.as_of) return <span className="text-muted">pas de prix</span>;
  return (
    <span className="inline-flex flex-wrap items-center gap-1 text-xs text-muted" title={formatDateTime(value.as_of)}>
      {formatAgo(value.as_of)}
      {value.basis === "annonce" && (
        <span className="rounded bg-border px-1.5 py-0.5" title="Aucune vente récente : prix de l'annonce la moins chère">
          annonce
        </span>
      )}
      {value.stale && (
        <span className="rounded bg-down/15 px-1.5 py-0.5 text-down" title="Plus de vente récente sur Skinport">
          ancienne
        </span>
      )}
    </span>
  );
}

export function SkinIcon({ url, name, size = 40 }: { url: string | null; name: string; size?: number }) {
  if (!url) return <div style={{ width: size, height: size }} className="shrink-0 rounded bg-border" />;
  return (
    // eslint-disable-next-line @next/next/no-img-element -- icônes Steam déjà petites, pas besoin d'optimisation
    <img src={`${url}/96fx96f`} alt={name} width={size} height={size} className="shrink-0 object-contain" />
  );
}

/** Boutons de choix d'une période ou d'un filtre, un seul actif. */
export function Tabs<T extends string>({ options, value, onChange }: {
  options: readonly { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
}) {
  return (
    <div className="flex gap-1">
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          onClick={() => onChange(option.value)}
          className={`rounded-md px-2.5 py-1 text-sm ${
            value === option.value ? "bg-accent text-white" : "text-muted hover:text-foreground"
          }`}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

export const PERIODES = [
  { value: "24h", label: "24 h" },
  { value: "7d", label: "7 j" },
  { value: "30d", label: "30 j" },
] as const;
export type Periode = (typeof PERIODES)[number]["value"];
