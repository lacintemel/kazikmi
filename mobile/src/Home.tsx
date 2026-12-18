import React, { useState } from 'react'
import { Text, View, Pressable } from 'react-native'
import { ArrowUpRight, ChartNoAxesCombined, Radar, CarFront } from 'lucide-react-native'
import { useResource } from './api'
import { observationLabel, dateLabel, money, number, Overview, Quote, Report, Owned } from './model'
import { c, s, Notice } from './ui'
import { styles as u, PriceSheet, WatchProps, titleOf, ember } from './Prices'
import { Photo } from './Photo'
import { Coupe } from './Art'

export function Home({
  go,
  showReport,
  owned,
  reports,
  ...watch
}: WatchProps & {
  showReport: (report: Report) => void
  go: (tab: number) => void
  owned: Owned[]
  reports: Report[]
}) {
  const result = useResource<Overview>('market/overview')
  const [selected, select] = useState<Quote>()
  const data = result.data
  const last = owned[0],
    latest = reports[0]
  return (
    <View style={{ gap: 18 }}>
      <Pressable onPress={() => go(0)} style={[u.dark, { padding: 20, gap: 2 }]}>
        <View style={s.between}>
          <Text style={[s.eyebrow, { color: ember }]}>FİYAT ANALİZİ</Text>
          <ArrowUpRight color="white" size={23} />
        </View>
        <Text style={[u.title, { color: 'white', fontSize: 30 }]}>Bu araç ne eder?</Text>
        <View style={[s.row, { gap: 0 }]}>
          <View style={{ width: '48%', gap: 16 }}>
            <Text style={[u.light, { fontSize: 14, lineHeight: 20, fontWeight: '400' }]}>
              İlan fiyatını benzer araçlarla karşılaştır.
            </Text>
            <View
              style={{ borderRadius: 12, alignSelf: 'flex-start', padding: 12, backgroundColor: ember }}
            >
              <Text style={[s.bold, { fontSize: 14 }]}>Değerini bul</Text>
            </View>
          </View>
          <View style={{ width: '60%', aspectRatio: 1.88 }}>
            <Coupe />
          </View>
        </View>
      </Pressable>
      <View style={s.row}>
        {[
          { name: 'Bütçe radarı', hint: 'Araç keşfet', icon: Radar, tab: 2 },
          {
            name: 'Garajım',
            hint: owned.length ? owned.length + ' aracım' : 'Araç ekle',
            icon: CarFront,
            tab: 3,
          },
        ].map(({ name, hint, icon: Icon, tab }) => (
          <Pressable key={name} style={[u.panel, s.grow, { gap: 4 }]} onPress={() => go(tab)}>
            <View style={[s.between, { marginBottom: 5 }]}>
              <Icon color={c.red} size={22} />
              <ArrowUpRight color={c.muted} size={16} />
            </View>
            <Text style={s.bold}>{name}</Text>
            <Text style={u.label}>{hint}</Text>
          </Pressable>
        ))}
      </View>
      {(last || latest) && (
        <Pressable onPress={() => (last ? go(3) : showReport(latest))} style={u.panel}>
          <Text style={s.eyebrow}>{last ? 'GARAJDAKİ ARACIM' : 'SON ANALİZ'}</Text>
          <PairLine
            title={last ? last.vehicle.brand + ' ' + last.vehicle.model : latest.listing.raw_title}
            value={money(last?.value ?? latest.valuation.predicted_price)}
          />
        </Pressable>
      )}
      <Pressable onPress={() => go(1)} style={s.between}>
        <Text style={u.heading}>Piyasanın nabzı</Text>
        <View style={s.row}>
          <ChartNoAxesCombined size={16} color={c.red} />
          <Text style={[u.label, { color: c.red }]}>Tümü →</Text>
        </View>
      </Pressable>
      {!data ? (
        <Notice {...result} />
      ) : (
        <View style={[u.panel, { gap: 12 }]}>
          <View style={s.between}>
            {[
              [data.total_records, 'İlan'],
              [data.total_brands, 'Marka'],
              [data.total_series ?? data.total_models, 'Seri'],
              ...(data.total_variants != null ? [[data.total_variants, 'Motor/model']] : []),
            ].map(([n, t]) => (
              <View key={t} style={{ gap: 3, flexShrink: 1 }}>
                <Text numberOfLines={1} adjustsFontSizeToFit style={u.heading}>
                  {number(n)}
                </Text>
                <Text numberOfLines={1} adjustsFontSizeToFit style={u.label}>
                  {t}
                </Text>
              </View>
            ))}
          </View>
          <Text style={s.hint}>
            {data.data_source === 'neon' ? 'Neon · ' : ''}Katalogda son gözlem ·{' '}
            {dateLabel(data.last_observed)}
          </Text>
          {data.records_with_series != null && (
            <Text style={[s.hint, { marginTop: -7 }]}>
              {number(data.records_with_series)} ilanda seri bilgisi kullanılabilir.
            </Text>
          )}
          <Text style={[s.eyebrow, u.line, { paddingTop: 14 }]}>EN ÇOK İLANI OLAN SERİLER</Text>
          {(data.most_listed || []).slice(0, 3).map((q) => (
            <Pressable key={q.symbol} style={s.row} onPress={() => select(q)}>
              <View style={{ width: 82, height: 54 }}>
                <Photo item={q} />
              </View>
              <View style={s.grow}>
                <Text style={s.bold}>{titleOf(q)}</Text>
                <Text style={u.label}>{number(q.listing_count)} ilan</Text>
                <Text style={u.label}>{observationLabel(q)}</Text>
              </View>
              <View style={{ alignItems: 'flex-end', gap: 3 }}>
                <Text style={[u.price, { fontSize: 14 }]}>{money(q.current_price)}</Text>
                <Text style={u.label}>
                  {q.reference_year} · {number(q.cohort_count)} ilan
                </Text>
              </View>
            </Pressable>
          ))}
        </View>
      )}
      {selected && <PriceSheet item={selected} close={() => select(undefined)} {...watch} />}
    </View>
  )
}
function PairLine({ title, value }: { title: string; value: string }) {
  return (
    <View style={s.between}>
      <Text style={[s.bold, s.grow]}>{title}</Text>
      <Text style={u.price}>{value}</Text>
    </View>
  )
}
