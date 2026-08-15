"""Permission partagee par plusieurs modules du paquet social.

`IsCreatorOrReadOnly` sert aux clubs ET aux fusions creatives. La laisser
dans l'un des deux aurait cree un couplage arbitraire entre eux.
"""

from rest_framework import permissions


class IsCreatorOrReadOnly(permissions.BasePermission):
    """Permission personnalisée pour autoriser uniquement les créateurs à modifier ou supprimer un objet."""

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        return obj.creator == request.user
