import os
import sys
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from PIL import Image, ImageTk

# ============================================================
# CivicFix AI - Production Annotation Tool (Tkinter-based)
# Supported Classes:
# 0 = pothole
# 1 = garbage_overflow
# ============================================================

CLASSES = {
    0: {"name": "Pothole", "color": "#FF2D55"},           # Bright red/pink
    1: {"name": "Garbage Overflow", "color": "#FF9500"}   # Bright orange
}

CLASS_NAMES = {0: "pothole", 1: "garbage_overflow"}
VALID_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def resolve_label_path(image_path: Path) -> Path:
    """
    Automatically determine YOLO label output path corresponding to an image.
    Preserves train/val/test split directory structure.
    """
    path_str = str(image_path)
    lower_path = path_str.lower()
    
    if "\\images\\" in lower_path:
        idx = lower_path.rfind("\\images\\")
        prefix = path_str[:idx]
        suffix = path_str[idx + len("\\images\\"):]
        label_dir = Path(prefix) / "labels" / Path(suffix).parent
    elif "/images/" in lower_path:
        idx = lower_path.rfind("/images/")
        prefix = path_str[:idx]
        suffix = path_str[idx + len("/images/"):]
        label_dir = Path(prefix) / "labels" / Path(suffix).parent
    else:
        label_dir = image_path.parent / "labels"

    label_dir.mkdir(parents=True, exist_ok=True)
    return label_dir / f"{image_path.stem}.txt"


class CivicFixAnnotatorApp:
    def __init__(self, root: tk.Tk, image_path: Path = None):
        self.root = root
        self.root.title("CivicFix AI Annotator")
        self.root.geometry("1280x880")
        self.root.minsize(950, 650)

        self.image_path = image_path
        self.label_path = None
        self.original_image = None
        self.display_image = None
        self.photo_image = None

        self.orig_w = 0
        self.orig_h = 0
        self.scale = 1.0

        # Annotations state: list of dicts:
        # {"class_id": int, "orig_box": (x1, y1, x2, y2), "canvas_id": int, "text_id": int}
        self.boxes = []
        self.selected_box_idx = None
        self.undo_stack = []

        # Mouse drawing state
        self.drag_start_x = None
        self.drag_start_y = None
        self.temp_rect_id = None
        self.drawing_mode = True  # True: drag to draw; False: select mode

        # Selected class variable
        self.current_class_var = tk.IntVar(value=0)

        # Build UI layout
        self._build_ui()

        # Bind keyboard shortcuts
        self._bind_shortcuts()

        # Load image if provided
        if self.image_path and self.image_path.exists():
            self.load_image(self.image_path)
        else:
            self._prompt_open_image()

    def _build_ui(self):
        # Top toolbar
        toolbar = ttk.Frame(self.root, padding="6 6 6 6")
        toolbar.pack(side=tk.TOP, fill=tk.X)

        ttk.Button(toolbar, text="📂 Open Image", command=self._open_image_dialog).pack(side=tk.LEFT, padx=4)
        ttk.Button(toolbar, text="💾 Save (Ctrl+S)", command=self.save_annotations, style="Accent.TButton").pack(side=tk.LEFT, padx=4)
        ttk.Button(toolbar, text="↩ Undo (Ctrl+Z)", command=self.undo).pack(side=tk.LEFT, padx=4)
        ttk.Button(toolbar, text="🗑 Delete Selected", command=self.delete_selected_box).pack(side=tk.LEFT, padx=4)
        ttk.Button(toolbar, text="🧹 Clear All", command=self.clear_all_boxes).pack(side=tk.LEFT, padx=4)

        # File & resolution info in toolbar
        self.info_label = ttk.Label(toolbar, text="No image loaded", font=("Segoe UI", 9, "bold"))
        self.info_label.pack(side=tk.RIGHT, padx=10)

        # Main content pane (Canvas on left, Sidebar on right)
        main_pane = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        main_pane.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=6, pady=4)

        # Canvas container
        canvas_frame = ttk.Frame(main_pane)
        main_pane.add(canvas_frame, weight=4)

        self.canvas = tk.Canvas(
            canvas_frame,
            bg="#1E1E1E",
            cursor="crosshair",
            highlightthickness=0
        )
        self.canvas.pack(fill=tk.BOTH, expand=True)

        self.canvas.bind("<ButtonPress-1>", self._on_canvas_press)
        self.canvas.bind("<B1-Motion>", self._on_canvas_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_canvas_release)

        # Sidebar container
        sidebar = ttk.Frame(main_pane, padding="10 10 10 10", width=320)
        main_pane.add(sidebar, weight=1)

        # Class Selection Group
        class_frame = ttk.LabelFrame(sidebar, text=" Class Selection ", padding="10 10 10 10")
        class_frame.pack(fill=tk.X, pady=(0, 10))

        rb_pothole = ttk.Radiobutton(
            class_frame,
            text="0: Pothole (🔴)",
            variable=self.current_class_var,
            value=0,
            command=self._on_class_radio_change
        )
        rb_pothole.pack(anchor=tk.W, pady=4)

        rb_garbage = ttk.Radiobutton(
            class_frame,
            text="1: Garbage Overflow (🟠)",
            variable=self.current_class_var,
            value=1,
            command=self._on_class_radio_change
        )
        rb_garbage.pack(anchor=tk.W, pady=4)

        # Mode toggle
        mode_frame = ttk.Frame(class_frame)
        mode_frame.pack(fill=tk.X, pady=6)
        ttk.Button(mode_frame, text="Change Class of Selected", command=self._change_selected_class).pack(fill=tk.X)

        # Object Count Summary Group
        count_frame = ttk.LabelFrame(sidebar, text=" Objects Summary ", padding="10 10 10 10")
        count_frame.pack(fill=tk.X, pady=(0, 10))

        self.pothole_count_label = ttk.Label(count_frame, text="Potholes (0): 0", font=("Segoe UI", 10, "bold"), foreground="#FF2D55")
        self.pothole_count_label.pack(anchor=tk.W, pady=2)

        self.garbage_count_label = ttk.Label(count_frame, text="Garbage Overflow (1): 0", font=("Segoe UI", 10, "bold"), foreground="#FF9500")
        self.garbage_count_label.pack(anchor=tk.W, pady=2)

        self.total_count_label = ttk.Label(count_frame, text="Total Objects: 0", font=("Segoe UI", 10))
        self.total_count_label.pack(anchor=tk.W, pady=2)

        # Bounding Boxes List Group
        list_frame = ttk.LabelFrame(sidebar, text=" Bounding Boxes ", padding="8 8 8 8")
        list_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 10))

        self.box_tree = ttk.Treeview(
            list_frame,
            columns=("class", "coords"),
            show="headings",
            selectmode="browse",
            height=8
        )
        self.box_tree.heading("class", text="Class")
        self.box_tree.heading("coords", text="Box (W x H)")
        self.box_tree.column("class", width=90, anchor=tk.CENTER)
        self.box_tree.column("coords", width=120, anchor=tk.CENTER)

        tree_scroll = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.box_tree.yview)
        self.box_tree.configure(yscrollcommand=tree_scroll.set)

        self.box_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        tree_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        self.box_tree.bind("<<TreeviewSelect>>", self._on_tree_select)

        # Status Bar
        self.status_bar = ttk.Label(
            self.root,
            text="Ready. Draw bounding boxes with mouse drag.",
            relief=tk.SUNKEN,
            anchor=tk.W,
            padding="4 2 4 2"
        )
        self.status_bar.pack(side=tk.BOTTOM, fill=tk.X)

    def _bind_shortcuts(self):
        self.root.bind("<Control-s>", lambda e: self.save_annotations())
        self.root.bind("<Control-z>", lambda e: self.undo())
        self.root.bind("<Delete>", lambda e: self.delete_selected_box())
        self.root.bind("<BackSpace>", lambda e: self.delete_selected_box())
        self.root.bind("<Escape>", lambda e: self.deselect_all())
        self.root.bind("1", lambda e: self._set_class(0))
        self.root.bind("2", lambda e: self._set_class(1))

    def _set_class(self, cls_id: int):
        self.current_class_var.set(cls_id)
        self._on_class_radio_change()

    def _open_image_dialog(self):
        path = filedialog.askopenfilename(
            title="Select Road Damage Image",
            filetypes=[
                ("Image files", "*.jpg *.jpeg *.png *.bmp *.webp"),
                ("All files", "*.*")
            ]
        )
        if path:
            self.load_image(Path(path))

    def _prompt_open_image(self):
        self._set_status("Please open an image file to begin annotating.")

    def load_image(self, image_path: Path):
        """Loads image, scales for canvas, and loads existing YOLO label if present."""
        if not image_path.exists():
            messagebox.showerror("Error", f"Image not found:\n{image_path}")
            return

        self.image_path = image_path
        self.label_path = resolve_label_path(image_path)

        try:
            self.original_image = Image.open(image_path).convert("RGB")
            self.orig_w, self.orig_h = self.original_image.size
        except Exception as e:
            messagebox.showerror("Error", f"Failed to load image: {e}")
            return

        # Clear existing state
        self.boxes.clear()
        self.selected_box_idx = None
        self.undo_stack.clear()

        # Load existing YOLO annotations if present
        self._load_existing_labels()

        # Render on canvas
        self._resize_and_render()

        # Update info labels
        self.info_label.config(
            text=f"Image: {image_path.name} | Res: {self.orig_w}x{self.orig_h} px | Label: {self.label_path.name}"
        )
        self._set_status(f"Loaded {image_path.name} ({self.orig_w}x{self.orig_h}). Ready.")

    def _load_existing_labels(self):
        """Reads YOLO format label file if it exists and populates self.boxes."""
        if not self.label_path or not self.label_path.exists():
            self._update_ui_counts_and_tree()
            return

        try:
            content = self.label_path.read_text(encoding="utf-8-sig", errors="replace")
            lines = [l.strip() for l in content.splitlines() if l.strip()]
            for l_idx, line in enumerate(lines, 1):
                parts = line.split()
                if len(parts) != 5:
                    continue
                try:
                    cls_id = int(parts[0])
                    xc = float(parts[1])
                    yc = float(parts[2])
                    w = float(parts[3])
                    h = float(parts[4])
                except ValueError:
                    continue

                if cls_id not in CLASSES:
                    continue

                # Convert normalized YOLO coordinates to original image coordinates
                orig_x1 = (xc - w / 2.0) * self.orig_w
                orig_y1 = (yc - h / 2.0) * self.orig_h
                orig_x2 = (xc + w / 2.0) * self.orig_w
                orig_y2 = (yc + h / 2.0) * self.orig_h

                # Clamp to original image bounds
                orig_x1 = max(0.0, min(orig_x1, float(self.orig_w)))
                orig_x2 = max(0.0, min(orig_x2, float(self.orig_w)))
                orig_y1 = max(0.0, min(orig_y1, float(self.orig_h)))
                orig_y2 = max(0.0, min(orig_y2, float(self.orig_h)))

                if orig_x2 - orig_x1 > 1 and orig_y2 - orig_y1 > 1:
                    self.boxes.append({
                        "class_id": cls_id,
                        "orig_box": (orig_x1, orig_y1, orig_x2, orig_y2)
                    })

            self._save_undo_state()
            self._update_ui_counts_and_tree()
        except Exception as e:
            messagebox.showwarning("Warning", f"Could not read existing label file:\n{e}")

    def _resize_and_render(self):
        """Fits image inside the canvas while preserving aspect ratio, then draws boxes."""
        if self.original_image is None:
            return

        canvas_w = self.canvas.winfo_width()
        canvas_h = self.canvas.winfo_height()

        # Handle initialization case where canvas has not finished geometry layout
        if canvas_w < 50 or canvas_h < 50:
            canvas_w = 900
            canvas_h = 650

        # Maintain margin
        max_w = max(100, canvas_w - 20)
        max_h = max(100, canvas_h - 20)

        scale_x = max_w / self.orig_w
        scale_y = max_h / self.orig_h
        self.scale = min(scale_x, scale_y, 1.0)

        disp_w = int(self.orig_w * self.scale)
        disp_h = int(self.orig_h * self.scale)

        self.display_image = self.original_image.resize((disp_w, disp_h), Image.Resampling.LANCZOS)
        self.photo_image = ImageTk.PhotoImage(self.display_image)

        self.canvas.delete("all")
        self.canvas.create_image(10, 10, anchor=tk.NW, image=self.photo_image, tags="image")

        # Redraw all boxes
        self._redraw_boxes()

    def _orig_to_canvas(self, x, y):
        """Converts original image pixel coordinate to canvas coordinate."""
        return 10 + x * self.scale, 10 + y * self.scale

    def _canvas_to_orig(self, cx, cy):
        """Converts canvas coordinate to original image pixel coordinate."""
        ox = (cx - 10) / self.scale
        oy = (cy - 10) / self.scale
        return max(0.0, min(ox, float(self.orig_w))), max(0.0, min(oy, float(self.orig_h)))

    def _redraw_boxes(self):
        """Draws all bounding boxes and text tags on canvas."""
        self.canvas.delete("annotation_box")

        for idx, box in enumerate(self.boxes):
            cls_id = box["class_id"]
            x1, y1, x2, y2 = box["orig_box"]
            cx1, cy1 = self._orig_to_canvas(x1, y1)
            cx2, cy2 = self._orig_to_canvas(x2, y2)

            is_selected = (idx == self.selected_box_idx)
            color = "#00FFFF" if is_selected else CLASSES[cls_id]["color"]
            width = 3 if is_selected else 2
            dash = (4, 2) if is_selected else None

            rect_id = self.canvas.create_rectangle(
                cx1, cy1, cx2, cy2,
                outline=color,
                width=width,
                dash=dash,
                tags=("annotation_box", f"box_{idx}")
            )

            # Class label banner
            cls_name = CLASSES[cls_id]["name"]
            tag_text = f"[{idx+1}] {cls_name}"
            text_bg = self.canvas.create_rectangle(
                cx1, cy1 - 18, cx1 + len(tag_text) * 7.5 + 4, cy1,
                fill=color,
                outline=color,
                tags=("annotation_box", f"tag_{idx}")
            )
            text_id = self.canvas.create_text(
                cx1 + 3, cy1 - 9,
                text=tag_text,
                fill="#000000" if is_selected else "#FFFFFF",
                font=("Segoe UI", 8, "bold"),
                anchor=tk.W,
                tags=("annotation_box", f"tag_{idx}")
            )

    # ------------------------------------------------------------
    # Mouse Interaction
    # ------------------------------------------------------------
    def _on_canvas_press(self, event):
        if not self.original_image:
            return

        # Check if clicked inside an existing box (selection)
        clicked_idx = self._find_box_under_cursor(event.x, event.y)
        if clicked_idx is not None and not (event.state & 0x0001): # Shift not held
            self._select_box(clicked_idx)
            return

        # Otherwise initiate new box drawing
        self.deselect_all()
        self.drag_start_x = event.x
        self.drag_start_y = event.y

        cls_id = self.current_class_var.get()
        color = CLASSES[cls_id]["color"]
        self.temp_rect_id = self.canvas.create_rectangle(
            event.x, event.y, event.x, event.y,
            outline=color,
            width=2,
            tags="temp_box"
        )

    def _on_canvas_drag(self, event):
        if self.temp_rect_id is not None:
            self.canvas.coords(
                self.temp_rect_id,
                self.drag_start_x,
                self.drag_start_y,
                event.x,
                event.y
            )

    def _on_canvas_release(self, event):
        if self.temp_rect_id is None:
            return

        self.canvas.delete(self.temp_rect_id)
        self.temp_rect_id = None

        if self.original_image is None or self.drag_start_x is None:
            return

        # Convert start & end coordinates to original image coordinates
        ox1, oy1 = self._canvas_to_orig(self.drag_start_x, self.drag_start_y)
        ox2, oy2 = self._canvas_to_orig(event.x, event.y)

        left = min(ox1, ox2)
        right = max(ox1, ox2)
        top = min(oy1, oy2)
        bottom = max(oy1, oy2)

        # Coordinate & size validation: minimum 5x5 pixels
        box_w = right - left
        box_h = bottom - top

        if box_w < 5 or box_h < 5:
            # Box is too small (accidental click)
            self._set_status("Box too small (min 5x5 px) — discarded.")
            return

        # Save to boxes
        cls_id = self.current_class_var.get()
        self.boxes.append({
            "class_id": cls_id,
            "orig_box": (left, top, right, bottom)
        })

        self._save_undo_state()
        self.selected_box_idx = len(self.boxes) - 1
        self._redraw_boxes()
        self._update_ui_counts_and_tree()
        self._set_status(f"Added {CLASSES[cls_id]['name']} box ({int(box_w)}x{int(box_h)} px).")

    def _find_box_under_cursor(self, cx, cy):
        """Finds topmost box index containing canvas coordinate (cx, cy)."""
        ox, oy = self._canvas_to_orig(cx, cy)
        for idx in reversed(range(len(self.boxes))):
            x1, y1, x2, y2 = self.boxes[idx]["orig_box"]
            if x1 <= ox <= x2 and y1 <= oy <= y2:
                return idx
        return None

    # ------------------------------------------------------------
    # Selection and Editing
    # ------------------------------------------------------------
    def _select_box(self, idx: int):
        if 0 <= idx < len(self.boxes):
            self.selected_box_idx = idx
            cls_id = self.boxes[idx]["class_id"]
            self.current_class_var.set(cls_id)
            self._redraw_boxes()

            # Select in treeview
            children = self.box_tree.get_children()
            if idx < len(children):
                self.box_tree.selection_set(children[idx])
                self.box_tree.see(children[idx])

            x1, y1, x2, y2 = self.boxes[idx]["orig_box"]
            w = int(x2 - x1)
            h = int(y2 - y1)
            self._set_status(f"Selected Box #{idx+1}: {CLASSES[cls_id]['name']} ({w}x{h} px)")

    def deselect_all(self):
        self.selected_box_idx = None
        self._redraw_boxes()
        self.box_tree.selection_remove(self.box_tree.selection())

    def _on_tree_select(self, event):
        selected_items = self.box_tree.selection()
        if not selected_items:
            return
        item_id = selected_items[0]
        children = self.box_tree.get_children()
        try:
            idx = children.index(item_id)
            self._select_box(idx)
        except ValueError:
            pass

    def _on_class_radio_change(self):
        """If a box is selected, changing radio updates its class immediately."""
        if self.selected_box_idx is not None and 0 <= self.selected_box_idx < len(self.boxes):
            new_cls = self.current_class_var.get()
            if self.boxes[self.selected_box_idx]["class_id"] != new_cls:
                self.boxes[self.selected_box_idx]["class_id"] = new_cls
                self._save_undo_state()
                self._redraw_boxes()
                self._update_ui_counts_and_tree()
                self._set_status(f"Updated Box #{self.selected_box_idx+1} to {CLASSES[new_cls]['name']}.")

    def _change_selected_class(self):
        if self.selected_box_idx is None:
            messagebox.showinfo("CivicFix", "Select a box first to change its class.")
            return
        self._on_class_radio_change()

    def delete_selected_box(self):
        if self.selected_box_idx is not None and 0 <= self.selected_box_idx < len(self.boxes):
            deleted = self.boxes.pop(self.selected_box_idx)
            self.selected_box_idx = None
            self._save_undo_state()
            self._redraw_boxes()
            self._update_ui_counts_and_tree()
            self._set_status(f"Deleted {CLASSES[deleted['class_id']]['name']} box.")
        else:
            self._set_status("No box selected to delete.")

    def clear_all_boxes(self):
        if not self.boxes:
            return
        if messagebox.askyesno("Confirm Clear", "Clear all bounding boxes on this image?"):
            self.boxes.clear()
            self.selected_box_idx = None
            self._save_undo_state()
            self._redraw_boxes()
            self._update_ui_counts_and_tree()
            self._set_status("Cleared all boxes.")

    # ------------------------------------------------------------
    # Undo System
    # ------------------------------------------------------------
    def _save_undo_state(self):
        snapshot = [
            {"class_id": b["class_id"], "orig_box": tuple(b["orig_box"])}
            for b in self.boxes
        ]
        self.undo_stack.append(snapshot)
        if len(self.undo_stack) > 30:
            self.undo_stack.pop(0)

    def undo(self):
        if len(self.undo_stack) > 1:
            self.undo_stack.pop()  # discard current
            prev_state = self.undo_stack[-1]
            self.boxes = [
                {"class_id": b["class_id"], "orig_box": tuple(b["orig_box"])}
                for b in prev_state
            ]
            self.selected_box_idx = None
            self._redraw_boxes()
            self._update_ui_counts_and_tree()
            self._set_status("Undid last action.")
        elif len(self.undo_stack) == 1:
            self.undo_stack.pop()
            self.boxes.clear()
            self.selected_box_idx = None
            self._redraw_boxes()
            self._update_ui_counts_and_tree()
            self._set_status("Undid last action (empty).")
        else:
            self._set_status("Nothing to undo.")

    # ------------------------------------------------------------
    # Statistics and UI Updates
    # ------------------------------------------------------------
    def _update_ui_counts_and_tree(self):
        pothole_count = sum(1 for b in self.boxes if b["class_id"] == 0)
        garbage_count = sum(1 for b in self.boxes if b["class_id"] == 1)
        total_count = len(self.boxes)

        self.pothole_count_label.config(text=f"Potholes (0): {pothole_count}")
        self.garbage_count_label.config(text=f"Garbage Overflow (1): {garbage_count}")
        self.total_count_label.config(text=f"Total Objects: {total_count}")

        # Update Treeview
        for item in self.box_tree.get_children():
            self.box_tree.delete(item)

        for idx, box in enumerate(self.boxes):
            cls_name = CLASSES[box["class_id"]]["name"]
            x1, y1, x2, y2 = box["orig_box"]
            dim_str = f"{int(x2 - x1)}x{int(y2 - y1)}"
            item_id = self.box_tree.insert("", tk.END, values=(f"#{idx+1} {cls_name}", dim_str))
            if idx == self.selected_box_idx:
                self.box_tree.selection_set(item_id)

    def _set_status(self, text: str):
        self.status_bar.config(text=text)

    # ------------------------------------------------------------
    # Save YOLO Annotations
    # ------------------------------------------------------------
    def save_annotations(self):
        """Converts boxes to normalized YOLO format and writes to label file."""
        if not self.image_path or not self.original_image:
            messagebox.showwarning("Warning", "No image loaded to save annotations for.")
            return

        lines = []
        for b in self.boxes:
            cls_id = b["class_id"]
            x1, y1, x2, y2 = b["orig_box"]

            box_w = abs(x2 - x1)
            box_h = abs(y2 - y1)
            center_x = min(x1, x2) + box_w / 2.0
            center_y = min(y1, y2) + box_h / 2.0

            # Normalize coordinates [0, 1]
            yolo_x = center_x / float(self.orig_w)
            yolo_y = center_y / float(self.orig_h)
            yolo_w = box_w / float(self.orig_w)
            yolo_h = box_h / float(self.orig_h)

            # Clamp safety
            yolo_x = max(0.0, min(1.0, yolo_x))
            yolo_y = max(0.0, min(1.0, yolo_y))
            yolo_w = max(0.0001, min(1.0, yolo_w))
            yolo_h = max(0.0001, min(1.0, yolo_h))

            lines.append(f"{cls_id} {yolo_x:.6f} {yolo_y:.6f} {yolo_w:.6f} {yolo_h:.6f}")

        try:
            content = "\n".join(lines) + ("\n" if lines else "")
            self.label_path.parent.mkdir(parents=True, exist_ok=True)
            self.label_path.write_text(content, encoding="utf-8")

            summary_msg = (
                f"Saved {len(lines)} annotations successfully!\n\n"
                f"Image: {self.image_path.name}\n"
                f"Label: {self.label_path}\n"
                f"Potholes: {sum(1 for b in self.boxes if b['class_id'] == 0)}\n"
                f"Garbage: {sum(1 for b in self.boxes if b['class_id'] == 1)}"
            )
            messagebox.showinfo("CivicFix AI Annotator", summary_msg)
            self._set_status(f"Saved {len(lines)} annotations to {self.label_path.name}.")
            print("=" * 60)
            print("CivicFix AI Annotations Saved")
            print("Image:", self.image_path)
            print("Label:", self.label_path)
            print("Total boxes:", len(lines))
            for line in lines:
                print(" ", line)
            print("=" * 60)
        except Exception as e:
            messagebox.showerror("Error", f"Failed saving label file:\n{e}")


def main():
    image_arg = None
    if len(sys.argv) > 1:
        candidate = Path(sys.argv[1])
        if candidate.exists() and candidate.suffix.lower() in VALID_IMAGE_EXTS:
            image_arg = candidate

    root = tk.Tk()
    
    # Modern styling
    style = ttk.Style()
    try:
        style.theme_use("clam")
    except Exception:
        pass

    app = CivicFixAnnotatorApp(root, image_arg)
    root.mainloop()


if __name__ == "__main__":
    main()
