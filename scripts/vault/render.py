"""Rendu Markdown des notes generees. Seul endroit ou l'ordre est fixe."""

from __future__ import annotations

from .model import PackageInfo, WiringReport

BANNIERE = (
    "<!-- GENERE par scripts/vault/generate_map.py - ne pas editer a la main. "
    "Toute modification sera ecrasee a la prochaine generation. -->"
)


def slug(key: str) -> str:
    """Transforme une cle de paquet en nom de note Obsidian."""
    return key.replace("/", "-")


def _section(titre: str, elements: list[str]) -> list[str]:
    return ["", f"## {titre}", "", *(elements or ["- (rien)"])]


def render_package(pkg: PackageInfo) -> str:
    total = sum(fichier.loc for fichier in pkg.files)
    lignes = [
        BANNIERE,
        "",
        f"# {pkg.key}",
        "",
        f"Couche **{pkg.kind}** - {len(pkg.files)} fichiers, {total} lignes.",
    ]
    lignes += _section(
        "Fichiers",
        [f"- `{f.path}` ({f.loc} l.)" for f in sorted(pkg.files, key=lambda f: f.path)],
    )
    lignes += _section(
        "Depend de", [f"- [[{slug(k)}]]" for k in sorted(pkg.imports_out)]
    )
    lignes += _section(
        "Utilise par", [f"- [[{slug(k)}]]" for k in sorted(pkg.imports_in)]
    )
    return "\n".join(lignes) + "\n"


def render_wiring(rapport: WiringReport) -> str:
    lignes = [
        BANNIERE,
        "",
        "# Cablage dependency_injector",
        "",
        "## Services declares",
        "",
        "| Chemin | Type | Cible |",
        "| --- | --- | --- |",
    ]
    for fournisseur in sorted(rapport.providers, key=lambda p: p.chemin):
        lignes.append(
            f"| `{fournisseur.chemin}` | {fournisseur.nature} | `{fournisseur.cible}` |"
        )
    lignes += [
        "",
        "## Sites d'injection",
        "",
        "| Fichier | Service injecte |",
        "| --- | --- |",
    ]
    for consommateur in sorted(
        rapport.consumers, key=lambda c: (c.fichier, c.provider)
    ):
        lignes.append(f"| `{consommateur.fichier}` | `{consommateur.provider}` |")
    return "\n".join(lignes) + "\n"


def render_index(paquets: list[PackageInfo]) -> str:
    lignes = [
        BANNIERE,
        "",
        "# Carte du code",
        "",
        "Notes generees, une par repertoire.",
        "",
    ]
    for couche in ("backend", "frontend"):
        lignes += [f"## {couche}", ""]
        # PackageInfo n'est pas ordonnable : le tri passe forcement par une cle.
        concernes = sorted(
            (p for p in paquets if p.kind == couche), key=lambda p: p.key
        )
        for pkg in concernes:
            lignes.append(f"- [[{slug(pkg.key)}]]")
        lignes.append("")
    lignes.append("Voir aussi [[cablage-di]].")
    return "\n".join(lignes) + "\n"
