import React, { useState } from 'react'
import { Pressable, ScrollView, Text, View } from 'react-native'
import { Bell, BellRing, CheckCheck } from 'lucide-react-native'
import { money, PriceEvent } from './model'
import { Button, c, s, Sheet } from './ui'
import { styles as u } from './Prices'

export function Inbox({
  events,
  count,
  status,
  change,
  garage,
  close,
}: {
  events: PriceEvent[]
  count: number
  status: string
  change: (events: PriceEvent[]) => void
  garage: () => void
  close: () => void
}) {
  const [confirm, setConfirm] = useState(false)
  const unread = events.some((e) => !e.read)
  return (
    <Sheet title="Bildirimler" close={close}>
      <ScrollView contentContainerStyle={s.stack}>
        <View style={[u.dark, { gap: 7 }]}>
          <View style={s.row}>
            <BellRing color={c.orange} size={19} />
            <Text style={[s.bold, { color: 'white' }]}>{count} fiyat alarmı</Text>
          </View>
          <Text style={u.light}>
            {count
              ? status || 'Hedefler kontrol ediliyor…'
              : 'Bir aracı takibe alın ve Garaj’dan hedef fiyat belirleyin.'}
          </Text>
          <Text style={u.light}>
            Kontrol uygulama açıldığında ve açıkken 5 dakikada bir yapılır. Son 50 uyarı bu cihazda
            tutulur.
          </Text>
        </View>
        <Button label="Garajı aç" secondary onPress={garage} />
        {!events.length && <Text style={s.hint}>Henüz fiyat uyarısı yok.</Text>}
        {unread && (
          <Pressable
            accessibilityRole="button"
            style={[s.row, { minHeight: 44 }]}
            onPress={() => change(events.map((e) => ({ ...e, read: true })))}
          >
            <CheckCheck color={c.green} size={18} />
            <Text style={[s.bold, { color: c.green }]}>Tümünü okundu işaretle</Text>
          </Pressable>
        )}
        {events.map((e, i) => (
          <View
            key={e.checkedAt + e.symbol}
            style={[u.panel, !e.read && { backgroundColor: '#eff9f4' }]}
          >
            <View style={s.row}>
              <Bell size={16} color={e.read ? c.muted : c.green} />
              <Text style={[s.bold, s.grow]}>{e.title}</Text>
              {!e.read && <Text style={{ color: c.green, fontWeight: '700' }}>Yeni</Text>}
            </View>
            <Text style={u.price}>{money(e.price)}</Text>
            <Text style={s.hint}>
              Hedef {money(e.limit)} ve {e.above ? 'üstü' : 'altı'} · Kontrol{' '}
              {new Date(e.checkedAt).toLocaleString('tr-TR')}
            </Text>
            {!e.read && (
              <Pressable
                accessibilityRole="button"
                style={{ minHeight: 36, justifyContent: 'center' }}
                onPress={() =>
                  change(events.map((item, j) => (i === j ? { ...item, read: true } : item)))
                }
              >
                <Text style={[s.bold, { color: c.green }]}>Okundu işaretle</Text>
              </Pressable>
            )}
          </View>
        ))}
        {!!events.length &&
          (confirm ? (
            <>
              <Text style={s.body}>
                Bildirim geçmişi silinsin mi? Alarmlarınız çalışmaya devam eder.
              </Text>
              <Button
                label="Geçmişi sil"
                onPress={() => {
                  change([])
                  setConfirm(false)
                }}
              />
              <Button label="Vazgeç" secondary onPress={() => setConfirm(false)} />
            </>
          ) : (
            <Button label="Geçmişi temizle" secondary onPress={() => setConfirm(true)} />
          ))}
      </ScrollView>
    </Sheet>
  )
}
