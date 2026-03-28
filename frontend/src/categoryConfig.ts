/**
 * Единый список категорий маркетплейса (подписи RU + соответствие slug в API).
 * Порядок и набор совпадают с формой «Post a Listing», фильтром «Категория» и логикой отображения.
 */

export type FixedCategory = {
  label: string;
  /**
   * Первый slug — канонический (именно его выставляет миграция БД); остальные — устаревшие алиасы
   * для сопоставления с уже существующими строками в `categories`.
   */
  slugs: string[];
  /** Варианты поля name в API (точное сравнение после нормализации). */
  nameAliases?: string[];
};

export const FIXED_CATEGORY_CHIPS: FixedCategory[] = [
  { label: 'Транспорт', slugs: ['transport', 'avto', 'cars'], nameAliases: ['transport', 'авто'] },
  { label: 'Недвижимость', slugs: ['nedvizhimost', 'real-estate', 'property'], nameAliases: ['real estate', 'недвижимость'] },
  { label: 'Дом и сад', slugs: ['dom-i-sad', 'home-garden', 'garden'], nameAliases: ['home and garden', 'дом'] },
  { label: 'Услуги', slugs: ['uslugi', 'services'], nameAliases: ['services', 'услуга'] },
  { label: 'Работа', slugs: ['rabota', 'jobs', 'work'], nameAliases: ['jobs', 'работа', 'work'] },
  { label: 'Личные вещи', slugs: ['lichnye-veschi', 'personal', 'clothes'], nameAliases: ['personal', 'одежда'] },
  { label: 'Животные', slugs: ['zhivotnye', 'animals', 'pets'], nameAliases: ['animals', 'pets', 'животные'] },
  {
    label: 'Детский мир',
    slugs: ['detskiy-mir', 'detskiy_mir', 'detskij-mir', 'kids', 'children', 'baby', 'toys', 'detmir'],
    nameAliases: ['kids', 'children', 'baby', 'детский мир', 'детские товары', 'детям', 'toys'],
  },
  { label: 'Спорт и хобби', slugs: ['sport-i-hobbi', 'sport', 'hobby'], nameAliases: ['sport', 'hobby', 'спорт'] },
  {
    label: 'Техника и электроника',
    slugs: ['tekhnika-i-elektronika', 'electronics', 'tech', 'elektronika', 'technic', 'gadgets'],
    nameAliases: ['electronics', 'tech', 'gadgets', 'техника и электроника', 'электроника', 'техника', 'phones'],
  },
];

/** Категории в фиксированном порядке + id из API (только совпавшие по slug). Для селекта и фильтров. */
export function orderedSelectableCategories(
  apiCategories: { id: number; slug: string }[],
): { id: number; label: string }[] {
  const labelToId = resolveCategoryIds(apiCategories);
  const out: { id: number; label: string }[] = [];
  for (const fc of FIXED_CATEGORY_CHIPS) {
    const id = labelToId.get(fc.label);
    if (id != null && id > 0) out.push({ id, label: fc.label });
  }
  return out;
}

/** Как orderedSelectableCategories, плюс число объявлений из ответа API (для главной). */
export function orderedHomeCategoryTiles(
  apiCategories: { id: number; slug: string; listings_count: number }[],
): { id: number; label: string; listings_count: number }[] {
  const byId = new Map(apiCategories.map((c) => [c.id, c.listings_count]));
  return orderedSelectableCategories(apiCategories).map((o) => ({
    ...o,
    listings_count: byId.get(o.id) ?? 0,
  }));
}

function normName(s: string): string {
  return s.trim().toLowerCase();
}

/**
 * Все 10 фиксированных категорий: сначала по slug, иначе по точному имени из API (если slug в БД нестандартный).
 */
export function fixedCategoryRowsFromApi(
  apiCategories: { id: number; name: string; slug: string }[],
): { id: number; label: string }[] {
  const bySlugResolved = orderedSelectableCategories(apiCategories);
  const byLabel = new Map(bySlugResolved.map((x) => [x.label, x]));
  const byNormName = new Map<string, { id: number; name: string; slug: string }>();
  for (const c of apiCategories) {
    const k = normName(c.name);
    if (!byNormName.has(k)) byNormName.set(k, c);
  }

  const out: { id: number; label: string }[] = [];
  for (const fc of FIXED_CATEGORY_CHIPS) {
    let row = byLabel.get(fc.label);
    if (!row) {
      const namesToTry = [fc.label, ...(fc.nameAliases ?? [])];
      for (const n of namesToTry) {
        const hit = byNormName.get(normName(n));
        if (hit) {
          row = { id: hit.id, label: fc.label };
          break;
        }
      }
    }
    if (!row) {
      for (const c of apiCategories) {
        const sl = c.slug.toLowerCase();
        if (fc.slugs.some((s) => s.toLowerCase() === sl)) {
          row = { id: c.id, label: fc.label };
          break;
        }
      }
    }
    if (row) out.push(row);
  }
  return out;
}

/**
 * Форма «Подать» и фильтр в профиле: 10 фиксированных (slug или имя), затем остальные из API.
 */
export function categoriesForForm(apiCategories: { id: number; name: string; slug: string }[]): {
  id: number;
  label: string;
}[] {
  const fixedPart = fixedCategoryRowsFromApi(apiCategories);
  const usedIds = new Set(fixedPart.map((f) => f.id));
  const rest = [...apiCategories]
    .filter((c) => !usedIds.has(c.id))
    .sort((a, b) => a.id - b.id)
    .map((c) => ({ id: c.id, label: c.name }));
  if (fixedPart.length > 0) return [...fixedPart, ...rest];
  return [...apiCategories]
    .slice()
    .sort((a, b) => a.id - b.id)
    .map((c) => ({ id: c.id, label: c.name }));
}

/** Главная: те же 10 фиксированных, что в профиле, плюс счётчики и хвост из API. */
export function homeTilesWithFallback(
  apiCategories: { id: number; name: string; slug: string; listings_count: number }[],
): { id: number; label: string; listings_count: number }[] {
  const fixedPart = fixedCategoryRowsFromApi(apiCategories);
  const countById = new Map(apiCategories.map((c) => [c.id, c.listings_count]));
  const fromFixed = fixedPart.map((f) => ({
    ...f,
    listings_count: countById.get(f.id) ?? 0,
  }));
  const fixedIds = new Set(fromFixed.map((t) => t.id));
  const rest = [...apiCategories]
    .filter((c) => !fixedIds.has(c.id))
    .sort((a, b) => a.id - b.id)
    .map((c) => ({ id: c.id, label: c.name, listings_count: c.listings_count }));
  if (fromFixed.length > 0) return [...fromFixed, ...rest];
  return [...apiCategories]
    .slice()
    .sort((a, b) => a.id - b.id)
    .map((c) => ({ id: c.id, label: c.name, listings_count: c.listings_count }));
}

export function resolveCategoryIds(
  apiCategories: { id: number; slug: string }[],
): Map<string, number | null> {
  const bySlug = new Map<string, number>();
  for (const c of apiCategories) {
    const k = c.slug.toLowerCase();
    if (!bySlug.has(k)) bySlug.set(k, c.id);
  }
  const m = new Map<string, number | null>();
  for (const fc of FIXED_CATEGORY_CHIPS) {
    let id: number | null = null;
    for (const s of fc.slugs) {
      const found = bySlug.get(s.toLowerCase());
      if (found != null) {
        id = found;
        break;
      }
    }
    m.set(fc.label, id);
  }
  return m;
}

/** Map API category id to a fixed chip label, or null if the slug is not on any chip (then UI shows «Все»). */
export function chipLabelForCategoryId(
  apiCategories: { id: number; slug: string }[],
  categoryId: number,
): string | null {
  const cat = apiCategories.find((c) => c.id === categoryId);
  if (!cat) return null;
  const slugLower = cat.slug.toLowerCase();
  for (const fc of FIXED_CATEGORY_CHIPS) {
    for (const s of fc.slugs) {
      if (s.toLowerCase() === slugLower) return fc.label;
    }
  }
  return null;
}
