// Types des réponses de l'API Polack (miroir de api/schemas.py).

export type Position = 'pour' | 'contre' | 'abstention' | 'non-votant';
export type PositionMajoritaire = 'pour' | 'contre' | 'abstention' | 'partagé' | 'absent';

export interface Page<T> {
  total: number;
  elements: T[];
}

export interface Sante {
  statut: 'ok';
  dernier_scrutin: string | null;
}

export interface GroupeRef {
  id: string;
  sigle: string | null;
  nom: string;
  couleur: string | null;
}

export interface DeputeRef {
  id: string;
  nom_complet: string;
  groupe: GroupeRef | null;
}

export interface DossierRef {
  id: string;
  titre: string;
}

export interface Decompte {
  pour: number | null;
  contre: number | null;
  abstention: number | null;
  non_votant: number | null;
}

export interface ScrutinResume {
  id: string;
  numero: number | null;
  date: string | null;
  titre: string;
  nature: string | null;
  resultat: string | null;
  decompte: Decompte;
  dossier: DossierRef | null;
}

export interface VoteGroupe {
  sigle: string | null;
  nom: string;
  couleur: string | null;
  pour: number;
  contre: number;
  abstention: number;
  non_votant: number;
  position_majoritaire: PositionMajoritaire;
}

export interface ScrutinAvecGroupes extends ScrutinResume {
  groupes: VoteGroupe[];
}

export interface VoteNominatif {
  id: string;
  nom_complet: string;
  position: Position;
  par_delegation: boolean;
}

export interface VoteGroupeDetail extends VoteGroupe {
  deputes: VoteNominatif[];
}

export interface ScrutinDetail extends ScrutinResume {
  type_vote: string | null;
  votants: number | null;
  exprimes: number | null;
  majorite_requise: number | null;
  groupes: VoteGroupeDetail[];
  lien_source: string;
}

export interface Depute {
  id: string;
  civilite: string | null;
  prenom: string;
  nom: string;
  nom_complet: string;
  date_naissance: string | null;
  groupe: GroupeRef | null;
  circonscription: string | null;
  en_fonction: boolean;
  debut_mandat: string | null;
  fin_mandat: string | null;
  motif_fin_mandat: string | null;
  participation: number | null;
  nombre_interventions: number;
  lien_source: string;
}

export interface VoteDepute {
  scrutin: ScrutinResume;
  position: Position;
  par_delegation: boolean;
}

export interface Intervention {
  id: string;
  date: string | null;
  sujet: string | null;
  dossier: DossierRef | null;
  qualite: string | null;
  extrait: string;
  texte: string;
  video_secondes: number | null;
}

export interface TexteDepute {
  id: string;
  titre: string | null;
  type: string | null;
  role: string;
  date_depot: string | null;
  dossier: DossierRef | null;
}

export interface Etape {
  code: string;
  libelle: string;
  date: string | null;
}

export interface ExplicationVote {
  depute: DeputeRef;
  date: string | null;
  extrait: string;
}

export interface DossierResume {
  id: string;
  titre: string;
  procedure: string | null;
  statut: 'promulguée' | 'en cours';
  date_promulgation: string | null;
  date_derniere_etape: string | null;
}

export interface DossierDetail extends DossierResume {
  derniere_etape: string | null;
  parcours: Etape[];
  auteurs: DeputeRef[];
  nombre_scrutins: number;
  scrutins_importants: ScrutinAvecGroupes[];
  explications_de_vote: ExplicationVote[];
  lien_source: string | null;
}

export interface Groupe {
  id: string;
  sigle: string | null;
  nom: string;
  couleur: string | null;
  nombre_deputes: number;
}

export interface PositionGroupe {
  scrutin: ScrutinResume;
  position_majoritaire: PositionMajoritaire;
}

export interface GroupeDetail extends Groupe {
  deputes: DeputeRef[];
  positions_recentes: PositionGroupe[];
}

export interface Accueil {
  derniers_votes_importants: ScrutinAvecGroupes[];
  lois_promulguees: DossierResume[];
}

export interface Recherche {
  deputes: DeputeRef[];
  dossiers: DossierResume[];
  groupes: Groupe[];
}
