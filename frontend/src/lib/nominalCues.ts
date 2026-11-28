const ENGLISH_NOMINAL_CUES: Record<string, string> = {
  accusative: 'whom? / what?',
  genitive: 'of what? / whose?',
  partitive: 'what? / some of what?',
  inessive: 'where? — in',
  elative: 'from where? / out of',
  illative: 'where to? / into',
  adessive: 'on/at what? / by what?',
  ablative: 'from what? / off',
  allative: 'onto/to what?',
  essive: 'as what?',
  translative: 'into what? / as what?',
}

/** Return a concise English meaning cue for a stable nominal card slot. */
export function englishNominalCue(targetForm: string): string | null {
  if (targetForm === 'nominal:nominative-plural' || targetForm === 'nominal-plural:nominative') return 'which ones?'
  const slot = targetForm.match(/^nominal(?:-plural)?:([^:]+)$/)?.[1]
  const caseSlot = slot?.replace(/-plural$/, '')
  return caseSlot ? ENGLISH_NOMINAL_CUES[caseSlot] ?? null : null
}
