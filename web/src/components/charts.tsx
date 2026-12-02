"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { STATUS } from "@/lib/format";

// Recessive axes and grid; text in text inks, never series colors (dataviz rules).
const AXIS = { stroke: "#cfcfcf", tick: { fill: "#5f5f5f", fontSize: 12 }, tickLine: false };
const GRID = { stroke: "#ededed", vertical: false };
const TOOLTIP = {
  contentStyle: { borderRadius: 8, border: "1px solid #e5e5e5", fontSize: 12 },
  cursor: { stroke: "#9a9a9a", strokeDasharray: "3 3" },
};
const pctFmt = (v: number) => `${Math.round(v * 100)}%`;

export function TrendLines({
  data,
  series,
  percent = true,
  height = 240,
}: {
  data: Record<string, string | number | null>[];
  series: { key: string; label: string; color: string }[];
  percent?: boolean;
  height?: number;
}) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
        <CartesianGrid {...GRID} />
        <XAxis dataKey="label" {...AXIS} />
        <YAxis {...AXIS} width={44} tickFormatter={percent ? pctFmt : undefined} domain={percent ? [0, 1] : ["auto", "auto"]} />
        <Tooltip {...TOOLTIP} formatter={(v) => (percent ? pctFmt(Number(v)) : Number(v).toFixed(1))} />
        {series.map((s) => (
          <Line
            key={s.key}
            type="monotone"
            dataKey={s.key}
            name={s.label}
            stroke={s.color}
            strokeWidth={2}
            dot={{ r: 4, strokeWidth: 2, stroke: "#fff", fill: s.color }}
            activeDot={{ r: 5, strokeWidth: 2, stroke: "#fff" }}
            isAnimationActive={false}
          />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}

/** Horizontal bars, one per entity; each bar keeps its entity's color. */
export function HBars({
  data,
  percent = true,
  height,
  max,
}: {
  data: { label: string; value: number; color: string }[];
  percent?: boolean;
  height?: number;
  max?: number;
}) {
  return (
    <ResponsiveContainer width="100%" height={height ?? Math.max(120, data.length * 34 + 24)}>
      <BarChart data={data} layout="vertical" margin={{ top: 0, right: 24, bottom: 0, left: 0 }} barCategoryGap={4}>
        <CartesianGrid {...GRID} horizontal={false} vertical />
        <XAxis type="number" {...AXIS} tickFormatter={percent ? pctFmt : undefined} domain={[0, max ?? (percent ? 1 : "auto")]} />
        <YAxis type="category" dataKey="label" {...AXIS} width={150} />
        <Tooltip {...TOOLTIP} cursor={{ fill: "#f5f5f5" }} formatter={(v) => (percent ? pctFmt(Number(v)) : Number(v).toLocaleString())} />
        <Bar dataKey="value" name={percent ? "Share" : "Value"} radius={[0, 4, 4, 0]} isAnimationActive={false}>
          {data.map((d) => (
            <Cell key={d.label} fill={d.color} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

/** Verified / unverified / spoofed per bot: reserved status colors with a 2px surface gap
 * between stacked segments, always next to a text legend. */
export function VerificationBars({ data }: { data: { bot: string; verified: number; unverified: number; spoofed: number }[] }) {
  return (
    <ResponsiveContainer width="100%" height={Math.max(140, data.length * 30 + 30)}>
      <BarChart data={data} layout="vertical" margin={{ top: 0, right: 24, bottom: 0, left: 0 }} barCategoryGap={4}>
        <CartesianGrid {...GRID} horizontal={false} vertical />
        <XAxis type="number" {...AXIS} />
        <YAxis type="category" dataKey="bot" {...AXIS} width={150} />
        <Tooltip {...TOOLTIP} cursor={{ fill: "#f5f5f5" }} />
        <Bar dataKey="verified" name="Verified" stackId="v" fill={STATUS.good} stroke="#fff" strokeWidth={2} isAnimationActive={false} />
        <Bar dataKey="unverified" name="Unverified (no published IPs)" stackId="v" fill={STATUS.neutral} stroke="#fff" strokeWidth={2} isAnimationActive={false} />
        <Bar dataKey="spoofed" name="Spoofed" stackId="v" fill={STATUS.critical} stroke="#fff" strokeWidth={2} radius={[0, 4, 4, 0]} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  );
}
