import { File } from 'expo-file-system';
import { Platform } from 'react-native';

// Set EXPO_PUBLIC_API_URL in mobile/.env to your Render URL (see README).
export const API_URL = (process.env.EXPO_PUBLIC_API_URL || 'https://myfitpro-api.onrender.com').replace(/\/$/, '');

// The free Render server sleeps when idle and takes up to a minute to wake.
const TIMEOUT_MS = 90_000;

let token: string | null = null;
let onUnauthorized: (() => void) | null = null;

export function setToken(t: string | null) {
  token = t;
}
export function setUnauthorizedHandler(fn: (() => void) | null) {
  onUnauthorized = fn;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function messageFrom(body: unknown, status: number): string {
  if (body && typeof body === 'object' && 'detail' in body) {
    const d = (body as { detail: unknown }).detail;
    if (typeof d === 'string') return d;
    if (Array.isArray(d) && d.length && typeof d[0]?.msg === 'string') {
      return String(d[0].msg).replace(/^Value error, /, '');
    }
  }
  if (status >= 500) return 'The server had a problem. Please try again.';
  return `Request failed (${status}).`;
}

async function request<T>(method: string, path: string, body?: unknown, form?: FormData): Promise<T> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), TIMEOUT_MS);
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  let res: Response;
  try {
    res = await fetch(API_URL + path, {
      method,
      headers,
      body: form ?? (body !== undefined ? JSON.stringify(body) : undefined),
      signal: ctrl.signal,
    });
  } catch {
    throw new ApiError(0, ctrl.signal.aborted
      ? 'The server is taking too long. Check your internet and try again.'
      : 'Can’t reach MyFitPro. Check your internet connection.');
  } finally {
    clearTimeout(timer);
  }
  let data: unknown = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  if (!res.ok) {
    if (res.status === 401 && token && onUnauthorized) onUnauthorized();
    throw new ApiError(res.status, messageFrom(data, res.status));
  }
  return data as T;
}

export const api = {
  get: <T>(path: string) => request<T>('GET', path),
  post: <T>(path: string, body?: unknown) => request<T>('POST', path, body ?? {}),
  put: <T>(path: string, body: unknown) => request<T>('PUT', path, body),
  del: <T>(path: string) => request<T>('DELETE', path),
  upload: <T>(path: string, form: FormData) => request<T>('POST', path, undefined, form),
};

/** Adds a local file (photo or recording) to a multipart form, on phones and in the web preview. */
export async function appendFile(form: FormData, field: string, uri: string, name: string, type: string) {
  if (Platform.OS === 'web') {
    const blob = await (await fetch(uri)).blob();
    form.append(field, blob, name);
  } else {
    // Expo's fetch can't upload React Native's { uri } file objects, so the file is
    // attached as an expo-file-system File, which works like a Blob.
    form.append(field, new File(uri) as unknown as Blob, name);
  }
}

// ---- Types returned by the API ------------------------------------------------

export type User = { id: number; name: string; email: string };
export type Session = { token: string; user: User };

export type Recommendation = {
  id: string;
  category: string;
  priority: number;
  title: string;
  why: string;
  action: string;
  response?: string | null;
};

export type ForecastSummary = {
  ok: boolean;
  reason?: string | null;
  end?: { date: string; mean: number; low: number; high: number };
  trend_today?: number;
  slope_per_week?: number;
  eta?: { status: string; days?: number | null; date?: string } | null;
};

export type Dashboard = {
  user: User;
  date: string;
  physiq: {
    score: number | null;
    sub_scores: Record<string, number | null>;
    notes: Record<string, string>;
    completeness: number | null;
    change_7d?: number | null;
  };
  today: {
    water_glasses_today: number;
    water_goal_glasses: number;
    calories_today: number;
    calorie_goal?: number;
    protein_g_today: number;
    workouts_this_week?: number;
    weekly_workout_goal: number;
    trained_today?: boolean;
    last_sleep_hours?: number;
    last_sleep_date?: string;
    sleep_goal_hours: number;
    latest_weight_kg?: number;
    latest_weight_date?: string;
    target_weight_kg?: number;
  };
  streak: number;
  recommendations: Recommendation[];
  forecast: ForecastSummary;
  briefing: string;
};

export type ForecastDetail = ForecastSummary & {
  history?: { date: string; value: number }[];
  forecast?: { date: string; mean: number; low: number; high: number }[];
  backtest?: { trend_mae: number; naive_mae: number; n: number };
  target?: number | null;
};

export type Action = {
  ok: boolean;
  tool: string;
  summary: string;
  undo: { table: string; id: number } | null;
  page: string | null;
  error?: string | null;
};

export type GrootReply = { heard: string; reply: string; actions: Action[] };

export type Goals = {
  target_weight: number;
  height_cm: number;
  weekly_workout_goal: number;
  daily_calories_goal: number;
  daily_water_goal: number;
  daily_sleep_goal: number;
};
export type Profile = { age?: number; gender?: string; fitness_level?: string; goal?: string };
