"""Renomme `SupportTicket.ai_response` en `response`.

Le champ s'appelait `ai_response` et la page annoncait « Réponse du Protocole
Cyber » avec une icone de cerveau. Personne n'a jamais rien genere : le backend
des tickets n'existait pas (mesure du 2026-09-10) et l'arbitrage du meme jour a
ete de repondre A LA MAIN. Un champ nomme `ai_response` qui contient une reponse
humaine ferait croire au prochain lecteur qu'un generateur tourne quelque part.

ECRITE A LA MAIN, deliberement. `makemigrations` demande une confirmation
interactive pour un renommage ; sans terminal, `--no-input` prend la valeur par
defaut -- NON -- et produit un `RemoveField` + `AddField`, ce qui EFFACE le
contenu de la colonne. `RenameField` le preserve.
"""

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("animetix", "0067_wallet_refund_type"),
    ]

    operations = [
        migrations.RenameField(
            model_name="supportticket",
            old_name="ai_response",
            new_name="response",
        ),
    ]
