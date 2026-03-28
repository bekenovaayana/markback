/** API client for Temshik marketplace backend */

export const API_BASE = import.meta.env.VITE_API_URL?.replace(/\/$/, '') || 'http://127.0.0.1:8000';

export function absoluteUrl(pathOrUrl: string): string {
  if (pathOrUrl.startsWith('http://') || pathOrUrl.startsWith('https://')) return pathOrUrl;
  const base = API_BASE.replace(/\/$/, '');
  const p = pathOrUrl.startsWith('/') ? pathOrUrl : `/${pathOrUrl}`;
  return `${base}${p}`;
}

export function getToken(): string | null {
  return localStorage.getItem('access_token');
}

export function setToken(token: string | null) {
  if (token) localStorage.setItem('access_token', token);
  else localStorage.removeItem('access_token');
}

async function request<T>(
  path: string,
  options: RequestInit & { token?: string | null; publicEndpoint?: boolean } = {},
): Promise<T> {
  const { publicEndpoint, token: tokenOption, ...fetchOpts } = options;
  const token =
    publicEndpoint === true
      ? null
      : tokenOption !== undefined
        ? tokenOption
        : getToken();
  const headers: HeadersInit = {
    ...(fetchOpts.body ? { 'Content-Type': 'application/json' } : {}),
    ...(fetchOpts.headers || {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
  const res = await fetch(`${API_BASE}${path}`, { ...fetchOpts, headers });
  if (!res.ok) {
    if (res.status === 401 && publicEndpoint !== true) {
      // Keep UI state consistent: invalid token should not remain in storage.
      setToken(null);
      throw new Error('Session expired. Please login again.');
    }
    const text = await res.text();
    let detail = text;
    try {
      const j = JSON.parse(text) as { detail?: unknown };
      detail = typeof j.detail === 'string' ? j.detail : text;
    } catch {
      /* keep text */
    }
    throw new Error(`${res.status}: ${detail}`);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export type CategoryPublic = {
  id: number;
  name: string;
  slug: string;
  listings_count: number;
};

export type ListingImage = { url: string; sort_order?: number };
export type ListingMine = {
  id: number;
  title: string | null;
  status: string;
  is_boosted: boolean;
  price: string | null;
  currency: string;
  category_id: number | null;
  city: string | null;
  images: ListingImage[];
};

export type Page<T> = {
  items: T[];
  meta: { page: number; page_size: number; total_items: number; total_pages: number };
};

export type PromotionRead = {
  id: number;
  listing_id: number;
  status: string;
  amount: string;
  currency: string;
};

export async function login(email: string, password: string) {
  const data = await request<{ access_token: string }>('/auth/login', {
    method: 'POST',
    body: JSON.stringify({ email, password }),
    token: null,
  });
  setToken(data.access_token);
  return data;
}

/** Публичный эндпоинт: без Authorization (чтобы просроченный JWT не ломал список категорий). */
export async function fetchCategories(_token?: string | null) {
  return request<CategoryPublic[]>('/categories?limit=500', { publicEndpoint: true });
}

export type ListingPublic = {
  id: number;
  title: string;
  description: string;
  price: string;
  currency: string;
  city: string;
  is_boosted: boolean;
  images: ListingImage[];
  category: { id: number; name: string; slug: string };
};

export type HomePayload = {
  categories: CategoryPublic[];
  recommended: ListingPublic[];
  latest: ListingPublic[];
};

export async function fetchHome(params?: { categoryId?: number | null; itemsLimit?: number }) {
  const sp = new URLSearchParams();
  if (params?.categoryId != null && params.categoryId > 0) {
    sp.set('category_id', String(params.categoryId));
  }
  sp.set('items_limit', String(params?.itemsLimit ?? 40));
  sp.set('categories_limit', '100');
  const q = sp.toString();
  return request<HomePayload>(`/home?${q}`);
}

export async function fetchMyListings(
  token: string,
  params: {
    status?: string;
    category_id?: number | null;
    sort?: 'newest' | 'price_asc' | 'price_desc';
    page?: number;
  },
) {
  const sp = new URLSearchParams();
  if (params.status) sp.set('status', params.status);
  if (params.category_id != null && params.category_id > 0) sp.set('category_id', String(params.category_id));
  if (params.sort) sp.set('sort', params.sort);
  sp.set('page', String(params.page ?? 1));
  sp.set('page_size', '50');
  const q = sp.toString();
  return request<Page<ListingMine>>(`/listings/me?${q}`, { token });
}

export async function fetchPromotions(token: string, status?: string) {
  const sp = new URLSearchParams();
  sp.set('page', '1');
  sp.set('page_size', '50');
  if (status) sp.set('status', status);
  return request<Page<PromotionRead>>(`/promotions?${sp.toString()}`, { token });
}

export async function fetchListingPreview(token: string, listingId: number) {
  return request<ListingMine>(`/listings/${listingId}/preview`, { token });
}

export async function fetchMe(token: string) {
  return request<Record<string, unknown>>('/users/me', { token });
}

export async function createDraftListing(token: string) {
  return request<ListingMine>('/listings/drafts', {
    method: 'POST',
    body: JSON.stringify({ currency: 'USD' }),
    token,
  });
}

export async function updateDraftListing(token: string, listingId: number, body: Record<string, unknown>) {
  return request<ListingMine>(`/listings/drafts/${listingId}`, {
    method: 'PUT',
    body: JSON.stringify(body),
    token,
  });
}

export async function publishListing(token: string, listingId: number) {
  return request<{ detail: string; listing: ListingMine }>(`/listings/${listingId}/publish`, {
    method: 'POST',
    body: JSON.stringify({}),
    token,
  });
}

export async function uploadListingImageFile(token: string, file: File): Promise<{ url: string }> {
  const fd = new FormData();
  fd.append('file', file);
  const res = await fetch(`${API_BASE}/uploads/images`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}` },
    body: fd,
  });
  const text = await res.text();
  if (!res.ok) {
    throw new Error(`${res.status}: ${text}`);
  }
  return JSON.parse(text) as { url: string };
}
