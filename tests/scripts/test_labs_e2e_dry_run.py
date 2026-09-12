"""La table de la sonde doit rester alignée sur l'urlconf : une route qui ne
résout plus rougit ici, sans lancer un seul modèle."""

from django.urls import resolve

from scripts.probe.labs_e2e import PROBES, dry_run


def test_every_probe_route_resolves():
    for probe in PROBES:
        resolve(f"/api/v1/{probe.route}")  # lève Resolver404 sinon


def test_group_and_only_filters_are_cumulative():
    """`--group A --group B` doit lancer A ET B : le premier jet ne gardait que
    le dernier `--group` (mesuré : A+B demandés, B seul lancé)."""
    from scripts.probe.labs_e2e import select_probes

    ab = select_probes(PROBES, groups=["A", "B"], only=[])
    assert {p.group for p in ab} == {"A", "B"}
    assert select_probes(PROBES, groups=[], only=[]) == PROBES
    seul = select_probes(PROBES, groups=["C"], only=["s2s"])
    assert [p.lab for p in seul] == ["s2s"]


def test_the_table_covers_the_three_groups():
    groups = {p.group for p in PROBES}
    assert groups == {"A", "B", "C"}
    assert len([p for p in PROBES if p.group == "C"]) >= 11


def test_dry_run_reports_missing_fixtures(tmp_path):
    problems = dry_run(fixtures_dir=tmp_path / "vide", generate=False)
    assert any("manga_page.png" in p for p in problems)


def test_dry_run_is_clean_when_fixtures_are_generated(tmp_path):
    problems = dry_run(fixtures_dir=tmp_path, generate=True)
    assert [p for p in problems if "clip.mp4" not in p] == []
