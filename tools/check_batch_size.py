import torch
from ultralytics import YOLO

device = 0
print(f"Testing YOLO26s batch memory on device {device} ({torch.cuda.get_device_name(device)})")
print(f"Total VRAM: {torch.cuda.get_device_properties(device).total_memory / (1024**3):.2f} GB")

for b in [8, 6, 4]:
    torch.cuda.empty_cache()
    torch.cuda.reset_peak_memory_stats(device)
    try:
        model = YOLO("yolo26s.pt")
        m = model.model.to(device)
        m.train()
        x = torch.randn(b, 3, 800, 800, device=device, requires_grad=True)
        with torch.amp.autocast('cuda', enabled=True):
            out = m(x)
            # Find all tensors with grad_fn
            tensors = []
            def collect(obj):
                if isinstance(obj, torch.Tensor):
                    tensors.append(obj)
                elif isinstance(obj, (list, tuple)):
                    for item in obj:
                        collect(item)
                elif isinstance(obj, dict):
                    for v in obj.values():
                        collect(v)
            collect(out)
            loss = sum(t.sum() for t in tensors)
            loss.backward()
        peak_vram = torch.cuda.max_memory_allocated(device) / (1024**3)
        print(f"Batch {b} @ imgsz=800: SUCCESS - Peak VRAM: {peak_vram:.2f} GB")
    except Exception as e:
        print(f"Batch {b} @ imgsz=800: FAILED - {e}")
