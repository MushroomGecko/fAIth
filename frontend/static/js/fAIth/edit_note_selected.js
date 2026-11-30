// Fill the edit modal for a note that has selected text, with the note the pencil button belongs to.
// Save is enabled when there is note text, a highlight, or both.
const editNoteSelectedModal = document.getElementById('editNoteSelectedModal');
const editNoteSelectedForm = document.getElementById('editNoteSelectedForm');
const editNoteSelectedText = document.getElementById('editNote');
const editNoteSelectedSave = editNoteSelectedForm.querySelector('button[type="submit"]');

function refreshEditNoteSelectedSave()
{
    const hasText = editNoteSelectedText.value.trim() !== '';
    const checkedColor = editNoteSelectedForm.querySelector('input[name="highlight_color"]:checked');
    const hasHighlight = checkedColor !== null && checkedColor.value !== '';
    editNoteSelectedSave.disabled = !(hasText || hasHighlight);
}

editNoteSelectedModal.addEventListener('show.bs.modal', function (event)
{
    const button = event.relatedTarget;
    document.getElementById('editNoteId').value = button.dataset.noteId;
    editNoteSelectedText.value = button.dataset.noteText;

    // Select the note's current color. A note with no color has nothing selected.
    editNoteSelectedForm.querySelectorAll('input[name="highlight_color"]').forEach(input =>
    {
        input.checked = input.value === button.dataset.noteColor;
    });
});

// The text and color are filled in after the modal opens, so check the button once it's shown
editNoteSelectedModal.addEventListener('shown.bs.modal', refreshEditNoteSelectedSave);
editNoteSelectedText.addEventListener('input', refreshEditNoteSelectedSave);
editNoteSelectedForm.addEventListener('change', refreshEditNoteSelectedSave);
refreshEditNoteSelectedSave();
