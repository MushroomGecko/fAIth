// Fill the edit modal for a note with no selected text, with the note the pencil button belongs to.
// Save is enabled only when there is note text.
const editNoteGeneralModal = document.getElementById('editNoteGeneralModal');
const editNoteGeneralForm = document.getElementById('editNoteGeneralForm');
const editNoteGeneralText = document.getElementById('editNoteGeneral');
const editNoteGeneralSave = editNoteGeneralForm.querySelector('button[type="submit"]');

function refreshEditNoteGeneralSave()
{
    editNoteGeneralSave.disabled = editNoteGeneralText.value.trim() === '';
}

editNoteGeneralModal.addEventListener('show.bs.modal', function (event)
{
    const button = event.relatedTarget;
    document.getElementById('editNoteGeneralId').value = button.dataset.noteId;
    editNoteGeneralText.value = button.dataset.noteText;
});

// The text is filled in after the modal opens, so check the button once it's shown
editNoteGeneralModal.addEventListener('shown.bs.modal', refreshEditNoteGeneralSave);
editNoteGeneralText.addEventListener('input', refreshEditNoteGeneralSave);
refreshEditNoteGeneralSave();
