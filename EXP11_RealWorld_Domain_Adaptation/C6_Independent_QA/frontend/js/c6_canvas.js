/**
 * CIVICFIX AI — EXP11 PHASE 9.2.1-C6
 * HIGH-PERFORMANCE 2D CANVAS CONTROLLER
 */

class QAAnnotationCanvas {
  constructor(canvasElement, options = {}) {
    this.canvas = canvasElement;
    this.ctx = canvasElement.getContext('2d');
    this.options = options;

    // Image State
    this.image = new Image();
    this.imageLoaded = false;
    this.imgWidth = 3000;
    this.imgHeight = 4000;

    // Viewport Transformation
    this.scale = 1.0;
    this.panX = 0;
    this.panY = 0;
    this.minScale = 0.05;
    this.maxScale = 10.0;

    // Interactive State
    this.isPanning = false;
    this.isDrawing = false;
    this.startPanX = 0;
    this.startPanY = 0;
    this.drawStartX = 0;
    this.drawStartY = 0;
    this.drawCurrentX = 0;
    this.drawCurrentY = 0;

    // Mode: 'PAN' or 'DRAW'
    this.mode = 'PAN';
    this.showBoxes = true;

    // Annotations
    this.boxes = [];
    this.missedBoxes = [];
    this.selectedBoxId = null;
    this.hoveredBoxId = null;

    // Callbacks
    this.onBoxSelected = options.onBoxSelected || (() => {});
    this.onBoxDrawn = options.onBoxDrawn || (() => {});
    this.onCoordsUpdate = options.onCoordsUpdate || (() => {});
    this.onZoomChange = options.onZoomChange || (() => {});

    this.initEventListeners();
    this.resizeCanvas();
  }

  resizeCanvas() {
    const parent = this.canvas.parentElement;
    if (!parent) return;
    this.canvas.width = parent.clientWidth;
    this.canvas.height = parent.clientHeight;
    this.render();
  }

  loadImage(url, width = 3000, height = 4000) {
    this.imageLoaded = false;
    this.imgWidth = width;
    this.imgHeight = height;
    this.image.onload = () => {
      this.imageLoaded = true;
      this.fitToScreen();
      this.render();
    };
    this.image.onerror = (err) => {
      console.error('Failed to load image:', url, err);
    };
    this.image.src = url;
  }

  setBoxes(boxes, missedBoxes = []) {
    this.boxes = boxes || [];
    this.missedBoxes = missedBoxes || [];
    this.render();
  }

  setSelectedBox(boxId) {
    this.selectedBoxId = boxId;
    this.render();
  }

  setMode(mode) {
    this.mode = mode;
    if (mode === 'DRAW') {
      this.canvas.parentElement.classList.add('drawing');
    } else {
      this.canvas.parentElement.classList.remove('drawing');
    }
  }

  toggleBoxVisibility() {
    this.showBoxes = !this.showBoxes;
    this.render();
    return this.showBoxes;
  }

  fitToScreen() {
    if (!this.canvas.width || !this.canvas.height) return;
    const padding = 32;
    const availW = this.canvas.width - padding;
    const availH = this.canvas.height - padding;

    const scaleW = availW / this.imgWidth;
    const scaleH = availH / this.imgHeight;
    this.scale = Math.min(scaleW, scaleH);

    this.panX = (this.canvas.width - this.imgWidth * this.scale) / 2;
    this.panY = (this.canvas.height - this.imgHeight * this.scale) / 2;

    this.onZoomChange(this.scale);
    this.render();
  }

  zoom100() {
    const cx = this.canvas.width / 2;
    const cy = this.canvas.height / 2;
    const oldScale = this.scale;
    this.scale = 1.0;

    this.panX = cx - (cx - this.panX) * (this.scale / oldScale);
    this.panY = cy - (cy - this.panY) * (this.scale / oldScale);

    this.onZoomChange(this.scale);
    this.render();
  }

  zoomBy(factor) {
    const cx = this.canvas.width / 2;
    const cy = this.canvas.height / 2;
    this.zoomAt(cx, cy, factor);
  }

  zoomAt(screenX, screenY, factor) {
    const oldScale = this.scale;
    let newScale = this.scale * factor;
    newScale = Math.max(this.minScale, Math.min(this.maxScale, newScale));

    this.panX = screenX - (screenX - this.panX) * (newScale / oldScale);
    this.panY = screenY - (screenY - this.panY) * (newScale / oldScale);
    this.scale = newScale;

    this.onZoomChange(this.scale);
    this.render();
  }

  zoomToBox(box) {
    if (!box) return;
    const boxPxX = (box.x_percent / 100.0) * this.imgWidth;
    const boxPxY = (box.y_percent / 100.0) * this.imgHeight;
    const boxPxW = (box.width_percent / 100.0) * this.imgWidth;
    const boxPxH = (box.height_percent / 100.0) * this.imgHeight;

    const padding = 120;
    const scaleW = (this.canvas.width - padding) / boxPxW;
    const scaleH = (this.canvas.height - padding) / boxPxH;
    this.scale = Math.min(scaleW, scaleH, 3.0); // Up to 300% zoom

    const boxCenterX = boxPxX + boxPxW / 2;
    const boxCenterY = boxPxY + boxPxH / 2;

    this.panX = this.canvas.width / 2 - boxCenterX * this.scale;
    this.panY = this.canvas.height / 2 - boxCenterY * this.scale;

    this.onZoomChange(this.scale);
    this.render();
  }

  // Coordinate Conversion
  screenToImage(sx, sy) {
    const ix = (sx - this.panX) / this.scale;
    const iy = (sy - this.panY) / this.scale;
    return {
      x: ix,
      y: iy,
      xPct: (ix / this.imgWidth) * 100.0,
      yPct: (iy / this.imgHeight) * 100.0,
    };
  }

  imageToScreen(ix, iy) {
    return {
      x: ix * this.scale + this.panX,
      y: iy * this.scale + this.panY,
    };
  }

  initEventListeners() {
    window.addEventListener('resize', () => this.resizeCanvas());

    this.canvas.addEventListener('wheel', (e) => {
      e.preventDefault();
      const rect = this.canvas.getBoundingClientRect();
      const sx = e.clientX - rect.left;
      const sy = e.clientY - rect.top;
      const factor = e.deltaY < 0 ? 1.15 : 0.85;
      this.zoomAt(sx, sy, factor);
    }, { passive: false });

    this.canvas.addEventListener('mousedown', (e) => {
      const rect = this.canvas.getBoundingClientRect();
      const sx = e.clientX - rect.left;
      const sy = e.clientY - rect.top;

      if (e.button === 1 || (e.button === 0 && this.mode === 'PAN' && !this.findBoxAt(sx, sy))) {
        // Start Pan
        this.isPanning = true;
        this.startPanX = sx - this.panX;
        this.startPanY = sy - this.panY;
        this.canvas.parentElement.classList.add('panning');
      } else if (e.button === 0 && this.mode === 'DRAW') {
        // Start Draw
        const imgCoords = this.screenToImage(sx, sy);
        this.isDrawing = true;
        this.drawStartX = imgCoords.xPct;
        this.drawStartY = imgCoords.yPct;
        this.drawCurrentX = imgCoords.xPct;
        this.drawCurrentY = imgCoords.yPct;
      } else if (e.button === 0 && this.mode === 'PAN') {
        // Click selection
        const hitBox = this.findBoxAt(sx, sy);
        if (hitBox) {
          this.selectedBoxId = hitBox.box_id;
          this.onBoxSelected(hitBox);
          this.render();
        }
      }
    });

    window.addEventListener('mousemove', (e) => {
      const rect = this.canvas.getBoundingClientRect();
      const sx = e.clientX - rect.left;
      const sy = e.clientY - rect.top;

      if (this.isPanning) {
        this.panX = sx - this.startPanX;
        this.panY = sy - this.startPanY;
        this.render();
      } else if (this.isDrawing) {
        const imgCoords = this.screenToImage(sx, sy);
        this.drawCurrentX = Math.max(0, Math.min(100, imgCoords.xPct));
        this.drawCurrentY = Math.max(0, Math.min(100, imgCoords.yPct));
        this.render();
      } else {
        // Hover detection
        const hitBox = this.findBoxAt(sx, sy);
        const newHover = hitBox ? hitBox.box_id : null;
        if (newHover !== this.hoveredBoxId) {
          this.hoveredBoxId = newHover;
          this.render();
        }

        const imgCoords = this.screenToImage(sx, sy);
        this.onCoordsUpdate({
          xPct: Math.max(0, Math.min(100, imgCoords.xPct)),
          yPct: Math.max(0, Math.min(100, imgCoords.yPct)),
          xPx: Math.max(0, Math.min(this.imgWidth, Math.round(imgCoords.x))),
          yPx: Math.max(0, Math.min(this.imgHeight, Math.round(imgCoords.y))),
        });
      }
    });

    window.addEventListener('mouseup', (e) => {
      if (this.isPanning) {
        this.isPanning = false;
        this.canvas.parentElement.classList.remove('panning');
      }

      if (this.isDrawing) {
        this.isDrawing = false;
        const x = Math.min(this.drawStartX, this.drawCurrentX);
        const y = Math.min(this.drawStartY, this.drawCurrentY);
        const w = Math.abs(this.drawCurrentX - this.drawStartX);
        const h = Math.abs(this.drawCurrentY - this.drawStartY);

        // Minimum box threshold: at least 0.5% in dimensions
        if (w >= 0.5 && h >= 0.5) {
          this.onBoxDrawn({
            x_percent: x,
            y_percent: y,
            width_percent: w,
            height_percent: h,
          });
        }
        this.render();
      }
    });
  }

  findBoxAt(sx, sy) {
    if (!this.showBoxes) return null;
    const imgCoords = this.screenToImage(sx, sy);
    const xPct = imgCoords.xPct;
    const yPct = imgCoords.yPct;

    // Check in reverse order so top-most drawn box is hit first
    for (let i = this.boxes.length - 1; i >= 0; i--) {
      const b = this.boxes[i];
      if (
        xPct >= b.x_percent &&
        xPct <= b.x_percent + b.width_percent &&
        yPct >= b.y_percent &&
        yPct <= b.y_percent + b.height_percent
      ) {
        return b;
      }
    }
    return null;
  }

  render() {
    const ctx = this.ctx;
    ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);

    // Draw Image
    if (this.imageLoaded) {
      ctx.save();
      ctx.translate(this.panX, this.panY);
      ctx.scale(this.scale, this.scale);

      ctx.imageSmoothingEnabled = true;
      ctx.imageSmoothingQuality = 'high';
      ctx.drawImage(this.image, 0, 0, this.imgWidth, this.imgHeight);

      ctx.restore();
    } else {
      ctx.fillStyle = '#131d33';
      ctx.fillRect(0, 0, this.canvas.width, this.canvas.height);
      ctx.fillStyle = '#64748b';
      ctx.font = '14px Inter, sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText('Loading image...', this.canvas.width / 2, this.canvas.height / 2);
      return;
    }

    if (!this.showBoxes) return;

    // Draw C5 Bounding Boxes
    this.boxes.forEach((box) => {
      this.renderBox(box, false);
    });

    // Draw Reviewer Missed Bounding Boxes
    this.missedBoxes.forEach((mBox) => {
      this.renderBox(mBox, true);
    });

    // Draw Temporary In-Progress Drawn Box
    if (this.isDrawing) {
      const x = Math.min(this.drawStartX, this.drawCurrentX);
      const y = Math.min(this.drawStartY, this.drawCurrentY);
      const w = Math.abs(this.drawCurrentX - this.drawStartX);
      const h = Math.abs(this.drawCurrentY - this.drawStartY);

      const sPos = this.imageToScreen((x / 100.0) * this.imgWidth, (y / 100.0) * this.imgHeight);
      const sW = (w / 100.0) * this.imgWidth * this.scale;
      const sH = (h / 100.0) * this.imgHeight * this.scale;

      ctx.strokeStyle = '#f59e0b';
      ctx.setLineDash([4, 4]);
      ctx.lineWidth = 2;
      ctx.strokeRect(sPos.x, sPos.y, sW, sH);
      ctx.fillStyle = 'rgba(245, 158, 11, 0.2)';
      ctx.fillRect(sPos.x, sPos.y, sW, sH);
      ctx.setLineDash([]);
    }
  }

  renderBox(box, isMissed = false) {
    const ctx = this.ctx;
    const pxX = (box.x_percent / 100.0) * this.imgWidth;
    const pxY = (box.y_percent / 100.0) * this.imgHeight;
    const pxW = (box.width_percent / 100.0) * this.imgWidth;
    const pxH = (box.height_percent / 100.0) * this.imgHeight;

    const sPos = this.imageToScreen(pxX, pxY);
    const sW = pxW * this.scale;
    const sH = pxH * this.scale;

    const isSelected = this.selectedBoxId === box.box_id;
    const isHovered = this.hoveredBoxId === box.box_id;

    // Determine colors
    let strokeColor = '#06b6d4'; // Cyan default
    let fillColor = 'rgba(6, 182, 212, 0.1)';

    if (isMissed) {
      strokeColor = '#f59e0b'; // Amber for missed
      fillColor = 'rgba(245, 158, 11, 0.15)';
    } else if (box.qa_decision === 'PASS') {
      strokeColor = '#10b981'; // Green
      fillColor = 'rgba(16, 185, 129, 0.15)';
    } else if (box.qa_decision === 'NEEDS_REVIEW') {
      strokeColor = '#f59e0b'; // Amber
      fillColor = 'rgba(245, 158, 11, 0.2)';
    } else if (box.qa_decision === 'FAIL') {
      strokeColor = '#f43f5e'; // Red
      fillColor = 'rgba(244, 63, 94, 0.25)';
    }

    if (isSelected) {
      strokeColor = '#facc15'; // Bright yellow selection
      fillColor = 'rgba(250, 204, 21, 0.25)';
    } else if (isHovered) {
      fillColor = 'rgba(255, 255, 255, 0.2)';
    }

    // Box rectangle
    ctx.lineWidth = isSelected ? 3 : 2;
    ctx.strokeStyle = strokeColor;
    if (isMissed) {
      ctx.setLineDash([6, 4]);
    } else {
      ctx.setLineDash([]);
    }

    ctx.strokeRect(sPos.x, sPos.y, sW, sH);
    ctx.fillStyle = fillColor;
    ctx.fillRect(sPos.x, sPos.y, sW, sH);
    ctx.setLineDash([]);

    // Header Label Tag
    const tagText = isMissed ? `MISSED: ${box.label}` : `#${box.box_index} ${box.label}`;
    ctx.font = 'bold 11px Inter, sans-serif';
    const textMetrics = ctx.measureText(tagText);
    const tagW = textMetrics.width + 10;
    const tagH = 18;

    const tagY = sPos.y - tagH >= 0 ? sPos.y - tagH : sPos.y;

    ctx.fillStyle = strokeColor;
    ctx.fillRect(sPos.x, tagY, tagW, tagH);

    ctx.fillStyle = strokeColor === '#facc15' || strokeColor === '#10b981' || strokeColor === '#f59e0b' ? '#070c18' : '#ffffff';
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.fillText(tagText, sPos.x + 5, tagY + tagH / 2);
  }
}

