"""Rattachement de la progression de lecture à un jeu de chapitres locaux.

Partagé par l'import de bibliothèque et la migration entre sources : les deux
ont exactement le même problème — des valeurs voulues, un jeu de chapitres
locaux, et le numéro pour seul lien entre les deux.
"""

from .library_coercion import _as_bool, _to_int


def apply_chapter_progress(user, manga, numbers):
    """Groupé PAR ŒUVRE : deux lectures (les chapitres, les progressions
    existantes) puis un `bulk_create`/`bulk_update` pour ce qui manque ou
    a changé — au lieu d'un aller-retour par chapitre. Les règles ne
    changent pas d'un iota : `max()` sur `last_page_read`,
    `is_read`/`is_bookmarked` seulement faux -> vrai, aucune ligne
    supprimée, aucun champ non mentionné réécrit, et seules les lignes
    RÉELLEMENT modifiées sont touchées.

    Rend l'ENSEMBLE des numéros DEMANDÉS qui ont trouvé un `MangaChapter`
    local — PAS un compte. Un appelant qui a aussi besoin de savoir ce qui
    N'A PAS matché (`unmatched`/`partial`) doit le déduire de ce même
    ensemble (`set(numbers) - matched`), jamais le recalculer par une
    seconde requête indépendante : les `MangaChapter` sont créés
    PARESSEUSEMENT (à l'ouverture de la liste des chapitres), donc une
    requête séparée, même dans la même transaction, pourrait voir un
    chapitre apparu entre les deux lectures et diverger de ce que cette
    fonction a réellement écrit — l'écran annoncerait alors une réussite
    sur un chapitre pour lequel rien n'a été rattaché. Un simple `len(...)`
    suffit à qui ne veut qu'un compte."""
    from animetix.models import MangaChapter, MangaReadingProgress

    chapters = list(MangaChapter.objects.filter(manga=manga, number__in=numbers.keys()))
    if not chapters:
        # Les `MangaChapter` sont créés PARESSEUSEMENT (à l'ouverture de
        # la liste des chapitres) : une œuvre tout juste retrouvée sur
        # une autre instance peut n'en avoir aucun. `post()` reporte ce
        # cas dans `partial`, pas dans `skipped` — l'œuvre elle-même
        # (favori, catégories) est bien rattachée.
        return set()
    # `select_for_update()` : verrouille les lignes existantes pour la
    # durée de la transaction. Sans lui, le `max()` plus bas se calcule en
    # Python sur une lecture non verrouillée ; une écriture concurrente
    # (le lecteur qui tourne une page dans un autre onglet PENDANT
    # l'import) entre ce SELECT et le `bulk_update` serait écrasée — un
    # recul, exactement ce que la règle centrale interdit. Les lignes
    # seront verrouillées par l'UPDATE de toute façon : ceci prend
    # simplement le verrou plus tôt, dans la même transaction. Sans effet
    # sur sqlite (tests) : `has_select_for_update` y est `False`, la
    # clause est silencieusement omise plutôt que de lever — la garantie
    # ne vaut que pour Postgres (prod), seule base réellement concurrente.
    existing = {
        row.chapter_id: row
        for row in MangaReadingProgress.objects.filter(
            user=user, chapter__in=chapters
        ).select_for_update()
    }

    to_create, to_update = [], []
    for chapter in chapters:
        wanted = numbers[chapter.number]
        wanted_page = _to_int(wanted.get("last_page_read")) or 0
        wanted_read = _as_bool(wanted.get("is_read"))
        wanted_bookmarked = _as_bool(wanted.get("is_bookmarked"))
        row = existing.get(chapter.id)
        if row is None:
            to_create.append(
                MangaReadingProgress(
                    user=user,
                    chapter=chapter,
                    last_page_read=wanted_page,
                    is_read=wanted_read,
                    is_bookmarked=wanted_bookmarked,
                )
            )
            continue
        new_page = max(row.last_page_read, wanted_page)
        new_read = row.is_read or wanted_read
        new_bookmarked = row.is_bookmarked or wanted_bookmarked
        if (new_page, new_read, new_bookmarked) == (
            row.last_page_read,
            row.is_read,
            row.is_bookmarked,
        ):
            continue
        row.last_page_read = new_page
        row.is_read = new_read
        row.is_bookmarked = new_bookmarked
        to_update.append(row)

    if to_create:
        # `ignore_conflicts=True` : `get_or_create` (avant cette réécriture
        # en bulk) attrapait l'`IntegrityError` d'une ligne (user,
        # chapitre) apparue entre la lecture et l'écriture, et rejouait la
        # lecture. `bulk_create` nu ne le fait pas : sans ce paramètre, la
        # même course ferait échouer l'`IntegrityError` jusqu'en haut,
        # annulant toute la transaction (500) au lieu de fusionner. Avec
        # lui, la ligne concurrente gagne — exactement la sémantique de
        # fusion voulue, pas une perte.
        MangaReadingProgress.objects.bulk_create(to_create, ignore_conflicts=True)
    if to_update:
        # `bulk_update` ne déclenche pas `auto_now` sur `updated_at`,
        # exactement comme le `save(update_fields=[...])` qu'il remplace
        # (qui excluait déjà `updated_at` de la liste) : comportement
        # inchangé, pas une régression de ce round.
        MangaReadingProgress.objects.bulk_update(
            to_update, ["last_page_read", "is_read", "is_bookmarked"]
        )
    return {chapter.number for chapter in chapters}
