import { Link } from 'expo-router';
import { useState } from 'react';
import { KeyboardAvoidingView, Platform, ScrollView, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Brand } from '@/components/Brand';
import { Button, ErrorText, Input, Muted, s } from '@/components/ui';
import { useAuth } from '@/lib/auth';
import { colors } from '@/lib/theme';

export default function SignIn() {
  const { signIn } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit() {
    if (!email || !password) return setError('Please enter your email and password.');
    setError('');
    setBusy(true);
    try {
      await signIn(email, password);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <SafeAreaView style={s.screen}>
      <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={{ flex: 1 }}>
        <ScrollView contentContainerStyle={[s.content, { flexGrow: 1 }]} keyboardShouldPersistTaps="handled">
          <Brand />
          <Input label="Email" value={email} onChangeText={setEmail} autoCapitalize="none" autoComplete="email"
            keyboardType="email-address" placeholder="you@example.com" />
          <Input label="Password" value={password} onChangeText={setPassword} secureTextEntry
            autoComplete="password" placeholder="Your password" onSubmitEditing={submit} />
          <ErrorText>{error}</ErrorText>
          <Button title="Sign in" onPress={submit} loading={busy} />
          {busy ? <Muted style={{ textAlign: 'center', marginTop: 10 }}>
            First sign-in of the day can take up to a minute while the server wakes up.
          </Muted> : null}
          <View style={{ alignItems: 'center', marginTop: 22, gap: 14 }}>
            <Link href="/sign-up" style={{ color: colors.accent, fontWeight: '700', fontSize: 15 }}>
              New here? Create an account
            </Link>
            <Link href="/reset" style={{ color: colors.muted, fontSize: 14 }}>Forgot password?</Link>
          </View>
          <Muted style={{ textAlign: 'center', marginTop: 28, fontSize: 12 }}>
            Same account as the MyFitPro website.
          </Muted>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}
