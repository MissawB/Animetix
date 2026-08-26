import type { SourceBinding } from './sourceBindingsService';

export interface ExtensionGroup {
  pkg: string;
  name: string;
  bindings: SourceBinding[];
}

/**
 * Range les liaisons par extension, puis par langue.
 *
 * L'extension qui porte la source ACTIVE remonte en tête : c'est elle qui
 * décide de ce que la liste de chapitres affiche, et l'enterrer sous dix autres
 * obligerait à la chercher.
 */
export function groupBindingsByExtension(bindings: SourceBinding[]): ExtensionGroup[] {
  const byExtension = new Map<string, SourceBinding[]>();
  for (const binding of bindings) {
    // Une liaison sans extension est sa PROPRE extension, clé sur sa source :
    // sans ça, toutes fusionneraient en une seule et l'utilisateur en perdrait.
    const key = binding.extension_pkg || `source:${binding.source_id}`;
    const bucket = byExtension.get(key);
    if (bucket) bucket.push(binding);
    else byExtension.set(key, [binding]);
  }

  const groups: ExtensionGroup[] = [...byExtension.entries()].map(([pkg, items]) => ({
    pkg,
    name: items[0].source_name,
    bindings: [...items].sort((a, b) => a.lang.localeCompare(b.lang)),
  }));

  return groups.sort((a, b) => {
    const aActive = a.bindings.some((x) => x.is_active) ? 0 : 1;
    const bActive = b.bindings.some((x) => x.is_active) ? 0 : 1;
    return aActive - bActive;
  });
}
