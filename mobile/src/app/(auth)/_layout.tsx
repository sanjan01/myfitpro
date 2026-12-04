import { Stack } from 'expo-router';
import { colors } from '@/lib/theme';

export const unstable_settings = { anchor: 'sign-in' };

export default function AuthLayout() {
  return (
    <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: colors.bg } }}>
      <Stack.Screen name="sign-in" />
      <Stack.Screen name="sign-up" />
      <Stack.Screen name="reset" options={{ headerShown: true, title: 'Reset password',
        headerStyle: { backgroundColor: colors.bg }, headerTintColor: colors.text }} />
    </Stack>
  );
}
