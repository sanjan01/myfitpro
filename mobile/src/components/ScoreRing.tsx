import React from 'react';
import { Text, View } from 'react-native';
import Svg, { Circle } from 'react-native-svg';
import { colors, scoreColor } from '@/lib/theme';

export function ScoreRing({ score, size = 150 }: { score: number | null; size?: number }) {
  const stroke = 12;
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  const v = score == null ? 0 : Math.max(0, Math.min(100, score));
  const col = scoreColor(score);
  return (
    <View style={{ width: size, height: size, alignItems: 'center', justifyContent: 'center' }}
      accessibilityLabel={score == null ? 'Physiq Score not available yet' : `Physiq Score ${Math.round(v)} out of 100`}>
      <Svg width={size} height={size} style={{ position: 'absolute' }}>
        <Circle cx={size / 2} cy={size / 2} r={r} stroke={colors.cardAlt} strokeWidth={stroke} fill="none" />
        {v > 0 && <Circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          stroke={col}
          strokeWidth={stroke}
          fill="none"
          strokeLinecap="round"
          strokeDasharray={`${(c * v) / 100} ${c}`}
          rotation={-90}
          origin={`${size / 2}, ${size / 2}`}
        />}
      </Svg>
      <Text style={{ color: colors.text, fontSize: size * 0.28, fontWeight: '800' }}>
        {score == null ? '–' : Math.round(v)}
      </Text>
      <Text style={{ color: colors.muted, fontSize: 12, marginTop: -2 }}>Physiq Score</Text>
    </View>
  );
}
