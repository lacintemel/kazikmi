import React from 'react'
import { Text, View } from 'react-native'
import Svg, { Circle, Ellipse, G, Path, Rect, Defs, LinearGradient, Stop } from 'react-native-svg'
import { c, serif } from './ui'

// Monochrome marks for the initial market board. Other brands use a monogram.
function emblem(brand: string) {
  switch (brand.toLowerCase()) {
    case 'renault':
      return <Path d="M20 2L31 20L20 38L9 20ZM17 7L25 20L17 33M23 7L15 20L23 33" />
    case 'volkswagen':
      return (
        <>
          <Circle cx={20} cy={20} r={17} />
          <Path strokeWidth={3} d="M12 5L20 19L28 5M5 13L14 32L20 21L26 32L35 13" />
        </>
      )
    case 'opel':
      return (
        <>
          <Circle cx={20} cy={20} r={14} />
          <Path fill={c.ink} stroke="none" d="M0 17H25L22 20L40 21L15 24L18 21Z" />
        </>
      )
    case 'citroën':
    case 'citroen':
      return <Path strokeWidth={4} d="M5 20L20 10L35 20M5 30L20 20L35 30" />
    case 'hyundai':
      return (
        <>
          <Ellipse cx={20} cy={20} rx={18} ry={10} />
          <Path
            fill={c.ink}
            stroke="none"
            d="M7 27Q15 12 14 11L19 11Q12 25 27 13L31 12L24 29H19Q27 13 7 27"
          />
        </>
      )
    case 'toyota':
      return (
        <>
          <Ellipse cx={20} cy={20} rx={18} ry={12} />
          <Ellipse cx={20} cy={20} rx={5.5} ry={12} />
          <Ellipse cx={20} cy={14} rx={14} ry={6} />
        </>
      )
    case 'mercedes-benz':
    case 'mercedes':
      return (
        <>
          <Circle cx={20} cy={20} r={17} />
          <Path d="M20 4V20L6 28L20 20L34 28" />
        </>
      )
    case 'bmw':
      return (
        <>
          <Circle cx={20} cy={20} r={17} />
          <Circle cx={20} cy={20} r={12} />
          <Path fill={c.ink} d="M20 20H8A12 12 0 0 1 20 8ZM20 20H32A12 12 0 0 1 20 32Z" />
        </>
      )
    case 'audi':
      return (
        <>
          {[8, 16, 24, 32].map((x) => (
            <Circle key={x} r={6.5} cx={x} cy={20} />
          ))}
        </>
      )
    case 'honda':
      return (
        <>
          <Path d="M5 10Q20 7 35 10L33 31Q20 34 7 31Z" />
          <Path d="M12 10L14 30M28 10L26 30M14 21H26" strokeWidth={3.5} />
        </>
      )
  }
}

export function Badge({ brand }: { brand: string }) {
  const mark = emblem(brand)
  const wordmark = ['fiat', 'ford', 'kia'].includes(brand.toLowerCase())
  return (
    <View
      style={{
        width: 40,
        height: 40,
        borderRadius: 13,
        alignItems: 'center',
        justifyContent: 'center',
        backgroundColor: '#f2f2ee',
      }}
    >
      {mark ? (
        <Svg width={30} height={30} viewBox="0 0 40 40">
          <G fill="none" stroke={c.ink} strokeWidth={2.2} strokeLinejoin="round">
            {mark}
          </G>
        </Svg>
      ) : (
        <Text
          style={{
            fontFamily: brand === 'Ford' ? serif : undefined,
            color: c.ink,
            fontSize: wordmark ? 14 : 15,
            fontWeight: '900',
            letterSpacing: -0.8,
            fontStyle: brand === 'Ford' ? 'italic' : 'normal',
          }}
        >
          {wordmark ? brand : brand.slice(0, 2).toUpperCase()}
        </Text>
      )}
    </View>
  )
}

export function Scope() {
  return (
    <Svg viewBox="0 0 180 180" width={188} height={188}>
      <G stroke="#f5fafa" strokeOpacity={0.16} fill="none" strokeWidth={0.8}>
        {[20, 40, 60, 80].map((r) => (
          <Circle key={r} r={r} cx={90} cy={90} />
        ))}
        <Path d="M0 90H180M90 0V180M32 32L148 148M32 148L148 32" />
      </G>
      {Array.from({ length: 24 }, (_, i) => (
        <Path
          key={i}
          d="M90 5V12"
          stroke="#96b1bb"
          opacity={0.36}
          transform={'rotate(' + 15 * i + ' 90 90)'}
        />
      ))}
      {Array.from({ length: 18 }, (_, i) => (
        <Path
          key={i}
          d="M90 90V10L98 10Z"
          fill="#ff764b"
          opacity={0.018 * i}
          transform={'rotate(' + (i * 5 - 29) + ' 90 90)'}
        />
      ))}
      <Path d="M90 90L157 47" stroke="#ff865d" strokeWidth={1.6} />
      {[
        [90, 90],
        [132, 63],
        [66, 49],
        [54, 106],
        [116, 126],
      ].map(([x, y], i) => (
        <G key={x}>
          <Circle cx={x} cy={y} r={8} fill="#ff8761" opacity={i === 1 ? 0.28 : 0.12} />
          <Circle cx={x} cy={y} r={i === 1 ? 4 : 2.6} fill={i === 1 ? '#fff6de' : '#ff8053'} />
        </G>
      ))}
    </Svg>
  )
}

// Stylized body types, not model photos.
const paints = [
  ['#e5eef1', '#7a94aa', '#304353'],
  ['#ffe0bf', '#e97645', '#912e1d'],
  ['#e8f8f2', '#53908b', '#224246'],
  ['#fdfdfa', '#c1c4c3', '#5c6771'],
  ['#f1d4cd', '#c64b40', '#61232b'],
  ['#d8eaff', '#547fba', '#233b61'],
]
export function VehicleArt({ body, paint = 0 }: { body: string; paint?: number }) {
  const id = 'coat' + React.useId().replace(/[^a-zA-Z0-9]/g, '')
  const tall = ['SUV', 'MPV', 'Pick-up', 'Station wagon'].includes(body)
  const short = body.startsWith('Hatch')
  const coupe = ['Cabrio', 'Coupe', 'Roadster'].includes(body)
  const [shine, base, shade] = paints[paint % paints.length]
  const back = short ? 239 : 270
  const wheel = back - 48
  const roof = tall ? 11 : coupe ? 32 : 22
  const tail = tall ? back - 19 : short ? back - 26 : back - 54
  const belt = tall ? 52 : 60
  const r = tall ? 25 : 22
  return (
    <Svg viewBox={'0 0 ' + (back + 12) + ' 130'} width="100%" height="100%">
      <Defs>
        <LinearGradient id={id} x1="0%" y1="0%" x2="0%" y2="100%">
          <Stop offset="0" stopColor={shine} />
          <Stop offset=".14" stopColor={base} />
          <Stop offset=".46" stopColor={shine} />
          <Stop offset=".52" stopColor={base} />
          <Stop offset=".88" stopColor={shade} />
          <Stop offset=".94" stopColor={base} />
          <Stop offset="1" stopColor={shade} />
        </LinearGradient>
      </Defs>
      <Ellipse cx={back / 2 + 6} cy={117} rx={back / 2 - 8} ry={6} fill="#1e2938" opacity={0.15} />
      <Path
        d={`M10 82 Q14 ${belt + 5} 74 ${belt} L112 ${roof + 7} Q124 ${roof - 1} 157 ${roof} H${tail - 32} Q${tail - 11} ${roof} ${tail} ${roof + 8} L${back - 13} 53 L${back} 60 V79 L${back + 4} 86 L${back} 100 L${back - 24} 105 H24 L7 101Z`}
        fill={'url(#' + id + ')'}
        stroke={shade}
        strokeWidth={2}
      />
      <Path
        d={`M82 ${belt}L117 ${roof + 9} Q127 ${roof + 3} 154 ${roof + 4} H${tail - 30} Q${tail - 12} ${roof + 4} ${tail} ${roof + 16} L${back - 35} 51Z`}
        fill="#17232c"
      />
      <Path
        d={`M95 ${belt - 4}L122 ${roof + 11}Q130 ${roof + 7} 150 ${roof + 7}L143 ${belt - 7}ZM157 ${roof + 7}H${tail - 26}L${tail - 10} 49L154 ${belt - 7}Z`}
        fill="#526370"
      />
      <Path
        d={`M99 ${belt - 5} L124 ${roof + 11}L138 ${roof + 9} L116 ${belt - 7}Z`}
        fill="#aebfc7"
        opacity={0.48}
      />
      <Path
        d={`M13 82L${back - 4} 62 M88 97L${wheel - 29} 90 M92 ${belt + 2}L90 82L95 97H${wheel - 34}L${wheel - 18} 60 M149 ${belt}L146 95`}
        stroke={shade}
        strokeWidth={1.2}
        opacity={0.75}
        fill="none"
      />
      <Path d={`M22 76L47 71L39 80L16 84Z`} fill="#fcf3d6" stroke={shade} />
      <Path d={`M${back} 63l-27 1 10 9 17 -1Z`} fill="#b53224" />
      <Path
        d={`M10 90H29L25 98H9ZM96 ${belt}l6 -8h9l-1 8Z M131 66H141 M${wheel - 40} 64h9 M16 103H${back - 13}`}
        stroke="#273139"
        strokeWidth={3}
        strokeLinecap="round"
        fill="#26323b"
      />
      {[59, wheel].map((x) => (
        <G key={x} transform={'translate(' + x + ' 96)'}>
          <Circle r={r + 3} fill="#182128" />
          <Circle r={r} stroke="#495054" strokeWidth={1.3} fill="#23292f" />
          <Circle r={r * 0.69} fill="#35404a" stroke="#e9eced" strokeWidth={3} />
          {[0, 60, 120, 180, 240, 300].map((a) => (
            <Path
              key={a}
              d="M-2 0L-5 -14L2 -14L1 -6L3 0Z"
              transform={'rotate(' + a + ')'}
              fill="#cbd0d3"
            />
          ))}
          <Circle r={4} stroke="#e3e7ea" strokeWidth={1.5} fill="#39444d" />
        </G>
      ))}
    </Svg>
  )
}
