// Mise en forme pour le grand public : dates, libellés en langage courant, résumés.

import type { Decompte, Etape, PositionMajoritaire, VoteGroupe } from '@/api/types';

const MONTHS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'];
const SHORT_MONTHS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'];

function parts(iso: string | null): [number, number, number] | null {
  const match = iso ? /^(\d{4})-(\d{2})-(\d{2})/.exec(iso) : null;
  return match ? [Number(match[1]), Number(match[2]) - 1, Number(match[3])] : null;
}

/** « 29 oct. 2026 » */
export function shortDate(iso: string | null): string {
  const p = parts(iso);
  return p ? `${p[2]} ${SHORT_MONTHS[p[1]]} ${p[0]}` : '';
}

/** « 18 août 2026 » (« 1er » pour le premier du mois) */
export function longDate(iso: string | null): string {
  const p = parts(iso);
  return p ? `${p[2] === 1 ? '1er' : p[2]} ${MONTHS[p[1]]} ${p[0]}` : '';
}

/** « mars 2025 » */
export function monthYear(iso: string | null): string {
  const p = parts(iso);
  return p ? `${MONTHS[p[1]]} ${p[0]}` : '';
}

const NATURE_LABELS: Record<string, string> = {
  ensemble: "Vote sur l'ensemble du texte",
  motion: 'Motion',
  amendement: 'Vote sur un amendement',
  article: 'Vote sur un article',
  autre: 'Autre vote',
};

export function natureLabel(nature: string | null): string {
  return NATURE_LABELS[nature ?? ''] ?? 'Vote';
}

/**
 * Titre à afficher pour un vote. Le titre du dossier ne convient qu'au vote sur l'ensemble du
 * texte : pour une motion de rejet « rejetée », afficher le titre de la loi laisserait croire
 * que c'est la loi qui a été rejetée. Sinon, l'intitulé officiel, avec une majuscule.
 */
export function voteHeadline(vote: { nature: string | null; titre: string; dossier: { titre: string } | null }): string {
  if (vote.nature === 'ensemble' && vote.dossier) return vote.dossier.titre;
  const title = vote.titre.replace(/\s*\((première|deuxième|nouvelle|lecture)[^)]*\)\.?$/i, '').replace(/\.$/, '');
  return title.charAt(0).toLocaleUpperCase('fr') + title.slice(1);
}

export function resultLabel(resultat: string | null): string {
  if (resultat === 'adopté') return 'Adopté';
  if (resultat === 'rejeté') return 'Rejeté';
  return resultat ?? '';
}

export function isAdopted(resultat: string | null): boolean {
  return resultat === 'adopté';
}

const POSITION_LABELS: Record<string, string> = {
  pour: 'Pour',
  contre: 'Contre',
  abstention: 'Abstention',
  'non-votant': 'Non-votant',
  partagé: 'Partagé',
  absent: 'Absent',
};

export function positionLabel(position: string): string {
  return POSITION_LABELS[position] ?? position;
}

// Étapes racines du parcours d'un dossier, d'après leur code (« AN1 », « SN1 »…).
const STEP_LABELS: Record<string, string> = {
  AN1: "Examen à l'Assemblée",
  SN1: 'Examen au Sénat',
  ANLUNI: "Examen à l'Assemblée",
  AN2: "Deuxième lecture à l'Assemblée",
  SN2: 'Deuxième lecture au Sénat',
  CMP: 'Commission mixte paritaire',
  ANNLEC: "Nouvelle lecture à l'Assemblée",
  SNNLEC: 'Nouvelle lecture au Sénat',
  ANLDEF: "Vote définitif de l'Assemblée",
  CC: 'Conseil constitutionnel',
  PROM: 'Promulgation',
};

export function stepLabel(step: Etape): string {
  return STEP_LABELS[step.code] ?? step.libelle;
}

export interface Shares {
  pour: number;
  contre: number;
  abstention: number;
}

/** Parts (en %) de pour / contre / abstention, pour les barres de vote. */
export function voteShares(counts: Pick<Decompte, 'pour' | 'contre' | 'abstention'>): Shares {
  const pour = counts.pour ?? 0;
  const contre = counts.contre ?? 0;
  const abstention = counts.abstention ?? 0;
  const total = pour + contre + abstention;
  if (total === 0) return { pour: 0, contre: 0, abstention: 0 };
  return { pour: (100 * pour) / total, contre: (100 * contre) / total, abstention: (100 * abstention) / total };
}

/** « Pour : LFI-NFP, SOC · Abstention : RN, EPR » (groupes rangés par position majoritaire). */
export function groupPositionsSummary(groups: VoteGroupe[]): string {
  const order: PositionMajoritaire[] = ['pour', 'contre', 'abstention', 'partagé'];
  return order
    .map((position) => {
      const names = groups.filter((g) => g.position_majoritaire === position && g.sigle).map((g) => g.sigle);
      return names.length ? `${positionLabel(position)} : ${names.join(', ')}` : '';
    })
    .filter(Boolean)
    .join(' · ');
}

/** « 50 % » */
export function percent(ratio: number | null): string {
  return ratio === null ? '—' : `${Math.round(ratio * 100)} %`;
}

/** « Rhône (69) – circonscription 11 » → « Rhône (69), 11e circonscription » */
export function constituencyLabel(constituency: string | null): string {
  const match = constituency ? /^(.*) – circonscription (\d+)$/.exec(constituency) : null;
  if (!match) return constituency ?? '';
  const rank = Number(match[2]);
  return `${match[1]}, ${rank === 1 ? '1re' : `${rank}e`} circonscription`;
}

export function initials(fullName: string): string {
  const words = fullName.split(/[\s-]+/).filter(Boolean);
  const first = words[0]?.[0] ?? '';
  const last = words.length > 1 ? words[words.length - 1][0] : '';
  return `${first}${last}`.toUpperCase();
}

/** Compte au pluriel : « 1 vote », « 931 votes » (espace fine comme séparateur de milliers). */
export function count(n: number, singular: string, plural = `${singular}s`): string {
  const formatted = String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
  return `${formatted} ${n > 1 ? plural : singular}`;
}
