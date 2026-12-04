import Ionicons from '@expo/vector-icons/Ionicons';
import * as ImagePicker from 'expo-image-picker';
import { useRef, useState } from 'react';
import {
  ActivityIndicator,
  Image,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  Text,
  TextInput,
  View,
  type ScrollViewInstance,
} from 'react-native';
import { ErrorText, Muted, s } from '@/components/ui';
import { api } from '@/lib/api';
import { colors } from '@/lib/theme';

type Msg = { role: 'user' | 'assistant'; text: string; images?: string[] };
type Photo = { uri: string; base64: string };

export default function Coach() {
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [text, setText] = useState('');
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [context, setContext] = useState<string[] | null>(null);
  const [showCtx, setShowCtx] = useState(false);
  const scroll = useRef<ScrollViewInstance>(null);

  async function pick(camera: boolean) {
    setError('');
    const perm = camera ? await ImagePicker.requestCameraPermissionsAsync()
      : await ImagePicker.requestMediaLibraryPermissionsAsync();
    if (!perm.granted) return setError(camera ? 'Camera permission is needed.' : 'Photo access is needed.');
    const opts: ImagePicker.ImagePickerOptions = { mediaTypes: ['images'], quality: 0.5, base64: true };
    const res = camera ? await ImagePicker.launchCameraAsync(opts) : await ImagePicker.launchImageLibraryAsync(opts);
    if (res.canceled) return;
    const a = res.assets[0];
    if (!a.base64) return setError('Couldn’t read that photo.');
    setPhotos((p) => [...p, { uri: a.uri, base64: a.base64! }].slice(0, 3));
  }

  async function send() {
    const t = text.trim();
    if ((!t && !photos.length) || busy) return;
    const history = msgs.slice(-16).map((m) => ({ role: m.role, text: m.text }));
    const userMsg: Msg = { role: 'user', text: t, images: photos.map((p) => p.uri) };
    setMsgs((m) => [...m, userMsg]);
    setText('');
    const imgs = photos.map((p) => p.base64);
    setPhotos([]);
    setBusy(true);
    setError('');
    setTimeout(() => scroll.current?.scrollToEnd({ animated: true }), 100);
    try {
      const res = await api.post<{ reply: string; context: string[] }>('/coach', { text: t, history, images: imgs });
      setContext(res.context);
      setMsgs((m) => [...m, { role: 'assistant', text: res.reply }]);
      setTimeout(() => scroll.current?.scrollToEnd({ animated: true }), 100);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={s.screen}
      keyboardVerticalOffset={90}>
      <ScrollView ref={scroll} style={{ flex: 1 }} contentContainerStyle={{ padding: 16 }}>
        {!msgs.length && (
          <View style={{ marginTop: 12 }}>
            <Text style={{ color: colors.text, fontSize: 20, fontWeight: '800' }}>Your AI coach</Text>
            <Muted style={{ marginTop: 6 }}>
              Ask anything about training, food or recovery, in English, ಕನ್ನಡ, हिन्दी, தமிழ் or తెలుగు. Attach a photo of a
              meal or a machine. Answers use your own MyFitPro data.
            </Muted>
          </View>
        )}
        {context && (
          <Pressable onPress={() => setShowCtx(!showCtx)} style={{ marginBottom: 10 }}>
            <Text style={{ color: colors.accent, fontWeight: '600' }}>{showCtx ? '▾' : '▸'} What your coach knows about you</Text>
            {showCtx ? context.map((c, i) => <Muted key={i} style={{ fontSize: 13 }}>• {c}</Muted>) : null}
          </Pressable>
        )}
        {msgs.map((m, i) => (
          <View key={i} style={{ alignSelf: m.role === 'user' ? 'flex-end' : 'flex-start', maxWidth: '88%',
            backgroundColor: m.role === 'user' ? colors.accentDim : colors.card, borderRadius: 16, padding: 12,
            marginBottom: 10, borderWidth: 1, borderColor: m.role === 'user' ? '#5a2222' : colors.border }}>
            {m.images?.length ? (
              <View style={[s.row, { gap: 6, marginBottom: m.text ? 8 : 0 }]}>
                {m.images.map((u) => <Image key={u} source={{ uri: u }} style={{ width: 70, height: 70, borderRadius: 10 }} />)}
              </View>
            ) : null}
            {m.text ? <Text style={{ color: colors.text, fontSize: 15, lineHeight: 22 }}>{m.text}</Text> : null}
          </View>
        ))}
        {busy ? <ActivityIndicator color={colors.accent} /> : null}
      </ScrollView>

      <View style={{ padding: 12, borderTopWidth: 1, borderTopColor: colors.border, backgroundColor: '#0E0E10' }}>
        <ErrorText>{error}</ErrorText>
        {photos.length ? (
          <View style={[s.row, { gap: 8, marginBottom: 8 }]}>
            {photos.map((p, i) => (
              <Pressable key={p.uri} onPress={() => setPhotos(photos.filter((_, j) => j !== i))} accessibilityLabel="Remove photo">
                <Image source={{ uri: p.uri }} style={{ width: 54, height: 54, borderRadius: 8 }} />
                <View style={{ position: 'absolute', top: -6, right: -6, backgroundColor: colors.bg, borderRadius: 10 }}>
                  <Ionicons name="close-circle" size={20} color={colors.muted} />
                </View>
              </Pressable>
            ))}
          </View>
        ) : null}
        <View style={s.row}>
          <Pressable onPress={() => void pick(true)} hitSlop={6} style={{ marginRight: 10 }} accessibilityLabel="Take photo">
            <Ionicons name="camera-outline" size={24} color={colors.muted} />
          </Pressable>
          <Pressable onPress={() => void pick(false)} hitSlop={6} style={{ marginRight: 10 }} accessibilityLabel="Attach photo">
            <Ionicons name="image-outline" size={24} color={colors.muted} />
          </Pressable>
          <TextInput value={text} onChangeText={setText} placeholder="Ask your coach…" placeholderTextColor={colors.faint}
            multiline style={{ flex: 1, minHeight: 44, maxHeight: 120, backgroundColor: colors.cardAlt, borderRadius: 22,
              paddingHorizontal: 16, paddingTop: 12, color: colors.text, borderWidth: 1, borderColor: colors.border }} />
          <Pressable onPress={send} disabled={busy} style={{ marginLeft: 10, opacity: text.trim() || photos.length ? 1 : 0.4 }}
            accessibilityLabel="Send">
            <Ionicons name="send" size={24} color={colors.accent} />
          </Pressable>
        </View>
      </View>
    </KeyboardAvoidingView>
  );
}
