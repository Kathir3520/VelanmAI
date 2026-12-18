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
import { Sun, CloudSun, Cloud, CloudFog, CloudDrizzle, CloudRain, CloudLightning, type LucideIcon } from 'lucide-react'
const ICON: Record<number, LucideIcon> = { 0: Sun, 1: CloudSun, 2: CloudSun, 3: Cloud, 45: CloudFog, 51: CloudDrizzle, 61: CloudDrizzle, 63: CloudRain, 65: CloudRain, 80: CloudRain, 95: CloudLightning }
/** lucide icon for an Open-Meteo weather code (no emojis on screen) */
export const wxIcon = (code: number): LucideIcon => ICON[wxBucket(code)] || CloudSun
