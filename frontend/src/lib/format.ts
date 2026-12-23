const euros = new Intl.NumberFormat("fr-FR", { style: "currency", currency: "EUR" });
const dateTime = new Intl.DateTimeFormat("fr-FR", { dateStyle: "short", timeStyle: "short" });
const shortDate = new Intl.DateTimeFormat("fr-FR", { day: "2-digit", month: "short" });

export function formatEuros(cents: number | null | undefined): string {
  return cents === null || cents === undefined ? "—" : euros.format(cents / 100);
}

export function formatSignedEuros(cents: number | null | undefined): string {
  if (cents === null || cents === undefined) return "—";
  return (cents > 0 ? "+" : "") + euros.format(cents / 100);
}

export function formatPct(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return `${value > 0 ? "+" : ""}${value.toLocaleString("fr-FR", { maximumFractionDigits: 1 })} %`;
}

export function formatDateTime(iso: string | null | undefined): string {
  return iso ? dateTime.format(new Date(iso)) : "—";
}

export function formatShortDate(value: number | string): string {
  return shortDate.format(new Date(value));
}

export function formatAgo(iso: string | null | undefined): string {
  if (!iso) return "jamais";
  const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (minutes < 1) return "à l'instant";
  if (minutes < 60) return `il y a ${minutes} min`;
  const hours = Math.round(minutes / 60);
  if (hours < 48) return `il y a ${hours} h`;
  return `il y a ${Math.round(hours / 24)} j`;
}

/** Saisie en euros (« 12,50 ») vers des centimes. Renvoie null si vide, NaN si invalide. */
export function parseEuros(text: string): number | null {
  const cleaned = text.replace(/\s|€/g, "").replace(",", ".");
  if (cleaned === "") return null;
  if (!/^\d+(\.\d{1,2})?$/.test(cleaned)) return Number.NaN;
  return Math.round(Number(cleaned) * 100);
}

export function trendClass(value: number | null | undefined): string {
  if (value === null || value === undefined || value === 0) return "text-muted";
  return value > 0 ? "text-up" : "text-down";
}
