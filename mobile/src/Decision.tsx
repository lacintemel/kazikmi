import React, { useState } from 'react'
import { Text, View, Pressable } from 'react-native'
import { c, s, Input, Button, Pair } from './ui'
import { request } from './api'
import { distribution, money, offer, priceScore, Report, target, validation } from './model'
import { styles as u } from './Prices'

export function Decision({ report }: { report: Report }) {
  const score = priceScore(report),
    guide = offer(report),
    bins = distribution(report)
  const scale = Math.max(1, ...bins.map((b) => b.count))
  const [km, setKm] = useState(String(report.listing.km))
  const [damage, setDamage] = useState(report.listing.heavy_damage)
  const [result, setResult] = useState<number>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const color = score >= 60 ? c.red : score > 20 ? '#a86809' : c.green
  async function simulate() {
    if (!report.input || busy) return
    const car = { ...report.input, km, heavy_damage: damage }
    setResult(undefined)
    const message = validation(car, 1)
    setError(message)
    if (message) return
    setBusy(true)
    try {
      const data = await request<Report>('reference-analysis', { target: target(car) })
      setResult(data.valuation.predicted_price)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <View style={u.panel}>
        <View style={s.between}>
          <Text style={u.heading}>Kazık skoru</Text>
          <Text style={[u.title, { color }]}>
            {score}
            <Text style={u.label}> / 100</Text>
          </Text>
        </View>
        <View style={{ backgroundColor: c.paper, height: 9, borderRadius: 9 }}>
          <View style={{ height: 9, borderRadius: 9, width: `${score}%`, backgroundColor: color }} />
        </View>
        <Text style={s.hint}>
          Adil değerin üzerindeki her %1 için 4 puan. %25 ve üzeri fark 100 puan. Düşük puan aracın
          güvenli olduğunu göstermez.
        </Text>
        <Text style={[u.heading, u.line, { paddingTop: 14 }]}>Pazarlık asistanı</Text>
        {guide ? (
          <>
            <Pair label="İlk teklif" value={money(guide.first)} />
            <Pair label="Hedef fiyat" value={money(guide.ideal)} />
            <Pair label="Üst sınır" value={money(guide.cap)} />
            <Text style={s.hint}>
              Alt tahmin, adil değer ve üst tahmin ilan fiyatını geçmeyecek şekilde sınırlandı.
            </Text>
          </>
        ) : (
          <Text style={s.hint}>Şüpheli fiyat veya yetersiz emsal nedeniyle teklif hesaplanmadı.</Text>
        )}
      </View>
      {!!bins.length && (
        <View style={u.panel}>
          <Text style={u.heading}>Emsal fiyat dağılımı</Text>
          <Text style={s.hint}>
            {report.same_vehicle_alternatives.length} emsal · Varsa kilometreye göre düzeltilmiş fiyatlar
          </Text>
          {bins.map((b) => (
            <View style={{ gap: 5 }} key={b.from}>
              <View style={s.between}>
                <Text style={u.label}>
                  {b.from === b.to ? money(b.from) : money(b.from) + ' – ' + money(b.to)}
                </Text>
                <Text style={s.bold}>{b.count}</Text>
              </View>
              <View style={{ backgroundColor: c.paper, height: 8, borderRadius: 6 }}>
                <View
                  style={{
                    backgroundColor: c.orange,
                    width: `${(100 * b.count) / scale}%`,
                    height: 8,
                    borderRadius: 6,
                  }}
                />
              </View>
            </View>
          ))}
        </View>
      )}
      {report.input && (
        <View style={u.panel}>
          <Text style={u.heading}>Değeri nasıl değişir?</Text>
          <Input
            label="Alternatif kilometre"
            value={km}
            placeholder="60.000"
            unit="km"
            onChange={(v) => {
              if (busy) return
              setKm(v)
              setResult(undefined)
            }}
          />
          <View style={s.row}>
            {[false, true].map((v) => (
              <Pressable
                key={String(v)}
                style={[
                  u.pill,
                  s.grow,
                  { paddingHorizontal: 2, backgroundColor: v === damage ? c.ink : c.paper },
                ]}
                onPress={() => {
                  if (busy) return
                  setDamage(v)
                  setResult(undefined)
                }}
              >
                <Text style={[u.label, { color: v === damage ? 'white' : c.ink }]}>
                  {v ? 'Ağır hasar var' : 'Ağır hasar yok'}
                </Text>
              </Pressable>
            ))}
          </View>
          <Text style={s.hint}>
            Diğer hasar, boya ve Tramer bilgileri korunur. Kayıtlı analiz değişmez.
          </Text>
          <Button label="Senaryoyu hesapla" busy={busy} onPress={simulate} />
          {!!error && <Text style={[s.hint, { color: c.red }]}>{error}</Text>}
          {!busy && result != null && (
            <>
              <Pair label="Yeni tahmin" value={money(result)} />
              <Pair label="İlk tahmine göre" value={money(result - report.valuation.predicted_price)} />
            </>
          )}
        </View>
      )}
    </>
  )
}
