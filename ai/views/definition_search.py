import logging
from pathlib import Path

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.template.loader import render_to_string
from django.utils.safestring import mark_safe
from django.views.decorators.csrf import csrf_protect
from ninja import Form, Router

from ai.serializers.definition_search import DefinitionSearchInputSerializer
from ai.serializers.server_text_response import ServerTextResponseSerializer
from ai.utils import (
    async_read_file,
    clean_llm_output,
    cross_references_query,
    definition_query,
    get_verse_numbers,
    stringify_cross_reference_results,
    stringify_vdb_results,
    unify_vdb_results,
)
from fAIth.api_tags import APITags

# Set up logging
logger = logging.getLogger(__name__)

# Create router for definition search API
router = Router()

# Configuration constants
MILVUS_SEARCH_LIMIT = settings.MILVUS_SEARCH_LIMIT
RAW_PROMPTS_DIRECTORY = Path("ai", "llm", "prompts")


@router.post("/definition_search", tags=[APITags.AI], url_name="definition_search")
@csrf_protect
async def post_definition_search(request: HttpRequest, payload: DefinitionSearchInputSerializer = Form(...)):
    """
    API endpoint for searching for definitions of selected text using RAG (Retrieval-Augmented Generation).

    Combines vector database search with LLM completions to provide context-aware definitions.
    The workflow: validate input -> search vector DB -> load prompts -> call LLM -> render HTML response.

    Process a selected text and return an LLM-generated definition with context.

    Workflow:
        1. Validate request payload (selected_text, verses_text, book, chapter and collection_name)
        2. Search vector database for relevant context
        3. Load and format system and user prompts
        4. Call LLM with prompts to generate response
        5. Convert markdown to HTML and render template
        6. Return HTML response to client

    Parameters:
        request: The HTTP request object containing:
            - state["milvus_db"]: Pre-initialized vector database connection
            - state["completions_obj"]: Pre-initialized LLM completions object
        payload: Validated request payload containing:
            - collection_name (str): Milvus vector collection to search
            - selected_text (str): The selected text from the user.
            - verses_text (str): The verses text from the user.
            - book (str): The book from the user.
            - chapter (str): The chapter from the user.

    Returns:
        HttpResponse: Rendered HTML template containing the LLM response.
            - 200 OK: HTML template with response_content
            - 400 Bad Request: Validation errors or missing required fields
    """
    file_directory = "definition_search"

    # Extract validated data from payload
    selected_text = payload.selected_text
    verses_text = payload.verses_text
    book = payload.book
    chapter = payload.chapter
    collection_name = payload.collection_name

    # Search vector database for relevant context
    try:
        vector_database = request.state["milvus_db"]
        # Split in half since we are using two queries
        half_limit = MILVUS_SEARCH_LIMIT // 2
        verses_results = await vector_database.search(
            collection_name=collection_name, query=verses_text, limit=half_limit
        )
        selected_text_results = await vector_database.search(
            collection_name=collection_name, query=selected_text, limit=half_limit
        )
    except Exception as e:
        logger.error(f"Error searching vector database: {e}")
        return HttpResponse(f"Error searching vector database: {e}", status=500, content_type="text/html")

    # Combine and stringify the results
    try:
        unified_results = await unify_vdb_results(verses_results + selected_text_results)
        stringified_unified_results = await stringify_vdb_results(unified_results)
    except Exception as e:
        logger.error(f"Error unifying vector database results: {e}")
        return HttpResponse(f"Error unifying vector database results: {e}", status=500, content_type="text/html")
    logger.info(f"Unified results:\n{stringified_unified_results}")

    # Get cross-references for the selected text
    try:
        verse_numbers = await get_verse_numbers(verses_text)
        if verse_numbers:
            cross_references = await cross_references_query(
                version=collection_name,
                starting_verse={
                    "book": book,
                    "chapter": chapter,
                    "verse_number": min(verse_numbers),
                },
                ending_verse={
                    "book": book,
                    "chapter": chapter,
                    "verse_number": max(verse_numbers),
                },
            )
        else:
            cross_references = []
        stringified_cross_references = await stringify_cross_reference_results(cross_references)
    except Exception as e:
        logger.error(f"Error getting cross-references: {e}")
        return HttpResponse(f"Error getting cross-references: {e}", status=500, content_type="text/html")
    logger.info(f"Cross-references:\n{stringified_cross_references}")

    # Search WordNet for relevant context
    try:
        definition_results = await definition_query(selected_text, request)
        definition_results = definition_results.strip()
    except Exception as e:
        logger.error(f"Error searching WordNet: {e}")
        return HttpResponse(f"Error searching WordNet: {e}", status=500, content_type="text/html")

    # Load system and user prompts from files and format with context
    try:
        system_prompt = await async_read_file(RAW_PROMPTS_DIRECTORY.joinpath(file_directory, "system.md"))
        user_prompt = await async_read_file(RAW_PROMPTS_DIRECTORY.joinpath(file_directory, "user.md"))
        user_prompt = user_prompt.format(
            selected_text=selected_text,
            verses_text=verses_text,
            book=book,
            chapter=chapter,
            collection_name=collection_name,
            vector_context=stringified_unified_results,
            cross_references_context=stringified_cross_references,
            definition_context=definition_results,
        )
    except Exception as e:
        logger.error(f"Error formatting user prompt: {e}")
        return HttpResponse(f"Error formatting user prompt: {e}", status=500, content_type="text/html")

    # Strip leading/trailing whitespace to ensure clean prompt formatting
    try:
        system_prompt = system_prompt.strip()
        user_prompt = user_prompt.strip()
    except Exception as e:
        logger.error(f"Error stripping whitespace: {e}")
        return HttpResponse(f"Error stripping whitespace: {e}", status=500, content_type="text/html")
    logger.info(f"System prompt:\n{system_prompt}")
    logger.info(f"User prompt:\n{user_prompt}")

    # Call LLM with prompts to generate response
    try:
        completions_obj = request.state["completions_obj"]
        result = await completions_obj.completions(system_prompt, user_prompt)
        logger.info(f"LLM result:\n{result}")
    except Exception as e:
        logger.error(f"Error generating LLM response: {e}")
        return HttpResponse(f"Error generating LLM response: {e}", status=500, content_type="text/html")

    # Convert markdown to HTML for display
    try:
        cleaned_result = await clean_llm_output(result)
        logger.info(f"Cleaned result:\n{cleaned_result}")
    except Exception as e:
        logger.error(f"Error cleaning LLM output: {e}")
        return HttpResponse(f"Error cleaning LLM output: {e}", status=500, content_type="text/html")

    # Render the response in an HTML template
    try:
        template_name = "partials/server_response_partial.html"
        context = {
            "response_content": mark_safe(cleaned_result),
        }
        rendered_template = render_to_string(template_name, context)
    except Exception as e:
        logger.error(f"Error rendering template: {e}")
        return HttpResponse(f"Error rendering template: {e}", status=500, content_type="text/html")

    # Simply validate the output
    try:
        _ = ServerTextResponseSerializer(response_content=rendered_template)
    except Exception as e:
        logger.error(f"Error validating output: {e}")
        return HttpResponse(f"Error validating output: {e}", status=500, content_type="text/html")

    # Return rendered HTML to client
    # 200 - OK
    return HttpResponse(rendered_template, status=200, content_type="text/html")
