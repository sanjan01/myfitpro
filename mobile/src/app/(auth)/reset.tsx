import { router } from 'expo-router';
import { useState } from 'react';
import { ScrollView } from 'react-native';
import { Button, ErrorText, Input, Muted, s } from '@/components/ui';
import { api } from '@/lib/api';

export default function Reset() {
  const [email, setEmail] = useState('');
  const [answer, setAnswer] = useState('');
  const [pw, setPw] = useState('');
  const [error, setError] = useState('');
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);

  async function submit() {
    if (pw.length < 6) return setError('New password must be at least 6 characters.');
    setBusy(true);
    setError('');
    try {
      await api.post('/auth/reset', { email: email.trim(), security_answer: answer, new_password: pw });
      setDone(true);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <ScrollView style={s.screen} contentContainerStyle={s.content} keyboardShouldPersistTaps="handled">
      {done ? (
        <>
          <Muted>Password changed. You can sign in now.</Muted>
          <Button title="Back to sign in" onPress={() => router.back()} style={{ marginTop: 16 }} />
        </>
      ) : (
        <>
          <Input label="Email" value={email} onChangeText={setEmail} autoCapitalize="none" keyboardType="email-address" />
          <Input label="Security answer: your favourite sport?" value={answer} onChangeText={setAnswer} />
          <Input label="New password" value={pw} onChangeText={setPw} secureTextEntry />
          <ErrorText>{error}</ErrorText>
          <Button title="Reset password" onPress={submit} loading={busy} />
        </>
      )}
    </ScrollView>
  );
}
