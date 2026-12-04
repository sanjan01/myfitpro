import { useEffect, useState } from 'react';
import { ScrollView, Text, useWindowDimensions, View } from 'react-native';
import { ForecastChart } from '@/components/ForecastChart';
import { Card, Chip, ErrorText, Loading, Muted, s, Title } from '@/components/ui';
import { api, ForecastDetail } from '@/lib/api';
import { colors, fmtDate } from '@/lib/theme';

export default function Forecast() {
  const { width } = useWindowDimensions();
  const [metric, setMetric] = useState<'weight' | 'physiq'>('weight');
  const [weeks, setWeeks] = useState(8);
  const [data, setData] = useState<ForecastDetail | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let alive = true;
    api.get<ForecastDetail>(`/forecast?metric=${metric}&weeks=${weeks}`)
      .then((d) => { if (alive) { setData(d); setError(''); } })
      .catch((e: Error) => { if (alive) setError(e.message); })
      .finally(() => { if (alive) setLoading(false); });
    return () => { alive = false; };
  }, [metric, weeks]);

  function choose(m: 'weight' | 'physiq', w: number) {
    if (m === metric && w === weeks) return;
    setLoading(true);
    setMetric(m);
    setWeeks(w);
  }

  const unit = metric === 'weight' ? 'kg' : 'pts';
  const eta = data?.eta;
  return (
    <ScrollView style={s.screen} contentContainerStyle={s.content}>
      <View style={s.wrap}>
        <Chip label="Weight" active={metric === 'weight'} onPress={() => choose('weight', weeks)} />
        <Chip label="Physiq Score" active={metric === 'physiq'} onPress={() => choose('physiq', weeks)} />
      </View>
      <View style={s.wrap}>
        {[4, 8, 12].map((w) => <Chip key={w} label={`${w} weeks`} active={weeks === w} onPress={() => choose(metric, w)} />)}
      </View>
      <ErrorText>{error}</ErrorText>
      {loading ? <Loading /> : data && (data.ok && data.end ? (
        <>
          <Card>
            <Text style={{ color: colors.muted }}>In {weeks} weeks</Text>
            <Text style={{ color: colors.text, fontSize: 30, fontWeight: '800' }}>{data.end.mean} {unit}</Text>
            <Muted>80% likely between {data.end.low} and {data.end.high} {unit}</Muted>
            <Muted>Trend: {data.slope_per_week! > 0 ? '+' : ''}{data.slope_per_week} {unit} per week</Muted>
            {metric === 'weight' && eta ? (
              <Text style={{ marginTop: 8, color: eta.status === 'on_track' || eta.status === 'at_target' ? colors.good : colors.warn }}>
                {eta.status === 'on_track' ? `At this pace you reach ${data.target} kg around ${fmtDate(eta.date)}.`
                  : eta.status === 'at_target' ? 'You are at your target weight. 🎉'
                  : eta.status === 'moving_away' ? `Your trend is moving away from your ${data.target} kg target.`
                  : eta.status === 'flat' ? 'Your weight is steady right now.'
                  : 'Your target is more than two years away at this pace.'}
              </Text>
            ) : null}
          </Card>
          <Card>
            <ForecastChart history={data.history ?? []} forecast={data.forecast ?? []} unit={unit}
              target={metric === 'weight' ? data.target : null} width={width - 32 - 34} />
            <View style={[s.wrap, { marginTop: 10, gap: 14 }]}>
              <Muted style={{ fontSize: 12 }}>● logged</Muted>
              <Muted style={{ fontSize: 12, color: colors.accent }}>━ forecast + 80% range</Muted>
              {metric === 'weight' && data.target ? <Muted style={{ fontSize: 12, color: colors.good }}>┅ target</Muted> : null}
            </View>
          </Card>
          {data.backtest ? (
            <Card>
              <Title>How accurate is it for you?</Title>
              <Muted>
                Tested on your own past entries: off by {data.backtest.trend_mae} {unit} on average, vs{' '}
                {data.backtest.naive_mae} {unit} for guessing “no change” ({data.backtest.n} checks).
              </Muted>
            </Card>
          ) : null}
          <Muted style={{ fontSize: 12 }}>
            The forecast fits a straight-line trend to your last 90 days. The shaded band is where the value will
            most likely be (80% of the time). Plateaus can make it less accurate.
          </Muted>
        </>
      ) : (
        <Card><Muted>{data.reason}</Muted></Card>
      ))}
    </ScrollView>
  );
}
