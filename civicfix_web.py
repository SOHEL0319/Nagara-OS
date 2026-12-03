"""
CivicFix AI — Developer Diagnostics & Web Entry Gateway
Maintains the developer-only multi-threshold diagnostic tool while serving
the authentic CivicFix application at root.
"""
import os
from pathlib import Path
import shutil
import gradio as gr
from ultralytics import YOLO

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = Path(os.environ.get("CIVICFIX_UPLOAD_DIR", BASE_DIR / "debug_uploads")).resolve()
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

MODEL_EXP04 = Path(
    os.environ.get("CIVICFIX_MODEL_PATH", BASE_DIR / "models" / "CivicFix_Enhanced_EXP04_Transfer" / "weights" / "best.pt")
).resolve()
MODEL_V1 = (BASE_DIR / "checkpoints" / "V1_final" / "CivicFix_V1_best.pt").resolve()
ACTIVE_MODEL_PATH = MODEL_EXP04 if MODEL_EXP04.exists() else MODEL_V1

_cached_model = None

def get_diagnostic_model():
    global _cached_model
    if _cached_model is None:
        _cached_model = YOLO(str(ACTIVE_MODEL_PATH))
    return _cached_model

def diagnose(image_path):
    if not image_path:
        return None, "Upload an image first."

    image_path = Path(str(image_path))
    saved_input = UPLOAD_DIR / "last_upload.jpg"
    shutil.copy2(image_path, saved_input)

    print()
    print("=" * 60)
    print("CivicFix AI — Developer Diagnostics Sweep")
    print("=" * 60)
    print("Uploaded:", image_path)
    print("Saved as:", saved_input)
    print("Model:", ACTIVE_MODEL_PATH)

    lines = [
        "# CivicFix AI — Developer Diagnostics",
        "",
        f"**Active Model:** `{ACTIVE_MODEL_PATH.name}` | **Saved image:** `{saved_input.name}`",
        ""
    ]

    model = get_diagnostic_model()

    # Multi-threshold sweep from 0.05 to 0.35
    for conf in [0.05, 0.10, 0.15, 0.20, 0.25, 0.35]:
        result = model.predict(
            source=str(saved_input),
            imgsz=640,
            conf=conf,
            device=0,
            augment=False,
            verbose=False
        )[0]

        detections = []
        for box in result.boxes:
            class_id = int(box.cls[0])
            score = float(box.conf[0])
            detections.append(f"{model.names[class_id]}={score:.3f}")

        print(f"conf={conf:.2f} -> {detections}")
        lines.append(f"**conf {conf:.2f}:** " + (", ".join(detections) if detections else "none"))

    # Standard reference result at 0.35
    final = model.predict(
        source=str(saved_input),
        imgsz=640,
        conf=0.35,
        device=0,
        verbose=False
    )[0]
    annotated = final.plot(pil=True)

    lines.append("")
    lines.append(
        "The low-confidence sweep above displays raw candidates down to 0.05 to diagnose "
        "model sensitivity prior to production threshold triage."
    )

    return annotated, "\n\n".join(lines)

def create_diagnostic_app():
    """Builds the Gradio Developer Diagnostics UI for internal model inspection."""
    with gr.Blocks(title="CivicFix AI — Developer Diagnostics", analytics_enabled=False) as demo:
        gr.Markdown(
            """
# 🛠️ CivicFix AI — Developer Diagnostics (Internal Tool)
*Accessible via Settings & Model > Developer Diagnostics*

Upload a road inspection scene to perform an automated multi-threshold sensitivity sweep (conf 0.05 to 0.35).
This verifies whether low-confidence candidates exist prior to municipal threshold triage.
"""
        )

        with gr.Row():
            with gr.Column():
                image = gr.Image(
                    label="Road Image",
                    sources=["upload"],
                    type="filepath"
                )
                button = gr.Button(
                    "🔍 Run Multi-Threshold Diagnostic",
                    variant="primary"
                )
            with gr.Column():
                output = gr.Image(
                    label="Detection Result (conf >= 0.35)"
                )
                report = gr.Markdown()

        button.click(
            diagnose,
            inputs=image,
            outputs=[output, report]
        )
    return demo

if __name__ == "__main__":
    import uvicorn
    # When running civicfix_web.py, launch the full CivicFix application on port 7860
    # serving the authentic product UI at / and Developer Diagnostics at /developer-diagnostics
    print("=" * 60)
    print("CivicFix AI — Launching Full Web Application on http://127.0.0.1:7860")
    print("Main Product UI:         http://127.0.0.1:7860/")
    print("Developer Diagnostics:   http://127.0.0.1:7860/developer-diagnostics")
    print("=" * 60)
    uvicorn.run("civicfix_service.api:app", host="127.0.0.1", port=7860, reload=False)