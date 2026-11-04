// Requêtes vers l'API, mises en cache par TanStack Query.

import { useInfiniteQuery, useQuery } from '@tanstack/react-query';

import { getJson } from './client';
import type {
  Accueil,
  Depute,
  DossierDetail,
  DossierResume,
  Groupe,
  GroupeDetail,
  Intervention,
  Page,
  Recherche,
  Sante,
  ScrutinDetail,
  TexteDepute,
  VoteDepute,
} from './types';

export const PAGE_SIZE = 20;

function nextOffset<T>(lastPage: Page<T>, pages: Page<T>[]): number | undefined {
  const loaded = pages.reduce((count, page) => count + page.elements.length, 0);
  return loaded < lastPage.total ? loaded : undefined;
}

export const useSante = () => useQuery({ queryKey: ['sante'], queryFn: () => getJson<Sante>('/sante') });

export const useAccueil = () => useQuery({ queryKey: ['accueil'], queryFn: () => getJson<Accueil>('/accueil') });

export const useRecherche = (q: string) =>
  useQuery({
    queryKey: ['recherche', q],
    queryFn: () => getJson<Recherche>('/recherche', { q }),
    enabled: q.trim().length >= 2,
  });

export const useGroupes = () => useQuery({ queryKey: ['groupes'], queryFn: () => getJson<Groupe[]>('/groupes') });

export const useGroupe = (id: string) =>
  useQuery({ queryKey: ['groupe', id], queryFn: () => getJson<GroupeDetail>(`/groupes/${id}`) });

export const useDepute = (id: string) =>
  useQuery({ queryKey: ['depute', id], queryFn: () => getJson<Depute>(`/deputes/${id}`) });

export const useDeputeVotes = (id: string) =>
  useInfiniteQuery({
    queryKey: ['depute', id, 'votes'],
    queryFn: ({ pageParam }) =>
      getJson<Page<VoteDepute>>(`/deputes/${id}/votes`, { limite: PAGE_SIZE, decalage: pageParam }),
    initialPageParam: 0,
    getNextPageParam: nextOffset,
  });

export const useDeputeInterventions = (id: string) =>
  useInfiniteQuery({
    queryKey: ['depute', id, 'interventions'],
    queryFn: ({ pageParam }) =>
      getJson<Page<Intervention>>(`/deputes/${id}/interventions`, { limite: PAGE_SIZE, decalage: pageParam }),
    initialPageParam: 0,
    getNextPageParam: nextOffset,
  });

export const useDeputeTextes = (id: string) =>
  useQuery({
    queryKey: ['depute', id, 'textes'],
    queryFn: () => getJson<Page<TexteDepute>>(`/deputes/${id}/textes`, { limite: 5 }),
  });

export const useDossiers = (promulguees: boolean) =>
  useInfiniteQuery({
    queryKey: ['dossiers', promulguees],
    queryFn: ({ pageParam }) =>
      getJson<Page<DossierResume>>('/dossiers', { promulguees, limite: PAGE_SIZE, decalage: pageParam }),
    initialPageParam: 0,
    getNextPageParam: nextOffset,
  });

export const useDossier = (id: string) =>
  useQuery({ queryKey: ['dossier', id], queryFn: () => getJson<DossierDetail>(`/dossiers/${id}`) });

export const useScrutin = (id: string) =>
  useQuery({ queryKey: ['scrutin', id], queryFn: () => getJson<ScrutinDetail>(`/scrutins/${id}`) });
