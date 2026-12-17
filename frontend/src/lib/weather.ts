export function wxBucket(code: number) {
  if (code === 0) return 0
  if (code <= 2) return code
  if (code === 3) return 3
  if (code < 50) return 45
  if (code < 60) return 51
  if (code <= 61) return 61
  if (code <= 63) return 63
  if (code < 70) return 65
  if (code < 95) return 80
  return 95
}
const ICON: Record<number, string> = { 0: '☀️', 1: '🌤️', 2: '⛅', 3: '☁️', 45: '🌫️', 51: '🌦️', 61: '🌦️', 63: '🌧️', 65: '🌧️', 80: '🌧️', 95: '⛈️' }
export const wxIcon = (code: number) => ICON[wxBucket(code)] || '🌤️'
