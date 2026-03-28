import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { absoluteUrl, fetchHome, type HomePayload, type ListingPublic } from './api';
import { homeTilesWithFallback } from './categoryConfig';

function ListingCard({ listing }: { listing: ListingPublic }) {
  const img = listing.images[0];
  return (
    <li className="home-listing-card">
      {img && <img src={absoluteUrl(img.url)} alt="" className="home-listing-img" />}
      <div className="home-listing-body">
        <div className="home-listing-title">{listing.title}</div>
        <div className="home-listing-meta">
          <span>
            {listing.price} {listing.currency}
          </span>
          {listing.city && <span>{listing.city}</span>}
        </div>
      </div>
    </li>
  );
}

export function HomePage() {
  const [selectedCategoryId, setSelectedCategoryId] = useState<number | null>(null);
  const [data, setData] = useState<HomePayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      setLoading(true);
      setError(null);
      try {
        const h = await fetchHome({
          categoryId: selectedCategoryId ?? undefined,
          itemsLimit: 48,
        });
        if (!cancelled) setData(h);
      } catch (e) {
        if (!cancelled) {
          setError(e instanceof Error ? e.message : 'Не удалось загрузить главную');
          setData(null);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [selectedCategoryId]);

  const tiles = useMemo(
    () => (data?.categories?.length ? homeTilesWithFallback(data.categories) : []),
    [data?.categories],
  );

  return (
    <div className="app-shell">
      <header className="app-header">
        <Link to="/" className="logo link-logo">
          Temshik
        </Link>
        <span className="page-title-h">Главная</span>
        <span className="nav-spacer" />
      </header>

      <main className="app-main home-main">
        <section className="home-section">
          <h2 className="home-section-title">Категории</h2>
          <div className="cat-rail-grid" role="list">
            <button
              type="button"
              role="listitem"
              className={`home-cat-tile ${selectedCategoryId === null ? 'home-cat-tile--active' : ''}`}
              onClick={() => setSelectedCategoryId(null)}
            >
              <span className="home-cat-label">Все</span>
              <span className="home-cat-count">Все объявления</span>
            </button>
            {tiles.map((t) => (
              <button
                key={t.id}
                type="button"
                role="listitem"
                className={`home-cat-tile ${selectedCategoryId === t.id ? 'home-cat-tile--active' : ''}`}
                onClick={() => setSelectedCategoryId(t.id)}
              >
                <span className="home-cat-label">{t.label}</span>
                <span className="home-cat-count">{t.listings_count.toLocaleString('ru-RU')} активн.</span>
              </button>
            ))}
          </div>
        </section>

        {error && <p className="ml-error">{error}</p>}
        {loading && <p className="ml-muted">Загрузка…</p>}

        {!loading && data && (
          <>
            <section className="home-section">
              <h2 className="home-section-title">
                Рекомендуемые
                {selectedCategoryId != null && (
                  <span className="home-filter-hint"> · по выбранной категории</span>
                )}
              </h2>
              {data.recommended.length === 0 ? (
                <p className="ml-muted">Нет объявлений</p>
              ) : (
                <ul className="home-listing-list">
                  {data.recommended.map((l) => (
                    <ListingCard key={l.id} listing={l} />
                  ))}
                </ul>
              )}
            </section>

            <section className="home-section">
              <h2 className="home-section-title">
                Новые
                {selectedCategoryId != null && (
                  <span className="home-filter-hint"> · по выбранной категории</span>
                )}
              </h2>
              {data.latest.length === 0 ? (
                <p className="ml-muted">Нет объявлений</p>
              ) : (
                <ul className="home-listing-list">
                  {data.latest.map((l) => (
                    <ListingCard key={l.id} listing={l} />
                  ))}
                </ul>
              )}
            </section>
          </>
        )}
      </main>

      <footer className="bottom-nav" role="navigation">
        <span className="bottom-nav-item bottom-nav-item--active">Главная</span>
        <Link to="/listings/new" className="bottom-nav-item">
          Подать
        </Link>
        <Link to="/profile" className="bottom-nav-item">
          Профиль
        </Link>
      </footer>
    </div>
  );
}
