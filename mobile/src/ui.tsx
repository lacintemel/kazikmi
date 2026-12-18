import React, { ReactNode, useState } from 'react'
import {
  ActivityIndicator,
  FlatList,
  KeyboardAvoidingView,
  Modal,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native'
import { SafeAreaView } from 'react-native-safe-area-context'
import { Check, ChevronDown, LucideIcon, Search, X } from 'lucide-react-native'
import { normalize, number } from './model'

export const c = {
  ink: '#192630',
  muted: '#646c70',
  paper: '#f5f5f1',
  card: '#ffffff',
  line: '#d8d4cb',
  orange: '#e95432',
  red: '#b53519',
  green: '#146a51',
  soft: '#f6f3eb',
}
export const serif = Platform.select({ ios: 'Georgia', web: 'Georgia, serif', default: 'serif' })
export const mono = Platform.select({ ios: 'Menlo', default: 'monospace' })
export const s = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  between: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  stack: { gap: 15 },
  grow: { flex: 1 },
  title: { fontFamily: serif, fontWeight: 'bold', fontSize: 31, letterSpacing: -1, color: c.ink },
  h2: { fontSize: 19, fontWeight: '800', letterSpacing: -0.4, color: c.ink },
  bold: { fontSize: 15, fontWeight: '700', color: c.ink },
  body: { fontSize: 15, lineHeight: 22, color: c.ink },
  hint: { fontSize: 13, lineHeight: 19, color: c.muted },
  eyebrow: { fontFamily: mono, fontSize: 11, letterSpacing: 1, fontWeight: '700', color: c.red },
  card: {
    backgroundColor: c.card,
    borderRadius: 18,
    borderColor: '#e6e7e3',
    borderWidth: 1,
    padding: 17,
    gap: 14,
    boxShadow: '0px 3px 12px rgba(24,36,48,0.035)',
  },
  line: { borderTopWidth: 1, borderColor: c.line },
  button: {
    minHeight: 52,
    justifyContent: 'center',
    alignItems: 'center',
    flexDirection: 'row',
    gap: 10,
    paddingHorizontal: 14,
    borderRadius: 13,
    backgroundColor: c.ink,
  },
  input: {
    backgroundColor: '#fff',
    borderRadius: 12,
    borderColor: '#dee0de',
    borderWidth: 1,
    minHeight: 51,
    paddingHorizontal: 13,
    flexDirection: 'row',
    gap: 11,
    alignItems: 'center',
  },
  textInput: {
    flex: 1,
    fontSize: 16,
    color: c.ink,
    minHeight: 48,
    paddingVertical: 9,
    paddingHorizontal: 0,
  },
  iconButton: { minWidth: 44, minHeight: 44, justifyContent: 'center', alignItems: 'center' },
  alert: { padding: 13, borderRadius: 7, gap: 8, backgroundColor: '#ffebe4' },
})
type Action = {
  onPress: () => void
  label: string
  icon?: LucideIcon
  secondary?: boolean
  busy?: boolean
  disabled?: boolean
}
export function Button({ onPress, label, icon: Icon, secondary, busy, disabled }: Action) {
  const color = secondary ? c.ink : c.card
  return (
    <Pressable
      accessibilityRole="button"
      disabled={disabled || busy}
      onPress={onPress}
      style={({ pressed }) => [
        s.button,
        secondary && { backgroundColor: c.soft, borderWidth: 1, borderColor: c.line },
        { opacity: pressed || disabled ? 0.6 : 1 },
      ]}
    >
      {busy ? (
        <ActivityIndicator color={color} />
      ) : (
        <>
          <Text style={[s.bold, { color, fontSize: 16, flexShrink: 1 }]}>{label}</Text>
          {Icon && <Icon size={21} color={secondary ? c.ink : '#ff8464'} />}
        </>
      )}
    </Pressable>
  )
}
export function Notice({ error, retry }: { error?: string; retry?: () => void }) {
  return error ? (
    <View style={s.alert}>
      <Text accessibilityRole="alert" style={[s.body, { color: c.red }]}>
        {error}
      </Text>
      {retry && <Button label="Tekrar dene" secondary onPress={retry} />}
    </View>
  ) : (
    <ActivityIndicator style={{ margin: 26 }} color={c.orange} />
  )
}
export function Input({
  label,
  value,
  onChange,
  placeholder,
  unit,
  numeric = true,
  year = false,
  icon: Icon,
}: {
  label: string
  value: string
  onChange: (v: string) => void
  placeholder: string
  unit?: string
  numeric?: boolean
  year?: boolean
  icon?: LucideIcon
}) {
  return (
    <View style={{ gap: 7 }}>
      <Text style={s.bold}>{label}</Text>
      <View style={s.input}>
        {Icon && <Icon size={19} color={c.muted} />}
        <TextInput
          accessibilityLabel={label}
          value={numeric && !year ? number(value) : value}
          style={s.textInput}
          placeholder={placeholder}
          placeholderTextColor={c.muted}
          keyboardType={numeric ? 'number-pad' : 'default'}
          maxLength={numeric ? 13 : 100}
          onChangeText={(v) =>
            onChange(
              numeric
                ? v
                    .replace(/[^0-9]/g, '')
                    .replace(/^0+(?=\d)/, '')
                    .slice(0, 10)
                : v,
            )
          }
        />
        {unit && <Text style={s.bold}>{unit}</Text>}
      </View>
    </View>
  )
}
export function FieldButton({
  label,
  value,
  placeholder,
  disabled,
  onPress,
  icon: Icon,
}: {
  label: string
  value: string
  placeholder?: string
  disabled?: boolean
  onPress: () => void
  icon?: LucideIcon
}) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label + (value ? ', ' + value : '')}
      disabled={disabled}
      onPress={onPress}
      style={({ pressed }) => [
        s.input,
        { backgroundColor: disabled ? c.soft : pressed ? '#ffede6' : '#fff' },
      ]}
    >
      {Icon && <Icon color={disabled ? '#8a8e8d' : c.ink} size={19} />}
      <View style={s.grow}>
        {!!value && <Text style={[s.hint, { fontSize: 11, lineHeight: 15 }]}>{label}</Text>}
        <Text
          style={{ fontSize: 16, fontWeight: value ? '700' : '500', color: value ? c.ink : c.muted }}
        >
          {value || placeholder || label}
        </Text>
      </View>
      <ChevronDown color={disabled ? '#93958f' : c.ink} size={18} />
    </Pressable>
  )
}
export function Sheet({
  title,
  close,
  children,
}: {
  title: string
  close: () => void
  children: ReactNode
}) {
  return (
    <Modal transparent animationType="slide" onRequestClose={close} statusBarTranslucent>
      <KeyboardAvoidingView
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        style={{ flex: 1, justifyContent: 'flex-end', backgroundColor: '#111b2366' }}
      >
        <Pressable onPress={close} accessibilityLabel="Kapat" style={StyleSheet.absoluteFill} />
        <SafeAreaView
          edges={['bottom']}
          style={{
            backgroundColor: c.card,
            maxHeight: '86%',
            borderTopLeftRadius: 21,
            borderTopRightRadius: 21,
            paddingHorizontal: 20,
            paddingTop: 12,
            width: '100%',
            maxWidth: 610,
            alignSelf: 'center',
          }}
        >
          <View style={[s.between, { marginBottom: 12 }]}>
            <Text style={[s.h2, s.grow]}>{title}</Text>
            <Pressable style={s.iconButton} accessibilityLabel="Kapat" onPress={close}>
              <X color={c.ink} />
            </Pressable>
          </View>
          {children}
          <View style={{ height: 16 }} />
        </SafeAreaView>
      </KeyboardAvoidingView>
    </Modal>
  )
}
export function Picker({
  title,
  items,
  value,
  optional,
  choose,
  close,
  error,
  retry,
}: {
  title: string
  items?: string[]
  value: string
  optional?: boolean
  choose: (v: string) => void
  close: () => void
  error?: string
  retry?: () => void
}) {
  const [search, setSearch] = useState('')
  const filtered = items?.filter((item) => normalize(item).includes(normalize(search))) || []
  return (
    <Sheet title={title} close={close}>
      {!items ? (
        <Notice error={error} retry={retry} />
      ) : (
        <>
          {items.length > 6 && (
            <View style={[s.input, { marginBottom: 8 }]}>
              <Search color={c.muted} size={20} />
              <TextInput
                style={s.textInput}
                placeholder="Listede ara"
                accessibilityLabel="Listede ara"
                placeholderTextColor={c.muted}
                value={search}
                onChangeText={setSearch}
              />
            </View>
          )}
          <FlatList
            keyboardShouldPersistTaps="handled"
            data={optional && !search ? ['', ...filtered] : filtered}
            keyExtractor={(item) => item}
            ListEmptyComponent={<Text style={[s.body, { padding: 18 }]}>Eşleşen seçenek yok.</Text>}
            renderItem={({ item }) => (
              <Pressable
                accessibilityRole="button"
                style={[s.between, s.line, { minHeight: 52, paddingVertical: 9 }]}
                onPress={() => choose(item)}
              >
                <Text style={[s.body, s.grow, item === value && { color: c.red, fontWeight: '700' }]}>
                  {item || 'Belirtmek istemiyorum'}
                </Text>
                {item === value && <Check color={c.red} size={20} />}
              </Pressable>
            )}
          />
        </>
      )}
    </Sheet>
  )
}
export function Pair({ label, value }: { label: string; value: string }) {
  return (
    <View style={s.between}>
      <Text style={[s.hint, { flexShrink: 1 }]}>{label}</Text>
      <Text style={[s.bold, { flexShrink: 1, textAlign: 'right' }]}>{value}</Text>
    </View>
  )
}
