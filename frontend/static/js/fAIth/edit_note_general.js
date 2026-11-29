// Fill the edit modal for a note with no selected text, with the note the pencil button belongs to
document.getElementById('editNoteGeneralModal').addEventListener('show.bs.modal', function (event)
{
    const button = event.relatedTarget;
    document.getElementById('editNoteGeneralId').value = button.dataset.noteId;
    document.getElementById('editNoteGeneral').value = button.dataset.noteText;
});
