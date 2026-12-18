import React, { useState } from 'react'
import { Pressable, Text, View, ScrollView } from 'react-native'
import { Bell, Plus } from 'lucide-react-native'
import { c, s, Input, Button, Pair, Sheet } from './ui'
import { request } from './api'
import { dateLabel, money, number, Owned, percent, Report, target, AlertRule, Quote } from './model'
import { styles as u, titleOf } from './Prices'

export function AddCar({
  report,
  close,
  add,
}: {
  report: Report
  close: () => void
  add: (car: Owned) => void
}) {
  const [amount, setAmount] = useState(String(report.listing.price))
  const [date, setDate] = useState('')
  const [error, setError] = useState('')
  function submit() {
    const parts = date.split('.').reverse().join('-')
    if (!report.input) return
    if (!+amount || +amount > 100000000) return setError('Geçerli bir alış fiyatı girin.')
    if (
      date &&
      (!/^\d{4}-\d{2}-\d{2}$/.test(parts) ||
        !Number.isFinite(Date.parse(parts)) ||
        new Date(parts).toISOString().slice(0, 10) !== parts ||
        Date.parse(parts) > Date.now())
    )
      return setError('Geçerli bir alış tarihi girin veya boş bırakın.')
    add({
      id: report.listing.external_id,
      vehicle: report.input,
      paid: +amount,
      purchased: parts,
      value: report.valuation.predicted_price,
      date: report.analyzed_at,
    })
  }
  return (
    <Sheet title="Garaja ekle" close={close}>
      <ScrollView contentContainerStyle={s.stack}>
        <Text style={s.bold}>{report.listing.raw_title}</Text>
        <Input
          label="Alış fiyatım"
          unit="TL"
          placeholder="1.200.000"
          value={amount}
          onChange={setAmount}
        />
        <Input
          numeric={false}
          label="Alış tarihi (isteğe bağlı)"
          placeholder="GG.AA.YYYY"
          value={date}
          onChange={setDate}
        />
        {!!error && <Text style={{ color: c.red }}>{error}</Text>}
        <Button label="Aracı kaydet" onPress={submit} />
      </ScrollView>
    </Sheet>
  )
}
export function Garage({
  cars,
  start,
  update,
}: {
  cars: Owned[]
  start: () => void
  update: (id: string, value?: Owned) => void
}) {
  const [editing, setEditing] = useState<Owned>()
  const [km, setKm] = useState('')
  const [busy, setBusy] = useState(false)
  const [confirm, ask] = useState(false)
  const [error, setError] = useState('')
  function close() {
    if (!busy) {
      setEditing(undefined)
      ask(false)
      setError('')
    }
  }
  async function refresh() {
    if (!editing || busy) return
    if (!km || +km > 2000000) return setError('Geçerli bir kilometre girin.')
    setBusy(true)
    setError('')
    const vehicle = { ...editing.vehicle, km }
    try {
      const result = await request<Report>('reference-analysis', { target: target(vehicle) })
      update(editing.id, {
        ...editing,
        vehicle,
        value: result.valuation.predicted_price,
        date: result.analyzed_at,
      })
      setEditing(undefined)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <View style={s.between}>
        <Text style={u.title}>Garajım</Text>
        <Pressable style={u.pill} onPress={start}>
          <Plus size={17} color={c.ink} />
          <Text style={s.bold}>Araç ekle</Text>
        </Pressable>
      </View>
      {!cars.length && (
        <Text style={s.hint}>
          Aracınızın bilgilerini Analiz’de girin. Sonuçtan garaja ekleyip alış fiyatına göre değerini
          takip edin.
        </Text>
      )}
      {cars.map((car) => (
        <View key={car.id} style={u.dark}>
          <Text style={[u.heading, { color: 'white' }]}>
            {car.vehicle.brand} {car.vehicle.model} · {car.vehicle.year}
          </Text>
          <Text style={u.light}>
            {car.vehicle.variant} · {number(car.vehicle.km)} km · Tahmin {dateLabel(car.date)}
          </Text>
          <Text style={[u.title, { color: 'white' }]}>{money(car.value)}</Text>
          <Text style={[s.bold, { color: car.value >= car.paid ? '#87e9c4' : '#ffa58d' }]}>
            {money(car.value - car.paid)} · {percent((car.value / car.paid - 1) * 100)}
          </Text>
          <Text style={u.light}>
            Alış {money(car.paid)} {car.purchased && ' · ' + dateLabel(car.purchased)}
          </Text>
          <Button
            secondary
            label="Kilometre ve değeri güncelle"
            onPress={() => {
              setEditing(car)
              setKm(car.vehicle.km)
            }}
          />
        </View>
      ))}
      {editing && (
        <Sheet title={confirm ? 'Araç garajdan kaldırılsın mı?' : 'Güncel değer'} close={close}>
          <View style={s.stack}>
            {confirm ? (
              <>
                <Button
                  label="Evet, kaldır"
                  onPress={() => {
                    update(editing.id)
                    close()
                  }}
                />
                <Button secondary label="Vazgeç" onPress={() => ask(false)} />
              </>
            ) : (
              <>
                <Input label="Güncel kilometre" placeholder="50.000" value={km} onChange={setKm} />
                {!!error && <Text style={{ color: c.red }}>{error}</Text>}
                <Button busy={busy} label="Değeri yenile" onPress={refresh} />
                {!busy && <Button secondary label="Garajdan kaldır" onPress={() => ask(true)} />}
              </>
            )}
          </View>
        </Sheet>
      )}
    </>
  )
}
export function PriceAlert({
  item,
  rule,
  change,
}: {
  item: Quote
  rule?: AlertRule
  change: (r?: AlertRule) => void
}) {
  const [open, setOpen] = useState(false)
  const [limit, setLimit] = useState('')
  const [above, setAbove] = useState(false)
  const valid = +limit > 0 && +limit <= 100000000
  return (
    <>
      <Pressable
        style={[s.row, { paddingVertical: 10 }]}
        onPress={() => {
          setOpen(true)
          setLimit(String(rule?.limit ?? item.current_price))
          setAbove(rule?.above ?? false)
        }}
      >
        <Bell size={16} color={rule?.triggered ? c.green : c.red} />
        <Text style={[s.bold, { fontSize: 13 }]}>
          {rule
            ? (rule.triggered ? 'Hedefe ulaştı · ' : '') +
              money(rule.limit) +
              (rule.above ? ' ve üstü' : ' ve altı')
            : 'Fiyat alarmı kur'}
        </Text>
      </Pressable>
      {open && (
        <Sheet title="Fiyat alarmı" close={() => setOpen(false)}>
          <View style={s.stack}>
            <Pair label={titleOf(item)} value={money(item.current_price)} />
            <Input
              label="Hedef fiyat"
              value={limit}
              unit="TL"
              placeholder="1.400.000"
              onChange={setLimit}
            />
            <View style={s.row}>
              {[false, true].map((v) => (
                <Pressable
                  key={String(v)}
                  style={[u.pill, s.grow, { backgroundColor: above === v ? c.ink : c.paper }]}
                  onPress={() => setAbove(v)}
                >
                  <Text style={[s.bold, { color: above === v ? 'white' : c.ink }]}>
                    {v ? 'Ve üstü' : 'Ve altı'}
                  </Text>
                </Pressable>
              ))}
            </View>
            <Text style={s.hint}>
              Filtresiz model medyanı uygulama açıldığında ve açıkken 5 dakikada bir kontrol edilir.
              Üçten az ilan varsa veya son gözlem 60 günü aştıysa alarm bekler. Uyarılar uygulama içinde
              görünür.
            </Text>
            {valid ? (
              <Button
                label="Alarmı kaydet"
                onPress={() => {
                  if (rule?.above !== above || rule.limit !== +limit)
                    change({ symbol: item.symbol, above, limit: +limit, triggered: false })
                  setOpen(false)
                }}
              />
            ) : (
              <Text style={s.hint}>Geçerli bir hedef girin.</Text>
            )}
            {rule && (
              <Button
                secondary
                label="Alarmı kaldır"
                onPress={() => {
                  change()
                  setOpen(false)
                }}
              />
            )}
          </View>
        </Sheet>
      )}
    </>
  )
}
