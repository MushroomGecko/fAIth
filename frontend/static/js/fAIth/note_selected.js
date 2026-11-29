// Save button for a note about selected text: enabled when there is note text, a highlight, or both
const noteSelectedForm = document.getElementById('noteSelectedForm');
const noteSelectedText = document.getElementById('note');
const noteSelectedSave = noteSelectedForm.querySelector('button[type="submit"]');

function refreshNoteSelectedSave()
{
    const hasText = noteSelectedText.value.trim() !== '';
    const checkedColor = noteSelectedForm.querySelector('input[name="highlight_color"]:checked');
    const hasHighlight = checkedColor !== null && checkedColor.value !== '';
    noteSelectedSave.disabled = !(hasText || hasHighlight);
}

noteSelectedText.addEventListener('input', refreshNoteSelectedSave);
noteSelectedForm.addEventListener('change', refreshNoteSelectedSave);
refreshNoteSelectedSave();
