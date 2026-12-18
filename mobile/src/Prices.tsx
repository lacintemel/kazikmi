import React from 'react'
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native'
import {
  ArrowDownRight,
  ArrowRight,
  ArrowUpRight,
  Bookmark,
  ChevronRight,
  Rows3,
} from 'lucide-react-native'
import { observationLabel, deltaLabel, Match, money, number, percent, Quote } from './model'
import { Button, c, Pair, s, Sheet } from './ui'
import { Badge } from './VehicleArt'
import { Photo, PhotoHeader } from './Photo'
import { Insights } from './Insights'

export type WatchProps = { watch: Quote[]; toggle: (q: Quote) => void }
export const ink = '#192630',
  ember = '#ff7950',
  muted = '#67737d'
export const styles = StyleSheet.create({
  title: { color: ink, fontWeight: '800', fontSize: 29, letterSpacing: -1 },
  heading: { color: ink, fontWeight: '800', fontSize: 18, letterSpacing: -0.5 },
  label: { fontSize: 12, fontWeight: '600', color: muted, lineHeight: 17 },
  light: { fontSize: 12, color: '#c3ced3', fontWeight: '600' },
  panel: {
    backgroundColor: '#ffffff',
    borderRadius: 18,
    borderWidth: 1,
    borderColor: '#e7e7e2',
    padding: 15,
    gap: 14,
  },
  dark: { backgroundColor: ink, padding: 17, borderRadius: 20, gap: 13, overflow: 'hidden' },
  price: {
    color: ink,
    fontSize: 16,
    fontWeight: '800',
    letterSpacing: -0.35,
    fontVariant: ['tabular-nums'],
  },
  pill: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: 30,
    paddingHorizontal: 13,
    minHeight: 38,
    gap: 6,
    backgroundColor: '#fff',
    borderWidth: 1,
    borderColor: '#e0e2de',
  },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10, minHeight: 70 },
  line: { borderTopWidth: 1, borderColor: '#edeee9' },
})
export function Change({ value, dark = false }: { value: number | null; dark?: boolean }) {
  if (value == null) return <Text style={dark ? styles.light : styles.label}>Yetersiz veri</Text>
  const Icon = value > 0 ? ArrowUpRight : value < 0 ? ArrowDownRight : ArrowRight
  const color = dark ? (value >= 0 ? '#87e9c4' : '#ffa58d') : value >= 0 ? c.green : c.red
  return (
    <View
      style={{
        flexDirection: 'row',
        alignItems: 'center',
        alignSelf: 'flex-start',
        gap: 2,
        paddingHorizontal: 6,
        paddingVertical: 3,
        borderRadius: 7,
        backgroundColor: dark
          ? value >= 0
            ? '#20453e'
            : '#4d3431'
          : value >= 0
            ? '#e2f5ec'
            : '#ffede7',
      }}
    >
      <Icon color={color} size={14} strokeWidth={2.5} />
      <Text style={{ fontWeight: '700', fontSize: 12, color }}>
        {percent(Math.abs(value)).replace('+', '')}
      </Text>
    </View>
  )
}
export function Mark({ item, watch, toggle }: { item: Quote } & WatchProps) {
  const saved = watch.some((q) => q.symbol === item.symbol)
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ selected: saved }}
      accessibilityLabel={saved ? 'Takipten çıkar' : 'Takibe al'}
      hitSlop={5}
      style={{ height: 40, width: 34, alignItems: 'center', justifyContent: 'center' }}
      onPress={() => toggle(item)}
    >
      <Bookmark
        color={saved ? c.red : muted}
        fill={saved ? c.orange : 'none'}
        size={21}
        strokeWidth={1.8}
      />
    </Pressable>
  )
}
export const titleOf = (q: Quote) => [q.brand, q.model].filter(Boolean).join(' ')
export function PriceRow({
  item,
  detail,
  inspect,
  ...watch
}: { item: Quote; detail?: string; inspect?: () => void } & WatchProps) {
  return (
    <View style={[styles.line, { paddingVertical: 4 }]}>
      <View style={[s.row, { gap: 4 }]}>
        <Pressable
          disabled={!inspect}
          accessibilityRole={inspect ? 'button' : undefined}
          style={[styles.row, s.grow]}
          onPress={inspect}
        >
          <Badge brand={item.brand} />
          <View style={s.grow}>
            <Text style={s.bold}>{titleOf(item)}</Text>
            <Text style={styles.label}>
              {item.reference_year} · {number(item.reference_km)} km
            </Text>
          </View>
          <View style={{ alignItems: 'flex-end', gap: 4 }}>
            <Text style={styles.price}>{money(item.current_price)}</Text>
            <View>
              <Change value={item.change_pct} />
            </View>
          </View>
        </Pressable>
        <Mark item={item} {...watch} />
      </View>
      <Text style={s.hint}>{observationLabel(item)}</Text>
      {!!detail && <Text style={s.hint}>{detail}</Text>}
    </View>
  )
}
export const bodyLabel = (type: string) =>
  type.replace('Hatchback/5', '5 kapı').replace('Hatchback/3', '3 kapı')
export function PeriodPrices({ item }: { item: Quote }) {
  if (item.previous_price == null || item.comparison_price == null)
    return (
      <View style={styles.panel}>
        <Text style={styles.heading}>Fiyat değişimi</Text>
        <Text style={s.hint}>
          Geçmiş veri yetersiz. Son iki gözlem ayının her birinde en az üç ilan gerekir.
        </Text>
      </View>
    )
  const max = Math.max(item.previous_price, item.comparison_price, 1)
  return (
    <View style={styles.panel}>
      <Text style={styles.heading}>Fiyat değişimi</Text>
      {(
        [
          [item.baseline_period + ' · ' + number(item.previous_count) + ' ilan', item.previous_price],
          [
            item.comparison_period + ' · ' + number(item.comparison_count) + ' ilan',
            item.comparison_price,
          ],
        ] as const
      ).map(([t, v], index) => (
        <View key={t} style={{ gap: 7 }}>
          <Pair label={t} value={money(v)} />
          <View style={{ backgroundColor: '#ebeeed', height: 9, borderRadius: 6 }}>
            <View
              style={{
                borderRadius: 6,
                height: 9,
                width: ((v / max) * 100 + '%') as `${number}%`,
                backgroundColor: index ? c.orange : '#95a5ad',
              }}
            />
          </View>
        </View>
      ))}
      <Pair
        label="Dönem farkı"
        value={
          (item.comparison_price > item.previous_price ? '+' : '') +
          money(item.comparison_price - item.previous_price)
        }
      />
    </View>
  )
}

export function PriceSheet({
  item,
  close,
  match,
  toRadar,
  ...watch
}: { item: Quote; close: () => void; match?: Match; toRadar?: (amount: number) => void } & WatchProps) {
  return (
    <Sheet title={titleOf(item)} close={close}>
      <ScrollView showsVerticalScrollIndicator={false}>
        <View style={[s.stack, { paddingBottom: 14 }]}>
          <PhotoHeader item={item} />
          <View style={[s.between, { gap: 6 }]}>
            <View style={s.grow}>
              <Text style={styles.label}>Medyan ilan fiyatı</Text>
              <Text
                numberOfLines={1}
                adjustsFontSizeToFit
                style={{ fontSize: 26, fontWeight: '800', letterSpacing: -0.9, color: ink }}
              >
                {money(item.current_price)}
              </Text>
            </View>
            <Change value={item.change_pct} />
            <Mark item={item} {...watch} />
          </View>
          <Text style={s.hint}>{observationLabel(item)}</Text>
          {match && (
            <View style={[styles.panel, { backgroundColor: '#f1f2ed' }]}>
              <View style={s.row}>
                <Badge brand={item.brand} />
                <View style={s.grow}>
                  <Text style={styles.label}>
                    {money(item.current_price - match.price_delta)} bütçeyle
                  </Text>
                  <Text style={[s.bold, { color: match.price_delta > 0 ? c.red : c.green }]}>
                    {deltaLabel(match.price_delta)}
                  </Text>
                </View>
              </View>
              <Text style={s.hint}>{match.reason}</Text>
              {match.engine_hp != null && <Pair label="Medyan güç" value={match.engine_hp + ' bg'} />}
              {match.engine_cc != null && (
                <Pair label="Motor hacmi" value={number(match.engine_cc) + ' cc'} />
              )}
              {match.body_type !== 'Belirtilmemiş' && (
                <Pair label="Kasa" value={bodyLabel(match.body_type)} />
              )}
              {match.fuel_type !== 'Belirtilmemiş' && <Pair label="Yakıt" value={match.fuel_type} />}
              {match.transmission !== 'Belirtilmemiş' && (
                <Pair label="Vites" value={match.transmission} />
              )}
            </View>
          )}
          <Insights item={item} />
          <PeriodPrices item={item} />
          <Pair
            label="Referans yıl ve km"
            value={item.reference_year + ' · ' + number(item.reference_km) + ' km'}
          />
          <Pair label="Fiyatı hesaplanan araç" value={number(item.cohort_count)} />
          {item.cohort_count < 3 && (
            <Text style={[s.hint, { color: c.red }]}>
              Bu yıl için üçten az ilan var. Gösterilen fiyat sınırlı bir örnekleme dayanıyor.
            </Text>
          )}
          <Text style={s.hint}>
            Fiyat, tüm gözlem dönemlerindeki ilanların medyanıdır. Aylık medyanlar farklı ilanları
            kapsayabilir. Son ay henüz tamamlanmamış olabilir.
            {match ? ' Takip listesi modelin filtresiz fiyatını izler.' : ''}
          </Text>
          {toRadar && item.current_price >= 100000 && item.current_price <= 100000000 && (
            <Button
              label="Bu bütçeyle araç bul"
              onPress={() => toRadar(item.current_price)}
              icon={ChevronRight}
            />
          )}
        </View>
      </ScrollView>
    </Sheet>
  )
}
export function Compare({ rows, close }: { rows: Match[]; close: () => void }) {
  const [first, ...others] = [...rows].sort(
    (a, b) => a.instrument.current_price - b.instrument.current_price,
  )
  return (
    <Sheet title="Araçları karşılaştır" close={close}>
      <ScrollView>
        <View style={s.stack}>
          <View style={s.row}>
            <Rows3 size={17} color={muted} />
            <Text style={[s.hint, s.grow]}>
              Fiyata göre sıralandı. Farklar en düşük fiyatlı araca göre hesaplanır.
            </Text>
          </View>
          <ScrollView horizontal contentContainerStyle={{ gap: 8 }}>
            {[first, ...others].map(({ instrument: q, ...m }, i) => (
              <View key={q.symbol} style={[styles.panel, { width: 156, padding: 10, gap: 9 }]}>
                <View style={{ height: 75 }}>
                  <Photo item={q} body={m.body_type} />
                </View>
                <Text numberOfLines={2} style={[s.bold, { height: 40 }]}>
                  {titleOf(q)}
                </Text>
                <Text style={styles.price}>{money(q.current_price)}</Text>
                <Text style={[styles.label, { color: i ? muted : c.green }]}>
                  {i ? '+' + money(q.current_price - first.instrument.current_price) : 'En düşük fiyat'}
                </Text>
                {[
                  ['Model yılı', q.reference_year],
                  ['Kilometre', number(q.reference_km) + ' km'],
                  ['Kasa', bodyLabel(m.body_type)],
                  ['Yakıt', m.fuel_type],
                  ['Vites', m.transmission],
                  ['Medyan güç', m.engine_hp ? m.engine_hp + ' bg' : '—'],
                  ['Motor hacmi', m.engine_cc ? number(m.engine_cc) + ' cc' : '—'],
                  ['Örneklem', number(q.cohort_count) + ' araç'],
                  ['Bütçe', deltaLabel(m.price_delta)],
                ].map(([label, value]) => (
                  <View key={label} style={[styles.line, { height: 58, paddingTop: 6 }]}>
                    <Text style={styles.label}>{label}</Text>
                    <Text numberOfLines={2} style={[s.bold, { fontSize: 13 }]}>
                      {value === 'Belirtilmemiş' ? '—' : value}
                    </Text>
                  </View>
                ))}
              </View>
            ))}
          </ScrollView>
        </View>
      </ScrollView>
    </Sheet>
  )
}
