import Ionicons from '@expo/vector-icons/Ionicons';
import * as Haptics from 'expo-haptics';
import { useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { Alert, KeyboardAvoidingView, Platform, Pressable, ScrollView, Text, View } from 'react-native';
import { Button, Card, Chip, ErrorText, Input, Muted, s, Title } from '@/components/ui';
import { Action, api } from '@/lib/api';
import { colors, fmtDate } from '@/lib/theme';

type Kind = 'workout' | 'weight' | 'water' | 'sleep' | 'meal';
const KINDS: { kind: Kind; label: string; list: string }[] = [
  { kind: 'workout', label: 'Workout', list: 'workouts' },
  { kind: 'weight', label: 'Weight', list: 'weights' },
  { kind: 'water', label: 'Water', list: 'water' },
  { kind: 'sleep', label: 'Sleep', list: 'sleep' },
  { kind: 'meal', label: 'Meal', list: 'nutrition' },
];
const QUALITY = ['Very Poor', 'Poor', 'Fair', 'Good', 'Excellent'];
type Row = Record<string, string | number | null> & { id: number; date: string };

function describe(kind: Kind, r: Row) {
  switch (kind) {
    case 'workout': return `${r.exercise} · ${r.duration} min · ${r.calories} kcal`;
    case 'weight': return `${r.weight} kg`;
    case 'water': return `${r.glasses} glass${r.glasses === 1 ? '' : 'es'}`;
    case 'sleep': return `${r.hours} h${r.quality ? ` · ${r.quality}` : ''}`;
    case 'meal': return `${r.meal} · ${r.calories} kcal · ${r.protein_g ?? 0} g protein`;
  }
}

export default function Log() {
  const [kind, setKind] = useState<Kind>('workout');
  const [daysAgo, setDaysAgo] = useState(0);
  const [v, setV] = useState<Record<string, string>>({});
  const [quality, setQuality] = useState<string | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [last, setLast] = useState<Action | null>(null);
  const [rows, setRows] = useState<Row[]>([]);
  const list = KINDS.find((k) => k.kind === kind)!.list;
  const set = (k: string) => (t: string) => setV({ ...v, [k]: t });
  const num = (k: string) => (v[k] ? Number(v[k].replace(',', '.')) : undefined);

  const loadRows = useCallback(async () => {
    try {
      setRows((await api.get<{ items: Row[] }>(`/logs/${list}?limit=10`)).items);
    } catch {
      setRows([]);
    }
  }, [list]);

  useFocusEffect(useCallback(() => {
    void loadRows();
  }, [loadRows]));

  function choose(k: Kind) {
    setKind(k);
    setV({});
    setQuality(null);
    setError('');
    setLast(null);
  }

  async function save(values: Record<string, unknown>) {
    setBusy(true);
    setError('');
    try {
      const res = await api.post<Action>('/log', { kind, values, days_ago: daysAgo });
      setLast(res);
      setV({});
      setQuality(null);
      void Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success).catch(() => {});
      void loadRows();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function submit() {
    switch (kind) {
      case 'workout':
        if (!v.exercise) return setError('What exercise did you do?');
        if (!num('minutes')) return setError('How many minutes?');
        return save({ exercise: v.exercise, duration_min: num('minutes'), sets: num('sets'), reps: num('reps') });
      case 'weight':
        if (!num('kg')) return setError('Enter your weight in kg.');
        return save({ value: num('kg'), unit: 'kg' });
      case 'water':
        if (!num('glasses')) return setError('How many glasses?');
        return save({ amount: num('glasses'), unit: 'glasses' });
      case 'sleep':
        if (!num('hours')) return setError('How many hours did you sleep?');
        return save({ hours: num('hours'), ...(quality ? { quality } : {}) });
      case 'meal':
        if (!v.meal) return setError('What did you eat?');
        if (num('calories') == null) return setError('Roughly how many calories? (Groot can estimate for you.)');
        return save({ meal: v.meal, calories: num('calories'), protein_g: num('protein'), carbs_g: num('carbs'),
          fats_g: num('fats') });
    }
  }

  async function undo() {
    if (!last?.undo) return;
    try {
      await api.post('/log/undo', last.undo);
      setLast(null);
      void loadRows();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  function remove(r: Row) {
    const go = async () => {
      try {
        await api.del(`/logs/${list}/${r.id}`);
        void loadRows();
      } catch (e) {
        setError((e as Error).message);
      }
    };
    if (Platform.OS === 'web') return void go();
    Alert.alert('Delete entry?', describe(kind, r), [
      { text: 'Cancel', style: 'cancel' },
      { text: 'Delete', style: 'destructive', onPress: () => void go() },
    ]);
  }

  return (
    <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={s.screen}>
      <ScrollView contentContainerStyle={s.content} keyboardShouldPersistTaps="handled">
        <View style={s.wrap}>
          {KINDS.map((k) => <Chip key={k.kind} label={k.label} active={kind === k.kind} onPress={() => choose(k.kind)} />)}
        </View>

        <Card>
          <View style={[s.row, { marginBottom: 12 }]}>
            {['Today', 'Yesterday'].map((l, i) => (
              <Chip key={l} label={l} active={daysAgo === i} onPress={() => setDaysAgo(i)} />
            ))}
          </View>

          {kind === 'workout' && (
            <>
              <Input label="Exercise" value={v.exercise ?? ''} onChangeText={set('exercise')} placeholder="e.g. Bench Press, Running" />
              <View style={[s.row, { gap: 10 }]}>
                <View style={{ flex: 1 }}><Input label="Minutes" value={v.minutes ?? ''} onChangeText={set('minutes')} keyboardType="numeric" /></View>
                <View style={{ flex: 1 }}><Input label="Sets" value={v.sets ?? ''} onChangeText={set('sets')} keyboardType="numeric" /></View>
                <View style={{ flex: 1 }}><Input label="Reps" value={v.reps ?? ''} onChangeText={set('reps')} keyboardType="numeric" /></View>
              </View>
            </>
          )}
          {kind === 'weight' && (
            <Input label="Weight (kg)" value={v.kg ?? ''} onChangeText={set('kg')} keyboardType="decimal-pad" placeholder="e.g. 78.4" />
          )}
          {kind === 'water' && (
            <>
              <Label2>Quick add</Label2>
              <View style={[s.row, { gap: 8, marginBottom: 12 }]}>
                {[1, 2, 3].map((n) => (
                  <Button key={n} small variant="outline" title={`+${n} glass${n > 1 ? 'es' : ''}`}
                    onPress={() => void save({ amount: n, unit: 'glasses' })} disabled={busy} />
                ))}
              </View>
              <Input label="Or enter glasses (250 ml each)" value={v.glasses ?? ''} onChangeText={set('glasses')} keyboardType="numeric" />
            </>
          )}
          {kind === 'sleep' && (
            <>
              <Input label="Hours slept" value={v.hours ?? ''} onChangeText={set('hours')} keyboardType="decimal-pad" placeholder="e.g. 7.5" />
              <Label2>How well? (optional)</Label2>
              <View style={s.wrap}>
                {QUALITY.map((q) => <Chip key={q} label={q} active={quality === q} onPress={() => setQuality(quality === q ? null : q)} />)}
              </View>
            </>
          )}
          {kind === 'meal' && (
            <>
              <Input label="What did you eat?" value={v.meal ?? ''} onChangeText={set('meal')} placeholder="e.g. 2 masala dosa" />
              <View style={[s.row, { gap: 10 }]}>
                <View style={{ flex: 1 }}><Input label="Calories" value={v.calories ?? ''} onChangeText={set('calories')} keyboardType="numeric" /></View>
                <View style={{ flex: 1 }}><Input label="Protein g" value={v.protein ?? ''} onChangeText={set('protein')} keyboardType="numeric" /></View>
              </View>
              <View style={[s.row, { gap: 10 }]}>
                <View style={{ flex: 1 }}><Input label="Carbs g" value={v.carbs ?? ''} onChangeText={set('carbs')} keyboardType="numeric" /></View>
                <View style={{ flex: 1 }}><Input label="Fats g" value={v.fats ?? ''} onChangeText={set('fats')} keyboardType="numeric" /></View>
              </View>
              <Muted style={{ fontSize: 12, marginBottom: 10 }}>Don’t know the numbers? Tell Groot “I had 2 dosas” and it estimates them.</Muted>
            </>
          )}

          <ErrorText>{error}</ErrorText>
          <Button title="Save" onPress={submit} loading={busy} />
          {last ? (
            <View style={[s.row, { marginTop: 12, justifyContent: 'space-between' }]}>
              <Text style={{ color: colors.good, flex: 1 }}>✓ {last.summary}</Text>
              <Button small variant="ghost" title="Undo" onPress={undo} />
            </View>
          ) : null}
        </Card>

        <Card>
          <Title>Recent</Title>
          {rows.length ? rows.map((r) => (
            <View key={r.id} style={[s.row, { paddingVertical: 8, borderTopWidth: 1, borderTopColor: colors.border }]}>
              <Text style={{ color: colors.faint, width: 86, fontSize: 13 }}>{fmtDate(String(r.date))}</Text>
              <Text style={{ color: colors.text, flex: 1 }}>{describe(kind, r)}</Text>
              <Pressable onPress={() => remove(r)} hitSlop={10} accessibilityLabel="Delete entry">
                <Ionicons name="trash-outline" size={18} color={colors.faint} />
              </Pressable>
            </View>
          )) : <Muted>Nothing logged yet.</Muted>}
        </Card>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

function Label2({ children }: { children: React.ReactNode }) {
  return <Text style={{ color: colors.muted, fontSize: 13, marginBottom: 8 }}>{children}</Text>;
}
