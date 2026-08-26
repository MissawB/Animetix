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

export interface LangGroup {
  lang: string;
  bindings: SourceBinding[];
}

/**
 * Range les liaisons par LANGUE, pour la popup des autres sources.
 *
 * L'axe est volontairement l'inverse de celui de la fiche. On choisit une autre
 * source parce qu'on veut lire dans une langue donnée, pas parce qu'on tient à
 * une extension ; à l'intérieur d'une langue, c'est la couverture qui départage.
 */
export function groupBindingsByLang(bindings: SourceBinding[]): LangGroup[] {
  const byLang = new Map<string, SourceBinding[]>();
  for (const binding of bindings) {
    const key = binding.lang || '??';
    const bucket = byLang.get(key);
    if (bucket) bucket.push(binding);
    else byLang.set(key, [binding]);
  }

  return [...byLang.entries()]
    .map(([lang, items]) => ({
      lang,
      bindings: [...items].sort(
        // La mieux fournie d'abord. `null` (jamais activée, donc jamais
        // comptée) descend en bas : c'est une inconnue, pas un zéro.
        (a, b) =>
          (b.chapter_count ?? -1) - (a.chapter_count ?? -1) ||
          a.source_name.localeCompare(b.source_name),
      ),
    }))
    .sort((a, b) => a.lang.localeCompare(b.lang));
}
