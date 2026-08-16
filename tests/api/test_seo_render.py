import json

from animetix.seo.metadata import PageMetadata, absolute_url
from animetix.seo.render import render_head


def _meta(**overrides):
    base = dict(
        title="Explorer le catalogue — Animetix",
        description="Parcourez plus de six mille animes, mangas et films.",
        canonical="https://animetix.xyz/fr/explore/",
        alternates={
            "fr": "https://animetix.xyz/fr/explore/",
            "en": "https://animetix.xyz/en/explore/",
            "x-default": "https://animetix.xyz/fr/explore/",
        },
    )
    base.update(overrides)
    return PageMetadata(**base)


def test_absolute_url_forces_https_and_the_configured_domain():
    assert absolute_url("/fr/explore/") == "https://animetix.xyz/fr/explore/"


def test_every_rendered_node_is_marked_as_coming_from_the_server():
    html = render_head(_meta(jsonld=[{"@type": "TVSeries"}]))
    opens = sum(html.count(f"<{tag} ") for tag in ("title", "meta", "link", "script"))
    # Le marqueur est le seul moyen pour le client de savoir quoi retirer.
    assert opens > 0
    assert html.count('data-seo="server"') == opens


def test_the_block_carries_title_description_canonical_and_alternates():
    html = render_head(_meta())
    assert '<title data-seo="server">Explorer le catalogue — Animetix</title>' in html
    assert (
        'name="description" content="Parcourez plus de six mille animes, mangas et films."'
        in html
    )
    assert 'rel="canonical" href="https://animetix.xyz/fr/explore/"' in html
    assert (
        'rel="alternate" hreflang="en" href="https://animetix.xyz/en/explore/"' in html
    )
    assert (
        'rel="alternate" hreflang="x-default" href="https://animetix.xyz/fr/explore/"'
        in html
    )


def test_open_graph_and_twitter_cards_are_emitted():
    html = render_head(_meta())
    assert 'property="og:title" content="Explorer le catalogue — Animetix"' in html
    assert 'property="og:url" content="https://animetix.xyz/fr/explore/"' in html
    assert 'property="og:type" content="website"' in html
    assert 'name="twitter:card" content="summary_large_image"' in html


def test_a_quote_in_the_title_cannot_break_out_of_the_attribute():
    html = render_head(_meta(title='Le "Nexus" & moi'))
    assert 'content="Le &quot;Nexus&quot; &amp; moi"' in html
    assert 'content="Le "Nexus"' not in html


def test_json_ld_is_embedded_and_cannot_close_its_own_script_tag():
    payload = {
        "@context": "https://schema.org",
        "@type": "TVSeries",
        "name": "</script><script>x",
    }
    html = render_head(_meta(jsonld=[payload]))
    assert '<script data-seo="server" type="application/ld+json">' in html
    # Une seule fermeture de script : celle que nous écrivons.
    assert html.count("</script>") == 1
    body = html.split('type="application/ld+json">')[1].split("</script>")[0]
    assert json.loads(body)["name"] == "</script><script>x"
