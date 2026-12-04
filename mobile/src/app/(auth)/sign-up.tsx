import { Link } from 'expo-router';
import { useState } from 'react';
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Button, ErrorText, Input, Muted, s } from '@/components/ui';
import { useAuth } from '@/lib/auth';
import { colors } from '@/lib/theme';
import { Brand } from '@/components/Brand';

export default function SignUp() {
  const { signUp } = useAuth();
  const [f, setF] = useState({ name: '', email: '', password: '', confirm: '', security_answer: '' });
  const [agree, setAgree] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f) => (v: string) => setF({ ...f, [k]: v });

  async function submit() {
    if (!f.name || !f.email || !f.password || !f.security_answer) return setError('Please fill in all fields.');
    if (f.password.length < 6) return setError('Password must be at least 6 characters.');
    if (f.password !== f.confirm) return setError('Passwords do not match.');
    if (!agree) return setError('Please agree to the Privacy Policy and Terms of Service.');
    setError('');
    setBusy(true);
    try {
      await signUp({ name: f.name.trim(), email: f.email, password: f.password,
        security_answer: f.security_answer, agree_terms: agree });
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <SafeAreaView style={s.screen}>
      <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={{ flex: 1 }}>
        <ScrollView contentContainerStyle={s.content} keyboardShouldPersistTaps="handled">
          <Brand />
          <Input label="Full name" value={f.name} onChangeText={set('name')} autoComplete="name" />
          <Input label="Email" value={f.email} onChangeText={set('email')} autoCapitalize="none"
            keyboardType="email-address" autoComplete="email" />
          <Input label="Password (min 6 characters)" value={f.password} onChangeText={set('password')} secureTextEntry />
          <Input label="Confirm password" value={f.confirm} onChangeText={set('confirm')} secureTextEntry />
          <Input label="Security question: your favourite sport?" value={f.security_answer}
            onChangeText={set('security_answer')} />
          <Pressable onPress={() => setAgree(!agree)} style={[s.row, { marginBottom: 14 }]}
            accessibilityRole="checkbox" accessibilityState={{ checked: agree }}>
            <View style={{ width: 22, height: 22, borderRadius: 6, borderWidth: 2, borderColor: colors.accent,
              backgroundColor: agree ? colors.accent : 'transparent', marginRight: 10 }} />
            <Text style={{ color: colors.muted, flex: 1 }}>I agree to the Privacy Policy and Terms of Service</Text>
          </Pressable>
          <ErrorText>{error}</ErrorText>
          <Button title="Create account" onPress={submit} loading={busy} />
          <View style={{ alignItems: 'center', marginTop: 20 }}>
            <Link href="/sign-in" style={{ color: colors.accent, fontWeight: '700' }}>Already have an account? Sign in</Link>
          </View>
          <Muted style={{ fontSize: 12, marginTop: 20 }}>
            Your data is used only to give you your own scores and tips. MyFitPro gives fitness guidance, not
            medical advice.
          </Muted>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}
