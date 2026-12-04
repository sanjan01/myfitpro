import * as ImagePicker from 'expo-image-picker';
import { useEffect, useState } from 'react';
import { Image, ScrollView, Text, View } from 'react-native';
import { Button, Card, Chip, ErrorText, Input, Muted, s, Title } from '@/components/ui';
import { api, appendFile } from '@/lib/api';
import { colors, fmtDate, scoreColor } from '@/lib/theme';

type Mode = 'physique' | 'form';
type PhysiqueResult = { score: number | null; bodyfat_range: string | null; build: string | null; analysis: string };
type FormResult = { rating: string; feedback: string };
type History = {
  physique: { date: string; score: number | null; analysis: string }[];
  form: { date: string; exercise: string; rating: string }[];
};

const RATING_COLOR: Record<string, string> = {
  'Good Form': colors.good, 'Minor Issues': colors.warn, 'Needs Work': colors.bad,
};

export default function Analyze() {
  const [mode, setMode] = useState<Mode>('physique');
  const [photo, setPhoto] = useState<string | null>(null);
  const [exercise, setExercise] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [physique, setPhysique] = useState<PhysiqueResult | null>(null);
  const [form, setForm] = useState<FormResult | null>(null);
  const [history, setHistory] = useState<History | null>(null);

  const loadHistory = () => api.get<History>('/analyze/history').then(setHistory).catch(() => {});
  useEffect(() => {
    void loadHistory();
  }, []);

  async function pick(camera: boolean) {
    setError('');
    const perm = camera ? await ImagePicker.requestCameraPermissionsAsync()
      : await ImagePicker.requestMediaLibraryPermissionsAsync();
    if (!perm.granted) return setError(camera ? 'Camera permission is needed.' : 'Photo access is needed.');
    const opts: ImagePicker.ImagePickerOptions = { mediaTypes: ['images'], quality: 0.6 };
    const res = camera ? await ImagePicker.launchCameraAsync(opts) : await ImagePicker.launchImageLibraryAsync(opts);
    if (!res.canceled) {
      setPhoto(res.assets[0].uri);
      setPhysique(null);
      setForm(null);
    }
  }

  async function run() {
    if (!photo) return setError('Take or choose a photo first.');
    if (mode === 'form' && exercise.trim().length < 2) return setError('Which exercise is in the photo?');
    setBusy(true);
    setError('');
    try {
      const f = new FormData();
      await appendFile(f, 'photo', photo, 'photo.jpg', 'image/jpeg');
      if (mode === 'physique') {
        setPhysique(await api.upload<PhysiqueResult>('/analyze/physique', f));
      } else {
        f.append('exercise', exercise.trim());
        setForm(await api.upload<FormResult>('/analyze/form', f));
      }
      void loadHistory();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <ScrollView style={s.screen} contentContainerStyle={s.content} keyboardShouldPersistTaps="handled">
      <View style={s.wrap}>
        <Chip label="Physique" active={mode === 'physique'} onPress={() => { setMode('physique'); setForm(null); }} />
        <Chip label="Exercise form" active={mode === 'form'} onPress={() => { setMode('form'); setPhysique(null); }} />
      </View>
      <Card>
        <Muted style={{ marginBottom: 12 }}>
          {mode === 'physique'
            ? 'A front or side photo in good light. You get posture, definition and symmetry notes and a 0–100 conditioning score. It is a visual impression, not a body-fat measurement.'
            : 'A photo of you mid-exercise, side-on if possible. You get Good Form / Minor Issues / Needs Work with cues to fix.'}
        </Muted>
        {mode === 'form' && <Input label="Exercise" value={exercise} onChangeText={setExercise} placeholder="e.g. Squat" />}
        {photo ? <Image source={{ uri: photo }} style={{ width: '100%', height: 320, borderRadius: 14, marginBottom: 12 }}
          resizeMode="cover" accessibilityLabel="Selected photo" /> : null}
        <View style={[s.row, { gap: 10, marginBottom: 12 }]}>
          <Button title="Camera" variant="outline" onPress={() => void pick(true)} style={{ flex: 1 }} />
          <Button title="Gallery" variant="outline" onPress={() => void pick(false)} style={{ flex: 1 }} />
        </View>
        <ErrorText>{error}</ErrorText>
        <Button title={mode === 'physique' ? 'Analyse physique' : 'Check my form'} onPress={run} loading={busy} disabled={!photo} />
        {busy ? <Muted style={{ textAlign: 'center', marginTop: 8 }}>Analysing… this takes 10–30 seconds.</Muted> : null}
      </Card>

      {physique && (
        <Card>
          <Title>Result</Title>
          {physique.score != null ? (
            <Text style={{ color: scoreColor(physique.score), fontSize: 30, fontWeight: '800' }}>{physique.score}/100</Text>
          ) : null}
          {physique.build ? <Text style={{ color: colors.text, fontWeight: '600' }}>{physique.build}</Text> : null}
          {physique.bodyfat_range ? <Muted>Estimated body-fat range: {physique.bodyfat_range}</Muted> : null}
          <Text style={{ color: colors.text, marginTop: 10, lineHeight: 21 }}>{physique.analysis}</Text>
        </Card>
      )}
      {form && (
        <Card>
          <Title>Result</Title>
          <Text style={{ color: RATING_COLOR[form.rating] ?? colors.muted, fontSize: 22, fontWeight: '800' }}>{form.rating}</Text>
          <Text style={{ color: colors.text, marginTop: 10, lineHeight: 21 }}>{form.feedback}</Text>
        </Card>
      )}

      {history && (mode === 'physique' ? history.physique : history.form).length ? (
        <Card>
          <Title>Past checks</Title>
          {mode === 'physique'
            ? history.physique.map((h, i) => (
              <Text key={i} style={{ color: colors.muted, paddingVertical: 4 }}>{fmtDate(h.date)} · {h.score ?? '–'}/100</Text>))
            : history.form.map((h, i) => (
              <Text key={i} style={{ color: colors.muted, paddingVertical: 4 }}>{fmtDate(h.date)} · {h.exercise} · {h.rating}</Text>))}
        </Card>
      ) : null}
    </ScrollView>
  );
}
