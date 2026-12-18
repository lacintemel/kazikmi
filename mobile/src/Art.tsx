import React from 'react'
import { View, Text, Pressable } from 'react-native'
import Svg, { Path, Circle, G, Ellipse, Rect } from 'react-native-svg'
import { c, s } from './ui'
import { Panel, Vehicle, conditions, panels } from './model'

export function Coupe() {
  return (
    <Svg width="100%" height="100%" viewBox="0 0 335 178">
      <Circle cx={212} cy={88} r={84} fill={c.orange} />
      {[62, 72, 83, 95, 108, 122].map((y, i) => (
        <Rect key={y} x={80} y={y} width={230} height={i + 1} fill={c.paper} />
      ))}
      <Path
        d="M8 145H330 M48 155H317 M2 163H216 M244 163H285 M29 171H129"
        stroke="#888982"
        strokeWidth={1.4}
      />
      <Ellipse cx={174} cy={146} rx={153} ry={7} fill={c.ink} />
      <G fill={c.ink} stroke={c.ink} strokeLinejoin="round" strokeWidth={3}>
        <Path
          d="M13 129L16 106 Q20 92 98 86 L150 59Q160 54 195 54L232 56Q246 57 286 83L317 88L323 95L319 127L289 139L38 141L13 136Z"
          fill="#f8f1db"
        />
        <Path d="M99 89L155 60Q164 57 193 57L230 59Q243 61 273 83Z" />
        <Path d="M109 87L158 62L182 60L138 86Z" fill="#8c9999" stroke="none" />
        <Path
          d="M153 86L189 61L215 61L216 84ZM224 61L235 62L261 81L225 83Z"
          fill="#566367"
          stroke="none"
        />
        <Path d="M170 81L191 64H203L183 80ZM229 65L235 65L252 79H246Z" fill="#b7c1b6" stroke="none" />
        <Path d="M19 110L320 94L318 120L16 136Z" fill="#94a09d" stroke="none" />
        <Path d="M15 117L321 104 M14 131L313 122 M128 137L237 132" />
        <Path d="M21 102L52 102L44 113L18 114Z M298 95L322 94L320 104L294 105Z" fill="#f47a43" />
        <Path d="M139 135L135 98L145 88L221 85L223 119L216 132Z" fill="none" strokeWidth={1.6} />
        <Path d="M210 96L198 97M129 89L133 81L144 81L147 89Z" />
        <Path d="M9 122L34 121L32 127L9 129Z M301 115H325V120H300Z" fill="#f5f1df" />
      </G>
      {[82, 267].map((x, i) => (
        <G key={x} transform={'translate(' + x + ' ' + (i ? 123 : 129) + ')'}>
          <Circle r={30} fill={c.ink} />
          <Circle r={20} fill="#ede8d8" />
          <Circle r={16} fill={c.ink} />
          {Array.from({ length: 8 }, (_, k) => (
            <Path key={k} d="M-2 0L-4 -15H3L2 0Z" transform={'rotate(' + 45 * k + ')'} fill="#d1d2c5" />
          ))}
          <Circle r={6} fill={c.ink} />
          <Circle r={3} fill="#d1d2c5" />
        </G>
      ))}
    </Svg>
  )
}

const shapes: Record<Panel, string> = {
  front_bumper: 'M124 20h112v30h-112Z',
  hood: 'M126 62 Q180 45 234 62 L246 150 Q180 132 114 150 Z',
  roof: 'M130 214 Q180 199 230 214 L231 307 Q180 322 129 307 Z',
  trunk: 'M115 361 Q180 380 245 361 L235 431 Q180 449 125 431 Z',
  rear_bumper: 'M124 441h112v30h-112Z',
  left_front_fender: 'M71 81 Q86 61 110 54 L104 149 L69 158 L60 121 Z',
  left_front_door: 'M68 166 L104 157 L112 254 L66 254 Z',
  left_rear_door: 'M66 262 L112 262 L104 357 L68 348 Z',
  left_rear_fender: 'M68 356 L104 365 L111 449 Q86 442 71 421 L60 382 Z',
  right_front_fender: 'M289 81 Q274 61 250 54 L256 149 L291 158 L300 121 Z',
  right_front_door: 'M292 166 L256 157 L248 254 L294 254 Z',
  right_rear_door: 'M294 262 L248 262 L256 357 L292 348 Z',
  right_rear_fender: 'M292 356 L256 365 L249 449 Q274 442 289 421 L300 382 Z',
}
export const colors = {
  original: '#d3d0c8',
  local_painted: '#f29b3f',
  painted: '#3f79bd',
  replaced: '#ed553d',
}
export function BodyMap({
  parts,
  edit,
}: {
  parts: Vehicle['body_condition']
  edit: (p: Panel) => void
}) {
  return (
    <View style={{ alignItems: 'center', gap: 4 }}>
      <Text style={s.eyebrow}>ÖN</Text>
      <Svg width="100%" height={352} viewBox="44 12 272 468">
        <Path
          d="M115 157 Q180 139 245 157 L231 207 Q180 192 129 207 Z M129 314 Q180 329 231 314 L244 354 Q180 373 116 354 Z"
          fill={c.ink}
        />
        {(Object.keys(shapes) as Panel[]).map((key) => (
          <Path
            key={key}
            d={shapes[key]}
            fill={colors[parts[key] || 'original']}
            stroke={c.ink}
            strokeWidth={2}
            onPress={() => edit(key)}
            accessibilityLabel={panels[key]}
          />
        ))}
      </Svg>
      <Text style={s.eyebrow}>ARKA</Text>
      {(Object.keys(parts) as Panel[]).map((key) => (
        <Pressable
          key={key}
          style={[s.between, { width: '100%', minHeight: 44 }]}
          onPress={() => edit(key)}
        >
          <Text style={s.bold}>{panels[key]}</Text>
          <Text style={s.body}>{conditions[parts[key]!]}</Text>
        </Pressable>
      ))}
    </View>
  )
}
