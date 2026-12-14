// Konva drawing overlay for #versesScroll with character-anchored coordinates.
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
let currentShapeTool = null;
let drawStartPos = null;
let erasedInGesture = [];
let relayoutFrameId = null;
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

// --- Character-anchored coordinate helpers ---

// Collect all non-empty text nodes inside verse element p with their cumulative character offsets.
function getVerseTextSegments(p)
{
    const segments = [];
    const walker = document.createTreeWalker(p, NodeFilter.SHOW_TEXT);
    let total = 0;
    let node = walker.nextNode();
    while (node)
    {
        const len = node.nodeValue.length;
        if (len > 0)
        {
            segments.push({ node: node, start: total, end: total + len });
            total += len;
        }
        node = walker.nextNode();
    }
    return { segments: segments, totalLength: total };
}

// Measure a single character at index inside precomputed verse text segments.
// Returns null for whitespace or collapsed zero-width characters (such as line-wrap spaces).
function measureVisibleChar(segments, index)
{
    for (let i = 0; i < segments.length; i++)
    {
        const seg = segments[i];
        if (index >= seg.start && index < seg.end)
        {
            const localOffset = index - seg.start;
            const ch = seg.node.nodeValue.charAt(localOffset);
            if (/\s/.test(ch))
            {
                return null;
            }
            const range = document.createRange();
            range.setStart(seg.node, localOffset);
            range.setEnd(seg.node, localOffset + 1);
            const rect = range.getBoundingClientRect();
            if (rect.width > 0 && rect.height > 0)
            {
                return { charOffset: index, rect: rect };
            }
            return null;
        }
    }
    return null;
}

// Find the nearest visible non-whitespace character to charOffset inside verse element p.
// Avoiding whitespace prevents anchoring to collapsed 0-width spaces stuck at the right edge of a wrapped line.
function findVisibleCharInVerse(p, charOffset)
{
    const { segments, totalLength } = getVerseTextSegments(p);
    if (totalLength === 0)
    {
        return { charOffset: 0, rect: p.getBoundingClientRect() };
    }

    const base = clampValue(charOffset, 0, totalLength - 1);
    const exact = measureVisibleChar(segments, base);
    if (exact)
    {
        return exact;
    }

    for (let delta = 1; delta < totalLength; delta++)
    {
        if (base - delta >= 0)
        {
            const leftHit = measureVisibleChar(segments, base - delta);
            if (leftHit)
            {
                return leftHit;
            }
        }
        if (base + delta < totalLength)
        {
            const rightHit = measureVisibleChar(segments, base + delta);
            if (rightHit)
            {
                return rightHit;
            }
        }
    }

    return { charOffset: base, rect: p.getBoundingClientRect() };
}

// Find the geometrically closest visible non-whitespace character inside verse element p to viewport (clientX, clientY).
function findClosestVisibleCharInVerse(p, clientX, clientY)
{
    const { segments, totalLength } = getVerseTextSegments(p);
    if (totalLength === 0)
    {
        const rect = p.getBoundingClientRect();
        return { charOffset: 0, rect: rect, distSq: Infinity };
    }

    let best = null;
    let bestDistSq = Infinity;

    for (let i = 0; i < totalLength; i++)
    {
        const hit = measureVisibleChar(segments, i);
        if (!hit)
        {
            continue;
        }
        const cx = hit.rect.left + (hit.rect.width / 2);
        const cy = hit.rect.top + (hit.rect.height / 2);
        const dx = clientX - cx;
        const dy = clientY - cy;
        const distSq = (dx * dx) + (dy * dy);
        if (distSq < bestDistSq)
        {
            bestDistSq = distSq;
            best = { charOffset: hit.charOffset, rect: hit.rect, distSq: distSq };
        }
    }

    return best || { charOffset: 0, rect: p.getBoundingClientRect(), distSq: Infinity };
}

// Convert a drawLayer (x, y) point into a character-anchored coordinate { verseId, charOffset, dx, dy }.
function anchorPoint(x, y)
{
    const scrollRect = versesScroll.getBoundingClientRect();
    const clientX = scrollRect.left + x;
    const clientY = scrollRect.top + y - versesScroll.scrollTop;

    // Check the 2 vertically nearest <p> elements so clicking in a margin below a long verse
    // still picks the character directly above it rather than a shorter heading/verse below it.
    const candidates = [];
    versesScroll.querySelectorAll('p[id]').forEach(function (p)
    {
        const rect = p.getBoundingClientRect();
        const vDist = clientY < rect.top ? rect.top - clientY : (clientY > rect.bottom ? clientY - rect.bottom : 0);
        candidates.push({ p: p, vDist: vDist });
    });

    if (candidates.length === 0)
    {
        return null;
    }

    candidates.sort(function (a, b) { return a.vDist - b.vDist; });
    const topCandidates = candidates.slice(0, 2);

    let bestP = null;
    let bestVisible = null;
    topCandidates.forEach(function (candidate)
    {
        const visible = findClosestVisibleCharInVerse(candidate.p, clientX, clientY);
        if (!bestVisible || visible.distSq < bestVisible.distSq)
        {
            bestP = candidate.p;
            bestVisible = visible;
        }
    });

    const charCenterX = (bestVisible.rect.left - scrollRect.left) + (bestVisible.rect.width / 2);
    const charCenterY = (bestVisible.rect.top - scrollRect.top + versesScroll.scrollTop) + (bestVisible.rect.height / 2);
    return {
        verseId: bestP.id,
        charOffset: bestVisible.charOffset,
        dx: x - charCenterX,
        dy: y - charCenterY,
    };
}

// Resolve a character-anchored coordinate back to current drawLayer (x, y) pixels.
function resolveAnchor(anchor)
{
    if (!anchor)
    {
        return null;
    }
    const p = document.getElementById(anchor.verseId);
    if (!p || !versesScroll.contains(p))
    {
        return null;
    }
    const scrollRect = versesScroll.getBoundingClientRect();
    const visible = findVisibleCharInVerse(p, anchor.charOffset);
    const charCenterX = (visible.rect.left - scrollRect.left) + (visible.rect.width / 2);
    const charCenterY = (visible.rect.top - scrollRect.top + versesScroll.scrollTop) + (visible.rect.height / 2);
    return {
        x: charCenterX + anchor.dx,
        y: charCenterY + anchor.dy,
    };
}

// Compute and attach character anchor metadata to a finished Konva shape.
function anchorShape(shape, tool)
{
    if (tool === 'arrow' || tool === 'line')
    {
        const pts = shape.points();
        const start = anchorPoint(pts[0], pts[1]);
        const end = anchorPoint(pts[2], pts[3]);
        if (start && end)
        {
            shape.setAttr('drawAnchor', { kind: 'twoPoint', start: start, end: end });
        }
    }
    else if (tool === 'ellipse')
    {
        const center = anchorPoint(shape.x(), shape.y());
        if (center)
        {
            shape.setAttr('drawAnchor', {
                kind: 'ellipse',
                center: center,
                radiusX: shape.radiusX(),
                radiusY: shape.radiusY(),
            });
        }
    }
    else
    {
        const pts = shape.points();
        if (pts.length >= 2)
        {
            const originX = pts[0];
            const originY = pts[1];
            const origin = anchorPoint(originX, originY);
            if (origin)
            {
                const offsets = [];
                for (let i = 0; i < pts.length; i += 2)
                {
                    offsets.push(pts[i] - originX, pts[i + 1] - originY);
                }
                shape.setAttr('drawAnchor', { kind: 'freehand', origin: origin, offsets: offsets });
            }
        }
    }
}

function clampValue(value, min, max)
{
    if (max < min)
    {
        return (min + max) / 2;
    }
    return Math.min(max, Math.max(min, value));
}

// Compute the valid drawable bounds inside #versesScroll (horizontal viewport width, vertical scrollable height).
function getDrawableBounds(shape)
{
    const pad = Math.ceil((shape.strokeWidth() || 0) / 2) + 2;
    const width = Math.max(versesScroll.clientWidth, pad * 2);
    const height = Math.max(versesScroll.scrollHeight, versesScroll.clientHeight, pad * 2);
    return {
        minX: pad,
        maxX: width - pad,
        minY: pad,
        maxY: height - pad,
    };
}

// Reposition a single Konva shape from its character anchor after text reflow or resize,
// coercing it to stay within the current viewport width and scrollable content height.
function relayoutShape(shape)
{
    const anchor = shape.getAttr('drawAnchor');
    if (!anchor)
    {
        return;
    }

    const bounds = getDrawableBounds(shape);

    if (anchor.kind === 'twoPoint')
    {
        const start = resolveAnchor(anchor.start);
        const end = resolveAnchor(anchor.end);
        if (start && end)
        {
            const sx = clampValue(start.x, bounds.minX, bounds.maxX);
            const sy = clampValue(start.y, bounds.minY, bounds.maxY);
            const ex = clampValue(end.x, bounds.minX, bounds.maxX);
            const ey = clampValue(end.y, bounds.minY, bounds.maxY);
            shape.points([sx, sy, ex, ey]);
        }
    }
    else if (anchor.kind === 'ellipse')
    {
        const center = resolveAnchor(anchor.center);
        if (center)
        {
            const maxRx = Math.max(0, (bounds.maxX - bounds.minX) / 2);
            const maxRy = Math.max(0, (bounds.maxY - bounds.minY) / 2);
            const rx = Math.min(anchor.radiusX, maxRx);
            const ry = Math.min(anchor.radiusY, maxRy);
            const cx = clampValue(center.x, bounds.minX + rx, bounds.maxX - rx);
            const cy = clampValue(center.y, bounds.minY + ry, bounds.maxY - ry);
            shape.x(cx);
            shape.y(cy);
            shape.radiusX(rx);
            shape.radiusY(ry);
        }
    }
    else if (anchor.kind === 'freehand')
    {
        const origin = resolveAnchor(anchor.origin);
        if (origin)
        {
            let minX = Infinity;
            let maxX = -Infinity;
            let minY = Infinity;
            let maxY = -Infinity;
            for (let i = 0; i < anchor.offsets.length; i += 2)
            {
                const px = origin.x + anchor.offsets[i];
                const py = origin.y + anchor.offsets[i + 1];
                if (px < minX) minX = px;
                if (px > maxX) maxX = px;
                if (py < minY) minY = py;
                if (py > maxY) maxY = py;
            }

            const availW = Math.max(1, bounds.maxX - bounds.minX);
            const availH = Math.max(1, bounds.maxY - bounds.minY);
            const strokeW = maxX - minX;
            const strokeH = maxY - minY;
            const scaleX = strokeW > availW ? availW / strokeW : 1;
            const scaleY = strokeH > availH ? availH / strokeH : 1;

            const scaledMinX = origin.x + (minX - origin.x) * scaleX;
            const scaledMaxX = origin.x + (maxX - origin.x) * scaleX;
            const scaledMinY = origin.y + (minY - origin.y) * scaleY;
            const scaledMaxY = origin.y + (maxY - origin.y) * scaleY;

            let shiftX = 0;
            if (scaledMinX < bounds.minX) shiftX = bounds.minX - scaledMinX;
            else if (scaledMaxX > bounds.maxX) shiftX = bounds.maxX - scaledMaxX;

            let shiftY = 0;
            if (scaledMinY < bounds.minY) shiftY = bounds.minY - scaledMinY;
            else if (scaledMaxY > bounds.maxY) shiftY = bounds.maxY - scaledMaxY;

            const pts = [];
            for (let i = 0; i < anchor.offsets.length; i += 2)
            {
                pts.push(
                    origin.x + anchor.offsets[i] * scaleX + shiftX,
                    origin.y + anchor.offsets[i + 1] * scaleY + shiftY
                );
            }
            shape.points(pts);
        }
    }
}

function relayoutAllShapes()
{
    drawLayer.getChildren().forEach(relayoutShape);
}

// --- Stage sizing, scroll sync, and cursor ---

// Keep the overlay matched to the visible area of #versesScroll (excluding scrollbars) and re-align anchored shapes
function resizeDrawStage()
{
    drawStage.width(versesScroll.clientWidth);
    drawStage.height(versesScroll.clientHeight);
    syncDrawLayerScroll();
    relayoutAllShapes();
}

// Coalesce rapid viewport/orientation/DOM updates into a single post-reflow relayout pass
function scheduleRelayout()
{
    if (relayoutFrameId !== null)
    {
        return;
    }
    relayoutFrameId = requestAnimationFrame(function ()
    {
        relayoutFrameId = null;
        resizeDrawStage();
    });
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
    if (versesDrawOverlay.dataset.isAuthenticated !== 'true')
    {
        return;
    }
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

// --- Object eraser hit-testing ---

function pointToSegmentDistSq(px, py, x1, y1, x2, y2)
{
    const dx = x2 - x1;
    const dy = y2 - y1;
    const lenSq = (dx * dx) + (dy * dy);
    if (lenSq === 0)
    {
        return ((px - x1) * (px - x1)) + ((py - y1) * (py - y1));
    }
    const t = clampValue(((px - x1) * dx + (py - y1) * dy) / lenSq, 0, 1);
    const projX = x1 + (t * dx);
    const projY = y1 + (t * dy);
    return ((px - projX) * (px - projX)) + ((py - projY) * (py - projY));
}

function shapeHitsEraser(shape, cx, cy, eraserRadius)
{
    const hitRadius = eraserRadius + ((shape.strokeWidth() || 0) / 2);
    const hitRadiusSq = hitRadius * hitRadius;

    if (shape instanceof Konva.Ellipse)
    {
        const rx = shape.radiusX();
        const ry = shape.radiusY();
        const dx = cx - shape.x();
        const dy = cy - shape.y();
        if (rx <= 0 || ry <= 0)
        {
            return ((dx * dx) + (dy * dy)) <= hitRadiusSq;
        }
        // Check if the pointer lies within hitRadius of the ellipse outline
        const outerX = rx + hitRadius;
        const outerY = ry + hitRadius;
        const innerX = Math.max(0, rx - hitRadius);
        const innerY = Math.max(0, ry - hitRadius);
        const insideOuter = ((dx * dx) / (outerX * outerX)) + ((dy * dy) / (outerY * outerY)) <= 1;
        if (!insideOuter)
        {
            return false;
        }
        if (innerX === 0 || innerY === 0)
        {
            return true;
        }
        const outsideInner = ((dx * dx) / (innerX * innerX)) + ((dy * dy) / (innerY * innerY)) >= 1;
        return outsideInner;
    }

    const pts = typeof shape.points === 'function' ? shape.points() : null;
    if (!pts || pts.length < 2)
    {
        return false;
    }
    if (pts.length === 2)
    {
        return pointToSegmentDistSq(cx, cy, pts[0], pts[1], pts[0], pts[1]) <= hitRadiusSq;
    }
    for (let i = 0; i < pts.length - 2; i += 2)
    {
        if (pointToSegmentDistSq(cx, cy, pts[i], pts[i + 1], pts[i + 2], pts[i + 3]) <= hitRadiusSq)
        {
            return true;
        }
    }
    return false;
}

function eraseShapesAt(pos)
{
    const eraserRadius = Math.max(getDrawSize() / 2, 4);
    const children = drawLayer.getChildren().slice();
    let erasedAny = false;
    children.forEach(function (shape)
    {
        if (shapeHitsEraser(shape, pos.x, pos.y, eraserRadius))
        {
            shape.remove();
            erasedInGesture.push(shape);
            erasedAny = true;
        }
    });
    if (erasedAny)
    {
        updateHistoryButtons();
    }
}

function undoDrawing()
{
    if (undoStack.length === 0)
    {
        return;
    }
    const action = undoStack.pop();
    if (action.type === 'clear' || action.type === 'erase')
    {
        action.shapes.forEach(function (shape)
        {
            drawLayer.add(shape);
            relayoutShape(shape);
        });
    }
    else
    {
        action.shape.remove();
    }
    redoStack.push(action);
    updateHistoryButtons();
    syncDrawingToServer();
}

function redoDrawing()
{
    if (redoStack.length === 0)
    {
        return;
    }
    const action = redoStack.pop();
    if (action.type === 'clear' || action.type === 'erase')
    {
        action.shapes.forEach(function (shape)
        {
            shape.remove();
        });
    }
    else
    {
        drawLayer.add(action.shape);
        relayoutShape(action.shape);
    }
    undoStack.push(action);
    updateHistoryButtons();
    syncDrawingToServer();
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
    deleteDrawingFromServer();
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
    currentShapeTool = activeTool;

    if (activeTool === 'eraser')
    {
        erasedInGesture = [];
        eraseShapesAt(pos);
        return;
    }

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
    if (!isDrawing)
    {
        return;
    }
    event.evt.preventDefault();

    const pos = drawLayer.getRelativePointerPosition();
    if (!pos)
    {
        return;
    }

    if (currentShapeTool === 'eraser')
    {
        eraseShapesAt(pos);
        return;
    }

    if (!currentShape || !drawStartPos)
    {
        return;
    }

    if (currentShapeTool === 'arrow' || currentShapeTool === 'line')
    {
        currentShape.points([drawStartPos.x, drawStartPos.y, pos.x, pos.y]);
    }
    else if (currentShapeTool === 'ellipse')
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
    let shouldSync = false;
    if (isDrawing && currentShapeTool === 'eraser' && erasedInGesture.length > 0)
    {
        discardRedoHistory();
        undoStack.push({ type: 'erase', shapes: erasedInGesture });
        updateHistoryButtons();
        shouldSync = true;
    }
    else if (isDrawing && currentShape)
    {
        anchorShape(currentShape, currentShapeTool);
        shouldSync = true;
    }
    isDrawing = false;
    currentShape = null;
    currentShapeTool = null;
    drawStartPos = null;
    erasedInGesture = [];

    if (shouldSync)
    {
        syncDrawingToServer();
    }
}

function canSyncDrawing()
{
    return (
        versesDrawOverlay.dataset.isAuthenticated === 'true'
        && Boolean(versesDrawOverlay.dataset.postUrl)
        && Boolean(versesDrawOverlay.dataset.deleteUrl)
        && Boolean(versesDrawOverlay.dataset.collectionName)
        && Boolean(versesDrawOverlay.dataset.book)
        && Boolean(versesDrawOverlay.dataset.chapter)
    );
}

function saveDrawingToServer()
{
    if (!canSyncDrawing())
    {
        return;
    }

    const body = new URLSearchParams();
    body.append('csrfmiddlewaretoken', getCsrfToken());
    body.append('collection_name', versesDrawOverlay.dataset.collectionName);
    body.append('book', versesDrawOverlay.dataset.book);
    body.append('chapter', versesDrawOverlay.dataset.chapter);
    body.append('drawing', drawLayer.toJSON());

    fetch(versesDrawOverlay.dataset.postUrl, {
        method: 'POST',
        body: body,
        credentials: 'same-origin',
    }).catch(function (error)
    {
        console.error('Failed to save drawing:', error);
    });
}

function deleteDrawingFromServer()
{
    if (!canSyncDrawing())
    {
        return;
    }

    const body = new URLSearchParams();
    body.append('csrfmiddlewaretoken', getCsrfToken());
    body.append('collection_name', versesDrawOverlay.dataset.collectionName);
    body.append('book', versesDrawOverlay.dataset.book);
    body.append('chapter', versesDrawOverlay.dataset.chapter);

    fetch(versesDrawOverlay.dataset.deleteUrl, {
        method: 'POST',
        body: body,
        credentials: 'same-origin',
    }).catch(function (error)
    {
        console.error('Failed to delete drawing:', error);
    });
}

function syncDrawingToServer()
{
    if (drawLayer.getChildren().length === 0)
    {
        deleteDrawingFromServer();
    }
    else
    {
        saveDrawingToServer();
    }
}

function loadSavedDrawing()
{
    const savedDataEl = document.getElementById('savedDrawingData');
    if (!savedDataEl)
    {
        return;
    }

    try
    {
        const layerData = JSON.parse(savedDataEl.textContent);
        if (!layerData || !Array.isArray(layerData.children))
        {
            return;
        }

        layerData.children.forEach(function (childData)
        {
            const shape = Konva.Node.create(childData);
            drawLayer.add(shape);
        });

        relayoutAllShapes();
        updateHistoryButtons();
    }
    catch (error)
    {
        console.error('Failed to load saved drawing:', error);
    }
}

new ResizeObserver(scheduleRelayout).observe(versesScroll);
new MutationObserver(scheduleRelayout).observe(versesScroll, { childList: true, subtree: true });
window.addEventListener('resize', scheduleRelayout);
window.addEventListener('orientationchange', scheduleRelayout);
if (window.visualViewport)
{
    window.visualViewport.addEventListener('resize', scheduleRelayout);
}
if (document.fonts && document.fonts.ready)
{
    document.fonts.ready.then(scheduleRelayout);
}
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
loadSavedDrawing();
