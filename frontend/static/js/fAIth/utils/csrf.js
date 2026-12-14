function getCsrfToken()
{
    const csrfInput = document.querySelector('input[name=csrfmiddlewaretoken]');
    return csrfInput ? csrfInput.value : '';
}
