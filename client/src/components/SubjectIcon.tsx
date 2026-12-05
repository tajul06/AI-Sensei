import type { ComponentType } from 'react'
import {
  Atom,
  BookBookmark,
  BookOpen,
  BookOpenText,
  Brain,
  Dna,
  Feather,
  Flask,
  Function as FunctionIcon,
  GlobeHemisphereWest,
  Scroll,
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
  BookBookmark,
}

export default function SubjectIcon({
  subject,
  size = 20,
  monochrome = false,
}: {
  subject: string
  size?: number
  monochrome?: boolean
}) {
  const meta = SUBJECT_META[subject as Subject]
  const IconComponent = meta ? SUBJECT_ICON_MAP[meta.icon] : BookOpen
  if (monochrome) {
    return <IconComponent size={size} weight="regular" color="currentColor" aria-hidden="true" />
  }
  const color = meta?.color ?? 'var(--text-secondary)'
  return <IconComponent size={size} weight="duotone" color={color} aria-hidden="true" />
}
