export const SUBJECTS = [
  'Physics',
  'Chemistry',
  'Biology',
  'Math',
  'Bangla',
  'English',
  'History',
  'Geography',
  'Philosophy',
  'Literature',
  'Social Science',
  'Religion',
] as const

export type Subject = (typeof SUBJECTS)[number]

export type SubjectIconName =
  | 'Atom'
  | 'Flask'
  | 'Dna'
  | 'Function'
  | 'Translate'
  | 'BookOpenText'
  | 'Scroll'
  | 'GlobeHemisphereWest'
  | 'Brain'
  | 'Feather'
  | 'UsersThree'
  | 'BookBookmark'

export interface SubjectMeta {
  icon: SubjectIconName
  color: string
  prompts: readonly string[]
}

export const SUBJECT_META: Record<Subject, SubjectMeta> = {
  Physics: {
    icon: 'Atom',
    color: '#3B6E8C',
    prompts: [
      'Explain the main equations and units in my notes',
      'Walk me through a step-by-step problem example',
      'Compare the key laws and when each applies',
      'Quiz me with 3 conceptual questions from this chapter',
    ],
  },
  Chemistry: {
    icon: 'Flask',
    color: '#C83E2B',
    prompts: [
      'Summarize the reaction mechanisms in my uploaded PDF',
      'List the key formulas, constants, and periodic trends',
      'Explain why this reaction favors the main product',
      'Create 3 practice questions on stoichiometry or bonding',
    ],
  },
  Biology: {
    icon: 'Dna',
    color: '#3A7D5C',
    prompts: [
      'Break down the biological process step by step',
      'Compare the structures and functions mentioned in my notes',
      'Make a concise glossary of the key terms in this chapter',
      'Test my recall with 3 short-answer questions',
    ],
  },
  Math: {
    icon: 'Function',
    color: '#B87314',
    prompts: [
      'Explain the theorem and its conditions intuitively',
      'Show a worked example using the method in my notes',
      'What common mistakes should I avoid on this topic?',
      'Give me 3 graduated practice problems with hints',
    ],
  },
  Bangla: {
    icon: 'Translate',
    color: '#C25934',
    prompts: [
      'Summarize the central theme and tone of this passage',
      'Explain the key vocabulary and grammatical rules covered',
      'Analyze the main literary devices used in the text',
      'Give me 3 comprehension questions based on my material',
    ],
  },
  English: {
    icon: 'BookOpenText',
    color: '#2F6B8F',
    prompts: [
      'Summarize the main arguments and supporting evidence',
      'Explain the grammar rules and usage examples in my notes',
      'Identify the rhetorical devices and thesis structure',
      'Generate 3 practice questions from this unit',
    ],
  },
  History: {
    icon: 'Scroll',
    color: '#8C5E3C',
    prompts: [
      'Build a chronological timeline of the key events',
      'Explain the primary causes and long-term consequences',
      'Compare the perspectives of the key historical figures',
      'Quiz me on dates, treaties, and turning points',
    ],
  },
  Geography: {
    icon: 'GlobeHemisphereWest',
    color: '#2E7D6B',
    prompts: [
      'Explain the physical processes shaping this region',
      'Summarize the climate, resources, and population patterns',
      'Compare the two geographic features in my notes',
      'Create 3 map-or-concept check questions',
    ],
  },
  Philosophy: {
    icon: 'Brain',
    color: '#6D5A8C',
    prompts: [
      'Reconstruct the core argument and its premises clearly',
      'Compare the competing philosophical viewpoints in my PDF',
      'What are the strongest objections to this position?',
      'Summarize the key definitions and distinctions',
    ],
  },
  Literature: {
    icon: 'Feather',
    color: '#A64B63',
    prompts: [
      'Analyze the major themes, motifs, and symbolism',
      'Trace how the main character develops across the text',
      'Explain the historical and cultural context of this work',
      'Suggest 3 essay prompts grounded in my study guide',
    ],
  },
  'Social Science': {
    icon: 'UsersThree',
    color: '#466B9C',
    prompts: [
      'Summarize the core theories and empirical findings',
      'Explain how these social institutions interact',
      'Compare the qualitative and quantitative evidence cited',
      'Give me 3 case-study questions from my notes',
    ],
  },
  Religion: {
    icon: 'BookBookmark',
    color: '#9C7326',
    prompts: [
      'Summarize the foundational teachings in this chapter',
      'Explain the historical context of these texts or practices',
      'Compare the key ethical principles discussed in my notes',
      'Review the essential terms and concepts with 3 questions',
    ],
  },
}

export const GUEST_DEMO_PROMPTS: Partial<Record<Subject, readonly string[]>> = {
  Math: [
    'What is the formal definition of a derivative as a limit?',
    'Explain the relationship between differentiability and continuity',
    'Walk through a worked example finding the derivative of a polynomial',
    'How do I find the slope of a tangent line at a point?',
  ],
  Chemistry: [
    "What are the 5 postulates of Dalton's atomic theory?",
    "How did Rutherford's gold foil experiment change the model of the atom?",
    'Why is the atomic mass of an element on the periodic table usually not a whole number?',
    'An ion has 53 protons, 74 neutrons, and 54 electrons. What is its mass number and net charge?',
  ],
  History: [
    'What factors led to the rise of early river valley civilizations?',
    'Compare the social structures of Mesopotamia and ancient Egypt',
    'Summarize the key achievements of the Bronze Age civilizations',
    'How did early writing systems shape ancient administration?',
  ],
}

export const SUBJECT_COLORS: Record<Subject, string> = {
  Physics: SUBJECT_META.Physics.color,
  Chemistry: SUBJECT_META.Chemistry.color,
  Biology: SUBJECT_META.Biology.color,
  Math: SUBJECT_META.Math.color,
  Bangla: SUBJECT_META.Bangla.color,
  English: SUBJECT_META.English.color,
  History: SUBJECT_META.History.color,
  Geography: SUBJECT_META.Geography.color,
  Philosophy: SUBJECT_META.Philosophy.color,
  Literature: SUBJECT_META.Literature.color,
  'Social Science': SUBJECT_META['Social Science'].color,
  Religion: SUBJECT_META.Religion.color,
}
