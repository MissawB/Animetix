"""Le filtre qui rend un dump Cloud SQL rejouable sur Neon.

Ce qui est teste ici n'est pas cosmetique : une ligne de DONNEES avalee par
le filtre produit une base silencieusement incomplete, qui passe tous les
controles superficiels. D'ou les tests sur les blocs ``COPY``.
"""

import pytest

from scripts.deploy.gcp.neon_dump_rewrite import rewrite_dump, rewrite_line


def test_strips_owner_to_postgres():
    assert rewrite_line("ALTER TABLE public.foo OWNER TO postgres;\n") is None


def test_strips_owner_to_cloudsqlsuperuser():
    assert rewrite_line("ALTER SCHEMA public OWNER TO cloudsqlsuperuser;\n") is None


def test_strips_cloudsql_grants():
    assert rewrite_line("GRANT ALL ON SCHEMA public TO cloudsqlsuperuser;\n") is None


def test_strips_create_extension():
    # l'extension vector est posee a la main sur Neon avant restauration
    line = "CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;\n"
    assert rewrite_line(line) is None


def test_strips_comment_on_extension():
    assert rewrite_line("COMMENT ON EXTENSION vector IS 'vector data type';\n") is None


def test_keeps_create_table():
    line = "CREATE TABLE public.animetix_vectorrecord (\n"
    assert rewrite_line(line) == line


def test_keeps_copy_header():
    line = "COPY public.animetix_vectorrecord (id, collection_name) FROM stdin;\n"
    assert rewrite_line(line) == line


def test_rewrite_dump_reports_what_it_dropped():
    src = [
        "CREATE TABLE public.t (id integer);\n",
        "ALTER TABLE public.t OWNER TO postgres;\n",
    ]
    kept, dropped = rewrite_dump(src)
    assert kept == ["CREATE TABLE public.t (id integer);\n"]
    assert dropped == 1


def test_data_inside_copy_block_is_never_filtered():
    """Le coeur du sujet : une donnee qui RESSEMBLE a du DDL doit survivre.

    Un synopsis d'anime peut litteralement commencer par "GRANT ALL ON ..." ;
    hors protection, le filtre supprimerait la ligne et la table arriverait
    incomplete sur Neon sans le moindre message d'erreur.
    """
    src = [
        "COPY public.animetix_mediaitem (id, synopsis) FROM stdin;\n",
        "1\tGRANT ALL ON SCHEMA public TO cloudsqlsuperuser;\n",
        "2\tALTER TABLE public.x OWNER TO postgres;\n",
        "3\tCREATE EXTENSION truc;\n",
        "\\.\n",
        "ALTER TABLE public.animetix_mediaitem OWNER TO postgres;\n",
    ]
    kept, dropped = rewrite_dump(src)
    assert kept == src[:5], "des lignes de donnees ont ete filtrees"
    assert dropped == 1, "seul le OWNER TO hors bloc COPY devait tomber"


def test_copy_block_terminator_is_recognised_exactly():
    r"""Seul un `\.` seul sur sa ligne ferme le bloc, pas une donnee qui y ressemble."""
    src = [
        "COPY public.t (id, txt) FROM stdin;\n",
        "1\t\\. pas un terminateur\n",
        "\\.\n",
        "GRANT ALL ON SCHEMA public TO cloudsqlsuperuser;\n",
    ]
    kept, dropped = rewrite_dump(src)
    assert kept == src[:3]
    assert dropped == 1


def test_drops_copy_blocks_of_cloudsql_only_schemas():
    """`google_ml` n'existe que sur Cloud SQL, cree par son extension.

    L'extension est filtree, donc le schema n'existera pas sur Neon : ses
    blocs COPY echoueraient et, sous ON_ERROR_STOP, feraient tomber toute la
    restauration. Mesure sur le dump reel du 2026-09-10 : les trois blocs
    (`auth_info`, `model_family_info`, `models`) sont vides.
    """
    src = [
        "COPY google_ml.auth_info (id, auth_type, info) FROM stdin;\n",
        "\\.\n",
        "COPY public.t (id) FROM stdin;\n",
        "1\n",
        "\\.\n",
    ]
    kept, dropped = rewrite_dump(src)
    assert kept == src[2:]
    assert dropped == 2


def test_refuses_to_silently_drop_a_non_empty_cloudsql_block():
    """Si un jour ces tables portent des donnees, il faut le savoir, pas les perdre."""
    src = [
        "COPY google_ml.models (id, provider) FROM stdin;\n",
        "1\tvertex\n",
        "\\.\n",
    ]
    with pytest.raises(ValueError, match="google_ml"):
        rewrite_dump(src)


def test_main_preserves_line_endings_byte_for_byte(tmp_path):
    """Le filtre ne doit JAMAIS retoucher les fins de ligne.

    Sous Windows, Python ouvre stdin/stdout en mode texte et traduit `\n` en
    `\r\n` : sur un dump reel de 87 903 lignes, cela ajoutait 87 143 octets,
    soit un octet par ligne, a l'interieur des blocs de donnees compris. Un
    dump n'est pas du texte a reformater, c'est un flux d'octets.
    """
    import subprocess
    import sys as _sys

    src = tmp_path / "in.sql"
    # melange deliberé : une ligne LF, une ligne CRLF, des donnees COPY
    src.write_bytes(
        b"CREATE TABLE public.t (id integer);\n"
        b"GRANT ALL ON SCHEMA public TO cloudsqlsuperuser;\r\n"
        b"COPY public.t (id, txt) FROM stdin;\n"
        b"1\tvaleur avec CRLF\r\n"
        b"2\tvaleur avec LF\n"
        b"\.\n"
    )
    expected = (
        b"CREATE TABLE public.t (id integer);\n"
        b"COPY public.t (id, txt) FROM stdin;\n"
        b"1\tvaleur avec CRLF\r\n"
        b"2\tvaleur avec LF\n"
        b"\.\n"
    )
    with open(src, "rb") as fh:
        out = subprocess.run(
            [_sys.executable, "scripts/deploy/gcp/neon_dump_rewrite.py"],
            stdin=fh,
            capture_output=True,
            check=True,
        )
    assert out.stdout == expected


def test_iter_rewrite_streams_without_buffering_everything():
    """Le job Cloud Run enchaine telechargement | filtre | psql en tube.

    Si le filtre accumulait les 236 Mio en liste, il faudrait dimensionner le
    job sur la taille du dump. Un generateur rend la memoire constante.
    """
    from scripts.deploy.gcp.neon_dump_rewrite import iter_rewrite

    def source():
        yield "CREATE TABLE public.t (id integer);\n"
        yield "ALTER TABLE public.t OWNER TO postgres;\n"
        yield "COPY public.t (id) FROM stdin;\n"
        yield "1\n"
        yield "\.\n"

    stats = {}
    gen = iter_rewrite(source(), stats)
    # consommation paresseuse : la premiere ligne sort sans lire toute la source
    assert next(gen) == "CREATE TABLE public.t (id integer);\n"
    assert list(gen) == [
        "COPY public.t (id) FROM stdin;\n",
        "1\n",
        "\.\n",
    ]
    assert stats["dropped"] == 1


def test_iter_rewrite_still_raises_on_truncated_copy_block():
    from scripts.deploy.gcp.neon_dump_rewrite import iter_rewrite

    src = ["COPY public.t (id) FROM stdin;\n", "1\n"]  # jamais ferme par \.
    with pytest.raises(ValueError, match="tronque"):
        list(iter_rewrite(src, {}))
