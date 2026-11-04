# Polack — application mobile

Application iPhone et Android (React Native avec Expo, TypeScript), qui lit l'API Polack
(`../api`). Écrans : accueil (derniers grands votes, lois promulguées), lois, groupes et
députés, recherche, et les fiches loi, vote, député et groupe.

## L'essayer sur son téléphone (Expo Go)

1. Installer l'application **Expo Go** (App Store ou Google Play) sur le téléphone.
2. Sur l'ordinateur, installer les dépendances :

   ```bash
   cd mobile && npm install
   ```

3. Indiquer l'adresse de l'API, puis lancer le serveur de développement :

   ```bash
   EXPO_PUBLIC_API_URL=https://api.votre-domaine.fr npx expo start
   ```

   Tant que l'API n'est pas en ligne, on peut lancer l'API sur l'ordinateur
   (`uv run uvicorn api.main:app --host 0.0.0.0` à la racine du dépôt) et utiliser l'adresse
   de l'ordinateur sur le réseau local, ex. `EXPO_PUBLIC_API_URL=http://192.168.1.20:8000`
   (téléphone et ordinateur sur le même Wi-Fi).

4. Scanner le QR code affiché avec l'appareil photo (iPhone) ou avec Expo Go (Android).

## Vérifications

```bash
npx tsc --noEmit
```

```bash
npm test
```

Les mêmes vérifications tournent à chaque envoi de code (workflow « Tests »).

## Organisation

```
src/app/            écrans (Expo Router) : (tabs)/ pour les onglets, loi/, scrutin/, depute/, groupe/
src/api/            types des réponses de l'API, client HTTP, requêtes (TanStack Query)
src/components/     composants d'interface (cartes, barres de vote, badges…)
src/lib/format.ts   mise en forme pour le grand public (dates, libellés en langage courant)
src/theme.ts        couleurs et typographie des maquettes validées
```

Pas de photos des députés : les portraits officiels de l'Assemblée ne sont pas réutilisables
sans accord préalable ; l'application affiche les initiales.
