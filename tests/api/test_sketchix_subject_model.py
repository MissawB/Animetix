"""Tests du modele SketchixSubject (cases de manga pour le mode Sketchix)."""

import pytest
from animetix.models import SketchixSubject
from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction


def _mk(i, source_ref=None):
    return SketchixSubject.objects.create(
        kind="manga",
        title=f"Manga {i}",
        series_slug=f"manga-{i}",
        external_id=str(i),
        image=ContentFile(b"jpeg", name=f"p{i}.jpg"),
        caption="c",
        rank=i,
        source_ref=source_ref or f"manga-{i}/000.jpg#f0",
    )


@pytest.mark.django_db
def test_pool_orders_by_rank_limits_and_excludes_titles():
    for i in (5, 1, 3, 2, 4):
        _mk(i)
    got = [
        s.rank
        for s in SketchixSubject.pool("manga", limit=3, exclude_titles={"Manga 2"})
    ]
    assert got == [1, 3, 4]


@pytest.mark.django_db
def test_source_ref_is_unique():
    _mk(1)
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            _mk(2, source_ref="manga-1/000.jpg#f0")
