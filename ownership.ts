export function onlyOwned<Item extends { cache_owner_id?: string }>(
  records: Item[],
  ownerId: string | null
): Item[] {
  return records.filter((item) => item.cache_owner_id === ownerId);
}
