import Ionicons from '@expo/vector-icons/Ionicons';
import { router } from 'expo-router';
import { Pressable, ScrollView, Text, View } from 'react-native';
import { Button, Card, Muted, s } from '@/components/ui';
import { API_URL } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { colors } from '@/lib/theme';

type Item = { icon: React.ComponentProps<typeof Ionicons>['name']; title: string; sub: string; href: '/forecast' | '/analyze' | '/goals' };
const ITEMS: Item[] = [
  { icon: 'trending-down', title: 'Progress prediction', sub: 'Weight & Physiq Score forecast with an 80% range', href: '/forecast' },
  { icon: 'body', title: 'Physique & form check', sub: 'AI feedback from a photo', href: '/analyze' },
  { icon: 'flag', title: 'Goals & profile', sub: 'Target weight, water, sleep, calories…', href: '/goals' },
];

export default function More() {
  const { user, signOut } = useAuth();
  return (
    <ScrollView style={s.screen} contentContainerStyle={s.content}>
      <Card>
        <Text style={{ color: colors.text, fontSize: 18, fontWeight: '800' }}>{user?.name}</Text>
        <Muted>{user?.email}</Muted>
      </Card>
      {ITEMS.map((it) => (
        <Pressable key={it.href} onPress={() => router.push(it.href)} accessibilityRole="button">
          <Card style={s.row}>
            <View style={{ width: 40, height: 40, borderRadius: 12, backgroundColor: colors.accentDim, alignItems: 'center',
              justifyContent: 'center', marginRight: 12 }}>
              <Ionicons name={it.icon} size={20} color={colors.accent} />
            </View>
            <View style={{ flex: 1 }}>
              <Text style={{ color: colors.text, fontWeight: '700', fontSize: 16 }}>{it.title}</Text>
              <Muted style={{ fontSize: 13 }}>{it.sub}</Muted>
            </View>
            <Ionicons name="chevron-forward" size={18} color={colors.faint} />
          </Card>
        </Pressable>
      ))}
      <Button title="Sign out" variant="outline" onPress={() => void signOut()} style={{ marginTop: 8 }} />
      <Muted style={{ textAlign: 'center', marginTop: 24, fontSize: 12 }}>
        MyFitPro: PhysiqAI · fitness guidance, not medical advice{'\n'}Server: {API_URL.replace('https://', '')}
      </Muted>
    </ScrollView>
  );
}
