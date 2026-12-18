import Constants from 'expo-constants'
import { Platform } from 'react-native'
import { useEffect, useState } from 'react'

const metroHost = Constants.expoConfig?.hostUri?.split(':')[0] || 'localhost'
const host =
  Platform.OS === 'android' && ['localhost', '127.0.0.1'].includes(metroHost) ? '10.0.2.2' : metroHost
export const base =
  process.env.EXPO_PUBLIC_API_URL?.replace(/\/+$/, '') || (__DEV__ ? 'http://' + host + ':8000' : '')

export async function request<T>(path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  if (!base) throw new Error('API adresi tanımlanmamış. EXPO_PUBLIC_API_URL ayarını kontrol edin.')
  const controller = new AbortController()
  const abort = () => controller.abort()
  const timeout = setTimeout(abort, 25000)
  signal?.addEventListener('abort', abort)
  try {
    const response = await fetch(base + '/api/v1/' + path, {
      signal: controller.signal,
      ...(body
        ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
        : {}),
    }).catch(() => {
      throw new Error(
        controller.signal.aborted
          ? 'İstek zaman aşımına uğradı.'
          : 'Sunucuya ulaşılamadı. İnternet bağlantınızı ve sunucu adresini kontrol edin.',
      )
    })
    const data = await response.json().catch(() => null)
    if (response.ok && data) return data
    if (response.status === 429)
      throw new Error('Analiz sınırına ulaştınız. Bir dakika sonra yeniden deneyin.')
    if (data?.detail === 'Not Found' || !data)
      throw new Error('Analiz servisi kullanılamıyor. Sunucu adresini ve API ayarlarını kontrol edin.')
    throw new Error(
      typeof data.detail === 'string'
        ? data.detail
        : 'İşlem tamamlanamadı. Girdiğiniz bilgileri kontrol edin.',
    )
  } finally {
    clearTimeout(timeout)
    signal?.removeEventListener('abort', abort)
  }
}

export function useResource<T>(path: string, delay = 0) {
  const [version, reload] = useState(0)
  const [state, set] = useState<{ key: string; data?: T; error?: string }>({ key: '' })
  const key = path + '#' + version
  useEffect(() => {
    if (!path) return
    const controller = new AbortController()
    const timer = setTimeout(() => {
      request<T>(path, undefined, controller.signal)
        .then((data) => {
          if (!controller.signal.aborted) set({ key, data })
        })
        .catch((e) => {
          if (!controller.signal.aborted) set({ key, error: e.message })
        })
    }, delay)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [key, delay, path])
  return { ...(state.key === key ? state : {}), retry: () => reload((v) => v + 1) }
}
