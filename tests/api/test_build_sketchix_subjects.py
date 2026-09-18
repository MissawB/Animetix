"""L'ingestion MangaZero : la case dominante, la correspondance de série,
l'idempotence — sur une fixture, storage local, sans réseau."""

import json
from unittest.mock import MagicMock

import pytest
from animetix.management.commands import build_sketchix_subjects as cmd
from animetix.models import SketchixSubject
from django.core.management import call_command
from PIL import Image


def _page(frames):
    return {"image_path": "one-piece/000.jpg", "frames": frames}


def _frame(bbox, chars=1, dialogs=0, caption="cap"):
    return {
        "bbox": list(bbox),
        "characters": [{"id": "1", "bbox": list(bbox), "type": 0}] * chars,
        "dialogs": [{"bbox": [0, 0, 1, 1]}] * dialogs,
        "caption": caption,
    }


def test_dominant_frame_picks_largest_eligible():
    page = _page(
        [
            _frame((0, 0, 100, 100)),
            _frame((0, 0, 700, 800)),
            _frame((0, 0, 900, 900), chars=0),
        ]
    )
    assert cmd.dominant_frame(page, 1000, 1000)["bbox"] == [0, 0, 700, 800]


def test_dominant_frame_rejects_small_or_talky():
    assert (
        cmd.dominant_frame(_page([_frame((0, 0, 500, 500))]), 1000, 1000) is None
    )  # 25 % < 35 %
    assert (
        cmd.dominant_frame(_page([_frame((0, 0, 700, 800), dialogs=3)]), 1000, 1000)
        is None
    )


def test_match_series_uses_normalised_similarity():
    titles = {
        "One Piece": {"id": 13, "title": "One Piece"},
        "Berserk": {"id": 2, "title": "Berserk"},
    }
    assert cmd.match_series("one-piece", titles)["id"] == 13
    assert cmd.match_series("20th-century-boys", titles) is None


def test_match_series_reads_the_english_and_native_titles_too():
    """Mesure du 2026-09-18 sur les 48 series MangaZero : les slugs sont en
    anglais, le catalogue en romaji, et 21 series restaient sans rang --
    « attack-on-titan » ratait « Shingeki no Kyojin », « one-piece » tombait
    sur « ONE PIECE episode A » (0,64), « fullmetal-alchemist » sur « Full
    Metal Panic! » (0,69). Le catalogue porte pourtant `title_english`."""
    titles = {
        "Shingeki no Kyojin": {
            "id": 1,
            "title": "Shingeki no Kyojin",
            "title_english": "Attack on Titan",
        },
        "ONE PIECE episode A": {"id": 9, "title": "ONE PIECE episode A"},
        "ONE PIECE": {"id": 13, "title": "ONE PIECE", "title_english": "One Piece"},
        "Full Metal Panic!": {"id": 4, "title": "Full Metal Panic!"},
        "Hagane no Renkinjutsushi": {
            "id": 5,
            "title": "Hagane no Renkinjutsushi",
            "title_english": "Fullmetal Alchemist",
        },
    }
    assert cmd.match_series("attack-on-titan", titles)["id"] == 1
    assert cmd.match_series("one-piece", titles)["id"] == 13
    assert cmd.match_series("fullmetal-alchemist", titles)["id"] == 5


def test_crop_frame_bounds_to_768():
    img = Image.new("RGB", (2000, 3000), "white")
    out = cmd.crop_frame(img, [100, 100, 1900, 2900])
    assert max(out.size) == 768


@pytest.fixture
def mangazero(tmp_path):
    pages = tmp_path / "pages" / "one-piece"
    pages.mkdir(parents=True)
    Image.new("RGB", (1000, 1000), "white").save(pages / "000.jpg")
    ann = tmp_path / "annotations.json"
    ann.write_text(
        json.dumps(
            [
                _page([_frame((0, 0, 700, 800))]),
                {"image_path": "unknown/000.jpg", "frames": [_frame((0, 0, 700, 800))]},
            ]
        )
    )
    return ann, tmp_path / "pages"


@pytest.fixture
def catalog(mocker):
    cat = MagicMock()
    cat.load_data = MagicMock(
        return_value={"db": [{"id": 13, "title": "One Piece", "image": "x"}]}
    )
    container = MagicMock()
    container.core.catalog_service.return_value = cat
    mocker.patch.object(cmd, "get_container", return_value=container)


@pytest.mark.django_db
def test_command_creates_subjects_idempotently(mangazero, catalog, settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path / "media")
    ann, pages = mangazero
    call_command("build_sketchix_subjects", annotations=str(ann), pages_dir=str(pages))
    call_command("build_sketchix_subjects", annotations=str(ann), pages_dir=str(pages))
    subs = list(SketchixSubject.objects.all())
    assert len(subs) == 1
    s = subs[0]
    assert s.title == "One Piece" and s.external_id == "13" and s.rank == 0
    assert s.source_ref == "one-piece/000.jpg#f0" and s.caption == "cap"
    assert s.image.name.startswith("sketchix/manga/")


@pytest.mark.django_db
def test_image_path_outside_pages_dir_is_skipped_with_a_warning(
    tmp_path, catalog, capsys
):
    """Les annotations sont une entrée externe : un `image_path` en `../` ne
    doit jamais faire lire (ni ouvrir dans PIL) un fichier hors de
    `--pages-dir`, même quand ce fichier existe."""
    outside = tmp_path / "etc"
    outside.mkdir()
    Image.new("RGB", (1000, 1000), "white").save(outside / "x.jpg")
    pages = tmp_path / "pages"
    pages.mkdir()
    ann = tmp_path / "annotations.json"
    ann.write_text(
        json.dumps(
            [
                {"image_path": "../../etc/x.jpg", "frames": [_frame((0, 0, 700, 800))]},
                {
                    "image_path": "one-piece/../../etc/x.jpg",
                    "frames": [_frame((0, 0, 700, 800))],
                },
            ]
        )
    )
    call_command(
        "build_sketchix_subjects",
        annotations=str(ann),
        pages_dir=str(pages),
        dry_run=True,
    )
    out = capsys.readouterr()
    assert SketchixSubject.objects.count() == 0
    assert "0 case(s)" in out.out
    assert out.err.count("hors de --pages-dir") == 2
    assert "../../etc/x.jpg" in out.err


@pytest.mark.django_db
def test_dry_run_writes_nothing(mangazero, catalog, capsys):
    ann, pages = mangazero
    call_command(
        "build_sketchix_subjects",
        annotations=str(ann),
        pages_dir=str(pages),
        dry_run=True,
    )
    assert SketchixSubject.objects.count() == 0
    assert "one-piece/000.jpg#f0" in capsys.readouterr().out
