import { useCallback, useEffect, useMemo, useState } from 'react';
import type { ReactNode } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  type CategoryPublic,
  type ListingMine,
  type PromotionRead,
  fetchCategories,
  fetchListingPreview,
  fetchMe,
  fetchMyListings,
  fetchPromotions,
  absoluteUrl,
  getToken,
  login,
  setToken,
} from './api';
import { categoriesForForm } from './categoryConfig';

export type StatusTab = 'active' | 'draft' | 'inactive' | 'sold' | 'pending_payment';

const STATUS_TABS: { key: StatusTab; label: string }[] = [
  { key: 'active', label: 'Активные' },
  { key: 'draft', label: 'Черновики' },
  { key: 'pending_payment', label: 'Ожидают оплаты' },
  { key: 'inactive', label: 'Снятые' },
  { key: 'sold', label: 'Продано' },
];

const EMPTY_RU: Record<StatusTab, string> = {
  active: 'активных',
  draft: 'черновых',
  pending_payment: 'с ожидающей оплатой продвижения',
  inactive: 'снятых с публикации',
  sold: 'проданных',
};

const SORT_OPTIONS: { value: 'newest' | 'price_asc' | 'price_desc'; label: string }[] = [
  { value: 'newest', label: 'Сначала новые' },
  { value: 'price_asc', label: 'Сначала дешевле' },
  { value: 'price_desc', label: 'Сначала дороже' },
];

type PendingRow = { promotion: PromotionRead; listing: ListingMine | null };

export function MyListings({
  token,
  refreshKey,
  tabRequest,
  onTabRequestConsumed,
  pendingCategoryFilterId,
  onPendingCategoryFilterConsumed,
}: {
  token: string;
  refreshKey: number;
  tabRequest: StatusTab | null;
  onTabRequestConsumed: () => void;
  pendingCategoryFilterId: number | undefined;
  onPendingCategoryFilterConsumed: () => void;
}) {
  const navigate = useNavigate();
  const [categories, setCategories] = useState<CategoryPublic[]>([]);
  const [categoriesReady, setCategoriesReady] = useState(false);
  const [tab, setTab] = useState<StatusTab>('active');
  const [filterCategoryId, setFilterCategoryId] = useState<number | null>(null);
  const [sort, setSort] = useState<'newest' | 'price_asc' | 'price_desc'>('newest');
  const [listings, setListings] = useState<ListingMine[]>([]);
  const [pendingRows, setPendingRows] = useState<PendingRow[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sortOpen, setSortOpen] = useState(false);
  const [categoryOpen, setCategoryOpen] = useState(false);

  const selectableChips = useMemo(() => categoriesForForm(categories), [categories]);

  const categoryIdForQuery =
    filterCategoryId != null && filterCategoryId > 0 ? filterCategoryId : null;

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const c = await fetchCategories();
        if (!cancelled) setCategories(c);
      } catch {
        if (!cancelled) setCategories([]);
      } finally {
        if (!cancelled) setCategoriesReady(true);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const loadListings = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      if (tab === 'pending_payment') {
        const promPage = await fetchPromotions(token, 'pending_payment');
        const rows: PendingRow[] = await Promise.all(
          promPage.items.map(async (p) => {
            try {
              const listing = await fetchListingPreview(token, p.listing_id);
              return { promotion: p, listing };
            } catch {
              return { promotion: p, listing: null };
            }
          }),
        );
        setPendingRows(rows);
        setListings([]);
      } else {
        const page = await fetchMyListings(token, {
          status: tab,
          category_id: categoryIdForQuery,
          sort,
        });
        setListings(page.items);
        setPendingRows([]);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Ошибка загрузки');
      setListings([]);
      setPendingRows([]);
    } finally {
      setLoading(false);
    }
  }, [token, tab, categoryIdForQuery, sort]);

  useEffect(() => {
    loadListings();
  }, [loadListings, refreshKey]);

  useEffect(() => {
    if (tabRequest) {
      setTab(tabRequest);
      onTabRequestConsumed();
    }
  }, [tabRequest, onTabRequestConsumed]);

  useEffect(() => {
    if (pendingCategoryFilterId === undefined) return;
    if (!categoriesReady) return;
    const id = pendingCategoryFilterId > 0 ? pendingCategoryFilterId : null;
    const valid = id != null && selectableChips.some((c) => c.id === id);
    setFilterCategoryId(valid ? id : null);
    onPendingCategoryFilterConsumed();
  }, [pendingCategoryFilterId, categoriesReady, selectableChips, onPendingCategoryFilterConsumed]);

  const filteredPending = useMemo(() => {
    if (tab !== 'pending_payment') return [];
    if (!categoryIdForQuery) return pendingRows;
    return pendingRows.filter((r) => r.listing?.category_id === categoryIdForQuery);
  }, [tab, pendingRows, categoryIdForQuery]);

  const displayListings =
    tab === 'pending_payment'
      ? filteredPending.map((r) => r.listing).filter(Boolean) as ListingMine[]
      : listings;

  const sortedPendingForPromo =
    tab === 'pending_payment'
      ? [...filteredPending].sort((a, b) => {
          if (sort === 'price_asc') {
            const pa = a.listing?.price ? Number(a.listing.price) : Infinity;
            const pb = b.listing?.price ? Number(b.listing.price) : Infinity;
            return pa - pb;
          }
          if (sort === 'price_desc') {
            const pa = a.listing?.price ? Number(a.listing.price) : -Infinity;
            const pb = b.listing?.price ? Number(b.listing.price) : -Infinity;
            return pb - pa;
          }
          return (b.promotion.id || 0) - (a.promotion.id || 0);
        })
      : [];

  function onChipClick(id: number) {
    setFilterCategoryId((cur) => (cur === id ? null : id));
  }

  function applyModalCategory(id: number | null) {
    setFilterCategoryId(id);
    setCategoryOpen(false);
  }

  const filterLabel =
    filterCategoryId != null ? selectableChips.find((c) => c.id === filterCategoryId)?.label : null;

  const categoryButtonText =
    filterLabel == null ? 'Категория: все' : `Категория: ${filterLabel}`;

  const sortButtonText = `Сортировать: ${SORT_OPTIONS.find((o) => o.value === sort)?.label ?? ''}`;

  const isEmpty =
    tab === 'pending_payment'
      ? sortedPendingForPromo.length === 0
      : displayListings.length === 0;

  return (
    <section className="ml ls-root">
      <div className="ml-title-row">
        <h2 className="ml-title">Мои объявления</h2>
        <button type="button" className="ml-cta ml-cta--inline" onClick={() => navigate('/listings/new')}>
          Post a Listing
        </button>
      </div>

      <div className="ml-chips ml-chips--cat-grid" role="list">
        <button
          type="button"
          className={`ml-chip ${filterCategoryId === null ? 'ml-chip--active' : ''}`}
          onClick={() => setFilterCategoryId(null)}
        >
          Все
        </button>
        {selectableChips.map((c) => (
          <button
            key={`${c.id}-${c.label}`}
            type="button"
            className={`ml-chip ${filterCategoryId === c.id ? 'ml-chip--active' : ''}`}
            onClick={() => onChipClick(c.id)}
          >
            {c.label}
          </button>
        ))}
      </div>

      <div className="ml-status-tabs" role="tablist">
        {STATUS_TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            role="tab"
            aria-selected={tab === t.key}
            className={`ml-tab ${tab === t.key ? 'ml-tab--active' : ''}`}
            onClick={() => setTab(t.key)}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div className="ml-filters">
        <button type="button" className="ml-filter-btn" onClick={() => setCategoryOpen(true)}>
          {categoryButtonText}
        </button>
        <button
          type="button"
          className="ml-filter-btn"
          onClick={() => setSortOpen(true)}
          disabled={tab === 'pending_payment'}
          title={tab === 'pending_payment' ? 'Сортировка для оплат упрощённая на клиенте' : ''}
        >
          {sortButtonText}
        </button>
      </div>

      {error && <p className="ml-error">{error}</p>}
      {loading && <p className="ml-muted">Загрузка…</p>}

      {!loading && isEmpty && (
        <div className="ml-empty">
          <h3>У вас нет {EMPTY_RU[tab]} объявлений</h3>
          <p>
            Разместите объявление на <strong>Temshik</strong> — так покупатели быстрее вас найдут.
          </p>
          <button type="button" className="ml-cta" onClick={() => navigate('/listings/new')}>
            Post a Listing
          </button>
        </div>
      )}

      {!loading && !isEmpty && tab !== 'pending_payment' && (
        <ul className="ml-cards">
          {displayListings.map((l) => (
            <li key={l.id} className="ml-card">
              {l.images[0] && (
                <img src={absoluteUrl(l.images[0].url)} alt="" className="ml-card-img" />
              )}
              <div className="ml-card-body">
                <div className="ml-card-top">
                  <span className="ml-card-title">{l.title || 'Без названия'}</span>
                  {l.is_boosted && <span className="ml-badge">Promote</span>}
                </div>
                <div className="ml-card-meta">
                  {l.price != null && (
                    <span>
                      {l.price} {l.currency}
                    </span>
                  )}
                  {l.city && <span>{l.city}</span>}
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}

      {!loading && !isEmpty && tab === 'pending_payment' && (
        <ul className="ml-cards">
          {sortedPendingForPromo.map(({ promotion: p, listing: l }) => (
            <li key={p.id} className="ml-card">
              {l?.images[0] && (
                <img src={absoluteUrl(l.images[0].url)} alt="" className="ml-card-img" />
              )}
              <div className="ml-card-body">
                <div className="ml-card-top">
                  <span className="ml-card-title">{l?.title || `Объявление #${p.listing_id}`}</span>
                  <span className="ml-badge ml-badge--warn">Ожидает оплаты</span>
                </div>
                <div className="ml-card-meta">
                  <span>
                    {p.amount} {p.currency}
                  </span>
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}

      {sortOpen && (
        <ModalSheet title="Сортировка" onClose={() => setSortOpen(false)}>
          {SORT_OPTIONS.map((o) => (
            <button
              key={o.value}
              type="button"
              className={`ml-sheet-item ${sort === o.value ? 'ml-sheet-item--active' : ''}`}
              onClick={() => {
                setSort(o.value);
                setSortOpen(false);
              }}
            >
              {o.label}
            </button>
          ))}
        </ModalSheet>
      )}

      {categoryOpen && (
        <ModalSheet title="Категория" onClose={() => setCategoryOpen(false)}>
          <button type="button" className="ml-sheet-item" onClick={() => applyModalCategory(null)}>
            Все категории
          </button>
          <button
            type="button"
            className="ml-sheet-clear"
            onClick={() => applyModalCategory(null)}
          >
            Очистить фильтр
          </button>
          {selectableChips.map((c) => (
            <button
              key={`${c.id}-${c.label}`}
              type="button"
              className={`ml-sheet-item ${filterCategoryId === c.id ? 'ml-sheet-item--active' : ''}`}
              onClick={() => applyModalCategory(c.id)}
            >
              {c.label}
            </button>
          ))}
        </ModalSheet>
      )}
    </section>
  );
}

function ModalSheet({
  title,
  children,
  onClose,
}: {
  title: string;
  children: ReactNode;
  onClose: () => void;
}) {
  return (
    <div className="ml-overlay" role="presentation" onClick={onClose}>
      <div
        className="ml-sheet"
        role="dialog"
        aria-label={title}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="ml-sheet-head">
          <strong>{title}</strong>
          <button type="button" className="ml-sheet-close" onClick={onClose} aria-label="Закрыть">
            ×
          </button>
        </div>
        <div className="ml-sheet-body">{children}</div>
      </div>
    </div>
  );
}

export function ProfileShell() {
  const location = useLocation();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loginError, setLoginError] = useState<string | null>(null);
  const [me, setMe] = useState<{ full_name?: string } | null>(null);
  const [tick, setTick] = useState(0);
  const [listVersion, setListVersion] = useState(0);
  const [tabRequest, setTabRequest] = useState<StatusTab | null>(null);
  const [pendingCategoryFilterId, setPendingCategoryFilterId] = useState<number | undefined>(undefined);

  const activeToken = getToken();

  useEffect(() => {
    const st = location.state as
      | { refreshMyListings?: number; listingsTab?: StatusTab; filterCategoryId?: number; authError?: string }
      | undefined;
    if (st?.authError) setLoginError(st.authError);
    if (st?.refreshMyListings === undefined) return;
    setListVersion((v) => v + 1);
    if (st.listingsTab) setTabRequest(st.listingsTab);
    if (st.filterCategoryId !== undefined) setPendingCategoryFilterId(st.filterCategoryId);
  }, [location.key, location.state]);

  useEffect(() => {
    if (!activeToken) return;
    fetchMe(activeToken)
      .then((m) => setMe(m as { full_name?: string }))
      .catch(() => setMe(null));
  }, [activeToken, tick]);

  async function onLogin(e: React.FormEvent) {
    e.preventDefault();
    setLoginError(null);
    try {
      await login(email, password);
      setTick((n) => n + 1);
    } catch (err) {
      setLoginError(err instanceof Error ? err.message : 'Ошибка входа');
    }
  }

  function logout() {
    setToken(null);
    setMe(null);
    setTick((n) => n + 1);
  }

  return (
    <div className="app-shell">
      <header className="app-header">
        <Link to="/" className="logo link-logo">
          Temshik
        </Link>
        <nav className="nav-icons" aria-label="Действия">
          <button type="button" className="icon-btn" title="Уведомления" aria-label="Уведомления">
            🔔
          </button>
          <button type="button" className="icon-btn" title="Настройки" aria-label="Настройки">
            ⚙
          </button>
        </nav>
      </header>

      <main className="app-main">
        {!activeToken ? (
          <form className="login-form" onSubmit={onLogin}>
            <h2>Вход</h2>
            <label>
              Email
              <input value={email} onChange={(e) => setEmail(e.target.value)} type="email" required />
            </label>
            <label>
              Пароль
              <input
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                type="password"
                required
              />
            </label>
            {loginError && <p className="ml-error">{loginError}</p>}
            <button type="submit">Войти</button>
          </form>
        ) : (
          <>
            <div className="profile-head">
              <div className="avatar-placeholder" aria-hidden />
              <div>
                <div className="profile-name">{me?.full_name || 'Пользователь'}</div>
                <button type="button" className="linkish" onClick={logout}>
                  Выйти
                </button>
              </div>
            </div>
            <MyListings
              token={activeToken}
              refreshKey={listVersion}
              tabRequest={tabRequest}
              onTabRequestConsumed={() => setTabRequest(null)}
              pendingCategoryFilterId={pendingCategoryFilterId}
              onPendingCategoryFilterConsumed={() => setPendingCategoryFilterId(undefined)}
            />
          </>
        )}
      </main>

      <footer className="bottom-nav" role="navigation">
        <Link to="/" className="bottom-nav-item">
          Главная
        </Link>
        <Link to="/listings/new" className="bottom-nav-item">
          Подать
        </Link>
        <span className="bottom-nav-item bottom-nav-item--active">Профиль</span>
      </footer>
    </div>
  );
}
