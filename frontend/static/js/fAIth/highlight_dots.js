// Color each note's dot in the notes list from its data-note-dot-color value
document.querySelectorAll('.highlight-dot[data-note-dot-color]').forEach(dot =>
{
    dot.style.backgroundColor = dot.dataset.noteDotColor;
});
