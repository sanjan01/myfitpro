import { useEffect, useState } from 'react';
import { ScrollView, View } from 'react-native';
import { Button, Card, Chip, ErrorText, Input, Loading, Muted, s, Title } from '@/components/ui';
import { api, Goals, Profile } from '@/lib/api';
import { colors } from '@/lib/theme';

const FIELDS: { key: keyof Goals; label: string }[] = [
  { key: 'target_weight', label: 'Target weight (kg)' },
  { key: 'height_cm', label: 'Height (cm)' },
  { key: 'weekly_workout_goal', label: 'Workouts per week' },
  { key: 'daily_calories_goal', label: 'Calories per day' },
  { key: 'daily_water_goal', label: 'Water per day (glasses)' },
  { key: 'daily_sleep_goal', label: 'Sleep per night (hours)' },
];
const LEVELS = ['Beginner', 'Intermediate', 'Advanced'];
const GENDERS = ['Male', 'Female', 'Other'];

export default function GoalsScreen() {
  const [g, setG] = useState<Record<string, string> | null>(null);
  const [p, setP] = useState<Profile>({});
  const [error, setError] = useState('');
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.get<{ goals: Goals; profile: Profile }>('/me').then((r) => {
      setG(Object.fromEntries(Object.entries(r.goals).map(([k, v]) => [k, String(v)])));
      setP(r.profile);
    }).catch((e) => setError((e as Error).message));
  }, []);

  async function save() {
    if (!g) return;
    setBusy(true);
    setError('');
    setSaved(false);
    try {
      const goals: Record<string, number> = {};
      for (const f of FIELDS) {
        const n = Number(String(g[f.key]).replace(',', '.'));
        if (!Number.isFinite(n)) throw new Error(`${f.label} must be a number.`);
        goals[f.key] = n;
      }
      await api.put('/me/goals', goals);
      await api.put('/me/profile', { age: p.age ? Number(p.age) : undefined, gender: p.gender, fitness_level: p.fitness_level });
      setSaved(true);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (!g) return error ? <View style={[s.screen, s.content]}><ErrorText>{error}</ErrorText></View> : <Loading />;
  return (
    <ScrollView style={s.screen} contentContainerStyle={s.content} keyboardShouldPersistTaps="handled">
      <Card>
        <Title>Goals</Title>
        {FIELDS.map((f) => (
          <Input key={f.key} label={f.label} value={g[f.key]} keyboardType="decimal-pad"
            onChangeText={(t) => setG({ ...g, [f.key]: t })} />
        ))}
      </Card>
      <Card>
        <Title>Profile</Title>
        <Input label="Age" value={p.age ? String(p.age) : ''} keyboardType="numeric"
          onChangeText={(t) => setP({ ...p, age: t ? Number(t) : undefined })} />
        <Muted style={{ marginBottom: 8 }}>Fitness level</Muted>
        <View style={s.wrap}>{LEVELS.map((l) => <Chip key={l} label={l} active={p.fitness_level === l}
          onPress={() => setP({ ...p, fitness_level: l })} />)}</View>
        <Muted style={{ marginVertical: 8 }}>Gender</Muted>
        <View style={s.wrap}>{GENDERS.map((l) => <Chip key={l} label={l} active={p.gender === l}
          onPress={() => setP({ ...p, gender: l })} />)}</View>
      </Card>
      <ErrorText>{error}</ErrorText>
      {saved ? <Muted style={{ color: colors.good, marginBottom: 10 }}>✓ Saved. Your score and tips now use these goals.</Muted> : null}
      <Button title="Save" onPress={save} loading={busy} />
    </ScrollView>
  );
}
