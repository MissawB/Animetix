"""Aligne la ligne django_site sur le domaine canonique.

``django.contrib.sites`` est installé depuis toujours, mais aucun code applicatif
ne lisait la ligne : elle portait encore le ``example.com`` posé par la migration
initiale de Django. Les vues sitemap construisent leurs URLs absolues à partir de
cette ligne — un sitemap déclarant des URLs sur un autre hôte est rejeté en
entier par Google, sans aucun symptôme côté serveur (200 OK, XML valide, zéro
indexation). Les futurs mails allauth cessent au passage de pointer vers
example.com.
"""

from django.conf import settings
from django.db import migrations

_PREVIOUS_DOMAIN = "example.com"
_PREVIOUS_NAME = "example.com"


def set_canonical_domain(apps, schema_editor):
    Site = apps.get_model("sites", "Site")
    domain = getattr(settings, "SITE_DOMAIN", "animetix.xyz")
    Site.objects.update_or_create(
        pk=settings.SITE_ID,
        defaults={"domain": domain, "name": "Animetix"},
    )


def restore_default_domain(apps, schema_editor):
    Site = apps.get_model("sites", "Site")
    Site.objects.filter(pk=settings.SITE_ID).update(
        domain=_PREVIOUS_DOMAIN, name=_PREVIOUS_NAME
    )


class Migration(migrations.Migration):
    dependencies = [
        ("sites", "0002_alter_domain_unique"),
        ("animetix", "0062_gameplaysession_details"),
    ]

    operations = [
        migrations.RunPython(set_canonical_domain, restore_default_domain),
    ]
