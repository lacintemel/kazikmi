import React, { useEffect, useRef, useState } from 'react'
import {
  AppState,
  BackHandler,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  Text,
  View,
} from 'react-native'
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context'
import { StatusBar } from 'expo-status-bar'
import AsyncStorage from '@react-native-async-storage/async-storage'
import {
  Warehouse,
  House,
  Bell,
  CarFront,
  ChartNoAxesCombined,
  CircleHelp,
  Radar as RadarIcon,
} from 'lucide-react-native'
import { Home } from './src/Home'
import { Garage } from './src/Garage'
import { request } from './src/api'
import { Inbox } from './src/Inbox'
import { checkTargets, AlertRule, Owned, money, PriceEvent, SavedSearch } from './src/model'
import { Analysis } from './src/Analysis'
import { Market } from './src/Market'
import { Radar } from './src/Radar'
import { empty, Quote, Report, initialRadar } from './src/model'
import { Result, Saved } from './src/Reports'
import { Button, c, Notice, s, Sheet } from './src/ui'

const tabs = ['Analiz', 'Piyasa', 'Radar', 'Garaj', 'Ana sayfa'] as const
const icons = [CarFront, ChartNoAxesCombined, RadarIcon, Warehouse, House]
const storageKey = 'kazikmi.mobile.v1'
type Library = {
  watch: Quote[]
  reports: Report[]
  owned: Owned[]
  rules: AlertRule[]
  events: PriceEvent[]
  searches: SavedSearch[]
}

function Mobile() {
  const [tab, setTab] = useState(4)
  const [banner, message] = useState('')
  const [status, setStatus] = useState('')
  const [inbox, openInbox] = useState(false)
  const latest = useRef<Library | undefined>(undefined)
  const [step, setStep] = useState(0)
  const [car, setCar] = useState(empty)
  const [radar, setRadar] = useState(initialRadar)
  const [report, setReport] = useState<Report>()
  const [info, setInfo] = useState(false)
  const [library, setLibrary] = useState<Library>()
  const [error, setError] = useState('')
  const scroll = useRef<React.ComponentRef<typeof ScrollView>>(null)
  const writes = useRef(Promise.resolve())
  function read() {
    setError('')
    AsyncStorage.getItem(storageKey)
      .then((raw) => {
        const data = raw ? JSON.parse(raw) : { watch: [], reports: [] }
        const records = { owned: [], rules: [], searches: [], events: [], ...data }
        for (const key of ['watch', 'reports', 'owned', 'rules', 'searches', 'events'])
          if (!Array.isArray(records[key])) throw Error()
        latest.current = records
        setLibrary(latest.current)
      })
      .catch(() => setError('Cihazdaki kayıtlar okunamadı.'))
  }
  useEffect(read, [])
  function save(patch: Partial<Library>) {
    if (!latest.current) return
    const data = { ...latest.current, ...patch }
    latest.current = data
    setLibrary(data)
    writes.current = writes.current
      .then(() => AsyncStorage.setItem(storageKey, JSON.stringify(data)))
      .catch(() => setError('Değişiklikler cihaza yazılamadı. Depolama alanını kontrol edin.'))
  }
  function back() {
    if (report) setReport(undefined)
    else if (tab === 0 && step) setStep(step - 1)
    else if (tab !== 4) setTab(4)
    else return false
    return true
  }
  useEffect(() => {
    scroll.current?.scrollTo({ y: 0, animated: false })
    const handler = BackHandler.addEventListener('hardwareBackPress', back)
    return () => handler.remove()
  }, [tab, step, report])
  const { watch = [], reports = [], owned = [], rules = [], events = [], searches = [] } = library || {}
  const unread = events.filter((e) => !e.read).length
  function showInbox() {
    message('')
    openInbox(true)
  }
  function start() {
    setCar(empty)
    setStep(0)
    setReport(undefined)
    setTab(0)
  }
  const ruleKey = JSON.stringify(rules.map((r) => [r.symbol, r.limit, r.above]))
  useEffect(() => {
    setStatus('')
    if (!rules.length) return
    let active = true,
      busy = false
    async function check() {
      if (busy || AppState.currentState === 'background') return
      busy = true
      try {
        const { results } = await request<{ results: Quote[] }>(
          'market/quotes?symbols=' + encodeURIComponent(rules.map((r) => r.symbol).join(',')),
        )
        if (!active || !latest.current) return
        const now = new Date()
        const current = latest.current
        const result = checkTargets(current.rules, current.watch, results, now.toISOString())
        setStatus(
          'Son kontrol ' +
            now.toLocaleTimeString('tr-TR') +
            (result.missing ? ' · ' + result.missing + ' hedef için güncel fiyat yok.' : ''),
        )
        if (result.changed)
          save({
            rules: result.updated,
            events: [...result.events, ...current.events].slice(0, 50),
          })
        const first = result.events[0]
        if (first)
          message(
            'Fiyat hedefi yakalandı · ' +
              first.title +
              ' · ' +
              money(first.price) +
              (result.events.length > 1 ? ' ve ' + (result.events.length - 1) + ' diğer hedef' : ''),
          )
      } catch {
        if (active) setStatus('Fiyatlar kontrol edilemedi. Bir sonraki kontrolde tekrar denenecek.')
      } finally {
        busy = false
      }
    }
    check()
    const timer = setInterval(check, 300000)
    const sub = AppState.addEventListener('change', (v) => {
      if (v === 'active') check()
    })
    return () => {
      active = false
      clearInterval(timer)
      sub.remove()
    }
  }, [ruleKey])
  function toggle(q: Quote) {
    const exists = watch.some((w) => w.symbol === q.symbol)
    if (!exists && (watch.length >= 30 || [q, ...watch].map((x) => x.symbol).join(',').length > 500)) {
      setError('Takip listesi dolu. Yeni bir araç için önce bir kaydı kaldırın.')
      return
    }
    save({
      rules: rules.filter((r) => r.symbol !== q.symbol),
      watch: exists ? watch.filter((w) => w.symbol !== q.symbol) : [q, ...watch],
    })
  }
  const saved = reports.some((r) => r.listing.external_id === report?.listing.external_id)
  function toggleReport() {
    if (!report) return
    if (!saved && reports.length >= 30) {
      setError('En fazla 30 analiz saklayabilirsiniz. Önce bir kaydı kaldırın.')
      return
    }
    save({
      watch,
      reports: saved
        ? reports.filter((r) => r.listing.external_id !== report.listing.external_id)
        : [report, ...reports],
    })
    if (saved && tab === 3) setReport(undefined)
  }
  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: c.card }}>
      <StatusBar style="dark" />
      <View style={{ backgroundColor: c.card, borderBottomWidth: 1, borderColor: '#e7e8e5' }}>
        <View
          style={[
            s.between,
            { paddingHorizontal: 20, height: 56, width: '100%', maxWidth: 590, alignSelf: 'center' },
          ]}
        >
          <View style={s.row}>
            <View
              style={{
                width: 34,
                height: 34,
                borderRadius: 10,
                backgroundColor: c.ink,
                justifyContent: 'center',
                alignItems: 'center',
              }}
            >
              <Text style={{ color: c.card, fontWeight: '900', fontSize: 23 }}>K</Text>
              <View
                style={{
                  position: 'absolute',
                  top: 4,
                  right: 4,
                  width: 6,
                  height: 6,
                  borderRadius: 6,
                  backgroundColor: c.orange,
                }}
              />
            </View>
            <Text style={[s.h2, { fontSize: 21, letterSpacing: -0.8 }]}>Kazık mı?</Text>
          </View>
          <View style={[s.row, { gap: 0 }]}>
            <Pressable
              disabled={!library}
              accessibilityRole="button"
              accessibilityLabel={'Bildirimler, ' + unread + ' okunmamış'}
              style={s.iconButton}
              onPress={showInbox}
            >
              <Bell color={c.ink} size={22} />
              {!!unread && (
                <View
                  style={{
                    position: 'absolute',
                    right: 0,
                    top: 1,
                    borderRadius: 11,
                    backgroundColor: c.red,
                    minWidth: 18,
                    height: 18,
                    alignItems: 'center',
                    justifyContent: 'center',
                  }}
                >
                  <Text style={{ color: 'white', fontSize: 11, fontWeight: '800' }}>{unread}</Text>
                </View>
              )}
            </Pressable>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Nasıl çalışır?"
              style={s.iconButton}
              onPress={() => setInfo(true)}
            >
              <CircleHelp color={c.ink} size={23} />
            </Pressable>
          </View>
        </View>
      </View>
      {!!banner && (
        <Pressable
          style={{ padding: 12, backgroundColor: '#e0f4eb' }}
          accessibilityRole="button"
          onPress={showInbox}
        >
          <Text style={s.bold}>{banner}</Text>
        </Pressable>
      )}
      <KeyboardAvoidingView
        style={{ flex: 1, backgroundColor: c.paper }}
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      >
        <ScrollView
          ref={scroll}
          keyboardShouldPersistTaps="handled"
          keyboardDismissMode="on-drag"
          contentContainerStyle={{
            width: '100%',
            maxWidth: 590,
            alignSelf: 'center',
            gap: 21,
            padding: 17,
            paddingBottom: 36,
          }}
        >
          {!library ? (
            <Notice error={error} retry={read} />
          ) : report ? (
            <Result
              report={report}
              edit={(vehicle) => {
                setCar(vehicle)
                setStep(1)
                setReport(undefined)
                setTab(0)
              }}
              owned={owned.some((o) => o.id === report.listing.external_id)}
              add={(v) => {
                save({ owned: [v, ...owned] })
                setReport(undefined)
                setTab(3)
              }}
              back={back}
              saved={saved}
              toggle={toggleReport}
              start={start}
            />
          ) : tab === 0 ? (
            <Analysis step={step} go={setStep} car={car} setCar={setCar} onReport={setReport} />
          ) : tab === 1 ? (
            <Market
              watch={watch}
              toggle={toggle}
              toRadar={(amount) => {
                setRadar({ ...initialRadar, budget: String(amount) })
                setTab(2)
              }}
            />
          ) : tab === 2 ? (
            <Radar
              searches={searches}
              changeSearches={(searches) => save({ searches })}
              watch={watch}
              toggle={toggle}
              state={radar}
              setState={setRadar}
            />
          ) : tab === 3 ? (
            <>
              <Garage
                cars={owned}
                start={start}
                update={(id, value) =>
                  save({
                    owned: (latest.current?.owned || []).flatMap((v) =>
                      v.id !== id ? [v] : value ? [value] : [],
                    ),
                  })
                }
              />
              <Saved
                rules={rules}
                onRule={(symbol, rule) =>
                  save({ rules: [...rules.filter((r) => r.symbol !== symbol), ...(rule ? [rule] : [])] })
                }
                reports={reports}
                watch={watch}
                toggle={toggle}
                show={setReport}
              />
            </>
          ) : (
            <Home
              showReport={setReport}
              owned={owned}
              reports={reports}
              watch={watch}
              toggle={toggle}
              go={setTab}
            />
          )}
        </ScrollView>
      </KeyboardAvoidingView>
      <View style={{ borderTopWidth: 1, borderColor: '#e3e5e3' }}>
        <View style={{ flexDirection: 'row', maxWidth: 590, alignSelf: 'center', width: '100%' }}>
          {[4, 0, 1, 2, 3].map((i) => {
            const label = tabs[i]
            const Icon = icons[i],
              active = i === tab
            return (
              <Pressable
                accessibilityRole="tab"
                accessibilityState={{ selected: active }}
                key={label}
                style={({ pressed }) => ({
                  flex: 1,
                  alignItems: 'center',
                  gap: 4,
                  minHeight: 65,
                  paddingBottom: 7,
                  opacity: pressed ? 0.6 : 1,
                })}
                onPress={() => {
                  setTab(i)
                  setReport(undefined)
                  scroll.current?.scrollTo({ y: 0 })
                }}
              >
                <View
                  style={{
                    height: 3,
                    width: 32,
                    borderRadius: 4,
                    backgroundColor: active ? c.orange : 'transparent',
                    marginBottom: 4,
                  }}
                />
                <Icon size={22} color={active ? c.red : c.muted} strokeWidth={active ? 2.5 : 1.9} />
                <Text
                  style={{
                    fontSize: 12,
                    fontWeight: active ? '800' : '500',
                    color: active ? c.red : c.muted,
                  }}
                >
                  {label}
                </Text>
              </Pressable>
            )
          })}
        </View>
      </View>
      {inbox && (
        <Inbox
          events={events}
          count={rules.length}
          status={status}
          change={(events) => save({ events })}
          close={() => openInbox(false)}
          garage={() => {
            openInbox(false)
            setReport(undefined)
            setTab(3)
            scroll.current?.scrollTo({ y: 0 })
          }}
        />
      )}
      {info && (
        <Sheet title="Nasıl çalışır?" close={() => setInfo(false)}>
          <ScrollView>
            <View style={s.stack}>
              <Text style={s.body}>
                Katalogdan aracı seçin. Kilometreyi, ilan fiyatını ve hasar bilgilerini girin. Benzer
                araçların fiyatlarından hesaplanan aralığı ilanla karşılaştırın.
              </Text>
              <Text style={s.body}>
                Kazık mı? sunucudaki referans verilerini kullanır. Fiyatlar tahminidir. Bir aracı satın
                almadan önce kayıtlarını ve ekspertiz raporunu kontrol edin.
              </Text>
              <Text style={s.hint}>
                Analiz için araç bilgileri sunucuya gönderilir. Kayıtlar ve takip listeniz bu cihazda
                tutulur. Yeni sorgular bağlantı gerektirir.
              </Text>
              <Button label="Anladım" onPress={() => setInfo(false)} />
            </View>
          </ScrollView>
        </Sheet>
      )}
      {!!library && !!error && (
        <Sheet title="Kayıtlar" close={() => setError('')}>
          <Text style={s.body}>{error}</Text>
        </Sheet>
      )}
    </SafeAreaView>
  )
}
export default function App() {
  return (
    <SafeAreaProvider>
      <Mobile />
    </SafeAreaProvider>
  )
}
