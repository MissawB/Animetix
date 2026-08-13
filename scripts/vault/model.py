"""Structures partagees par les scanners et le rendu de la carte du vault."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class FileEntry:
    """Un fichier source, chemin relatif a la racine du depot, en slashs avant."""

    path: str
    loc: int


@dataclass
class PackageInfo:
    """Un repertoire de code, unite de la carte generee."""

    key: str
    kind: str
    files: list[FileEntry] = field(default_factory=list)
    imports_out: set[str] = field(default_factory=set)
    imports_in: set[str] = field(default_factory=set)


@dataclass(frozen=True)
class Provider:
    """Un service declare dans le container dependency_injector.

    `nature` porte le type de provider (Singleton, Factory...). Le champ ne
    s'appelle pas `type` pour ne pas masquer le builtin.
    """

    chemin: str
    nature: str
    cible: str


@dataclass(frozen=True)
class Consumer:
    """Un site d'injection Provide[Container.<sous-container>.<service>]."""

    fichier: str
    provider: str


@dataclass
class WiringReport:
    providers: list[Provider] = field(default_factory=list)
    consumers: list[Consumer] = field(default_factory=list)
