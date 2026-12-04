import React from 'react';
import { View } from 'react-native';
import Svg, { Circle, Line, Path, Polygon, Text as SvgText } from 'react-native-svg';
import { colors } from '@/lib/theme';

type Pt = { date: string; value: number };
type Fc = { date: string; mean: number; low: number; high: number };

/** Logged values as dots, the forecast as a line with its 80% range shaded, and the target as a dashed line. */
export function ForecastChart({ history, forecast, target, width, height = 220, unit = 'kg' }: {
  history: Pt[];
  forecast: Fc[];
  target?: number | null;
  width: number;
  height?: number;
  unit?: string;
}) {
  if (!history.length || !forecast.length || width <= 0) return null;
  const padL = 40, padR = 12, padT = 12, padB = 26;
  const t = (d: string) => Date.parse(d);
  const xs = [...history.map((p) => t(p.date)), ...forecast.map((p) => t(p.date))];
  const x0 = Math.min(...xs), x1 = Math.max(...xs);
  const ys = [...history.map((p) => p.value), ...forecast.flatMap((p) => [p.low, p.high])];
  if (target != null) ys.push(target);
  let y0 = Math.min(...ys), y1 = Math.max(...ys);
  const pad = Math.max(0.5, (y1 - y0) * 0.08);
  y0 -= pad; y1 += pad;
  const X = (d: string) => padL + ((t(d) - x0) / Math.max(1, x1 - x0)) * (width - padL - padR);
  const Y = (v: number) => padT + (1 - (v - y0) / Math.max(1e-6, y1 - y0)) * (height - padT - padB);

  const band = [
    ...forecast.map((p) => `${X(p.date)},${Y(p.high)}`),
    ...[...forecast].reverse().map((p) => `${X(p.date)},${Y(p.low)}`),
  ].join(' ');
  const meanPath = forecast.map((p, i) => `${i ? 'L' : 'M'}${X(p.date)} ${Y(p.mean)}`).join(' ');
  const ticks = [y0 + pad, (y0 + y1) / 2, y1 - pad];
  const fmt = (d: string) => {
    const [, m, day] = d.split('-');
    return `${Number(day)} ${['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][Number(m) - 1]}`;
  };
  const first = history[0].date, last = forecast[forecast.length - 1].date;

  return (
    <View accessibilityLabel={`Chart of ${history.length} logged values and the forecast to ${fmt(last)}`}>
      <Svg width={width} height={height}>
        {ticks.map((v, i) => (
          <React.Fragment key={i}>
            <Line x1={padL} x2={width - padR} y1={Y(v)} y2={Y(v)} stroke={colors.border} strokeWidth={1} />
            <SvgText x={padL - 6} y={Y(v) + 4} fill={colors.faint} fontSize={10} textAnchor="end">
              {v.toFixed(unit === 'kg' ? 1 : 0)}
            </SvgText>
          </React.Fragment>
        ))}
        <Polygon points={band} fill={colors.accent} fillOpacity={0.16} />
        <Path d={meanPath} stroke={colors.accent} strokeWidth={2.5} fill="none" />
        {target != null && (
          <Line x1={padL} x2={width - padR} y1={Y(target)} y2={Y(target)} stroke={colors.good}
            strokeWidth={1.5} strokeDasharray="6 5" />
        )}
        {history.map((p) => (
          <Circle key={p.date} cx={X(p.date)} cy={Y(p.value)} r={3} fill={colors.text} />
        ))}
        <SvgText x={padL} y={height - 6} fill={colors.faint} fontSize={10}>{fmt(first)}</SvgText>
        <SvgText x={width - padR} y={height - 6} fill={colors.faint} fontSize={10} textAnchor="end">{fmt(last)}</SvgText>
      </Svg>
    </View>
  );
}
