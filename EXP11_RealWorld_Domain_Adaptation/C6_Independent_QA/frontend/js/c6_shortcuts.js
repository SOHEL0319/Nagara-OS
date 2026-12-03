/**
 * CIVICFIX AI — EXP11 PHASE 9.2.1-C6
 * KEYBOARD SHORTCUTS MANAGER
 */

class QAShortcutsManager {
  constructor(app) {
    this.app = app;
    this.enabled = true;
    this.init();
  }

  init() {
    window.addEventListener('keydown', (e) => {
      if (!this.enabled) return;

      // Ignore when user is actively editing an input or textarea
      const activeEl = document.activeElement;
      const isInput = activeEl && (activeEl.tagName === 'INPUT' || activeEl.tagName === 'TEXTAREA' || activeEl.tagName === 'SELECT');
      
      // Allow Escape even in inputs to blur
      if (e.key === 'Escape') {
        if (isInput) activeEl.blur();
        this.app.closeAllModals();
        return;
      }

      if (isInput) return;

      switch (e.key) {
        // Quick Decision on Selected Box
        case '1':
          e.preventDefault();
          this.app.quickDecideSelectedBox('PASS');
          break;
        case '2':
          e.preventDefault();
          this.app.quickDecideSelectedBox('NEEDS_REVIEW');
          break;
        case '3':
          e.preventDefault();
          this.app.quickDecideSelectedBox('FAIL');
          break;

        // Box Navigation
        case 'Tab':
          e.preventDefault();
          if (e.shiftKey) {
            this.app.selectPrevBox();
          } else {
            this.app.selectNextBox();
          }
          break;

        // Task Navigation
        case '[':
        case 'ArrowLeft':
          if (!e.ctrlKey && !e.metaKey) {
            e.preventDefault();
            this.app.navigatePrevTask();
          }
          break;
        case ']':
        case 'ArrowRight':
          if (!e.ctrlKey && !e.metaKey) {
            e.preventDefault();
            this.app.navigateNextTask();
          }
          break;

        // Canvas Viewport Controls
        case 'f':
        case 'F':
        case '0':
          e.preventDefault();
          this.app.canvas.fitToScreen();
          break;
        case 'z':
        case 'Z':
          e.preventDefault();
          this.app.zoomToSelectedBox();
          break;
        case 'b':
        case 'B':
          e.preventDefault();
          this.app.toggleBoxOverlay();
          break;
        case 'm':
        case 'M':
          e.preventDefault();
          this.app.toggleDrawMode();
          break;

        // Help Modal
        case '?':
          e.preventDefault();
          this.app.openShortcutsModal();
          break;

        default:
          break;
      }
    });
  }
}

