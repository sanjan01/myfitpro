export const colors = {
  bg: '#0A0A0A',
  card: '#151517',
  cardAlt: '#1C1C1F',
  border: '#2A2A2E',
  text: '#F2F2F2',
  muted: '#9A9AA0',
  faint: '#5F5F66',
  accent: '#FF4B4B',
  accentDim: '#3A1616',
  good: '#3DD68C',
  warn: '#F5B83D',
  bad: '#FF6B6B',
  blue: '#5AA9FF',
};

export const radius = { sm: 10, md: 14, lg: 20 };

export function scoreColor(v: number | null | undefined) {
  if (v == null) return colors.faint;
  if (v >= 75) return colors.good;
  if (v >= 50) return colors.warn;
  return colors.bad;
}

export const LANGS = [
  { code: 'en-IN', label: 'English' },
  { code: 'kn-IN', label: 'ಕನ್ನಡ' },
  { code: 'hi-IN', label: 'हिन्दी' },
  { code: 'ta-IN', label: 'தமிழ்' },
  { code: 'te-IN', label: 'తెలుగు' },
] as const;

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
/** "2027-01-12" -> "12 Jan 2027" */
export function fmtDate(iso: string | null | undefined) {
  if (!iso) return '';
  const [y, m, d] = iso.slice(0, 10).split('-').map(Number);
  if (!y || !m || !d) return iso;
  return `${d} ${MONTHS[m - 1]} ${y}`;
}
