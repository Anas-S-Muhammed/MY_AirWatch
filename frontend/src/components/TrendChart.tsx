import {
  Area,
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { WeatherPoint } from "../types/api";

interface TrendDatum {
  time: string;
  PM2_5?: number;
  PM10?: number;
  temperature_c?: number;
  humidity_pct?: number;
  precipitation_mm?: number;
}

interface TrendChartProps {
  data: TrendDatum[];
  weather?: WeatherPoint[];
}

interface WeatherFields {
  temperature_c?: number;
  humidity_pct?: number;
  precipitation_mm?: number;
}

function weatherKey(iso: string): string {
  return new Date(iso).toLocaleString("en-MY", {
    timeZone: "Asia/Kuala_Lumpur",
    day: "2-digit",
    month: "short",
    hour: "2-digit",
  });
}

export default function TrendChart({ data, weather = [] }: TrendChartProps) {
  const byTime = new Map<string, WeatherFields>();
  for (const w of weather) {
    if (!w.observed_at) continue;
    byTime.set(weatherKey(w.observed_at), {
      temperature_c: w.temperature_c ?? undefined,
      humidity_pct: w.humidity_pct ?? undefined,
      precipitation_mm: w.precipitation_mm ?? undefined,
    });
  }

  const merged = data.map((row) => {
    const w = byTime.get(row.time);
    return w ? { ...row, ...w } : { ...row };
  });

  // The right axis carries temperature (°C) and humidity (%) together.
  // Derive its domain from the data instead of clipping humidity at 40%.
  const weatherMax = merged.reduce(
    (max, row) => Math.max(max, row.temperature_c ?? 0, row.humidity_pct ?? 0),
    0
  );
  const rightDomainMax = Math.max(40, Math.ceil(weatherMax * 1.1));

  return (
    <div className="trend-chart-wrap" style={{ height: 330, width: "100%" }}>
      <ResponsiveContainer>
        <ComposedChart data={merged} margin={{ top: 16, right: 10, left: -20, bottom: 0 }}>
          <defs>
            <linearGradient id="pm25Fill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#47b9ad" stopOpacity={0.25} />
              <stop offset="95%" stopColor="#47b9ad" stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid stroke="#e9eef0" vertical={false} />
          <XAxis
            dataKey="time"
            tickLine={false}
            axisLine={false}
            tick={{ fill: "#75818a", fontSize: 11 }}
            minTickGap={28}
          />
          <YAxis
            yAxisId="left"
            tickLine={false}
            axisLine={false}
            tick={{ fill: "#75818a", fontSize: 11 }}
          />
          <YAxis
            yAxisId="right"
            orientation="right"
            tickLine={false}
            axisLine={false}
            tick={{ fill: "#75818a", fontSize: 11 }}
            domain={[0, rightDomainMax]}
          />
          <Tooltip
            contentStyle={{ border: "1px solid #e4e9ea", borderRadius: 8, fontSize: 12 }}
          />
          {/* Linear segments only: no smoothing is implied between observations. */}
          <Area
            yAxisId="left"
            type="linear"
            dataKey="PM2_5"
            name="PM2.5"
            stroke="#178e84"
            strokeWidth={2.5}
            fill="url(#pm25Fill)"
          />
          <Area
            yAxisId="left"
            type="linear"
            dataKey="PM10"
            name="PM10"
            stroke="#6f8dac"
            strokeWidth={2}
            fill="none"
          />
          <Line
            yAxisId="right"
            type="linear"
            dataKey="temperature_c"
            name="Temp (C)"
            stroke="#ed9b54"
            strokeWidth={1.8}
            dot={false}
          />
          <Line
            yAxisId="right"
            type="linear"
            dataKey="humidity_pct"
            name="Humidity (%)"
            stroke="#47b9ad"
            strokeWidth={1.6}
            dot={false}
            strokeDasharray="4 3"
          />
          <Bar
            yAxisId="left"
            dataKey="precipitation_mm"
            name="Precip (mm)"
            fill="#6f8dac"
            fillOpacity={0.28}
            barSize={4}
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
