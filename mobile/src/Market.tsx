import React, { useState } from 'react'
import { Pressable, Text, TextInput, View } from 'react-native'
import { ArrowDownUp, ChevronRight, ChevronDown, ChevronUp, Search, X } from 'lucide-react-native'
import { useResource } from './api'
import { dateLabel, money, number, Overview, query, Quote } from './model'
import {
  Change,
  PeriodPrices,
  ember,
  ink,
  muted,
  PriceRow,
  PriceSheet,
  styles as u,
  WatchProps,
} from './Prices'
import { Badge } from './VehicleArt'
import { Button, c, Notice, Picker, s } from './ui'

const shortName = (brand: string) =>
  ({ Volkswagen: 'VW', Hyundai: 'HYU', Opel: 'OPL', Peugeot: 'PEU', Citroen: 'CIT' })[brand] ||
  brand.substring(0, 3).toUpperCase()
const sortLabels = ['Öne çıkanlar', 'En düşük fiyat', 'En yüksek fiyat', 'En çok yükselen']
function sortQuotes(a: Quote, b: Quote, order: string) {
  if (order === sortLabels[1]) return a.current_price - b.current_price
  if (order === sortLabels[2]) return b.current_price - a.current_price
  if (order === sortLabels[3]) return (b.change_pct ?? -Infinity) - (a.change_pct ?? -Infinity)
  return 0
}
function Board({
  brands,
  focus,
  setFocus,
  inspect,
}: {
  brands: Quote[]
  focus: Quote
  setFocus: (q: Quote) => void
  inspect: () => void
}) {
  const [change, setChange] = useState(false)
  const metric = (q: Quote) => (change ? (q.change_pct ?? 0) : q.current_price)
  const max = Math.max(0, ...brands.map(metric))
  const min = Math.min(0, ...brands.map(metric))
  const scale = 76 / (max - min || 1)
  const zero = 8 - min * scale
  return (
    <View style={[u.dark, { gap: 8 }]}>
      <View style={s.between}>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={focus.brand + ' fiyat detayı'}
          style={[s.grow, { gap: 5 }]}
          onPress={inspect}
        >
          <Text style={[u.light, { fontSize: 14, color: '#fff' }]}>
            {focus.brand}{' '}
            <Text style={{ color: '#b2c2cc', fontWeight: '400', fontSize: 12 }}>· Medyan</Text>
          </Text>
          <Text
            numberOfLines={1}
            adjustsFontSizeToFit
            style={{ color: 'white', fontSize: 26, fontWeight: '800', letterSpacing: -1 }}
          >
            {money(focus.current_price)}
          </Text>
        </Pressable>
        <View style={{ gap: 7, alignItems: 'flex-end' }}>
          <View
            style={{ flexDirection: 'row', backgroundColor: '#32414a', borderRadius: 10, padding: 3 }}
          >
            {['Fiyat', 'Fark'].map((t, i) => (
              <Pressable
                key={t}
                hitSlop={{ top: 6, bottom: 6 }}
                accessibilityRole="button"
                accessibilityState={{ selected: !!i === change }}
                onPress={() => setChange(!!i)}
                style={{
                  paddingVertical: 7,
                  paddingHorizontal: 10,
                  borderRadius: 7,
                  backgroundColor: !!i === change ? '#fff' : 'transparent',
                }}
              >
                <Text style={[u.light, { fontWeight: '700', color: !!i === change ? ink : '#e0e7ec' }]}>
                  {t}
                </Text>
              </Pressable>
            ))}
          </View>
          <View>
            {change ? (
              <Change value={focus.change_pct} dark />
            ) : (
              <Text style={u.light}>{number(focus.sample_count)} kayıt</Text>
            )}
          </View>
        </View>
      </View>
      <View style={{ flexDirection: 'row', height: 106 }}>
        {[zero, zero + (max * scale) / 2, zero + max * scale].map((y, i) => (
          <View
            key={i}
            style={{
              position: 'absolute',
              left: 0,
              right: 0,
              bottom: y + 17,
              borderTopWidth: 1,
              borderColor: i ? '#33434d' : '#5a676f',
              borderStyle: i ? 'dashed' : 'solid',
            }}
          />
        ))}
        {brands.map((q) => {
          const active = q.symbol === focus.symbol
          const v = metric(q)
          const height = Math.max(3, Math.abs(v) * scale)
          return (
            <Pressable
              key={q.symbol}
              accessibilityRole="button"
              accessibilityLabel={q.brand + ' grafiği'}
              accessibilityState={{ selected: active }}
              onPress={() => setFocus(q)}
              style={{ flex: 1, alignItems: 'center', justifyContent: 'flex-end' }}
            >
              <View
                style={{
                  width: '57%',
                  maxWidth: 22,
                  borderRadius: 4,
                  position: 'absolute',
                  height: change && q.change_pct == null ? 0 : height,
                  bottom: 17 + zero - (v < 0 ? height : 0),
                  backgroundColor: active ? ember : v < 0 ? '#fba6a1' : change ? '#75cbaa' : '#8399a6',
                }}
              />
              <Text
                numberOfLines={1}
                adjustsFontSizeToFit
                style={{
                  fontSize: 10,
                  color: active ? ember : '#c1cdd4',
                  fontWeight: active ? '900' : '600',
                }}
              >
                {shortName(q.brand)}
              </Text>
            </Pressable>
          )
        })}
      </View>
      <View style={[s.between, { marginTop: 4 }]}>
        <Text style={[u.light, { fontSize: 11 }]}>
          {change ? 'Medyan fiyat değişimi' : 'Medyan fiyatlar · TL'}
        </Text>
        <Text style={[u.light, { fontSize: 11 }]}>
          {change
            ? [focus.baseline_period, focus.comparison_period].filter(Boolean).join(' → ')
            : 'Tüm dönemler'}
        </Text>
      </View>
    </View>
  )
}

export function Market({ toRadar, ...watch }: WatchProps & { toRadar: (n: number) => void }) {
  const [term, setTerm] = useState('')
  const [selected, select] = useState('')
  const [opened, open] = useState('')
  const [item, inspect] = useState<Quote>()
  const [sort, setSort] = useState(sortLabels[0])
  const [list, setList] = useState<'most_listed' | 'gainers' | 'losers'>('most_listed')
  const [sorting, setSorting] = useState(false)
  const overview = useResource<Overview>('market/overview')
  const searching = !!term.trim()
  const search = useResource<{ results: Quote[] }>(
    searching ? query('market/search', { q: term.trim(), limit: '30' }) : '',
    260,
  )
  const groups = overview.data?.top_brands || []
  const brands = groups.map((g) => g.brand)
  const focus =
    brands.find((q) => q.symbol === selected) ||
    [...brands].sort((a, b) => b.sample_count - a.sample_count)[0]
  const results = search.data?.results || []
  const single = searching && results.length === 1 ? results[0] : undefined
  return (
    <View style={{ gap: 16 }}>
      <View style={s.between}>
        <Text style={u.title}>Araç piyasası</Text>
        {overview.data && (
          <Text style={u.label}>
            {number(overview.data.total_series ?? overview.data.total_models)} seri
          </Text>
        )}
      </View>
      <View style={[s.input, { minHeight: 48, borderRadius: 15, borderColor: '#e2e3de', gap: 9 }]}>
        <Search size={20} color={muted} />
        <TextInput
          style={[s.textInput, { minHeight: 46, fontSize: 15 }]}
          placeholder="Marka veya model ara"
          accessibilityLabel="Marka veya model ara"
          placeholderTextColor={muted}
          maxLength={100}
          value={term}
          onChangeText={setTerm}
          autoCorrect={false}
          returnKeyType="search"
        />
        {!!term && (
          <Pressable onPress={() => setTerm('')} hitSlop={10} accessibilityLabel="Aramayı temizle">
            <X color={ink} size={20} />
          </Pressable>
        )}
      </View>
      {!searching && focus && (
        <Board
          brands={brands}
          focus={focus}
          setFocus={(q) => {
            select(q.symbol)
            open(q.symbol)
          }}
          inspect={() => inspect(focus)}
        />
      )}
      {!searching && overview.data && (
        <>
          <View style={s.between}>
            <Text style={u.label}>{number(overview.data.total_records)} ilan</Text>
            <Text style={u.label}>Son gözlem · {dateLabel(overview.data.last_observed)}</Text>
          </View>
          <View style={[u.panel, { gap: 6 }]}>
            <View style={[s.row, { gap: 2 }]}>
              {(['most_listed', 'gainers', 'losers'] as const).map((key, i) => (
                <Pressable
                  key={key}
                  style={[
                    u.pill,
                    { flex: 1, paddingHorizontal: 2, backgroundColor: list === key ? ink : c.paper },
                  ]}
                  onPress={() => setList(key)}
                >
                  <Text
                    numberOfLines={1}
                    adjustsFontSizeToFit
                    style={[u.label, { color: list === key ? 'white' : ink }]}
                  >
                    {['En çok ilan', 'Yükselenler', 'Düşenler'][i]}
                  </Text>
                </Pressable>
              ))}
            </View>
            <Text style={s.hint}>
              {list === 'most_listed'
                ? 'Tüm model yıllarındaki ilan sayısına göre'
                : [overview.data.baseline_period, overview.data.reference_period]
                    .filter(Boolean)
                    .join(' → ') + ' · İlan medyanları'}
            </Text>
            {(overview.data[list] || []).slice(0, 3).map((q) => (
              <PriceRow
                key={q.symbol}
                item={q}
                {...watch}
                inspect={() => inspect(q)}
                detail={
                  list === 'most_listed'
                    ? number(q.listing_count) + ' ilan'
                    : number(q.previous_count) + ' ve ' + number(q.comparison_count) + ' ilan'
                }
              />
            ))}
            {!overview.data[list]?.length && (
              <Text style={s.hint}>Bu dönemde uygun model bulunamadı.</Text>
            )}
          </View>
        </>
      )}
      <View style={s.between}>
        <Text style={u.heading}>{searching ? 'Arama sonuçları' : 'Markalar'}</Text>
        {!single && (
          <Pressable
            accessibilityRole="button"
            onPress={() => setSorting(true)}
            hitSlop={7}
            style={[s.row, { gap: 6, minHeight: 30 }]}
          >
            <ArrowDownUp color={muted} size={15} />
            <Text style={[u.label, { fontSize: 13 }]}>{sort}</Text>
          </Pressable>
        )}
      </View>
      {searching ? (
        !search.data ? (
          <Notice {...search} />
        ) : !results.length ? (
          <View style={u.panel}>
            <Text style={s.bold}>Eşleşen araç bulunamadı</Text>
            <Text style={s.hint}>Daha kısa bir isim veya yalnızca marka ile arayın.</Text>
          </View>
        ) : (
          <View style={[u.panel, { gap: 0, paddingVertical: 0 }]}>
            {[...results]
              .sort((a, b) => sortQuotes(a, b, sort))
              .map((q) => (
                <PriceRow key={q.symbol} item={q} {...watch} inspect={() => inspect(q)} />
              ))}
          </View>
        )
      ) : !overview.data ? (
        <Notice {...overview} />
      ) : (
        <View style={[u.panel, { paddingVertical: 0, gap: 0, marginTop: -6 }]}>
          {[...groups]
            .sort((a, b) => sortQuotes(a.brand, b.brand, sort))
            .map(({ brand: q, models }, i) => {
              const expanded = opened === q.symbol
              const Chevron = expanded ? ChevronUp : ChevronDown
              return (
                <View key={q.symbol} style={i ? u.line : undefined}>
                  <Pressable
                    accessibilityRole="button"
                    accessibilityState={{ expanded }}
                    onPress={() => {
                      open(expanded ? '' : q.symbol)
                      select(q.symbol)
                    }}
                    style={({ pressed }) => [u.row, { gap: 8, opacity: pressed ? 0.55 : 1 }]}
                  >
                    <Badge brand={q.brand} />
                    <View style={s.grow}>
                      <Text style={s.bold}>{q.brand}</Text>
                      <Text style={u.label}>{number(q.sample_count)} kayıt</Text>
                    </View>
                    <View style={{ alignItems: 'flex-end', gap: 4 }}>
                      <Text style={u.price}>{money(q.current_price)}</Text>
                      <View>
                        <Change value={q.change_pct} />
                      </View>
                    </View>
                    <Chevron color={muted} size={17} />
                  </Pressable>
                  {expanded && (
                    <View style={{ paddingBottom: 11 }}>
                      {models.map((model) => (
                        <PriceRow
                          key={model.symbol}
                          item={model}
                          inspect={() => inspect(model)}
                          {...watch}
                        />
                      ))}
                      <View style={[s.between, u.line, { paddingTop: 10 }]}>
                        <Pressable hitSlop={6} onPress={() => inspect(q)}>
                          <Text style={[u.label, { color: c.red }]}>Marka detayı</Text>
                        </Pressable>
                        <Pressable hitSlop={6} onPress={() => setTerm(q.brand)}>
                          <Text style={u.label}>Modelleri ara →</Text>
                        </Pressable>
                      </View>
                    </View>
                  )}
                </View>
              )
            })}
        </View>
      )}
      {single && (
        <>
          <PeriodPrices item={single} />
          {single.current_price >= 100000 && single.current_price <= 100000000 && (
            <Button
              label="Bu bütçeyle araç bul"
              icon={ChevronRight}
              onPress={() => toRadar(single.current_price)}
            />
          )}
        </>
      )}
      <Text style={s.hint}>
        {overview.data?.change_basis} Fiyatlar ilan medyanıdır. Gerçek satış fiyatları değişebilir.
      </Text>
      {item && <PriceSheet item={item} {...watch} close={() => inspect(undefined)} toRadar={toRadar} />}
      {sorting && (
        <Picker
          title="Sıralama"
          items={sortLabels}
          choose={(value) => {
            setSort(value)
            setSorting(false)
          }}
          close={() => setSorting(false)}
          value={sort}
        />
      )}
    </View>
  )
}
