import React, { useRef, useState } from 'react'
import {
  Keyboard,
  Pressable,
  ScrollView,
  Text,
  TextInput,
  View,
  useWindowDimensions,
} from 'react-native'
import {
  ArrowLeft,
  Check,
  ChevronRight,
  CarFront,
  GitCompareArrows,
  Pencil,
  SlidersHorizontal,
  X,
} from 'lucide-react-native'
import { useResource } from './api'
import {
  availableCategory,
  categories,
  Category,
  deltaLabel,
  observationLabel,
  Discovery,
  Filters,
  initialFilters,
  Match,
  money,
  number,
  radarPath,
  RadarState,
  profiles,
} from './model'
import {
  bodyLabel,
  Compare,
  ember,
  ink,
  Mark,
  muted,
  PriceSheet,
  styles as u,
  titleOf,
  WatchProps,
} from './Prices'
import { Button, c, FieldButton, Input, Notice, s, Sheet } from './ui'
import { Scope } from './VehicleArt'
import { RadarTools, SearchProps } from './RadarTools'
import { Photo } from './Photo'

const filters = { fuel_type: 'Yakıt', transmission: 'Vites', body_type: 'Kasa tipi' }
type Filter = keyof typeof filters
function FilterSheet({
  initial,
  close,
  apply,
}: {
  initial: Filters
  close: () => void
  apply: (values: Filters) => void
}) {
  const [values, set] = useState(initial)
  const [active, edit] = useState<Filter>()
  const choices = useResource<Record<string, string[]>>('market/filters')
  const yearError = values.min_year && (+values.min_year < 1950 || +values.min_year > 2100)
  const kmError = +values.max_km > 2000000
  const invalid = !!yearError || kmError
  return (
    <Sheet title={active ? filters[active] : 'Filtreler'} close={close}>
      <ScrollView keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
        <View style={[s.stack, { paddingBottom: 8 }]}>
          {active ? (
            <>
              <Pressable style={s.row} onPress={() => edit(undefined)}>
                <ArrowLeft size={19} color={ink} />
                <Text style={s.bold}>Tüm filtreler</Text>
              </Pressable>
              {choices.data ? (
                ['', ...choices.data[active + 's']].map((value) => (
                  <Pressable
                    key={value}
                    style={[u.line, s.between, { minHeight: 44 }]}
                    onPress={() => {
                      set({ ...values, [active]: value })
                      edit(undefined)
                    }}
                  >
                    <Text style={s.body}>{value || 'Tümü'}</Text>
                    {values[active] === value && <Check color={c.green} size={20} />}
                  </Pressable>
                ))
              ) : (
                <Notice {...choices} />
              )}
            </>
          ) : (
            <>
              <Input
                label="En düşük model yılı"
                year
                value={values.min_year}
                onChange={(v) => set({ ...values, min_year: v.slice(0, 4) })}
                placeholder="Örn. 2018"
              />
              <Input
                label="En yüksek kilometre"
                value={values.max_km}
                onChange={(v) => set({ ...values, max_km: v })}
                placeholder="Örn. 90.000"
                unit="km"
              />
              {(Object.keys(filters) as Filter[])
                .filter((k) => !choices.data || choices.data[k + 's']?.length)
                .map((k) => (
                  <FieldButton
                    key={k}
                    label={filters[k]}
                    value={values[k]}
                    onPress={() => {
                      Keyboard.dismiss()
                      edit(k)
                    }}
                  />
                ))}
              {invalid && (
                <Notice
                  error={
                    yearError
                      ? '1950 ile 2100 arasında bir yıl girin.'
                      : 'En fazla 2.000.000 km girebilirsiniz.'
                  }
                />
              )}
              <View style={s.row}>
                <Pressable style={{ padding: 12 }} onPress={() => set(initialFilters)}>
                  <Text style={[s.bold, { color: c.red }]}>Sıfırla</Text>
                </Pressable>
                <View style={s.grow}>
                  <Button label="Uygula" icon={Check} disabled={invalid} onPress={() => apply(values)} />
                </View>
              </View>
            </>
          )}
        </View>
      </ScrollView>
    </Sheet>
  )
}

function Budget({ value, change }: { value: string; change: (v: string) => void }) {
  const compact = useWindowDimensions().width < 370
  const amountFont = value.length > 7 ? (compact ? 21 : 25) : compact ? 26 : 31
  const amountStyle = {
    fontSize: amountFont,
    fontWeight: '800',
    letterSpacing: -1,
    color: 'white',
  } as const
  const input = useRef<React.ComponentRef<typeof TextInput>>(null)
  return (
    <View style={[u.dark, { padding: 18, gap: 18 }]}>
      <View pointerEvents="none" style={{ position: 'absolute', right: compact ? -72 : -38, top: -38 }}>
        <Scope />
      </View>
      <View style={{ gap: 5 }}>
        <Pressable
          style={[s.row, { gap: 6, alignSelf: 'flex-start' }]}
          onPress={() => input.current?.focus()}
        >
          <Text style={[u.light, { fontSize: 13 }]}>Araç bütçeniz</Text>
          <Pencil size={13} color={ember} />
        </Pressable>
        <View style={{ flexDirection: 'row', alignItems: 'center', maxWidth: '80%' }}>
          <View style={{ height: 44, minWidth: 32, flexShrink: 1 }}>
            {/* Use the rendered number to size the adjacent currency label on each platform. */}
            <Text
              accessible={false}
              aria-hidden
              numberOfLines={1}
              style={[amountStyle, { opacity: 0, paddingRight: 9 }]}
            >
              {number(value) || '0'}
            </Text>
            <TextInput
              ref={input}
              accessibilityLabel="Araç bütçeniz"
              placeholder="0"
              placeholderTextColor="#829299"
              style={[
                amountStyle,
                { position: 'absolute', left: 0, right: 0, top: 0, height: 44, padding: 0 },
              ]}
              maxLength={12}
              selectTextOnFocus
              keyboardType="number-pad"
              selectionColor={ember}
              value={number(value)}
              onChangeText={(v) =>
                change(
                  v
                    .replace(/\D/g, '')
                    .replace(/^0+(?=\d)/, '')
                    .slice(0, 9),
                )
              }
            />
          </View>
          <Text style={{ fontWeight: '700', fontSize: 19, color: ember }}>TL</Text>
        </View>
      </View>
      <View style={[s.row, { gap: 6 }]}>
        {['750000', '1000000', '1500000', '2000000'].map((v, i) => (
          <Pressable
            key={v}
            accessibilityRole="button"
            accessibilityLabel={money(+v)}
            accessibilityState={{ selected: v === value }}
            onPress={() => {
              Keyboard.dismiss()
              change(v)
            }}
            style={{
              flex: 1,
              minHeight: 37,
              alignItems: 'center',
              justifyContent: 'center',
              backgroundColor: value === v ? ember : '#31404a',
              borderRadius: 11,
            }}
          >
            <Text
              numberOfLines={1}
              adjustsFontSizeToFit
              style={{ color: v === value ? ink : '#f6f7f8', fontWeight: '700', fontSize: 13 }}
            >
              {['750 bin', '1 M', '1,5 M', '2 M'][i]}
            </Text>
          </Pressable>
        ))}
      </View>
    </View>
  )
}

function ResultCard({
  match,
  index,
  inspect,
  ...watch
}: WatchProps & { match: Match; index: number; inspect: () => void }) {
  const q = match.instrument
  const extra = match.price_delta > 0
  return (
    <View style={[u.panel, { padding: 14, gap: 11 }]}>
      <View style={[s.row, { gap: 5 }]}>
        <Pressable style={[s.row, s.grow]} onPress={inspect} accessibilityRole="button">
          <View
            style={{
              width: '32%',
              aspectRatio: 1.65,
              alignItems: 'center',
              justifyContent: 'center',
              backgroundColor: ['#ebf0f4', '#faf0e7', '#e9f1ef', '#f0f0ec'][index % 4],
              borderRadius: 12,
              padding: 3,
            }}
          >
            <Photo item={q} body={match.body_type} paint={index} />
          </View>
          <View style={[s.grow, { gap: 4 }]}>
            <Text style={[s.bold, { fontSize: 16, letterSpacing: -0.3 }]}>{titleOf(q)}</Text>
            <Text style={[u.price, { fontSize: 18 }]}>{money(q.current_price)}</Text>
          </View>
        </Pressable>
        <Mark item={q} {...watch} />
      </View>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={titleOf(q) + ' detayları'}
        onPress={inspect}
        style={{ gap: 11 }}
      >
        <Text style={u.label}>
          {observationLabel(q)}
          {'\n'}
          {[q.reference_year, number(q.reference_km) + ' km', match.fuel_type, match.transmission]
            .filter((v) => v !== 'Belirtilmemiş')
            .join('  ·  ')}
        </Text>
        <View style={[s.between, u.line, { paddingTop: 9 }]}>
          <View style={[s.row, { gap: 5, flexShrink: 1 }]}>
            <CarFront color={muted} size={14} />
            <Text style={u.label}>
              {match.body_type === 'Belirtilmemiş'
                ? number(q.cohort_count) + ' emsal'
                : bodyLabel(match.body_type)}
            </Text>
          </View>
          <View style={[s.row, { gap: 3 }]}>
            <Text style={[s.bold, { fontSize: 13, color: extra ? c.red : c.green }]}>
              {deltaLabel(match.price_delta)}
            </Text>
            <ChevronRight size={15} color={muted} />
          </View>
        </View>
      </Pressable>
    </View>
  )
}

export function Radar({
  state,
  setState,
  searches,
  changeSearches,
  ...watch
}: WatchProps & SearchProps) {
  const { budget, filters } = state
  const radarWatch: WatchProps = {
    watch: watch.watch,
    toggle: (quote) => watch.toggle({ ...quote, fromRadar: true }),
  }
  const [filtering, showFilters] = useState(false)
  const [comparing, compare] = useState(false)
  const [match, inspect] = useState<Match>()
  const path = radarPath(state)
  const result = useResource<Discovery>(path, 350)
  const data = result.data
  const category = data ? availableCategory(data, state.category) : state.category
  const rows = data?.[category] || []
  const active = (Object.keys(filters) as (keyof Filters)[]).filter((k) => filters[k])
  function update(patch: Partial<RadarState>) {
    setState({ ...state, category: 'best_fit', ...patch })
  }
  return (
    <View style={{ gap: 16 }}>
      <View style={s.between}>
        <Text style={[u.title, { flexShrink: 1 }]}>Bütçe radarı</Text>
        <Pressable
          style={[u.pill, active.length > 0 && { borderColor: ember }]}
          onPress={() => showFilters(true)}
          accessibilityRole="button"
        >
          <SlidersHorizontal color={ink} size={16} />
          <Text style={[s.bold, { fontSize: 13 }]}>
            Filtreler{active.length ? ' · ' + active.length : ''}
          </Text>
        </Pressable>
      </View>
      <Budget value={budget} change={(v) => update({ budget: v, extra: 0 })} />
      <RadarTools
        state={{ ...state, category }}
        setState={(next) => {
          if (radarPath(next) === path) result.retry()
          setState(next)
        }}
        searches={searches}
        changeSearches={changeSearches}
      />
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 6 }}>
        {Object.entries(profiles).map(([id, label]) => (
          <Pressable
            key={id}
            style={[u.pill, state.profile === id && { backgroundColor: ink }]}
            onPress={() => update({ profile: id })}
          >
            <Text style={[u.label, { color: id === state.profile ? 'white' : ink }]}>{label}</Text>
          </Pressable>
        ))}
      </ScrollView>
      <View style={[u.panel, { gap: 8, padding: 12 }]}>
        <View style={s.between}>
          <Text style={s.bold}>Bütçeyi artırırsam?</Text>
          <Text style={[u.price, { color: c.green }]}>{money(+budget + state.extra)}</Text>
        </View>
        <View style={[s.row, { gap: 5 }]}>
          {[0, 50000, 100000, 250000].map((n) => (
            <Pressable
              key={n}
              style={[
                u.pill,
                { paddingHorizontal: 2, flex: 1 },
                state.extra === n && { backgroundColor: '#ffe9de', borderColor: ember },
              ]}
              onPress={() => update({ extra: n })}
            >
              <Text adjustsFontSizeToFit numberOfLines={1} style={u.label}>
                {n ? '+' + number(n) : 'Mevcut'}
              </Text>
            </Pressable>
          ))}
        </View>
      </View>
      {!!active.length && (
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 5 }}>
          {active.map((k) => (
            <Pressable
              key={k}
              onPress={() => update({ filters: { ...filters, [k]: '' } })}
              style={u.pill}
            >
              <Text style={u.label}>
                {k === 'min_year'
                  ? filters[k] + ' ve sonrası'
                  : k === 'max_km'
                    ? 'En çok ' + number(filters[k]) + ' km'
                    : filters[k]}
              </Text>
              <X size={15} color={muted} />
            </Pressable>
          ))}
        </View>
      )}
      {!path ? (
        <Notice error="100.000 ile 100.000.000 TL arasında bir bütçe girin." />
      ) : !data ? (
        <Notice {...result} />
      ) : !data.result_count ? (
        <View style={u.panel}>
          <Text style={u.heading}>Eşleşen araç yok</Text>
          <Text style={s.body}>Bütçeyi değiştirin veya filtreleri genişletin.</Text>
          {(!!active.length || !!state.profile) && (
            <Button
              label="Filtreleri temizle"
              secondary
              onPress={() => update({ filters: initialFilters, profile: '' })}
            />
          )}
        </View>
      ) : (
        <>
          <View style={s.between}>
            <Text style={u.heading}>{data.result_count} öneri</Text>
            {rows.length > 1 && (
              <Pressable
                style={[s.row, { gap: 6, minHeight: 34 }]}
                hitSlop={5}
                onPress={() => compare(true)}
              >
                <GitCompareArrows color={c.red} size={17} />
                <Text style={[s.bold, { fontSize: 13, color: c.red }]}>Karşılaştır ({rows.length})</Text>
              </Pressable>
            )}
          </View>
          <View
            style={{
              flexDirection: 'row',
              backgroundColor: '#e6e8e5',
              padding: 4,
              borderRadius: 14,
              marginTop: -7,
            }}
          >
            {(Object.keys(categories) as Category[]).map((k) => (
              <Pressable
                key={k}
                disabled={!data[k].length}
                accessibilityRole="tab"
                accessibilityState={{ selected: k === category }}
                onPress={() => setState({ ...state, category: k })}
                style={{
                  flex: k === 'best_fit' ? 1.22 : 1,
                  alignItems: 'center',
                  justifyContent: 'center',
                  minHeight: 39,
                  borderRadius: 11,
                  backgroundColor: k === category ? 'white' : 'transparent',
                  opacity: data[k].length ? 1 : 0.4,
                }}
              >
                <Text
                  numberOfLines={1}
                  adjustsFontSizeToFit
                  style={{ fontSize: 12, fontWeight: '700', color: k === category ? ink : muted }}
                >
                  {categories[k]}
                </Text>
              </Pressable>
            ))}
          </View>
          <View style={{ gap: 11 }}>
            {rows.map((m, i) => (
              <ResultCard
                key={m.instrument.symbol}
                index={i}
                match={m}
                inspect={() => inspect(m)}
                {...radarWatch}
              />
            ))}
          </View>
          <Text style={s.hint}>
            Bütçeye yakın araçlar hedefin en fazla %8 altında veya üstündedir. Ek bütçe grubunda fark
            %30’a kadar çıkabilir. Fotoğraflar model örneğidir. Kaynaklar araç detayında. Fotoğraf yoksa
            temsili çizim kullanılır. Fiyatlar tahminidir.
          </Text>
        </>
      )}
      {filtering && (
        <FilterSheet
          initial={filters}
          close={() => showFilters(false)}
          apply={(values) => {
            update({ filters: values })
            showFilters(false)
          }}
        />
      )}
      {match && (
        <PriceSheet
          item={match.instrument}
          match={match}
          close={() => inspect(undefined)}
          {...radarWatch}
        />
      )}
      {comparing && rows.length > 1 && <Compare rows={rows} close={() => compare(false)} />}
    </View>
  )
}
