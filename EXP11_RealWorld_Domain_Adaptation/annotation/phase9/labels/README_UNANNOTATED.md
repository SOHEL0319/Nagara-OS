# CIVICFIX AI — UNANNOTATED LABELS DIRECTORY

> [!CAUTION]
> **CRITICAL GOVERNANCE GUARD: DO NOT TREAT EMPTY LABEL FILES AS VERIFIED NEGATIVES.**
>
> All 85 `.txt` files in this directory are empty placeholder files prepared for annotation tooling (CVAT, Label Studio, semi-automated bounding box annotators).
>
> In YOLO object detection:
> - An empty `.txt` file represents a **verified negative background tile** with zero objects.
> - **THESE 85 IMAGES ARE POSITIVE ROAD DEFECTS (POTHOLES).**
> - Therefore, treating these files as training data prior to bounding box labeling will cause severe model degradation (teaching the detector that severe road cavities are background asphalt).
>
> **Training readiness is strictly `False` until human or verified tool-assisted bounding boxes are drawn, formatted, and certified.**
