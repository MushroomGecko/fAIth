import logging

from django.http import HttpResponse
from django.views.decorators.csrf import csrf_protect
from ninja import Form, Router

from backend.models.drawing import Drawing
from backend.serializers.drawing import (
    DeleteDrawingInputSerializer,
    DrawingInputSerializer,
)
from fAIth.api_tags import APITags

# Set up logging
logger = logging.getLogger(__name__)

# Create router for note selected API
router = Router()


@router.post("/post_drawing", tags=[APITags.BACKEND], url_name="post_drawing")
@csrf_protect
async def post_drawing(request, payload: DrawingInputSerializer = Form(...)):
    """
    Save a drawing for a single Bible chapter.

    Args:
        request: The HTTP request (authenticated user is attached to the drawing).
        payload: Validated drawing data (collection_name, book, chapter, drawing).

    Returns:
        HttpResponse: 200 OK with a plain-text confirmation, or 401 if not signed in.
    """
    # Refuse signed-out visitors before anything is built or saved
    user = await request.auser()
    if not user.is_authenticated:
        return HttpResponse("Please sign in to save drawings.", status=401, content_type="text/plain")

    # Extract validated data from payload
    collection_name = payload.collection_name
    book = payload.book
    chapter = payload.chapter
    drawing = payload.drawing

    # If the layer has no shapes left, remove any saved drawing for this chapter
    if drawing is None:
        await Drawing.objects.filter(
            user=user,
            collection_name=collection_name,
            book=book,
            chapter=chapter,
        ).adelete()
    else:
        # Get or create the user's drawing for this chapter, then store the encrypted Konva JSON
        drawing_obj, _ = await Drawing.objects.aget_or_create(
            user=user,
            collection_name=collection_name,
            book=book,
            chapter=chapter,
        )
        drawing_obj.set_drawing(drawing.model_dump(by_alias=True, exclude_none=True))
        await drawing_obj.asave(update_fields=["encrypted_drawing", "updated_at"])

    # Return success response
    # HX-Refresh tells htmx to reload the whole page so the drawings render again
    return HttpResponse(
        "Drawing saved successfully",
        status=200,
        content_type="text/plain",
        headers={"HX-Refresh": "true"},
    )


@router.post("/delete_drawing", tags=[APITags.BACKEND], url_name="delete_drawing")
@csrf_protect
async def delete_drawing(request, payload: DeleteDrawingInputSerializer = Form(...)):
    """
    Delete one of the signed-in user's drawings.

    Args:
        request: The HTTP request (used to identify the signed-in user).
        payload: Validated delete data (collection_name, book, chapter).

    Returns:
        HttpResponse: 200 OK on success, 401 if not signed in, 404 if the drawing isn't the user's.
    """
    user = await request.auser()
    if not user.is_authenticated:
        return HttpResponse("Please sign in to delete drawings.", status=401, content_type="text/plain")

    # Filtering by user confirms ownership before anything is deleted
    drawing = await Drawing.objects.filter(
        collection_name=payload.collection_name,
        book=payload.book,
        chapter=payload.chapter,
        user=user,
    ).afirst()
    if drawing is None:
        return HttpResponse("Drawing not found.", status=404, content_type="text/plain")

    await drawing.adelete()

    return HttpResponse(
        "Drawing deleted successfully",
        status=200,
        content_type="text/plain",
        headers={"HX-Refresh": "true"},
    )
