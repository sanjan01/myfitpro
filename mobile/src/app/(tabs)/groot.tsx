import Ionicons from '@expo/vector-icons/Ionicons';
import {
  RecordingOptions,
  RecordingPresets,
  requestRecordingPermissionsAsync,
  setAudioModeAsync,
  useAudioRecorder,
  useAudioRecorderState,
} from 'expo-audio';
import * as Haptics from 'expo-haptics';
import * as Speech from 'expo-speech';
import { useRef, useState } from 'react';
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  Text,
  TextInput,
  View,
  type ScrollViewInstance,
} from 'react-native';
import { Chip, ErrorText, Muted, s } from '@/components/ui';
import { Action, api, appendFile, GrootReply } from '@/lib/api';
import { colors, LANGS } from '@/lib/theme';

// Small mono AAC files: quick to upload on mobile data and accepted by Gemini.
const VOICE: RecordingOptions = {
  ...RecordingPresets.HIGH_QUALITY,
  extension: Platform.OS === 'android' ? '.aac' : '.m4a',
  sampleRate: 16000,
  numberOfChannels: 1,
  bitRate: 64000,
  android: { outputFormat: 'aac_adts', audioEncoder: 'aac', extension: '.aac' },
};
const MIME = Platform.OS === 'android' ? 'audio/aac' : Platform.OS === 'web' ? 'audio/webm' : 'audio/mp4';
const MAX_SECONDS = 30;

type Msg = { role: 'user' | 'assistant'; text: string; actions?: Action[]; voice?: boolean };

export default function Groot() {
  const recorder = useAudioRecorder(VOICE);
  const rec = useAudioRecorderState(recorder, 250);
  const [lang, setLang] = useState<string>('en-IN');
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [undone, setUndone] = useState<Record<number, boolean>>({});
  const scroll = useRef<ScrollViewInstance>(null);
  const stopTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const history = () => msgs.slice(-16).map((m) => ({ role: m.role, text: m.text }));
  const lastActions = () => [...msgs].reverse().find((m) => m.role === 'assistant')?.actions ?? [];

  function speak(t: string) {
    void Speech.stop();
    Speech.speak(t, { language: lang, rate: 1.0 });
  }

  function show(userText: string, res: GrootReply, voice: boolean) {
    setMsgs((m) => [...m, { role: 'user', text: res.heard || userText, voice },
      { role: 'assistant', text: res.reply, actions: res.actions }]);
    if (res.actions.some((a) => a.ok && a.undo)) {
      void Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success).catch(() => {});
    }
    speak(res.reply);
    setTimeout(() => scroll.current?.scrollToEnd({ animated: true }), 100);
  }

  async function sendText() {
    const t = text.trim();
    if (!t || busy) return;
    setText('');
    setBusy(true);
    setError('');
    try {
      show(t, await api.post<GrootReply>('/groot', { text: t, history: history(), lang, last_actions: lastActions() }), false);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function startRecording() {
    setError('');
    const perm = await requestRecordingPermissionsAsync();
    if (!perm.granted) {
      setError('Microphone permission is needed to talk to Groot. You can still type below.');
      return;
    }
    void Speech.stop();
    await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
    await recorder.prepareToRecordAsync();
    recorder.record();
    void Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Medium).catch(() => {});
    stopTimer.current = setTimeout(() => void stopAndSend(), MAX_SECONDS * 1000);
  }

  async function stopAndSend() {
    if (stopTimer.current) clearTimeout(stopTimer.current);
    stopTimer.current = null;
    if (!recorder.isRecording) return;
    await recorder.stop();
    await setAudioModeAsync({ allowsRecording: false, playsInSilentMode: true });
    const uri = recorder.uri;
    if (!uri) return setError('Nothing was recorded. Try again?');
    setBusy(true);
    try {
      const form = new FormData();
      await appendFile(form, 'audio', uri, `groot${VOICE.extension}`, MIME);
      form.append('lang', lang);
      form.append('history', JSON.stringify(history()));
      form.append('last_actions', JSON.stringify(lastActions()));
      show('', await api.upload<GrootReply>('/groot/voice', form), true);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function undo(i: number, a: Action) {
    if (!a.undo) return;
    try {
      await api.post('/log/undo', a.undo);
      setUndone((u) => ({ ...u, [i * 100 + (a.undo?.id ?? 0)]: true }));
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function briefing() {
    setBusy(true);
    setError('');
    try {
      const { text: t } = await api.get<{ text: string }>('/groot/briefing');
      setMsgs((m) => [...m, { role: 'assistant', text: t }]);
      speak(t);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const recording = rec.isRecording;
  return (
    <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={s.screen}
      keyboardVerticalOffset={90}>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ flexGrow: 0 }}
        contentContainerStyle={{ paddingHorizontal: 16, paddingTop: 12 }}>
        {LANGS.map((l) => <Chip key={l.code} label={l.label} active={lang === l.code} onPress={() => setLang(l.code)} />)}
      </ScrollView>

      <ScrollView ref={scroll} style={{ flex: 1 }} contentContainerStyle={{ padding: 16 }}>
        {!msgs.length && (
          <View style={{ alignItems: 'center', marginTop: 24 }}>
            <Text style={{ color: colors.text, fontSize: 22, fontWeight: '800' }}>Hey, I’m Groot 🌱</Text>
            <Muted style={{ textAlign: 'center', marginTop: 8 }}>
              Tap the mic and talk. Try: “I drank two glasses of water”, “I slept 7 hours”, “I did 3 sets of 10
              squats”, “I had 2 dosas for breakfast” or “How am I doing?”
            </Muted>
            <Pressable onPress={briefing} style={{ marginTop: 16 }} accessibilityRole="button">
              <Text style={{ color: colors.accent, fontWeight: '700' }}>▶ Tell me about my day</Text>
            </Pressable>
          </View>
        )}
        {msgs.map((m, i) => (
          <View key={i} style={{ alignSelf: m.role === 'user' ? 'flex-end' : 'flex-start', maxWidth: '86%',
            backgroundColor: m.role === 'user' ? colors.accentDim : colors.card, borderRadius: 16, padding: 12,
            marginBottom: 10, borderWidth: 1, borderColor: m.role === 'user' ? '#5a2222' : colors.border }}>
            {m.voice ? <Text style={{ color: colors.faint, fontSize: 11, marginBottom: 2 }}>🎤 you said</Text> : null}
            <Text style={{ color: colors.text, fontSize: 15, lineHeight: 21 }}>{m.text}</Text>
            {m.actions?.filter((a) => a.summary).map((a, j) => {
              const key = i * 100 + (a.undo?.id ?? 0);
              return (
                <View key={j} style={[s.row, { marginTop: 8, justifyContent: 'space-between' }]}>
                  <Text style={{ color: a.ok ? colors.good : colors.warn, fontSize: 13, flex: 1 }}>
                    {undone[key] ? '↺ Undone: ' : a.ok ? '✓ ' : '! '}{a.summary}
                  </Text>
                  {a.ok && a.undo && !undone[key] ? (
                    <Pressable onPress={() => void undo(i, a)} hitSlop={8}>
                      <Text style={{ color: colors.accent, fontWeight: '700', marginLeft: 8 }}>Undo</Text>
                    </Pressable>
                  ) : null}
                </View>
              );
            })}
            {m.role === 'assistant' ? (
              <Pressable onPress={() => speak(m.text)} hitSlop={8} style={{ marginTop: 6 }} accessibilityLabel="Read aloud">
                <Ionicons name="volume-medium-outline" size={16} color={colors.faint} />
              </Pressable>
            ) : null}
          </View>
        ))}
        {busy ? <ActivityIndicator color={colors.accent} style={{ marginTop: 6 }} /> : null}
      </ScrollView>

      <View style={{ padding: 16, borderTopWidth: 1, borderTopColor: colors.border, backgroundColor: '#0E0E10' }}>
        <ErrorText>{error}</ErrorText>
        <View style={{ alignItems: 'center', marginBottom: 12 }}>
          <Pressable onPress={() => void (recording ? stopAndSend() : startRecording())} disabled={busy}
            accessibilityRole="button" accessibilityLabel={recording ? 'Stop and send' : 'Talk to Groot'}
            style={({ pressed }) => ({ width: 76, height: 76, borderRadius: 38, alignItems: 'center',
              justifyContent: 'center', backgroundColor: recording ? colors.bad : colors.accent,
              opacity: busy ? 0.5 : pressed ? 0.8 : 1 })}>
            <Ionicons name={recording ? 'stop' : 'mic'} size={34} color="#fff" />
          </Pressable>
          <Text style={{ color: colors.muted, marginTop: 8, fontSize: 13 }}>
            {recording ? `Listening… ${Math.floor((rec.durationMillis ?? 0) / 1000)}s · tap to send`
              : busy ? 'Groot is thinking…' : 'Tap to talk'}
          </Text>
        </View>
        <View style={s.row}>
          <TextInput value={text} onChangeText={setText} placeholder="Or type to Groot…" placeholderTextColor={colors.faint}
            onSubmitEditing={sendText} returnKeyType="send"
            style={{ flex: 1, height: 44, backgroundColor: colors.cardAlt, borderRadius: 22, paddingHorizontal: 16,
              color: colors.text, borderWidth: 1, borderColor: colors.border }} />
          <Pressable onPress={sendText} disabled={busy || !text.trim()} style={{ marginLeft: 10, opacity: text.trim() ? 1 : 0.4 }}
            accessibilityLabel="Send">
            <Ionicons name="send" size={24} color={colors.accent} />
          </Pressable>
        </View>
      </View>
    </KeyboardAvoidingView>
  );
}
