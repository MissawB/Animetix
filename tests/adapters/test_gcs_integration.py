import pytest
from animetix.models import CreativeFusion
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage


@pytest.mark.django_db
def test_django_storage_local_saving():
    # Verify that saving via default_storage works (local storage in test environment)
    file_name = "test_fusions/test_image.txt"
    content = b"fake-image-bytes"

    if default_storage.exists(file_name):
        default_storage.delete(file_name)

    saved_path = default_storage.save(file_name, ContentFile(content))
    assert default_storage.exists(saved_path)

    # Read content back
    with default_storage.open(saved_path) as f:
        read_content = f.read()
    assert read_content == content

    # Clean up
    default_storage.delete(saved_path)


@pytest.mark.django_db
def test_archetypist_task_status_view_saves_to_storage(client, django_user_model):
    # Create user and authenticate
    user = django_user_model.objects.create_user(
        username="testuser", password="password"
    )
    client.force_login(user)

    # Create a creative fusion entry
    fusion = CreativeFusion.objects.create(
        title_a="Naruto",
        title_b="One Piece",
        media_type_a="Anime",
        media_type_b="Anime",
        scenario_text="Génération en cours...",
        creator=user,
    )

    # The view reads task results from the Django cache (not Celery AsyncResult).
    fake_base64_image = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
    task_result = {
        "scenario": "A crossover between Naruto and Luffy.",
        "fusion_image": fake_base64_image,
    }

    # Set the mocked task data in Django cache since the view reads from cache
    from django.core.cache import cache  # noqa: E402

    cache.set(
        "task_result:mock-task-id",
        {"state": "SUCCESS", "ready": True, "result": task_result},
    )

    # Make GET request to the ArchetypistTaskStatusView using the correct prefix path /api/v1/
    response = client.get(
        f"/api/v1/archetypist/status/?task_id=mock-task-id&fusion_id={fusion.id}"
    )

    assert response.status_code == 200
    data = response.json()
    assert data["completed"] is True
    assert data["scenario"] == "A crossover between Naruto and Luffy."
    assert "media/fusions/fusion_" in data["image_url"]

    # Verify DB state is updated
    updated_fusion = CreativeFusion.objects.get(id=fusion.id)
    assert updated_fusion.scenario_text == "A crossover between Naruto and Luffy."
    # La base garde le NOM de fichier, l'URL se signe à la lecture (ed04d0f7 :
    # une URL signée dépasse les 500 caractères du champ et expire).
    assert updated_fusion.image_url.startswith("fusions/fusion_")
    assert data["image_url"] == default_storage.url(updated_fusion.image_url)

    # Clean up created file from default_storage
    file_name = updated_fusion.image_url.split("/media/")[-1]
    if default_storage.exists(file_name):
        default_storage.delete(file_name)

    # Clear cache
    cache.delete("task_result:mock-task-id")
