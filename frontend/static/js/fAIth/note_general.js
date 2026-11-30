// Save button for a general note: enabled only when there is note text
const noteGeneralForm = document.getElementById('noteGeneralForm');
const noteGeneralText = document.getElementById('noteGeneral');
const noteGeneralSave = noteGeneralForm.querySelector('button[type="submit"]');

function refreshNoteGeneralSave()
{
    noteGeneralSave.disabled = noteGeneralText.value.trim() === '';
}

noteGeneralText.addEventListener('input', refreshNoteGeneralSave);
refreshNoteGeneralSave();
