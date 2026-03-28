import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  absoluteUrl,
  createDraftListing,
  fetchCategories,
  getToken,
  publishListing,
  setToken,
  updateDraftListing,
  uploadListingImageFile,
} from './api';
import { categoriesForForm } from './categoryConfig';

export function CreateListingPage() {
  const navigate = useNavigate();
  const token = getToken();
  const [listingId, setListingId] = useState<number | null>(null);
  /** Подмножество категорий из единого списка (совпадение slug с categoryConfig). */
  const [selectableCategories, setSelectableCategories] = useState<{ id: number; label: string }[]>([]);
  const [categoryId, setCategoryId] = useState<number>(0);
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [price, setPrice] = useState('');
  const [city, setCity] = useState('');
  const [phone, setPhone] = useState('+996');
  const [imageUrls, setImageUrls] = useState<string[]>([]);
  const [uploading, setUploading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  /** Ошибка только загрузки категорий (черновик уже создан). */
  const [categoriesError, setCategoriesError] = useState<string | null>(null);

  function isSessionExpiredError(e: unknown): boolean {
    const msg = e instanceof Error ? e.message.toLowerCase() : '';
    return msg.includes('session expired') || msg.startsWith('401:') || msg.includes('401 unauthorized');
  }

  function handleSessionExpired(e: unknown): boolean {
    if (!isSessionExpiredError(e)) return false;
    setToken(null);
    navigate('/profile', {
      replace: true,
      state: { authError: 'Сессия истекла. Войдите снова.' },
    });
    return true;
  }

  useEffect(() => {
    if (!token) {
      navigate('/profile', { replace: true });
      return;
    }
    let cancelled = false;
    setError(null);
    setCategoriesError(null);
    (async () => {
      try {
        const draft = await createDraftListing(token);
        if (cancelled) return;
        setListingId(draft.id);
      } catch (e) {
        if (!cancelled) {
          if (handleSessionExpired(e)) return;
          setError(e instanceof Error ? e.message : 'Не удалось создать черновик');
        }
        return;
      }
      try {
        const cats = await fetchCategories();
        if (cancelled) return;
        const selectable = categoriesForForm(cats);
        setSelectableCategories(selectable);
        setCategoryId((id) => {
          if (!selectable.length) return 0;
          if (id !== 0 && selectable.some((c) => c.id === id)) return id;
          return selectable[0].id;
        });
      } catch (e) {
        if (!cancelled) {
          setSelectableCategories([]);
          setCategoryId(0);
          setCategoriesError(e instanceof Error ? e.message : 'Не удалось загрузить категории');
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [token, navigate]);

  async function onPickImages(files: FileList | null) {
    if (!files?.length || !token || !listingId) return;
    setUploading(true);
    setError(null);
    try {
      const next = [...imageUrls];
      for (let i = 0; i < files.length && next.length < 10; i++) {
        const up = await uploadListingImageFile(token, files[i]);
        next.push(absoluteUrl(up.url));
      }
      setImageUrls(next);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Ошибка загрузки фото');
    } finally {
      setUploading(false);
    }
  }

  function buildPayload(requireImages: boolean) {
    const pid = Number(price);
    if (!categoryId) throw new Error('Выберите категорию');
    if (title.trim().length < 3) throw new Error('Заголовок — минимум 3 символа');
    if (description.trim().length < 10) throw new Error('Описание — минимум 10 символов');
    if (Number.isNaN(pid) || pid < 0) throw new Error('Укажите цену');
    if (city.trim().length < 2) throw new Error('Укажите город');
    if (phone.trim().length < 6) throw new Error('Укажите телефон');
    const images = imageUrls.map((url, sort_order) => ({ url, sort_order }));
    if (requireImages && !images.length) {
      throw new Error('Добавьте хотя бы одно фото для публикации');
    }
    return {
      category_id: categoryId,
      title: title.trim(),
      description: description.trim(),
      price: pid,
      currency: 'USD',
      city: city.trim(),
      contact_phone: phone.trim(),
      images,
    };
  }

  async function saveDraftOnly() {
    if (!token || !listingId) return;
    setSaving(true);
    setError(null);
    try {
      const payload = buildPayload(false);
      await updateDraftListing(token, listingId, payload);
      navigate('/profile', {
        replace: false,
        state: { refreshMyListings: Date.now(), listingsTab: 'draft', filterCategoryId: categoryId },
      });
    } catch (e) {
      if (handleSessionExpired(e)) return;
      setError(e instanceof Error ? e.message : 'Ошибка сохранения');
    } finally {
      setSaving(false);
    }
  }

  async function saveAndPublish() {
    if (!token || !listingId) return;
    setSaving(true);
    setError(null);
    try {
      const payload = buildPayload(true);
      await updateDraftListing(token, listingId, payload);
      await publishListing(token, listingId);
      navigate('/profile', {
        replace: false,
        state: { refreshMyListings: Date.now(), listingsTab: 'active', filterCategoryId: categoryId },
      });
    } catch (e) {
      if (handleSessionExpired(e)) return;
      setError(e instanceof Error ? e.message : 'Ошибка публикации');
    } finally {
      setSaving(false);
    }
  }

  if (!token) return null;

  return (
    <div className="app-shell">
      <header className="app-header">
        <Link to="/" className="logo link-logo">
          Temshik
        </Link>
        <span className="page-title-h">Post a Listing</span>
        <span className="nav-spacer" />
      </header>

      <main className="app-main create-page">
        <Link to="/profile" className="back-link">
          ← Назад в профиль
        </Link>

        {!listingId && !error && <p className="ml-muted">Подготовка черновика…</p>}
        {error && <p className="ml-error">{error}</p>}
        {listingId && categoriesError && <p className="ml-error">{categoriesError}</p>}

        {listingId && selectableCategories.length === 0 && !categoriesError && (
          <p className="ml-error">
            Каталог категорий пуст. Примените миграцию БД или проверьте slug в таблице categories — они должны
            совпадать с алиасами в <code>categoryConfig.ts</code>.
          </p>
        )}

        {listingId && selectableCategories.length > 0 && (
          <form
            className="create-form"
            onSubmit={(e) => {
              e.preventDefault();
              void saveAndPublish();
            }}
          >
            <div className="create-field">
              <span className="create-label">Категория (одна)</span>
              <div className="cat-rail-grid create-cat-rail" role="list">
                {selectableCategories.map((c) => (
                  <button
                    key={c.id}
                    type="button"
                    role="listitem"
                    className={`home-cat-tile ${categoryId === c.id ? 'home-cat-tile--active' : ''}`}
                    onClick={() => setCategoryId(c.id)}
                  >
                    <span className="home-cat-label">{c.label}</span>
                  </button>
                ))}
              </div>
            </div>

            <label className="create-field">
              Title
              <input value={title} onChange={(e) => setTitle(e.target.value)} required minLength={3} />
            </label>

            <label className="create-field">
              Description
              <textarea
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                required
                minLength={10}
                rows={4}
              />
            </label>

            <label className="create-field">
              Price (USD)
              <input
                type="number"
                min={0}
                step="0.01"
                value={price}
                onChange={(e) => setPrice(e.target.value)}
                required
              />
            </label>

            <label className="create-field">
              City
              <input value={city} onChange={(e) => setCity(e.target.value)} required minLength={2} />
            </label>

            <label className="create-field">
              Contact phone
              <input value={phone} onChange={(e) => setPhone(e.target.value)} required />
            </label>

            <div className="create-field">
              <span className="create-label">Photos (required to publish)</span>
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp"
                multiple
                disabled={uploading}
                onChange={(e) => void onPickImages(e.target.files)}
              />
              {uploading && <p className="ml-muted">Загрузка…</p>}
              <ul className="thumb-list">
                {imageUrls.map((u) => (
                  <li key={u}>
                    <img src={u} alt="" className="thumb" />
                  </li>
                ))}
              </ul>
            </div>

            <div className="create-actions">
              <button type="button" className="btn-secondary" disabled={saving} onClick={() => void saveDraftOnly()}>
                Save draft
              </button>
              <button type="submit" className="btn-primary" disabled={saving}>
                {saving ? 'Публикация…' : 'Publish'}
              </button>
            </div>
          </form>
        )}
      </main>
    </div>
  );
}
