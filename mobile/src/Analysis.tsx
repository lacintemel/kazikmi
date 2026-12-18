import React, { useState, useEffect, useRef } from 'react'
import { View, Text, Pressable, Switch, useWindowDimensions } from 'react-native'
import {
  ArrowLeft,
  ArrowRight,
  CalendarDays,
  CarFront,
  Check,
  ChevronRight,
  ClipboardList,
  Fuel,
  Gauge,
  Layers,
  MapPin,
  Settings2,
  SlidersHorizontal,
  Sparkles,
  Tags,
} from 'lucide-react-native'
import { BodyMap, Coupe, colors } from './Art'
import {
  Catalog,
  catalogPath,
  Condition,
  conditions,
  empty,
  example,
  Field,
  labels,
  options,
  Panel,
  panels,
  Report,
  selectField,
  target,
  validation,
  Vehicle,
} from './model'
import { request, useResource } from './api'
import { Button, c, FieldButton, Input, Notice, Picker, s, serif, Sheet } from './ui'

const icons = {
  brand: CarFront,
  model: Layers,
  variant: Settings2,
  package: Tags,
  year: CalendarDays,
  fuel_type: Fuel,
  transmission: SlidersHorizontal,
}
function CatalogSheet({
  field,
  car,
  choose,
  close,
}: {
  field: Field
  car: Vehicle
  choose: (v: string) => void
  close: () => void
}) {
  const { data, error, retry } = useResource<Catalog>(catalogPath(car, field))
  if (field === 'model' && data && !data.series.length)
    return (
      <Sheet title={labels[field]} close={close}>
        <Text style={s.body}>
          Bu markanın ilanlarında kullanılabilir seri bilgisi bulunmuyor. Başka bir marka seçin.
        </Text>
      </Sheet>
    )
  return (
    <Picker
      title={labels[field]}
      items={data?.[options[field]].map(String)}
      value={car[field]}
      optional={['package', 'fuel_type', 'transmission'].includes(field)}
      choose={choose}
      close={close}
      error={error}
      retry={retry}
    />
  )
}
function Hero() {
  const size = Math.min(42, useWindowDimensions().width * 0.085)
  const title = { fontFamily: serif, fontSize: size, letterSpacing: -1.5, lineHeight: size * 1.08 }
  return (
    <View style={[s.row, { gap: 0, marginVertical: 5 }]}>
      <View style={{ width: '49%' }}>
        <Text style={[s.eyebrow, { marginBottom: 7 }]}>FİYAT ANALİZİ</Text>
        <Text style={[title, { color: c.ink, fontWeight: 'bold' }]}>İlan fiyatı</Text>
        <Text style={[title, { color: c.red, fontStyle: 'italic' }]}>makul mü?</Text>
      </View>
      <View style={{ width: '51%', aspectRatio: 1.88 }}>
        <Coupe />
      </View>
    </View>
  )
}
function Steps({ step }: { step: number }) {
  return (
    <View style={[s.between, { gap: 5 }]}>
      {['Araç', 'İlan', 'Hasar'].map((label, i) => (
        <React.Fragment key={label}>
          {i > 0 && (
            <View style={{ flex: 1, height: 1.5, backgroundColor: i <= step ? c.orange : '#c9c5bc' }} />
          )}
          <View style={[s.row, { gap: 6 }]}>
            <View
              style={{
                width: 25,
                height: 25,
                borderRadius: 15,
                backgroundColor: i === step ? c.ink : i < step ? c.green : '#dedbd3',
                justifyContent: 'center',
                alignItems: 'center',
              }}
            >
              {i < step ? (
                <Check size={15} color="white" />
              ) : (
                <Text style={{ fontWeight: '700', fontSize: 13, color: i === step ? 'white' : c.muted }}>
                  {i + 1}
                </Text>
              )}
            </View>
            <Text style={[s.bold, { fontSize: 14, color: i <= step ? c.ink : c.muted }]}>{label}</Text>
          </View>
        </React.Fragment>
      ))}
    </View>
  )
}
function Damage({ car, update }: { car: Vehicle; update: (v: Partial<Vehicle>) => void }) {
  const [panel, setPanel] = useState<Panel>()
  const [list, setList] = useState(false)
  function apply(value: Condition) {
    if (!panel) return
    const next = { ...car.body_condition }
    if (value === 'original') delete next[panel]
    else next[panel] = value
    update({ body_condition: next })
    setPanel(undefined)
  }
  return (
    <>
      {(['heavy_damage', 'tramer_record'] as const).map((key) => {
        const title = key === 'heavy_damage' ? 'Ağır hasar kaydı' : 'Tramer kaydı'
        return (
          <View key={key} style={s.between}>
            <Text style={s.bold}>{title}</Text>
            <View style={s.row}>
              <Text style={s.hint}>{car[key] ? 'Var' : 'Yok'}</Text>
              <Switch
                accessibilityLabel={title}
                value={car[key]}
                onValueChange={(v) => update({ [key]: v })}
                trackColor={{ true: c.orange }}
              />
            </View>
          </View>
        )
      })}
      {car.tramer_record && (
        <Input
          label="Tramer tutarı (isteğe bağlı)"
          value={car.tramer_amount}
          onChange={(v) => update({ tramer_amount: v })}
          placeholder="185.000"
          unit="TL"
        />
      )}
      <View style={s.line} />
      <View style={s.between}>
        <Text style={s.bold}>Kaporta durumu</Text>
        <Pressable style={s.row} hitSlop={10} onPress={() => setList(!list)}>
          <ClipboardList size={17} color={c.red} />
          <Text style={[s.bold, { color: c.red }]}>{list ? 'Şema' : 'Liste'}</Text>
        </Pressable>
      </View>
      <Text style={s.hint}>
        İşlem gören parçaya dokunup durumunu seçin. İşaretlenmeyen parçalar orijinal kabul edilir.
      </Text>
      {list ? (
        (Object.keys(panels) as Panel[]).map((key) => (
          <Pressable
            key={key}
            style={[s.between, s.line, { minHeight: 44 }]}
            onPress={() => setPanel(key)}
          >
            <Text style={s.bold}>{panels[key]}</Text>
            <Text style={s.hint}>{conditions[car.body_condition[key] || 'original']}</Text>
            <ChevronRight size={17} color={c.ink} />
          </Pressable>
        ))
      ) : (
        <BodyMap parts={car.body_condition} edit={setPanel} />
      )}
      {panel && (
        <Sheet title={panels[panel]} close={() => setPanel(undefined)}>
          {(Object.keys(conditions) as Condition[]).map((key) => (
            <Pressable key={key} style={[s.row, s.line, { minHeight: 56 }]} onPress={() => apply(key)}>
              <View style={{ width: 18, height: 18, borderRadius: 5, backgroundColor: colors[key] }} />
              <Text style={[s.bold, s.grow]}>{conditions[key]}</Text>
              {(car.body_condition[panel] || 'original') === key && <Check color={c.green} />}
            </Pressable>
          ))}
        </Sheet>
      )}
    </>
  )
}

type Props = {
  step: number
  go: (i: number) => void
  car: Vehicle
  setCar: (v: Vehicle) => void
  onReport: (result: Report) => void
}
export function Analysis({ step, go, car, setCar, onReport }: Props) {
  const [field, setField] = useState<Field>()
  const [busy, setBusy] = useState(false)
  const pending = useRef<AbortController | null>(null)
  useEffect(
    () => () => {
      pending.current?.abort()
    },
    [step],
  )
  const [error, setError] = useState('')
  function update(v: Partial<Vehicle>) {
    setCar({ ...car, ...v })
    setError('')
  }
  async function next() {
    const message = validation(car, step)
    setError(message)
    if (message) return
    if (step < 2) {
      go(step + 1)
      return
    }
    const controller = new AbortController()
    pending.current = controller
    setBusy(true)
    try {
      const data = await request<Report>(
        'reference-analysis',
        { target: target(car) },
        controller.signal,
      )
      if (!controller.signal.aborted) onReport({ ...data, input: car })
    } catch (e) {
      if (!controller.signal.aborted) setError((e as Error).message)
    } finally {
      pending.current = null
      setBusy(false)
    }
  }
  function select(key: Field, placeholder?: string) {
    const disabled =
      key === 'model'
        ? !car.brand
        : key === 'variant'
          ? !car.model
          : key === 'package' || key === 'year'
            ? !car.variant
            : false
    return (
      <FieldButton
        key={key}
        label={labels[key]}
        value={car[key]}
        placeholder={placeholder}
        disabled={disabled}
        icon={icons[key]}
        onPress={() => setField(key)}
      />
    )
  }
  return (
    <>
      {step === 0 ? (
        <Hero />
      ) : (
        <View>
          <Text style={s.title}>
            {car.brand} {car.model}
          </Text>
          <Text style={s.body}>
            {[car.year, car.variant, car.package].filter(Boolean).join('  ·  ')}
          </Text>
        </View>
      )}
      <Steps step={step} />
      <View style={[s.card, { gap: 12 }]} pointerEvents={busy ? 'none' : 'auto'}>
        <View style={s.between}>
          <Text style={[s.h2, s.grow]}>
            {['Araç bilgileri', 'İlan bilgileri', 'Hasar geçmişi'][step]}
          </Text>
          {step === 0 && (
            <Pressable
              accessibilityRole="button"
              hitSlop={10}
              style={[s.row, { gap: 5 }]}
              onPress={() => update(car.brand ? empty : example)}
            >
              {!car.brand && <Sparkles color={c.red} size={15} />}
              <Text style={[s.bold, { fontSize: 13, color: c.red }]}>
                {car.brand ? 'Temizle' : 'Örnek doldur'}
              </Text>
            </Pressable>
          )}
        </View>
        {step === 0 && (
          <>
            {select('brand', 'Marka seçin')}
            {select('model', 'Seri seçin')}
            {select('variant')}
            {select('package', 'Paket (isteğe bağlı)')}
            {select('year')}
            {!!car.model && (
              <Text style={s.hint}>
                Katalogda tüm kayıtlı seçenekler görünür. Değerleme için en az 3 benzer ilan gerekir.
              </Text>
            )}
          </>
        )}
        {step === 1 && (
          <>
            <Input
              label="Kilometre"
              icon={Gauge}
              value={car.km}
              onChange={(km) => update({ km })}
              unit="km"
              placeholder="45.000"
            />
            <Input
              label="İlan fiyatı"
              icon={Tags}
              value={car.price}
              onChange={(price) => update({ price })}
              unit="TL"
              placeholder="3.200.000"
            />
            <Text style={s.eyebrow}>İSTEĞE BAĞLI</Text>
            {select('fuel_type')}
            {select('transmission')}
            <Input
              label="Şehir"
              icon={MapPin}
              numeric={false}
              value={car.city}
              onChange={(city) => update({ city })}
              placeholder="İstanbul"
            />
          </>
        )}
        {step === 2 && <Damage car={car} update={update} />}
        {!!error && <Notice error={error} />}
        <View style={[s.row, { marginTop: 4 }]}>
          {step > 0 && (
            <Pressable
              accessibilityLabel="Geri"
              style={s.iconButton}
              onPress={() => {
                setError('')
                go(step - 1)
              }}
            >
              <ArrowLeft color={c.ink} />
            </Pressable>
          )}
          <View style={s.grow}>
            <Button
              busy={busy}
              label={step === 2 ? 'Fiyatı analiz et' : 'Devam et'}
              icon={ArrowRight}
              onPress={next}
            />
          </View>
        </View>
      </View>
      {field && (
        <CatalogSheet
          car={car}
          field={field}
          choose={(value) => {
            update(selectField(car, field, value))
            setField(undefined)
          }}
          close={() => setField(undefined)}
        />
      )}
    </>
  )
}
