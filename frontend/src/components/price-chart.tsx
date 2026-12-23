"use client";

import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { formatDateTime, formatEuros, formatShortDate } from "@/lib/format";

export type ChartPoint = { t: string; v: number | null };
export type ChartSeries = {
  name: string;
  points: ChartPoint[];
  color: string;
  dashed?: boolean;
  hideInLegend?: boolean;
};

type Row = { t: number; v: number | null };

function toRows(points: ChartPoint[]): Row[] {
  return points.map((p) => ({ t: new Date(p.t).getTime(), v: p.v }));
}

/** Courbes de prix sur un axe de temps commun. Une valeur nulle coupe la ligne (trou de collecte). */
export function PriceChart({ series, height = 320 }: { series: ChartSeries[]; height?: number }) {
  const visible = series.filter((s) => s.points.some((p) => p.v !== null));
  if (visible.length === 0) {
    return (
      <div style={{ height }} className="flex items-center justify-center text-sm text-muted">
        Pas encore de relevé sur cette période.
      </div>
    );
  }
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart margin={{ top: 8, right: 8, bottom: 0, left: 8 }}>
        <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" vertical={false} />
        <XAxis
          dataKey="t"
          type="number"
          scale="time"
          domain={["dataMin", "dataMax"]}
          tickFormatter={formatShortDate}
          stroke="var(--muted)"
          fontSize={12}
          allowDuplicatedCategory={false}
        />
        <YAxis
          tickFormatter={(cents: number) => formatEuros(cents)}
          stroke="var(--muted)"
          fontSize={12}
          width={84}
          domain={["auto", "auto"]}
        />
        <Tooltip
          labelFormatter={(t) => formatDateTime(new Date(Number(t)).toISOString())}
          formatter={(value) => formatEuros(Number(value))}
          contentStyle={{ background: "var(--surface)", border: "1px solid var(--border)", borderRadius: 8 }}
        />
        <Legend wrapperStyle={{ fontSize: 12 }} />
        {visible.map((s, index) => (
          <Line
            key={`${s.name}-${index}`}
            data={toRows(s.points)}
            dataKey="v"
            name={s.name}
            stroke={s.color}
            strokeWidth={s.dashed ? 1.5 : 2}
            strokeDasharray={s.dashed ? "6 4" : undefined}
            dot={false}
            isAnimationActive={false}
            connectNulls={false}
            legendType={s.hideInLegend ? "none" : s.dashed ? "plainline" : "line"}
          />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}
