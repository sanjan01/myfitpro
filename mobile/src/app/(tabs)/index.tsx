import Ionicons from '@expo/vector-icons/Ionicons';
import * as Speech from 'expo-speech';
import { router, useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { Pressable, RefreshControl, ScrollView, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { ScoreRing } from '@/components/ScoreRing';
import { Bar, Button, Card, ErrorText, Loading, Muted, s, Title } from '@/components/ui';
import { api, Dashboard, Recommendation } from '@/lib/api';
import { colors, fmtDate, scoreColor } from '@/lib/theme';

const SUB = [
  { key: 'consistency', label: 'Consistency', weight: '30%' },
  { key: 'body', label: 'Body composition', weight: '25%' },
  { key: 'recovery', label: 'Recovery & sleep', weight: '25%' },
  { key: 'nutrition', label: 'Nutrition', weight: '20%' },
];

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening';
}

function Tile({ icon, label, value, sub }: { icon: React.ComponentProps<typeof Ionicons>['name']; label: string;
  value: string; sub?: string }) {
  return (
    <View style={{ width: '48%', backgroundColor: colors.cardAlt, borderRadius: 14, padding: 12, marginBottom: 10 }}>
      <View style={s.row}>
        <Ionicons name={icon} size={16} color={colors.accent} />
        <Text style={{ color: colors.muted, marginLeft: 6, fontSize: 13 }}>{label}</Text>
      </View>
      <Text style={{ color: colors.text, fontSize: 20, fontWeight: '800', marginTop: 6 }}>{value}</Text>
      {sub ? <Text style={{ color: colors.faint, fontSize: 12, marginTop: 2 }}>{sub}</Text> : null}
    </View>
  );
}

function RecCard({ rec, onAnswer }: { rec: Recommendation; onAnswer: (id: string, r: string) => void }) {
  return (
    <View style={{ borderTopWidth: 1, borderTopColor: colors.border, paddingTop: 12, marginTop: 12 }}>
      <Text style={{ color: colors.accent, fontSize: 12, fontWeight: '700' }}>{rec.category.toUpperCase()}</Text>
      <Text style={{ color: colors.text, fontSize: 16, fontWeight: '700', marginTop: 4 }}>{rec.title}</Text>
      <Muted style={{ marginTop: 4 }}>Why: {rec.why}</Muted>
      <Text style={{ color: colors.text, marginTop: 6, lineHeight: 20 }}>{rec.action}</Text>
      <View style={[s.row, { marginTop: 10, gap: 8 }]}>
        <Button small title="Done" onPress={() => onAnswer(rec.id, 'done')} />
        <Button small variant="outline" title="Helpful" onPress={() => onAnswer(rec.id, 'helpful')} />
        <Button small variant="ghost" title="Not for me" onPress={() => onAnswer(rec.id, 'not_for_me')} />
      </View>
    </View>
  );
}

export default function Home() {
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState('');
  const [refreshing, setRefreshing] = useState(false);
  const [speaking, setSpeaking] = useState(false);

  const load = useCallback(async () => {
    try {
      setError('');
      setData(await api.get<Dashboard>('/dashboard'));
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  useFocusEffect(useCallback(() => {
    void load();
  }, [load]));

  async function answer(id: string, response: string) {
    if (!data) return;
    setData({ ...data, recommendations: data.recommendations.filter((r) => r.id !== id || response === 'helpful') });
    try {
      await api.post(`/recommendations/${id}/feedback`, { response });
    } catch {
      void load();
    }
  }

  function speakBriefing() {
    if (!data) return;
    if (speaking) {
      void Speech.stop();
      setSpeaking(false);
      return;
    }
    setSpeaking(true);
    Speech.speak(data.briefing, { language: 'en-IN', onDone: () => setSpeaking(false), onStopped: () => setSpeaking(false) });
  }

  if (!data && !error) return <Loading text="Loading your dashboard… (the first load can take a minute)" />;

  const t = data?.today;
  const fc = data?.forecast;
  return (
    <SafeAreaView style={s.screen} edges={['top']}>
      <ScrollView contentContainerStyle={s.content}
        refreshControl={<RefreshControl refreshing={refreshing} tintColor={colors.accent}
          onRefresh={async () => { setRefreshing(true); await load(); setRefreshing(false); }} />}>
        <Text style={{ color: colors.muted, fontSize: 15 }}>{greeting()},</Text>
        <Text style={{ color: colors.text, fontSize: 26, fontWeight: '800', marginBottom: 14 }}>
          {data?.user.name.split(' ')[0] ?? ''}
        </Text>
        <ErrorText>{error}</ErrorText>
        {error && !data ? <Button title="Try again" onPress={load} /> : null}

        {data && t && (
          <>
            <Card style={{ alignItems: 'center' }}>
              <ScoreRing score={data.physiq.score} />
              {data.physiq.change_7d ? (
                <Text style={{ color: data.physiq.change_7d > 0 ? colors.good : colors.bad, marginTop: 8, fontWeight: '700' }}>
                  {data.physiq.change_7d > 0 ? '▲' : '▼'} {Math.abs(data.physiq.change_7d)} this week
                </Text>
              ) : null}
              {data.physiq.score == null ? (
                <Muted style={{ textAlign: 'center', marginTop: 10 }}>
                  Log a workout, your weight, sleep or a meal and your Physiq Score appears here.
                </Muted>
              ) : null}
              <View style={{ alignSelf: 'stretch', marginTop: 16 }}>
                {SUB.map((x) => {
                  const v = data.physiq.sub_scores[x.key];
                  return (
                    <View key={x.key} style={{ marginBottom: 12 }}>
                      <View style={[s.row, { justifyContent: 'space-between', marginBottom: 5 }]}>
                        <Text style={{ color: colors.text, fontWeight: '600' }}>{x.label}
                          <Text style={{ color: colors.faint, fontWeight: '400' }}>  ·  {x.weight}</Text></Text>
                        <Text style={{ color: scoreColor(v), fontWeight: '700' }}>{v == null ? 'no data' : Math.round(v)}</Text>
                      </View>
                      <Bar value={v} color={scoreColor(v)} />
                      {data.physiq.notes[x.key] ? (
                        <Text style={{ color: colors.faint, fontSize: 12, marginTop: 4 }}>{data.physiq.notes[x.key]}</Text>
                      ) : null}
                    </View>
                  );
                })}
              </View>
            </Card>

            <Card>
              <View style={[s.row, { justifyContent: 'space-between' }]}>
                <Title>Today</Title>
                {data.streak > 0 ? <Text style={{ color: colors.warn, fontWeight: '700' }}>🔥 {data.streak}-day streak</Text> : null}
              </View>
              <View style={[s.wrap, { justifyContent: 'space-between' }]}>
                <Tile icon="water" label="Water" value={`${t.water_glasses_today}/${t.water_goal_glasses}`} sub="glasses" />
                <Tile icon="barbell" label="Workouts" value={`${t.workouts_this_week ?? 0}/${t.weekly_workout_goal}`}
                  sub={t.trained_today ? 'trained today ✓' : 'this week'} />
                <Tile icon="restaurant" label="Calories" value={`${t.calories_today}`}
                  sub={t.calorie_goal ? `goal ${t.calorie_goal} · ${t.protein_g_today} g protein` : `${t.protein_g_today} g protein`} />
                <Tile icon="moon" label="Sleep" value={t.last_sleep_hours != null ? `${t.last_sleep_hours} h` : '–'}
                  sub={`goal ${t.sleep_goal_hours} h`} />
              </View>
              <Pressable onPress={speakBriefing} style={[s.row, { marginTop: 4 }]} accessibilityRole="button">
                <Ionicons name={speaking ? 'stop-circle' : 'volume-high'} size={20} color={colors.accent} />
                <Text style={{ color: colors.accent, marginLeft: 8, fontWeight: '700' }}>
                  {speaking ? 'Stop' : 'Hear my day summary'}
                </Text>
              </Pressable>
            </Card>

            <Pressable onPress={() => router.push('/forecast')} accessibilityRole="button">
              <Card>
                <View style={[s.row, { justifyContent: 'space-between' }]}>
                  <Title>Weight forecast</Title>
                  <Ionicons name="chevron-forward" size={18} color={colors.faint} />
                </View>
                {fc?.ok && fc.end ? (
                  <>
                    <Text style={{ color: colors.text, fontSize: 22, fontWeight: '800' }}>
                      {fc.end.mean} kg <Text style={{ color: colors.muted, fontSize: 14, fontWeight: '400' }}>in 8 weeks</Text>
                    </Text>
                    <Muted>80% likely between {fc.end.low} and {fc.end.high} kg · trend {fc.slope_per_week! > 0 ? '+' : ''}{fc.slope_per_week} kg/week</Muted>
                    {fc.eta?.status === 'on_track' && fc.eta.date ? (
                      <Text style={{ color: colors.good, marginTop: 6 }}>On track to reach {t.target_weight_kg} kg around {fmtDate(fc.eta.date)}</Text>
                    ) : null}
                  </>
                ) : (
                  <Muted>{fc?.reason || 'Log your weight on a few days to unlock a prediction.'}</Muted>
                )}
              </Card>
            </Pressable>

            <Card>
              <Title>For you today</Title>
              {data.recommendations.length ? data.recommendations.map((r) => (
                <RecCard key={r.id} rec={r} onAnswer={answer} />
              )) : (
                <Muted>Nothing needs fixing right now. Keep logging and new tips appear when your data shows something.</Muted>
              )}
            </Card>
          </>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}
