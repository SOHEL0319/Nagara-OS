from PIL import Image

p = Image.open("scratch/pothole_tests/candidates/Letfern.jpg")
w, h = p.size
# Crop around the foreground pothole (bottom right-center)
crop = p.crop((int(w * 0.4), int(h * 0.45), int(w * 0.85), int(h * 0.85)))
crop.save("scratch/pothole_tests/crops/letfern_pothole_crop.jpg", quality=95)
print("Saved letfern_pothole_crop.jpg")

