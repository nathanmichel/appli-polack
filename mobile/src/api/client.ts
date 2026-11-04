// Accès à l'API Polack. L'adresse vient de EXPO_PUBLIC_API_URL (voir mobile/README.md).

export const API_URL = (process.env.EXPO_PUBLIC_API_URL ?? 'http://localhost:8000').replace(/\/+$/, '');

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status?: number,
  ) {
    super(message);
  }
}

type Params = Record<string, string | number | boolean | null | undefined>;

export function buildUrl(path: string, params: Params = {}): string {
  const query = Object.entries(params)
    .filter(([, value]) => value !== undefined && value !== null && value !== '')
    .map(([key, value]) => `${encodeURIComponent(key)}=${encodeURIComponent(String(value))}`)
    .join('&');
  return `${API_URL}${path}${query ? `?${query}` : ''}`;
}

export async function getJson<T>(path: string, params?: Params): Promise<T> {
  let response: Response;
  try {
    response = await fetch(buildUrl(path, params), { headers: { Accept: 'application/json' } });
  } catch {
    throw new ApiError('Connexion impossible. Vérifiez votre accès à Internet.');
  }
  if (response.status === 404) {
    throw new ApiError('Cette page n’existe pas ou plus.', 404);
  }
  if (!response.ok) {
    throw new ApiError('Le service est momentanément indisponible.', response.status);
  }
  return (await response.json()) as T;
}
