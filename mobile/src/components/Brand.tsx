import { Text, View } from 'react-native';
import { colors } from '@/lib/theme';

export function Brand() {
  return (
    <View style={{ alignItems: 'center', marginTop: 32, marginBottom: 28 }}>
      <Text style={{ fontSize: 40, fontWeight: '900', color: colors.text }}>
        MyFit<Text style={{ color: colors.accent }}>Pro</Text>
      </Text>
      <Text style={{ color: colors.faint, letterSpacing: 3, marginTop: 6, fontSize: 12 }}>
        TRAIN HARD · TRACK SMART · LIVE FIT
      </Text>
    </View>
  );
}
