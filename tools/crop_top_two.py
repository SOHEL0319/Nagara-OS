from PIL import Image

# Crop Ballynahatty pothole
im1 = Image.open("scratch/pothole_tests/batch2/Ballynahatty.jpg")
w1, h1 = im1.size
c1 = im1.crop((int(w1 * 0.15), int(h1 * 0.5), int(w1 * 0.45), int(h1 * 0.85)))
c1.save("scratch/pothole_tests/crops/ballynahatty_pothole.jpg", quality=95)

# Crop Rosemary pothole
im2 = Image.open("scratch/pothole_tests/batch2/Rosemary.jpg")
w2, h2 = im2.size
c2 = im2.crop((int(w2 * 0.55), int(h2 * 0.65), int(w2 * 0.95), int(h2 * 0.98)))
c2.save("scratch/pothole_tests/crops/rosemary_pothole.jpg", quality=95)

print("Saved ballynahatty_pothole.jpg and rosemary_pothole.jpg")

