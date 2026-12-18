import React, { useState } from 'react'
import { View, Text, Pressable, ScrollView } from 'react-native'
import { useResource } from './api'
import { dateLabel, money, number, query, Quote } from './model'
import { s, c, Notice, Pair } from './ui'

type Point = { label: string; price: number; count: number }
type Configuration = {
  variant: string | null
  package: string | null
  fuel_type: string | null
  transmission: string | null
  count: number
}
type Detail = {
  index_estimate?: {
    segment: string
    base_price: number
    base_period: string
    sample_count: number
    estimated_price: number
    target_period: string
  } | null
  configurations: Configuration[]
  days: Point[]
  cities: Point[]
  latest: string | null
  count: number
}
export function Insights({ item }: { item: Quote }) {
  const [span, setSpan] = useState(30)
  const result = useResource<Detail>(
    query('market/insights', {
      symbol: item.symbol,
      year: item.model ? String(item.reference_year) : '',
    }),
  )
  const d = result.data
  if (!d) return <Notice {...result} />
  const estimate = d.index_estimate
  const days = d.days.filter(
    (p) => d.latest && Date.parse(d.latest) - Date.parse(p.label) < span * 86400000,
  )
  const peak = Math.max(1, ...days.map((p) => p.price))
  const [cheapest] = d.cities
  return (
    <>
      {estimate && (
        <View style={[s.card, { backgroundColor: '#eef6f1' }]}>
          <Text style={s.eyebrow}>KAZIK MI? · {estimate.segment} SEGMENTİ</Text>
          <Text style={s.h2}>Endeks tahmini · {estimate.target_period.slice(0, 7)}</Text>
          <Text style={[s.title, { color: c.green }]}>{money(estimate.estimated_price)}</Text>
          <Pair
            label={estimate.base_period.slice(0, 7) + ' · ' + number(estimate.sample_count) + ' ilan'}
            value={money(estimate.base_price)}
          />
          <Text style={s.hint}>
            Bu model yılının aylık ilan medyanına segment değişimleri uygulandı. Radar filtreleri ve
            aracın kondisyonu hesaba katılmadı. Bu tahmin fiyat alarmını tetiklemez.
          </Text>
        </View>
      )}
      {!!d.configurations?.length && (
        <View style={s.card}>
          <Text style={s.h2}>Motor ve paketler</Text>
          <Text style={s.hint}>
            {item.reference_year} model yılı için tüm ilanlarda en sık görülen seçenekler
          </Text>
          {d.configurations.map((v, i) => (
            <View key={i} style={[s.row, s.line, { paddingTop: 9 }]}>
              <View style={s.grow}>
                <Text style={s.bold}>{v.variant || 'Motor belirtilmemiş'}</Text>
                <Text style={s.hint}>
                  {[v.package || 'Paket belirtilmemiş', v.fuel_type, v.transmission]
                    .filter(Boolean)
                    .join(' · ')}
                </Text>
              </View>
              <Text style={s.bold}>{number(v.count)} ilan</Text>
            </View>
          ))}
        </View>
      )}
      <View style={s.card}>
        <Text style={s.h2}>İlan fiyat geçmişi</Text>
        <Text style={s.hint}>
          {item.model ? item.reference_year + ' model' : 'Tüm modeller'} · {number(d.count)} tarihli ilan
          {d.latest ? ' · Son gözlem ' + dateLabel(d.latest) : ''}
        </Text>
        <View style={[s.row, { backgroundColor: c.paper, borderRadius: 14, padding: 4 }]}>
          {[
            [7, '7 gün'],
            [30, '30 gün'],
            [365, '1 yıl'],
          ].map(([value, title]) => (
            <Pressable
              key={value}
              onPress={() => setSpan(Number(value))}
              style={{
                flex: 1,
                paddingVertical: 10,
                borderRadius: 11,
                backgroundColor: value === span ? c.ink : 'transparent',
              }}
            >
              <Text style={[s.bold, { textAlign: 'center', color: value === span ? 'white' : c.ink }]}>
                {title}
              </Text>
            </Pressable>
          ))}
        </View>
        {days.length < 2 ? (
          <Text style={s.hint}>Geçmiş veri yetersiz. En az iki ayrı gözlem günü gerekir.</Text>
        ) : (
          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            contentContainerStyle={{ gap: 8 }}
          >
            {days.map((p) => (
              <View
                key={p.label}
                style={{ alignItems: 'center', gap: 5, justifyContent: 'flex-end', minWidth: 88 }}
              >
                <Text style={[s.bold, { fontSize: 12 }]}>{money(p.price)}</Text>
                <View
                  style={{
                    width: 24,
                    height: (88 * p.price) / peak,
                    backgroundColor: c.orange,
                    borderTopLeftRadius: 6,
                    borderTopRightRadius: 6,
                  }}
                />
                <Text style={s.hint}>
                  {dateLabel(p.label).slice(0, 5)} · {p.count} ilan
                </Text>
              </View>
            ))}
          </ScrollView>
        )}
        <Text style={s.hint}>
          Son gözlemden geriye doğru en az 3 ilan bulunan günlerin medyanı. Araçlar günden güne
          değişebilir.
        </Text>
      </View>
      <View style={s.card}>
        <Text style={s.h2}>Şehir karşılaştırması</Text>
        {d.cities.length < 2 ? (
          <Text style={s.hint}>Karşılaştırmak için en az iki şehirde üçer ilan gerekir.</Text>
        ) : (
          <>
            {d.cities.map((p) => (
              <View key={p.label} style={{ gap: 4 }}>
                <Pair label={p.label + ' · ' + number(p.count) + ' ilan'} value={money(p.price)} />
                <View style={{ backgroundColor: c.paper, height: 5, borderRadius: 4 }}>
                  <View
                    style={{
                      height: 5,
                      borderRadius: 4,
                      width: ((100 * p.price) / d.cities[d.cities.length - 1].price +
                        '%') as `${number}%`,
                      backgroundColor: p === cheapest ? c.green : '#99aeb6',
                    }}
                  />
                </View>
              </View>
            ))}
            <Text style={s.hint}>
              En çok ilan bulunan 10 şehre kadar gösterilir. Medyanlar tüm kayıt dönemlerini kapsar.
              Paket ve kilometre dağılımı değişebilir.
            </Text>
          </>
        )}
      </View>
    </>
  )
}
