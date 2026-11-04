import { describe, expect, it } from '@jest/globals';

import type { VoteGroupe } from '@/api/types';

import {
  constituencyLabel,
  count,
  groupPositionsSummary,
  initials,
  longDate,
  monthYear,
  percent,
  resultLabel,
  shortDate,
  stepLabel,
  voteHeadline,
  voteShares,
} from './format';

const group = (sigle: string, position: VoteGroupe['position_majoritaire']): VoteGroupe => ({
  sigle,
  nom: sigle,
  couleur: '#000000',
  pour: 0,
  contre: 0,
  abstention: 0,
  non_votant: 0,
  position_majoritaire: position,
});

describe('dates en français', () => {
  it('formate une date courte, longue et un mois', () => {
    expect(shortDate('2026-10-29')).toBe('29 oct. 2026');
    expect(longDate('2026-08-18')).toBe('18 août 2026');
    expect(longDate('2026-08-01')).toBe('1er août 2026');
    expect(monthYear('2025-03-11')).toBe('mars 2025');
  });

  it('renvoie une chaîne vide sans date', () => {
    expect(shortDate(null)).toBe('');
  });
});

describe('libellés', () => {
  it('traduit les étapes du parcours en langage courant', () => {
    expect(stepLabel({ code: 'SN1', libelle: '1ère lecture (2ème assemblée saisie)', date: null })).toBe('Examen au Sénat');
    expect(stepLabel({ code: 'XYZ', libelle: 'Étape inconnue', date: null })).toBe('Étape inconnue');
  });

  it('met une majuscule au résultat', () => {
    expect(resultLabel('adopté')).toBe('Adopté');
    expect(resultLabel('rejeté')).toBe('Rejeté');
  });

  it('présente la circonscription simplement', () => {
    expect(constituencyLabel('Rhône (69) – circonscription 11')).toBe('Rhône (69), 11e circonscription');
    expect(constituencyLabel('Gironde (33) – circonscription 1')).toBe('Gironde (33), 1re circonscription');
  });

  it('calcule les initiales, y compris les prénoms composés', () => {
    expect(initials('Jean-Luc Fugit')).toBe('JF');
    expect(initials('Alain David')).toBe('AD');
  });

  it('accorde les comptes et sépare les milliers', () => {
    expect(count(1, 'vote')).toBe('1 vote');
    expect(count(1418746, 'vote')).toBe('1 418 746 votes');
  });
});

describe('votes', () => {
  it('calcule les parts de pour / contre / abstention', () => {
    const shares = voteShares({ pour: 291, contre: 241, abstention: 29 });
    expect(shares.pour).toBeCloseTo(51.87, 1);
    expect(shares.pour + shares.contre + shares.abstention).toBeCloseTo(100);
    expect(voteShares({ pour: 0, contre: 0, abstention: 0 })).toEqual({ pour: 0, contre: 0, abstention: 0 });
  });

  it('résume la position des groupes', () => {
    const summary = groupPositionsSummary([group('LFI-NFP', 'pour'), group('RN', 'abstention'), group('SOC', 'pour'), group('X', 'absent')]);
    expect(summary).toBe('Pour : LFI-NFP, SOC · Abstention : RN');
  });

  it("n'affiche le titre de la loi que pour le vote sur l'ensemble du texte", () => {
    const dossier = { titre: 'Projet de loi de financement de la sécurité sociale pour 2027' };
    const motion = {
      nature: 'motion',
      titre: 'la motion de rejet préalable, déposée par Mme Mathilde Panot, du projet de loi de financement de la sécurité sociale pour 2027 (première lecture).',
      dossier,
    };
    expect(voteHeadline(motion)).toBe(
      'La motion de rejet préalable, déposée par Mme Mathilde Panot, du projet de loi de financement de la sécurité sociale pour 2027',
    );
    expect(voteHeadline({ ...motion, nature: 'ensemble' })).toBe(dossier.titre);
  });

  it('affiche la participation en pourcentage', () => {
    expect(percent(0.495)).toBe('50 %');
    expect(percent(null)).toBe('—');
  });
});
