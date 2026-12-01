export interface User {
  id: number;
  username: string;
}

export type TileId = 'calendar' | 'activity' | 'meal' | 'foods';

export interface ColorPair {
  bg: string;
  text: string;
}

export interface LayoutItem {
  i: TileId;
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface Settings {
  user_name: string;
  colors: Record<TileId, ColorPair>;
  layout: LayoutItem[];
}

export type EnergyLevel = 'None' | 'Low' | 'Medium' | 'High';

export interface Capacity {
  spoons_count: number;
  water_count: number;
  energy: EnergyLevel;
  max_spoons: number;
  max_water: number;
}

export interface Activity {
  timestamp: string;
  time_str: string;
  time?: string;
  name: string;
  duration: number;
  intensity: string;
  sensory: string;
}

export interface Meal {
  timestamp?: string;
  time_str?: string;
  time?: string;
  name: string;
  type: string;
  calories: number;
  effort: string;
}

export interface Medication {
  id: number;
  name: string;
  dosage: string;
  time: string;
  taken: boolean;
  taken_today: boolean;
  logged_at_time: string | null;
}

export interface ShoppingItem {
  id: number;
  item: string;
  category: string;
  bought: boolean;
}

export interface SafeFood {
  id: string;
  name: string;
  category: string;
  texture: string;
  taste: string;
  temp: string;
  effort: string;
  notes: string;
}

export interface CalendarEvent {
  id: string;
  title: string;
  start: string;
  end?: string;
  allDay: boolean;
  backgroundColor?: string;
  borderColor?: string;
}

export type AssistantMode = 'food' | 'task' | 'overwhelm' | 'custom';

export interface AssistantRequest {
  mode: AssistantMode;
  energy?: string;
  texture?: string;
  task?: string;
  text?: string;
  system?: string;
  user?: string;
  temperature?: number;
}

export interface AssistantResponse {
  response: string;
  suggestions: string[];
}

export const MEAL_TYPES = ['Breakfast', 'Lunch', 'Dinner', 'Snack', 'Drink'];
export const EFFORT_LEVELS = ['None', 'Low', 'Medium', 'High'];
export const INTENSITIES = ['Gentle / Low Demand', 'Moderate', 'High Energy'];
export const SENSORY_ENVIRONMENTS = ['Calm & Quiet', 'Outdoors / Nature', 'Music / Upbeat', 'High Stimulus'];
export const SHOPPING_CATEGORIES = ['Produce', 'Dairy', 'Pantry', 'Fridge', 'Frozen', 'Other'];
export const FOOD_CATEGORIES = ['Breakfast', 'Lunch', 'Dinner', 'Snack', 'Drink', 'Other'];
export const TEXTURES = ['Soft', 'Crunchy', 'Smooth', 'Chewy', 'Liquid', 'Gloopy', 'Any', 'Other'];
export const TASTES = ['Sweet', 'Sour', 'Salty', 'Savory', 'Other'];
export const TEMPERATURES = ['Cold', 'Room Temperature', 'Warm', 'Hot', 'Any'];

/** Pastel chip colors, carried over from the Streamlit annotated-text badges. */
export const CHIP_COLORS: Record<string, string> = {
  Breakfast: '#fef08a',
  Lunch: '#bbf7d0',
  Dinner: '#bfdbfe',
  Snack: '#fed7aa',
  Drink: '#aafee5',
  None: '#bbf7d0',
  Low: '#bfdbfe',
  Medium: '#fef08a',
  High: '#fecaca',
  'Gentle / Low Demand': '#bbf7d0',
  Moderate: '#fef08a',
  'High Energy': '#fecaca',
  'Calm & Quiet': '#bfdbfe',
  'Outdoors / Nature': '#bbf7d0',
  'Music / Upbeat': '#fed7aa',
  'High Stimulus': '#ddd6fe',
};

export function chipColor(value: string | undefined): string {
  return (value && CHIP_COLORS[value]) || '#e2e8f0';
}

/** Formats a Date as a local, timezone-free ISO string (what the backend stores). */
export function toLocalIso(d: Date): string {
  const p = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}:00`;
}

export function toLocalDate(d: Date): string {
  return toLocalIso(d).slice(0, 10);
}
