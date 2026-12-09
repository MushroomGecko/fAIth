// Konva drawing overlay for #versesScroll.
// Toggling Draw Mode switches pointer-events on the overlay so scrolling and text highlighting work normally when off.
const versesScroll = document.getElementById('versesScroll');
const versesDrawOverlay = document.getElementById('versesDrawOverlay');
const drawToggleBtn = document.getElementById('drawToggleBtn');
const drawColorPicker = document.getElementById('drawColorPicker');
const drawSizeInput = document.getElementById('drawSizeInput');
const drawPenBtn = document.getElementById('drawPenBtn');
const drawLineBtn = document.getElementById('drawLineBtn');
const drawArrowBtn = document.getElementById('drawArrowBtn');
const drawEllipseBtn = document.getElementById('drawEllipseBtn');
const drawEraserBtn = document.getElementById('drawEraserBtn');
const drawUndoBtn = document.getElementById('drawUndoBtn');
const drawRedoBtn = document.getElementById('drawRedoBtn');
const drawClearBtn = document.getElementById('drawClearBtn');

const drawToolButtons = {
    pen: drawPenBtn,
    line: drawLineBtn,
    arrow: drawArrowBtn,
    ellipse: drawEllipseBtn,
    eraser: drawEraserBtn,
};

const MIN_DRAW_SIZE = 1;
const MAX_DRAW_SIZE = 64;
const DEFAULT_DRAW_SIZE = 3;

const drawStage = new Konva.Stage({
    container: 'versesDrawOverlay',
    width: versesScroll.clientWidth,
    height: versesScroll.clientHeight,
});

const drawLayer = new Konva.Layer();
drawStage.add(drawLayer);

// Separate non-listening layer for the pen/eraser size cursor so it never interferes with drawn strokes
const cursorLayer = new Konva.Layer({ listening: false });
const drawCursor = new Konva.Circle({
    visible: false,
    listening: false,
});
cursorLayer.add(drawCursor);
drawStage.add(cursorLayer);

let drawEnabled = false;
let activeTool = 'pen';
let isDrawing = false;
let currentShape = null;
let drawStartPos = null;
const undoStack = [];
const redoStack = [];

function getDrawSize()
{
    const parsed = parseInt(drawSizeInput.value, 10);
    if (Number.isNaN(parsed))
    {
        return DEFAULT_DRAW_SIZE;
    }
    return Math.min(MAX_DRAW_SIZE, Math.max(MIN_DRAW_SIZE, parsed));
}

function usesCircleCursor()
{
    return activeTool === 'pen' || activeTool === 'eraser';
}

function updateOverlayCursor()
{
    if (!drawEnabled)
    {
        versesDrawOverlay.style.cursor = 'default';
    }
    else if (usesCircleCursor())
    {
        versesDrawOverlay.style.cursor = 'none';
    }
    else
    {
        versesDrawOverlay.style.cursor = 'crosshair';
    }
}

function updateHistoryButtons()
{
    drawUndoBtn.disabled = !drawEnabled || undoStack.length === 0;
    drawRedoBtn.disabled = !drawEnabled || redoStack.length === 0;
    drawClearBtn.disabled = !drawEnabled || drawLayer.getChildren().length === 0;
}

function discardRedoHistory()
{
    while (redoStack.length > 0)
    {
        const action = redoStack.pop();
        if (action.type === 'add')
        {
            action.shape.destroy();
        }
    }
}

// Keep the overlay matched to the visible area of #versesScroll (excluding scrollbars)
function resizeDrawStage()
{
    drawStage.width(versesScroll.clientWidth);
    drawStage.height(versesScroll.clientHeight);
}

// Shift the Konva layer in sync with #versesScroll so drawings stay aligned with the verses
function syncDrawLayerScroll()
{
    drawLayer.y(-versesScroll.scrollTop);
}

function updateDrawCursorStyle()
{
    const size = getDrawSize();
    if (activeTool === 'eraser')
    {
        drawCursor.radius(Math.max(size / 2, 2));
        drawCursor.fill('rgba(255, 255, 255, 0.35)');
        drawCursor.stroke('#495057');
        drawCursor.strokeWidth(1.5);
    }
    else
    {
        drawCursor.radius(Math.max(size / 2, 2));
        drawCursor.fill(drawColorPicker.value);
        drawCursor.stroke('#000000');
        drawCursor.strokeWidth(0.75);
    }
}

function updateDrawCursorPosition()
{
    if (!drawEnabled || !usesCircleCursor())
    {
        drawCursor.visible(false);
        return;
    }
    const pos = drawStage.getPointerPosition();
    if (!pos)
    {
        return;
    }
    drawCursor.position(pos);
    drawCursor.visible(true);
}

function hideDrawCursor()
{
    drawCursor.visible(false);
}

function setDrawTool(tool)
{
    activeTool = tool;
    Object.entries(drawToolButtons).forEach(function ([name, button])
    {
        const isActive = name === activeTool;
        button.classList.toggle('btn-primary', isActive);
        button.classList.toggle('btn-secondary', !isActive);
    });
    updateDrawCursorStyle();
    updateOverlayCursor();
    if (!usesCircleCursor())
    {
        hideDrawCursor();
    }
}

function toggleDrawMode()
{
    drawEnabled = !drawEnabled;
    versesDrawOverlay.style.pointerEvents = drawEnabled ? 'auto' : 'none';
    drawColorPicker.disabled = !drawEnabled;
    drawSizeInput.disabled = !drawEnabled;
    Object.values(drawToolButtons).forEach(function (button)
    {
        button.disabled = !drawEnabled;
    });
    if (!drawEnabled)
    {
        hideDrawCursor();
    }
    updateOverlayCursor();
    updateHistoryButtons();
    drawToggleBtn.textContent = drawEnabled ? 'Draw: On' : 'Draw: Off';
    drawToggleBtn.classList.toggle('btn-success', drawEnabled);
    drawToggleBtn.classList.toggle('btn-secondary', !drawEnabled);
}

function undoDrawing()
{
    if (undoStack.length === 0)
    {
        return;
    }
    const action = undoStack.pop();
    if (action.type === 'clear')
    {
        action.shapes.forEach(function (shape)
        {
            drawLayer.add(shape);
        });
    }
    else
    {
        action.shape.remove();
    }
    redoStack.push(action);
    updateHistoryButtons();
}

function redoDrawing()
{
    if (redoStack.length === 0)
    {
        return;
    }
    const action = redoStack.pop();
    if (action.type === 'clear')
    {
        action.shapes.forEach(function (shape)
        {
            shape.remove();
        });
    }
    else
    {
        drawLayer.add(action.shape);
    }
    undoStack.push(action);
    updateHistoryButtons();
}

function clearDrawing()
{
    const shapes = drawLayer.getChildren().slice();
    if (shapes.length === 0)
    {
        return;
    }
    discardRedoHistory();
    shapes.forEach(function (shape)
    {
        shape.remove();
    });
    undoStack.push({ type: 'clear', shapes: shapes });
    updateHistoryButtons();
}

function startDrawing(event)
{
    if (!drawEnabled)
    {
        return;
    }
    event.evt.preventDefault();
    isDrawing = true;

    const pos = drawLayer.getRelativePointerPosition();
    if (!pos)
    {
        return;
    }
    drawStartPos = pos;

    // Starting a new shape discards any redo history
    discardRedoHistory();

    const size = getDrawSize();
    const color = drawColorPicker.value;

    if (activeTool === 'arrow')
    {
        currentShape = new Konva.Arrow({
            points: [pos.x, pos.y, pos.x, pos.y],
            stroke: color,
            fill: color,
            strokeWidth: size,
            pointerLength: Math.max(8, size * 3),
            pointerWidth: Math.max(7, size * 2.5),
            lineCap: 'round',
            lineJoin: 'round',
        });
    }
    else if (activeTool === 'ellipse')
    {
        currentShape = new Konva.Ellipse({
            x: pos.x,
            y: pos.y,
            radiusX: 0,
            radiusY: 0,
            stroke: color,
            strokeWidth: size,
        });
    }
    else
    {
        currentShape = new Konva.Line({
            stroke: color,
            strokeWidth: size,
            globalCompositeOperation: activeTool === 'eraser' ? 'destination-out' : 'source-over',
            lineCap: 'round',
            lineJoin: 'round',
            points: [pos.x, pos.y, pos.x, pos.y],
        });
    }

    drawLayer.add(currentShape);
    undoStack.push({ type: 'add', shape: currentShape });
    updateHistoryButtons();
}

function continueDrawing(event)
{
    if (!isDrawing || !currentShape || !drawStartPos)
    {
        return;
    }
    event.evt.preventDefault();

    const pos = drawLayer.getRelativePointerPosition();
    if (!pos)
    {
        return;
    }

    if (activeTool === 'arrow' || activeTool === 'line')
    {
        currentShape.points([drawStartPos.x, drawStartPos.y, pos.x, pos.y]);
    }
    else if (activeTool === 'ellipse')
    {
        currentShape.x((drawStartPos.x + pos.x) / 2);
        currentShape.y((drawStartPos.y + pos.y) / 2);
        currentShape.radiusX(Math.abs(pos.x - drawStartPos.x) / 2);
        currentShape.radiusY(Math.abs(pos.y - drawStartPos.y) / 2);
    }
    else
    {
        currentShape.points(currentShape.points().concat([pos.x, pos.y]));
    }
}

function stopDrawing()
{
    isDrawing = false;
    currentShape = null;
    drawStartPos = null;
}

new ResizeObserver(resizeDrawStage).observe(versesScroll);
versesScroll.addEventListener('scroll', syncDrawLayerScroll);
drawToggleBtn.addEventListener('click', toggleDrawMode);
Object.entries(drawToolButtons).forEach(function ([name, button])
{
    button.addEventListener('click', function ()
    {
        setDrawTool(name);
    });
});
drawUndoBtn.addEventListener('click', undoDrawing);
drawRedoBtn.addEventListener('click', redoDrawing);
drawClearBtn.addEventListener('click', clearDrawing);
drawSizeInput.addEventListener('input', updateDrawCursorStyle);
drawColorPicker.addEventListener('input', function ()
{
    if (activeTool === 'eraser')
    {
        setDrawTool('pen');
    }
    else
    {
        updateDrawCursorStyle();
    }
});

drawStage.on('mousedown touchstart', startDrawing);
drawStage.on('mousemove touchmove', continueDrawing);
drawStage.on('mousemove mouseenter', updateDrawCursorPosition);
drawStage.on('mouseleave touchstart', hideDrawCursor);
drawStage.on('mouseup touchend', stopDrawing);
window.addEventListener('mouseup', stopDrawing);
window.addEventListener('touchend', stopDrawing);

setDrawTool('pen');
updateHistoryButtons();
syncDrawLayerScroll();
