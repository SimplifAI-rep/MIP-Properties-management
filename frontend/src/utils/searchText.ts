/** Case-insensitive substring match across one or more text fields. */
export function matchesSearch(
  query: string,
  parts: Array<string | number | null | undefined>,
): boolean {
  const q = query.trim().toLowerCase();
  if (!q) return true;
  return parts.some((part) => {
    if (part == null || part === '') return false;
    return String(part).toLowerCase().includes(q);
  });
}
