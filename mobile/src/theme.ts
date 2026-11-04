// Palette et typographie validées sur les maquettes (fond crème, bleu et orange adoucis).

export const colors = {
  ground: '#F7F2E8',
  surface: '#FFFCF6',
  border: '#E8E0D2',
  ink: '#15171C',
  text: '#3B404C',
  muted: '#565C6B',
  accent: '#2F3DB5',
  // Positions de vote : bleu / orange (distinguables par les daltoniens), gris chaud.
  pourBar: '#6289CB',
  pourText: '#2F5C9F',
  pourSoft: '#E6EDF7',
  contreBar: '#E0894F',
  contreText: '#9E4F1C',
  contreSoft: '#F8E9DC',
  abstention: '#B7AFA2',
  promulgueText: '#1F5E3B',
  promulgueSoft: '#E3F3EA',
} as const;

export const fonts = {
  regular: 'PublicSans_400Regular',
  medium: 'PublicSans_500Medium',
  semibold: 'PublicSans_600SemiBold',
  bold: 'PublicSans_700Bold',
  extrabold: 'PublicSans_800ExtraBold',
} as const;

export const radius = { card: 14, pill: 999 } as const;

export const MIN_TOUCH = 44;
