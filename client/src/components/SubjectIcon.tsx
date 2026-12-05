import type { ComponentType } from 'react'
import {
  Atom,
  BookOpen,
  BookOpenText,
  Brain,
  Dna,
  Feather,
  Flask,
  Function as FunctionIcon,
  GlobeHemisphereWest,
  Scroll,
  Sparkle,
  Translate,
  UsersThree,
  type IconProps,
} from '@phosphor-icons/react'
import { SUBJECT_META, type Subject, type SubjectIconName } from '../lib/constants'

const SUBJECT_ICON_MAP: Record<SubjectIconName, ComponentType<IconProps>> = {
  Atom,
  Flask,
  Dna,
  Function: FunctionIcon,
  Translate,
  BookOpenText,
  Scroll,
  GlobeHemisphereWest,
  Brain,
  Feather,
  UsersThree,
  Sparkle,
}

export default function SubjectIcon({
  subject,
  size = 20,
}: {
  subject: string
  size?: number
}) {
  const meta = SUBJECT_META[subject as Subject]
  const IconComponent = meta ? SUBJECT_ICON_MAP[meta.icon] : BookOpen
  const color = meta?.color ?? 'var(--text-secondary)'
  return <IconComponent size={size} weight="duotone" color={color} aria-hidden="true" />
}
